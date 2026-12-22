"""Practice drone: a small built-in simulator so the app works with no drone.

It behaves like a Penguin running ArduPilot in GUIDED mode, close enough for
learning the app, the safety rules and the live commands: it arms, climbs,
flies to points at the set speed, turns, holds, lands and disarms by itself,
and its battery runs down. It is not a physics simulator; use ArduPilot SITL
for that (see docs/dev-sitl.md).
"""
from __future__ import annotations

import functools
import json
import math
import random
import threading
import time
from pathlib import Path

from .base import (
    Capabilities,
    CommandError,
    Firmware,
    FirmwareAdapter,
    VehicleState,
)

TICK = 0.05  # 20 Hz
CLIMB = 0.6  # m/s up
DESCEND = 0.4  # m/s down when landing
YAW_RATE = 45.0  # deg/s
AUTO_DISARM = 15.0  # s armed on the ground without taking off (DISARM_DELAY)
FULL, EMPTY = 16.8, 14.0  # 4S pack volts
FLIGHT_MINUTES = 8.0

SETTINGS_FILE = Path(__file__).parent.parent / "data" / "practice_drone.json"
REBOOT_SECONDS = 2.0

# The practice drone is wired like a Penguin: the Pi on SERIAL1, the flow sensor
# on SERIAL5 and the receiver on SERIAL6. Port: (jobs that fit, speed setting or
# None if the drone finds the speed itself, bytes a second out and in).
PLUGGED_IN = {
    1: ((1, 2), 921, (900.0, 300.0)),
    5: ((1, 2), 115, (40.0, 420.0)),
    6: ((23,), None, (0.0, 150.0)),
}
PENGUIN_PORTS = {
    "SERIAL1_PROTOCOL": 2.0, "SERIAL1_BAUD": 921.0,
    "SERIAL5_PROTOCOL": 1.0, "SERIAL5_BAUD": 115.0, "SERIAL5_OPTIONS": 1024.0,
    "SERIAL6_PROTOCOL": 23.0,
}
PRETEND_CAN = (
    {"id": 10, "name": "org.ardupilot.practice", "health": "ok", "mode": "working", "uptime": 95,
     "software": "4.6", "hardware": "1.0", "uid": "00" * 15 + "0a"},
    {"id": 42, "name": "org.penguinlink.pretend_gps", "health": "ok", "mode": "working", "uptime": 93,
     "software": "1.2", "hardware": "1.0", "uid": "00" * 15 + "2a"},
)

MODES = {"GUIDED", "LAND", "BRAKE", "LOITER", "STABILIZE", "ALT_HOLD"}


