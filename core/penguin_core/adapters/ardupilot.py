"""ArduPilot adapter: MAVLink2 via pymavlink.

Connects to a flight controller (through mavlink-router on the Pi), or to
ArduPilot SITL on a laptop. The connection string is anything pymavlink
accepts, e.g. ``udpin:0.0.0.0:14551`` (router endpoint on the Pi),
``tcp:127.0.0.1:5760`` (SITL) or ``COM5,115200`` (USB on Windows).
"""
from __future__ import annotations

import copy
import functools
import json
import logging
import math
import os
import socket
import struct
import threading
import time
from pathlib import Path

os.environ.setdefault("MAVLINK20", "1")
from pymavlink import mavutil  # noqa: E402

from .. import boards  # noqa: E402
from ..dronecan import NodeWatcher  # noqa: E402
from .base import (  # noqa: E402
    Capabilities,
    CommandError,
    Firmware,
    FirmwareAdapter,
    VehicleState,
)

log = logging.getLogger(__name__)
mav = mavutil.mavlink

# Core identifies as the ground station. ArduPilot's lost-GCS failsafe
# (FS_GCS_ENABLE) watches heartbeats from MAV_GCS_SYSID, which defaults to 255.
GCS_SYSID = 255
GCS_COMPID = mav.MAV_COMP_ID_MISSIONPLANNER

# Messages Core asks for, in Hz.
STREAMS = {
    mav.MAVLINK_MSG_ID_ATTITUDE: 10,
    mav.MAVLINK_MSG_ID_LOCAL_POSITION_NED: 5,
    mav.MAVLINK_MSG_ID_GLOBAL_POSITION_INT: 5,
    mav.MAVLINK_MSG_ID_SYS_STATUS: 2,
    mav.MAVLINK_MSG_ID_EKF_STATUS_REPORT: 2,
    mav.MAVLINK_MSG_ID_EXTENDED_SYS_STATE: 2,
    mav.MAVLINK_MSG_ID_RC_CHANNELS: 2,
}

PREARM_BIT = mav.MAV_SYS_STATUS_PREARM_CHECK
EKF_POS_OK = mav.EKF_POS_HORIZ_REL | mav.EKF_POS_HORIZ_ABS
IN_AIR = {
    mav.MAV_LANDED_STATE_IN_AIR,
    mav.MAV_LANDED_STATE_TAKEOFF,
    mav.MAV_LANDED_STATE_LANDING,
}
PARAM_META = Path(__file__).parent.parent / "data" / "ardupilot_copter_params.json"
IDENTITY_WAIT = 3.0  # s to wait for AUTOPILOT_VERSION before using the system ID
HEARTBEAT_TIMEOUT = 2.0  # seconds without FC heartbeat = link lost
RC_TIMEOUT = 1.5  # seconds without live RC channels = no radio

# MAVLink FTP (mavlink.io/en/services/ftp.html), for @SYS/uarts.txt
FTP_TERMINATE, FTP_OPEN_RO, FTP_READ, FTP_ACK, FTP_NAK = 1, 4, 5, 128, 129
FTP_EOF = 6
FTP_CHUNK = 239


