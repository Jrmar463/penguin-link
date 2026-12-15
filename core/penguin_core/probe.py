"""Find out what is talking on a serial port before choosing an adapter.

Like Mission Planner's and QGroundControl's connect, a port is opened and
we listen for a MAVLink heartbeat (ArduPilot or PX4). Like Betaflight
Configurator, if nothing speaks MAVLink we ask in MSP. Nothing is changed on
the board: a ground-station heartbeat and MSP read requests only.
"""
from __future__ import annotations

import errno
import logging
import os
import time
from dataclasses import dataclass, field

os.environ.setdefault("MAVLINK20", "1")
from pymavlink.dialects.v20 import ardupilotmega as mavlink  # noqa: E402

from . import msp  # noqa: E402

log = logging.getLogger(__name__)

AUTOPILOTS = {
    mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA: "ardupilot",
    mavlink.MAV_AUTOPILOT_PX4: "px4",
}


@dataclass
class ProbeResult:
    firmware: str | None = None  # ardupilot, px4, betaflight, inav, or None: nothing answered
    mavlink_system: int | None = None
    vehicle_type: int | None = None
    betaflight: msp.BetaflightInfo | None = None
    problem: str = ""  # busy, permission, gone, silent
    detail: str = ""
    heard_bytes: int = 0
    extra: dict = field(default_factory=dict)


def open_problem(exc: Exception) -> str:
    """Why a serial port wouldn't open, as one of Core's problem codes."""
    text = str(exc).lower()
    err = getattr(exc, "errno", None)
    if err in (errno.EBUSY,) or "busy" in text or "access is denied" in text or "in use" in text:
        return "busy"
    if err in (errno.EACCES, errno.EPERM) or "permission" in text:
        return "permission"
    if err in (errno.ENOENT, errno.ENODEV, errno.ENXIO) or "could not open port" in text or "no such" in text or "cannot find" in text:
        return "gone"
    return "open_failed"


def _heartbeat(mav) -> bytes:
    return mav.heartbeat_encode(mavlink.MAV_TYPE_GCS, mavlink.MAV_AUTOPILOT_INVALID, 0, 0, mavlink.MAV_STATE_ACTIVE).pack(mav)


def probe(device: str, baud: int = 115200, listen: float = 1.5, opener=None) -> ProbeResult:
    """Open ``device``, listen for MAVLink, then ask in MSP. Blocks up to ~4 s."""
    if opener is None:
        import serial

        def opener(dev, b):
            return serial.Serial(dev, b, timeout=0.05, write_timeout=0.5, exclusive=True)

    try:
        port = opener(device, baud)
    except Exception as e:  # serial.SerialException, OSError
        return ProbeResult(problem=open_problem(e), detail=str(e))
    try:
        return _talk(port, listen)
    except Exception as e:  # unplugged mid-probe
        log.debug("probe %s failed", device, exc_info=True)
        return ProbeResult(problem=open_problem(e) if isinstance(e, OSError) else "gone", detail=str(e))
    finally:
        try:
            port.close()
        except Exception:
            pass


def _talk(port, listen: float) -> ProbeResult:
    mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=mavlink.MAV_COMP_ID_MISSIONPLANNER)
    mav.robust_parsing = True
    parser = msp.Parser()
    info = msp.BetaflightInfo()
    heard = 0

    def read_for(seconds: float, want_msp: bool) -> ProbeResult | None:
        nonlocal heard
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            data = port.read(512)
            if not data:
                continue
            heard += len(data)
            try:
                msgs = mav.parse_buffer(data) or []
            except Exception:
                msgs = []
            for m in msgs:
                if m.get_type() == "HEARTBEAT" and m.autopilot != mavlink.MAV_AUTOPILOT_INVALID:
                    return ProbeResult(
                        firmware=AUTOPILOTS.get(m.autopilot, "mavlink"),
                        mavlink_system=m.get_srcSystem(), vehicle_type=m.type, heard_bytes=heard,
                    )
            if want_msp:
                for cmd, ok, payload in parser.feed(data):
                    if ok:
                        msp.apply(info, cmd, payload)
                if info.board_name and info.ports and info.uid:
                    return None  # everything asked for has arrived
        return None

    # 1. Listen: ArduPilot and PX4 send a heartbeat every second on USB.
    found = read_for(listen, want_msp=False)
    if found:
        return found
    # 2. Ask in MSP (Betaflight, INAV) and say hello in MAVLink (some links
    #    only start sending after a ground station's heartbeat).
    port.write(_heartbeat(mav) + b"".join(msp.request(c) for c in msp.PROBE))
    found = read_for(1.2, want_msp=True)
    if found:
        return found
    if info.variant or info.api:
        if info.variant and not info.board_name:
            read_for(0.5, want_msp=True)
        return ProbeResult(firmware=info.firmware or "betaflight", betaflight=info, heard_bytes=heard)
    port.write(_heartbeat(mav))
    found = read_for(1.2, want_msp=False)
    if found:
        return found
    return ProbeResult(problem="silent", heard_bytes=heard,
                       detail="Opened the port, but nothing answered in MAVLink or MSP.")