class PracticeAdapter(FirmwareAdapter):
    firmware = Firmware.ARDUPILOT
    capabilities = Capabilities(
        autonomous_flight=True,
        position_hold=True,
        gripper=False,
        led_control=False,
        parameters=True,
        motor_test=False,
    )
    practice = True

    def __init__(self, radio: bool = True, drift: float = 0.0, seed: int | None = None):
        """``radio`` False makes it behave like a drone with no radio
        controller set up (FS_THR_ENABLE 0), so Core's stricter rules apply.
        ``drift`` adds a small random wander in metres, for realism."""
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._rng = random.Random(seed)
        self._drift = drift
        # A fresh ArduCopter's real settings (core/tools/make_practice_drone.py),
        # with the practice drone's own choices on top.
        self._params: dict[str, float] = dict(_practice_settings()["params"])
        self._params |= {
            "FS_THR_ENABLE": 1.0 if radio else 0.0,
            "FS_GCS_ENABLE": 1.0,
            "FS_GCS_TIMEOUT": 5.0,
            "WPNAV_SPEED": 100.0,
            "DISARM_DELAY": AUTO_DISARM,
            **PENGUIN_PORTS,
        }
        self._s = VehicleState(
            link_ok=False,
            firmware=Firmware.ARDUPILOT.value,
            firmware_version="practice",
            mode="STABILIZE",
            position_ok=True,
            ekf_origin_set=True,
            battery_voltage=FULL,
            battery_percent=100,
            radio_required=radio,
            prearm_ok=True,
        )
        self._target: tuple[float, float, float] | None = None  # n, e, up
        self._yaw_target: float | None = None
        self._speed = 1.0
        self._armed_at = 0.0
        self._flown = False
        self._used = 0.0  # battery fraction used
        self._started = time.monotonic()
        self._down_until = 0.0  # restarting: no link until then

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        with self._lock:
            self._s.link_ok = True
            self._s.last_heartbeat = time.monotonic()
            self._s.last_message = "Practice drone ready"
        self._thread = threading.Thread(target=self._loop, name="practice", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)

    def snapshot(self) -> VehicleState:
        with self._lock:
            s = VehicleState(**{**self._s.__dict__, "prearm_messages": list(self._s.prearm_messages)})
        if time.monotonic() < self._down_until:
            s.link_ok = False
        return s

    # ------------------------------------------------------------ simulation
    def _loop(self) -> None:
        last = time.monotonic()
        while not self._stop.wait(TICK):
            now = time.monotonic()
            dt, last = now - last, now
            with self._lock:
                self.step(dt, now)

    def step(self, dt: float, now: float | None = None) -> None:
        """Advance the simulation by ``dt`` seconds. Call with the lock held
        (tests call it directly to run faster than real time)."""
        s = self._s
        now = time.monotonic() if now is None else now
        s.last_heartbeat = now
        up = -s.down
        if s.armed:
            self._used += dt / (FLIGHT_MINUTES * 60) * (1.0 if s.flying else 0.15)
            self._used = min(self._used, 1.0)
        s.battery_voltage = round(FULL - (FULL - EMPTY) * self._used, 2)
        s.battery_percent = max(0, round(100 * (1 - self._used)))

        if s.armed and s.mode == "LAND":
            up = max(0.0, up - DESCEND * dt)
            if up <= 0.0:
                self._touchdown("Landed. Motors off.")
        elif s.armed and self._target is not None:
            tn, te, tu = self._target
            dn, de = tn - s.north, te - s.east
            dist = math.hypot(dn, de)
            step = self._speed * dt
            if dist <= step:
                s.north, s.east = tn, te
            else:
                s.north += dn / dist * step
                s.east += de / dist * step
            du = tu - up
            climb = CLIMB * dt
            up = tu if abs(du) <= climb else up + math.copysign(climb, du)
        if s.flying and self._drift:
            s.north += self._rng.gauss(0, self._drift) * dt
            s.east += self._rng.gauss(0, self._drift) * dt
        s.down = -up
        s.altitude = round(up, 3)
        was_flying = s.flying
        s.flying = s.armed and up > 0.05
        if s.flying:
            self._flown = True
        if was_flying and not s.flying and s.mode != "LAND":
            self._touchdown("Touched down. Motors off.")

        if self._yaw_target is not None:
            diff = (self._yaw_target - s.yaw + 540) % 360 - 180
            turn = YAW_RATE * dt
            if abs(diff) <= turn:
                s.yaw = self._yaw_target
                self._yaw_target = None
            else:
                s.yaw = (s.yaw + math.copysign(turn, diff)) % 360

        # Gentle tilt while moving, so the attitude display has something to show.
        moving = self._target is not None and s.flying and math.hypot(
            self._target[0] - s.north, self._target[1] - s.east
        ) > 0.02
        s.pitch = -5.0 if moving else 0.0
        if s.armed and not self._flown and now - self._armed_at > AUTO_DISARM:
            s.armed = False
            s.last_message = "Disarmed: no take-off"
        if self._used >= 1.0 and s.flying and s.mode != "LAND":
            s.mode = "LAND"
            s.last_message = "Battery empty: landing"

    def _touchdown(self, msg: str) -> None:
        s = self._s
        s.armed = False
        s.flying = False
        s.down = 0.0
        s.altitude = 0.0
        s.pitch = 0.0
        self._target = None
        self._yaw_target = None
        s.last_message = msg

    # ------------------------------------------------------------ parameters
    def get_params(self) -> dict[str, float]:
        with self._lock:
            return dict(self._params)

    def fetch_params(self, timeout: float = 60.0) -> dict[str, float]:
        return self.get_params()

    def request_param(self, name: str, timeout: float = 3.0) -> float | None:
        with self._lock:
            return self._params.get(name.upper())

    def param_info(self) -> dict[str, dict]:
        return _practice_settings()["info"]

    def param_is_integer(self, name: str) -> bool:
        return name.upper() in _practice_settings()["integer"]

    def identity(self) -> dict | None:
        return {"key": "practice", "label": "Practice drone"}

    def board(self) -> dict | None:
        from ..boards import practice_board

        return practice_board()

    def live_ports(self) -> dict[int, dict] | None:
        """Pretend traffic for the pretend wiring (PLUGGED_IN). A device is only
        heard when its port has the right job; at the wrong speed it is noise."""
        now = time.monotonic()
        with self._lock:
            params, up = dict(self._params), now - self._started
        out = {}
        for p in (self.board() or {}).get("ports", []):
            n = p["n"]
            tx = rx = errors = 0.0
            if n == 0:
                tx, rx = 220.0, 40.0
            elif n in PLUGGED_IN:
                protocols, baud, speed = PLUGGED_IN[n]
                if params.get(f"SERIAL{n}_PROTOCOL") in protocols:
                    tx, rx = speed
                    if baud and params.get(f"SERIAL{n}_BAUD") != baud:
                        rx, errors = 0.0, 5 * up
            out[n] = {"uart": p["uart"], "tx_bytes": int(tx * up), "rx_bytes": int(rx * up),
                      "tx_rate": tx, "rx_rate": rx, "errors": int(errors), "flow": False}
        return out

    def can_devices(self, bus: int, seconds: float = 3.0) -> list[dict]:
        """Two pretend devices on CAN port 1, once it is turned on."""
        if not self.get_params().get(f"CAN_P{bus}_DRIVER") or bus != 1:
            return []
        time.sleep(min(seconds, 0.5))
        return [dict(d) for d in PRETEND_CAN]

    def reboot(self, timeout: float = 5.0) -> None:
        with self._lock:
            if self._s.armed:
                raise CommandError("Restart only with the motors off")
            self._params["STAT_BOOTCNT"] = self._params.get("STAT_BOOTCNT", 0) + 1
            self._s.last_message = "Restarting"
        self._down_until = time.monotonic() + REBOOT_SECONDS

    def set_param(self, name: str, value: float, timeout: float = 3.0) -> float:
        name = name.upper()
        with self._lock:
            if name not in self._params:
                raise CommandError(f"no setting called {name}")
            if self.param_is_integer(name):
                value = float(int(value))
            self._params[name] = float(value)
            if name == "FS_THR_ENABLE":
                self._s.radio_required = value != 0
            return self._params[name]

    # ------------------------------------------------------------ flight
    def set_mode(self, mode: str, timeout: float = 3.0) -> None:
        mode = mode.upper()
        if mode not in MODES:
            raise CommandError(f"Unknown mode {mode}")
        with self._lock:
            s = self._s
            s.mode = mode
            if mode in ("BRAKE", "LOITER"):
                self._target = (s.north, s.east, -s.down)

    def arm(self, timeout: float = 5.0) -> None:
        with self._lock:
            s = self._s
            if s.armed:
                return
            if self._used >= 0.95:
                raise CommandError("Battery too low to arm")
            s.armed = True
            s.last_message = "Armed"
            self._armed_at = time.monotonic()
            self._flown = False
            self._target = None

    def disarm_on_ground(self, timeout: float = 5.0) -> None:
        with self._lock:
            if self._s.flying:
                raise CommandError("Flight controller refused: still flying")
            self._s.armed = False
            self._s.last_message = "Disarmed"

    def takeoff(self, altitude: float, timeout: float = 5.0) -> None:
        with self._lock:
            s = self._s
            if not s.armed or s.mode != "GUIDED":
                raise CommandError("Take-off needs GUIDED mode and armed motors")
            self._target = (s.north, s.east, altitude)

    def land(self, timeout: float = 3.0) -> None:
        self.set_mode("LAND")

    def hold(self, timeout: float = 3.0) -> None:
        with self._lock:
            s = self._s
            if s.mode != "GUIDED":
                s.mode = "BRAKE"
            self._target = (s.north, s.east, -s.down)
            self._yaw_target = None

    def goto_local(self, north: float, east: float, altitude: float) -> None:
        with self._lock:
            if self._s.mode != "GUIDED":
                raise CommandError("Moves need GUIDED mode")
            self._target = (north, east, altitude)

    def set_speed(self, metres_per_second: float) -> None:
        with self._lock:
            self._speed = max(0.05, float(metres_per_second))

    def set_yaw(self, degrees: float, relative: bool = True) -> None:
        with self._lock:
            s = self._s
            if not s.flying:
                raise CommandError("Take off before turning")
            base = s.yaw if relative else 0.0
            self._yaw_target = (base + degrees) % 360

    def set_ekf_origin(self, lat: float, lon: float, alt_m: float) -> None:
        pass  # the practice drone always knows where it is


@functools.cache
def _practice_settings() -> dict:
    doc = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    doc["integer"] = set(doc["integer"])
    return doc