class ArduPilotAdapter(FirmwareAdapter):
    firmware = Firmware.ARDUPILOT
    capabilities = Capabilities(
        autonomous_flight=True,
        position_hold=True,
        gripper=True,
        led_control=True,
        parameters=True,
        motor_test=True,
    )

    def __init__(self, connection: str, baud: int = 921600, usb_product: str = "", sitl: bool | None = None):
        """``usb_product`` is the USB product string of the port (the hwdef
        name on ChibiOS boards), which picks the exact board when several
        share a board ID. ``sitl`` marks the simulator (default: a TCP link
        to port 5760, SITL's own)."""
        self._url = connection
        self._baud = baud
        self._usb_product = usb_product
        self._sitl = connection.endswith(":5760") if sitl is None else sitl
        self._board_id: int | None = None
        self._version_seen = False
        self._ftp_lock = threading.Lock()
        self._ftp_seq = 0
        self._ftp_replies: dict[int, tuple] = {}
        self._can: NodeWatcher | None = None  # listening to a CAN bus right now
        self._can_lock = threading.Lock()
        self._fwd: socket.socket | None = None
        self._fwd_target: tuple[str, int] | None = None
        self._fwd_count = 0
        self._fwd_errors = 0
        self._conn = None
        self._target_sys: int | None = None
        self._target_comp = 1
        self._state = VehicleState(firmware=self.firmware.value)
        self._params: dict[str, float] = {}
        self._param_types: dict[str, int] = {}
        self._param_count = 0
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._acks: dict[int, int] = {}  # command id -> MAV_RESULT
        self._send_lock = threading.Lock()
        self._running = False
        self._threads: list[threading.Thread] = []
        # Tests set this to simulate a frozen Core (heartbeats stop, link stays).
        self.pause_heartbeat = False
        self._rc_seen = 0.0
        self._uid = ""
        self._first_heartbeat = 0.0
        self.autopilot: int | None = None  # MAV_AUTOPILOT of the flight controller

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        self._conn = mavutil.mavlink_connection(
            self._url,
            baud=self._baud,
            source_system=GCS_SYSID,
            source_component=GCS_COMPID,
            dialect="ardupilotmega",
            autoreconnect=True,
        )
        self._running = True
        for fn in (self._read_loop, self._heartbeat_loop):
            t = threading.Thread(target=fn, daemon=True, name=fn.__name__)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._running = False
        for t in self._threads:
            t.join(timeout=2)
        if self._conn is not None:
            self._conn.close()
        self.set_forward(None)

    def wait_connected(self, timeout: float = 30.0) -> bool:
        with self._cond:
            return self._cond.wait_for(
                lambda: self._target_sys is not None, timeout=timeout
            )

    def snapshot(self) -> VehicleState:
        with self._lock:
            s = copy.deepcopy(self._state)
        now = time.monotonic()
        s.link_ok = bool(
            s.last_heartbeat and now - s.last_heartbeat < HEARTBEAT_TIMEOUT
        )
        s.rc_present = s.link_ok and now - self._rc_seen < RC_TIMEOUT
        with self._lock:
            fs_thr = self._params.get("FS_THR_ENABLE")
        s.radio_required = fs_thr is not None and fs_thr != 0
        return s

    def request_param(self, name: str, timeout: float = 3.0) -> float | None:
        target = self._require_link()
        self._send(
            "param_request_read_send", target, self._target_comp, name.encode(), -1
        )
        with self._cond:
            self._cond.wait_for(lambda: name in self._params, timeout=timeout)
            return self._params.get(name)

    # ------------------------------------------------------------ threads
    def _send(self, fn_name: str, *args) -> None:
        with self._send_lock:
            getattr(self._conn.mav, fn_name)(*args)

    def _heartbeat_loop(self) -> None:
        # Core -> FC heartbeat every second. If Core dies, these stop and the
        # FC's lost-GCS failsafe lands the drone (framework doc, heartbeat chain).
        while self._running:
            if self.pause_heartbeat:
                time.sleep(0.2)
                continue
            try:
                self._send(
                    "heartbeat_send",
                    mav.MAV_TYPE_GCS,
                    mav.MAV_AUTOPILOT_INVALID,
                    0,
                    0,
                    mav.MAV_STATE_ACTIVE,
                )
            except Exception:  # link down; autoreconnect handles it
                log.debug("heartbeat send failed", exc_info=True)
            time.sleep(1.0)

    def _read_loop(self) -> None:
        while self._running:
            try:
                msg = self._conn.recv_match(blocking=True, timeout=0.5)
            except Exception:
                log.debug("recv failed", exc_info=True)
                time.sleep(0.2)
                continue
            if msg is None or msg.get_type() == "BAD_DATA":
                continue
            if self._fwd is not None:
                self._forward(msg)
            try:
                self._handle(msg)
            except Exception:
                log.exception("error handling %s", msg.get_type())

    def _on_first_heartbeat(self) -> None:
        for msg_id, hz in STREAMS.items():
            self._command_nowait(
                mav.MAV_CMD_SET_MESSAGE_INTERVAL, msg_id, int(1e6 / hz)
            )
        for msg_id in (
            mav.MAVLINK_MSG_ID_AUTOPILOT_VERSION,
            mav.MAVLINK_MSG_ID_GPS_GLOBAL_ORIGIN,
        ):
            self._command_nowait(mav.MAV_CMD_REQUEST_MESSAGE, msg_id)

    def _handle(self, msg) -> None:  # noqa: C901 - one switch on message type
        t = msg.get_type()
        src = msg.get_srcSystem()
        if t == "HEARTBEAT":
            if msg.autopilot == mav.MAV_AUTOPILOT_INVALID:
                return  # another ground station, not the FC
            first = False
            with self._cond:
                if self._target_sys is None:
                    self._target_sys = src
                    self._target_comp = msg.get_srcComponent()
                    self.autopilot = msg.autopilot
                    first = True
                if src != self._target_sys:
                    return
                s = self._state
                s.last_heartbeat = time.monotonic()
                s.armed = bool(msg.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)
                s.mode = mavutil.mode_string_v10(msg)
                self._cond.notify_all()
            if first:
                self._first_heartbeat = time.monotonic()
                log.info("flight controller found: system %s", src)
                self._on_first_heartbeat()
            return
        if self._target_sys is not None and src != self._target_sys:
            return

        with self._cond:
            s = self._state
            if t == "ATTITUDE":
                s.roll = round(math.degrees(msg.roll), 1)
                s.pitch = round(math.degrees(msg.pitch), 1)
                s.yaw = round(math.degrees(msg.yaw) % 360, 1)
            elif t == "LOCAL_POSITION_NED":
                s.north, s.east, s.down = (
                    round(msg.x, 2),
                    round(msg.y, 2),
                    round(msg.z, 2),
                )
            elif t == "GLOBAL_POSITION_INT":
                s.altitude = round(msg.relative_alt / 1000.0, 2)
            elif t == "SYS_STATUS":
                s.battery_voltage = round(msg.voltage_battery / 1000.0, 2)
                s.battery_percent = (
                    None if msg.battery_remaining < 0 else msg.battery_remaining
                )
                s.prearm_ok = bool(msg.onboard_control_sensors_health & PREARM_BIT)
                if s.prearm_ok:
                    s.prearm_messages = []
            elif t == "RC_CHANNELS":
                # Information only: channel count stays set after a radio
                # stops, so safety decisions use radio_required instead.
                self._rc_seen = time.monotonic() if msg.chancount > 0 else 0.0
            elif t == "EKF_STATUS_REPORT":
                s.position_ok = bool(msg.flags & EKF_POS_OK) and not (
                    msg.flags & mav.EKF_UNINITIALIZED
                )
            elif t == "EXTENDED_SYS_STATE":
                s.flying = msg.landed_state in IN_AIR
            elif t == "GPS_GLOBAL_ORIGIN":
                s.ekf_origin_set = True
            elif t == "AUTOPILOT_VERSION":
                # GCS_Common.cpp: board_version = APJ_BOARD_ID << 16 (0 in SITL)
                self._board_id = (msg.board_version >> 16) or None
                self._version_seen = True
                v = msg.flight_sw_version
                s.firmware_version = f"{v >> 24 & 255}.{v >> 16 & 255}.{v >> 8 & 255}"
                uid2 = bytes(getattr(msg, "uid2", b"") or b"")
                if any(uid2):
                    self._uid = uid2.rstrip(b"\0").hex()
                elif msg.uid:
                    self._uid = f"{msg.uid:016x}"
            elif t == "STATUSTEXT":
                text = msg.text.strip()
                s.last_message = text
                if text.startswith("PreArm:") or text.startswith("Arm:"):
                    if text not in s.prearm_messages:
                        s.prearm_messages = (s.prearm_messages + [text])[-10:]
            elif t == "PARAM_VALUE":
                name = msg.param_id
                self._params[name] = msg.param_value
                self._param_types[name] = msg.param_type
                self._param_count = msg.param_count
            elif t == "COMMAND_ACK":
                if msg.result != mav.MAV_RESULT_IN_PROGRESS:
                    self._acks[msg.command] = msg.result
            elif t == "CAN_FRAME":
                if self._can is not None:
                    self._can.frame(msg.id, bytes(msg.data[: msg.len]))
            elif t == "FILE_TRANSFER_PROTOCOL":
                p = bytes(msg.payload)
                seq, session, op, size, req = struct.unpack_from("<HBBBB", p)
                self._ftp_replies[seq] = (op, session, size, req, p[12 : 12 + size])
            else:
                return
            self._cond.notify_all()

    # ------------------------------------------------------------ commands
    def _require_link(self) -> int:
        if self._target_sys is None or not self.snapshot().link_ok:
            raise CommandError("No link to the flight controller")
        return self._target_sys

    def _command_nowait(self, cmd: int, *params: float) -> None:
        p = list(params) + [0.0] * (7 - len(params))
        self._send(
            "command_long_send",
            self._target_sys,
            self._target_comp,
            cmd,
            0,
            *p,
        )

    def _command(self, cmd: int, *params: float, timeout: float = 3.0) -> None:
        self._require_link()
        with self._cond:
            self._acks.pop(cmd, None)
        self._command_nowait(cmd, *params)
        with self._cond:
            ok = self._cond.wait_for(lambda: cmd in self._acks, timeout=timeout)
            result = self._acks.pop(cmd, None)
        name = mav.enums["MAV_CMD"][cmd].name
        if not ok:
            raise CommandError(f"{name}: no answer from the flight controller")
        if result != mav.MAV_RESULT_ACCEPTED:
            rname = mav.enums["MAV_RESULT"][result].name
            raise CommandError(f"{name} refused ({rname})")

    def set_mode(self, mode: str, timeout: float = 3.0) -> None:
        self._require_link()
        mapping = self._conn.mode_mapping() or {}
        if mode.upper() not in mapping:
            raise CommandError(f"Unknown mode {mode}")
        self._command(
            mav.MAV_CMD_DO_SET_MODE,
            mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
            mapping[mode.upper()],
            timeout=timeout,
        )
        self._wait_state(lambda s: s.mode == mode.upper(), 3.0, f"switch to {mode}")

    def _wait_state(self, pred, timeout: float, what: str) -> None:
        """The ACK can arrive before the next heartbeat shows the change.
        Wait for it so the next command sees the new state."""
        with self._cond:
            if not self._cond.wait_for(lambda: pred(self._state), timeout=timeout):
                raise CommandError(f"Flight controller accepted but did not {what}")

    def arm(self, timeout: float = 5.0) -> None:
        self._command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1, timeout=timeout)
        self._wait_state(lambda s: s.armed, 3.0, "arm")

    def disarm_on_ground(self, timeout: float = 5.0) -> None:
        # param2 = 0: never the 21196 "force" value. The FC refuses in the air.
        self._command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 0, 0, timeout=timeout)

    def takeoff(self, altitude: float, timeout: float = 5.0) -> None:
        self._command(
            mav.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, altitude, timeout=timeout
        )

    def land(self, timeout: float = 3.0) -> None:
        self.set_mode("LAND", timeout=timeout)

    def hold(self, timeout: float = 3.0) -> None:
        s = self.snapshot()
        if s.mode == "GUIDED" and s.flying:
            # Hover where we are and stay in GUIDED so a paused student
            # program can resume.
            self.goto_local(s.north, s.east, -s.down)
        else:
            self.set_mode("BRAKE", timeout=timeout)

    def goto_local(self, north: float, east: float, altitude: float) -> None:
        target = self._require_link()
        position_only = 0b0000_1101_1111_1000  # ignore vel, accel, yaw, yaw rate
        self._send(
            "set_position_target_local_ned_send",
            0,
            target,
            self._target_comp,
            mav.MAV_FRAME_LOCAL_NED,
            position_only,
            north,
            east,
            -altitude,
            0, 0, 0, 0, 0, 0, 0, 0,
        )

    def set_speed(self, metres_per_second: float) -> None:
        self._command(mav.MAV_CMD_DO_CHANGE_SPEED, 1, metres_per_second, -1)

    def set_yaw(self, degrees: float, relative: bool = True) -> None:
        direction = (1 if degrees >= 0 else -1) if relative else 0
        rate = 30.0  # deg/s, slow enough to watch and measure
        self._command(
            mav.MAV_CMD_CONDITION_YAW, abs(degrees), rate, direction, 1 if relative else 0
        )

    def set_ekf_origin(self, lat: float, lon: float, alt_m: float) -> None:
        target = self._require_link()
        self._send(
            "set_gps_global_origin_send",
            target,
            int(lat * 1e7),
            int(lon * 1e7),
            int(alt_m * 1000),
            0,
        )
        self._command_nowait(
            mav.MAV_CMD_REQUEST_MESSAGE, mav.MAVLINK_MSG_ID_GPS_GLOBAL_ORIGIN
        )

    # ------------------------------------------------------------ parameters
    def param_info(self) -> dict[str, dict]:
        return _copter_meta()

    def param_is_integer(self, name: str) -> bool:
        with self._lock:
            t = self._param_types.get(name.upper())
        return t is not None and t not in (mav.MAV_PARAM_TYPE_REAL32, mav.MAV_PARAM_TYPE_REAL64)

    def param_progress(self) -> tuple[int, int]:
        with self._lock:
            return len(self._params), self._param_count

    def identity(self) -> dict | None:
        """The board's unique ID from AUTOPILOT_VERSION. Boards that don't
        send one (and SITL) fall back to the MAVLink system ID."""
        if self._target_sys is None:
            return None
        if self._uid:
            return {"key": f"ardupilot-{self._uid}", "label": f"ArduPilot drone {self._uid[-6:].upper()}"}
        if time.monotonic() - self._first_heartbeat < IDENTITY_WAIT:
            return None
        return {"key": f"ardupilot-sys{self._target_sys}", "label": f"ArduPilot drone {self._target_sys}"}

    # ------------------------------------------------------------ board ID
    def board(self) -> dict | None:
        """The board, from the board ID in AUTOPILOT_VERSION (boards.py)."""
        if not self._version_seen:
            return None
        if self._sitl and not self._board_id:
            return {"name": "ArduPilot simulator (SITL)", "firmware": "ardupilot", "source": "sitl",
                    "board_id": None, "variants": [], "mcu": "", "maker": "", "known": True, "ports": [], "sitl": True}
        return boards.ardupilot_board(self._board_id, self._usb_product) or boards.unknown_ardupilot(
            self._board_id, self._usb_product)

    def live_ports(self) -> dict[int, dict] | None:
        """ArduPilot 4.1+ lists bytes in and out of every port in the virtual
        file @SYS/uarts.txt, read over MAVLink FTP."""
        try:
            return boards.parse_uarts(self.read_file("@SYS/uarts.txt").decode("ascii", "replace"))
        except CommandError as e:
            log.info("uarts.txt: %s", e)
            return None

    def can_devices(self, bus: int, seconds: float = 3.0) -> list[dict]:
        """Listen to CAN port ``bus`` (1 or 2) for a few seconds, like Mission
        Planner's DroneCAN page. The flight controller stops copying frames
        by itself if we go away."""
        with self._can_lock:
            watcher = NodeWatcher()
            with self._cond:
                self._can = watcher
            try:
                self._command(mav.MAV_CMD_CAN_FORWARD, bus)
                target, end = self._require_link(), time.monotonic() + seconds
                while time.monotonic() < end:
                    with self._cond:
                        ask = watcher.requests()
                    for can_id, data in ask:
                        self._send("can_frame_send", target, self._target_comp, bus - 1, len(data),
                                   can_id, data.ljust(8, b"\0"))
                    time.sleep(0.05)
                with self._cond:
                    return watcher.devices()
            finally:
                with self._cond:
                    self._can = None
                self._command_nowait(mav.MAV_CMD_CAN_FORWARD, 0)

    def read_file(self, path: str, timeout: float = 3.0) -> bytes:
        """Read a small file from the flight controller with MAVLink FTP."""
        with self._ftp_lock:
            op, session, size, _, data = self._ftp(FTP_OPEN_RO, 0, 0, path.encode(), timeout)
            if op != FTP_ACK:
                raise CommandError(f"The flight controller can't open {path}")
            out = bytearray()
            try:
                while len(out) < 64_000:
                    op, _, size, _, data = self._ftp(FTP_READ, session, len(out), b"", timeout, size=FTP_CHUNK)
                    if op == FTP_NAK:
                        if data[:1] == bytes([FTP_EOF]):
                            break
                        raise CommandError(f"Reading {path} failed")
                    out += data
                    if size < FTP_CHUNK:
                        break
            finally:
                self._ftp_send(FTP_TERMINATE, session, 0, b"")
            return bytes(out)

    def _ftp_send(self, op: int, session: int, offset: int, data: bytes, size: int | None = None) -> int:
        target = self._require_link()
        self._ftp_seq = (self._ftp_seq + 1) & 0xFFFF
        seq = self._ftp_seq
        header = struct.pack("<HBBBBBBI", seq, session, op, len(data) if size is None else size, 0, 0, 0, offset)
        payload = (header + data).ljust(251, b"\0")
        self._send("file_transfer_protocol_send", 0, target, self._target_comp, payload)
        return seq

    def _ftp(self, op, session, offset, data, timeout, size=None):
        for _ in range(3):
            with self._cond:
                self._ftp_replies.clear()
            seq = self._ftp_send(op, session, offset, data, size)
            want = (seq + 1) & 0xFFFF
            with self._cond:
                if self._cond.wait_for(lambda: want in self._ftp_replies, timeout=timeout / 3):
                    return self._ftp_replies.pop(want)
        raise CommandError("No answer from the flight controller's file service")

    # ------------------------------------------------------------ forwarding
    def set_forward(self, target: tuple[str, int] | None) -> None:
        """Watch-only copy for a backup ground station (QGC's "MAVLink
        forwarding"). Nothing it sends is passed to the drone, so it can't
        get around Penguin Core's safety gate."""
        old, self._fwd = self._fwd, None
        if old is not None:
            old.close()
        self._fwd_target, self._fwd_count, self._fwd_errors = target, 0, 0
        if target:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setblocking(False)
            self._fwd = sock

    def _forward(self, msg) -> None:
        sock, target = self._fwd, self._fwd_target
        if sock is None or target is None:
            return
        try:
            sock.sendto(msg.get_msgbuf(), target)
            self._fwd_count += 1
        except OSError:
            self._fwd_errors += 1

    def forward_stats(self) -> dict | None:
        if not self._fwd_target:
            return None
        return {"host": self._fwd_target[0], "port": self._fwd_target[1],
                "sent": self._fwd_count, "errors": self._fwd_errors}

    def reboot(self, timeout: float = 5.0) -> None:
        if self.snapshot().armed:
            raise CommandError("Restart only with the motors off")
        self._command(mav.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN, 1, timeout=timeout)

    def get_params(self) -> dict[str, float]:
        with self._lock:
            return dict(self._params)

    def fetch_params(self, timeout: float = 60.0) -> dict[str, float]:
        target = self._require_link()
        self._send("param_request_list_send", target, self._target_comp)
        deadline = time.monotonic() + timeout
        with self._cond:
            self._cond.wait_for(
                lambda: self._param_count
                and len(self._params) >= self._param_count,
                timeout=timeout,
            )
        if time.monotonic() > deadline and len(self._params) < self._param_count:
            raise CommandError(
                f"Only got {len(self._params)} of {self._param_count} parameters"
            )
        return self.get_params()

    def set_param(self, name: str, value: float, timeout: float = 3.0) -> float:
        target = self._require_link()
        name = name.upper()
        ptype = self._param_types.get(name, mav.MAV_PARAM_TYPE_REAL32)
        with self._cond:
            self._params.pop(name, None)
        for _ in range(3):
            self._send(
                "param_set_send",
                target,
                self._target_comp,
                name.encode(),
                float(value),
                ptype,
            )
            with self._cond:
                # A late answer to an earlier read or write can still carry the
                # old value, so give the right one until the end of this try.
                def right() -> bool:
                    return name in self._params and math.isclose(
                        self._params[name], value, rel_tol=1e-6, abs_tol=1e-6)

                if self._cond.wait_for(right, timeout / 3):
                    return self._params[name]
                if name in self._params:
                    raise CommandError(f"{name} stored as {self._params[name]}, not {value}")
        raise CommandError(f"{name}: no answer from the flight controller")


@functools.cache
def _copter_meta() -> dict[str, dict]:
    """ArduCopter's own setting descriptions (core/tools/make_param_meta.py)."""
    try:
        return json.loads(PARAM_META.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("no ArduPilot setting descriptions at %s", PARAM_META)
        return {}
