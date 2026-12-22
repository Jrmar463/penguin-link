"""Firmware-neutral adapter interface.

Penguin Core talks only to this interface. Each firmware (ArduPilot, PX4,
Betaflight) gets one adapter that implements it. Core, the safety gate and
the apps never see MAVLink or MSP directly.
"""
from __future__ import annotations

import abc
import time
from dataclasses import asdict, dataclass, field
from enum import Enum


class Firmware(str, Enum):
    ARDUPILOT = "ardupilot"
    PX4 = "px4"
    BETAFLIGHT = "betaflight"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Capabilities:
    """What this firmware can do. The apps hide or explain missing features
    instead of pretending they exist (see framework doc, feature table)."""

    autonomous_flight: bool  # take off, move, land from code
    position_hold: bool
    gripper: bool
    led_control: bool
    parameters: bool
    motor_test: bool


@dataclass
class VehicleState:
    """Live snapshot of the drone, in plain units. Sent to apps as JSON."""

    link_ok: bool = False  # heartbeats arriving from the flight controller
    firmware: str = Firmware.UNKNOWN.value
    firmware_version: str = ""
    armed: bool = False
    mode: str = ""
    flying: bool = False  # in the air, by the FC's own landed state
    # Attitude in degrees.
    roll: float = 0.0
    pitch: float = 0.0
    yaw: float = 0.0
    # Height above the take-off point, metres (rangefinder indoors).
    altitude: float = 0.0
    # Local position in metres from the EKF origin, north/east/down.
    north: float = 0.0
    east: float = 0.0
    down: float = 0.0
    position_ok: bool = False  # EKF has a usable horizontal position
    ekf_origin_set: bool = False
    battery_voltage: float = 0.0
    battery_percent: int | None = None
    rc_present: bool = False  # radio channels seen (information only)
    # The FC is set up to need the teacher's radio (radio failsafe on), so it
    # refuses to arm without one and lands if it is lost. False, or not yet
    # known, means no-controller mode: Core applies the stricter limits.
    radio_required: bool = False
    prearm_ok: bool = False
    prearm_messages: list[str] = field(default_factory=list)
    last_message: str = ""  # latest status text from the FC
    last_heartbeat: float = 0.0  # time.monotonic() of last FC heartbeat

    def to_dict(self) -> dict:
        d = asdict(self)
        d["heartbeat_age"] = (
            round(time.monotonic() - self.last_heartbeat, 2)
            if self.last_heartbeat
            else None
        )
        d.pop("last_heartbeat")
        return d


class CommandError(Exception):
    """The flight controller refused or did not answer a command."""


class FirmwareAdapter(abc.ABC):
    """One per firmware. All methods are blocking and thread-safe; Core calls
    them from worker threads so the event loop never stalls."""

    firmware: Firmware = Firmware.UNKNOWN
    capabilities: Capabilities

    @abc.abstractmethod
    def start(self) -> None:
        """Open the link and start reading in the background."""

    @abc.abstractmethod
    def stop(self) -> None: ...

    @abc.abstractmethod
    def snapshot(self) -> VehicleState:
        """Copy of the current state."""

    # --- parameters -------------------------------------------------------
    @abc.abstractmethod
    def get_params(self) -> dict[str, float]:
        """Cached parameters (may be incomplete until fetch_params finishes)."""

    @abc.abstractmethod
    def fetch_params(self, timeout: float = 60.0) -> dict[str, float]: ...

    @abc.abstractmethod
    def request_param(self, name: str, timeout: float = 3.0) -> float | None:
        """Read one parameter into the cache."""

    @abc.abstractmethod
    def set_param(self, name: str, value: float, timeout: float = 3.0) -> float:
        """Set and confirm a parameter. Returns the value the FC stored."""

    # Optional extras for the settings engine (settings.py). The defaults
    # keep a bare adapter working; each firmware fills in what it can.
    def param_info(self) -> dict[str, dict]:
        """What each setting means, from the firmware's own metadata:
        ``{NAME: {n: display name, d: description, u: units, r: [low, high],
        v: {value: label}, b: {bit: label}, reboot, readonly, calibration,
        volatile, advanced}}``. Empty if the firmware has none."""
        return {}

    def param_is_integer(self, name: str) -> bool:
        """True if the FC stores this setting as a whole number."""
        return False

    def param_progress(self) -> tuple[int, int]:
        """(settings read so far, settings the FC says it has)."""
        n = len(self.get_params())
        return n, n

    def identity(self) -> dict | None:
        """``{key, label}`` that tells this drone apart from others, so each
        drone keeps its own history and backups. None until known."""
        return None

    def reboot(self, timeout: float = 5.0) -> None:
        """Restart the flight controller (on the ground only)."""
        raise CommandError("This drone can't be restarted from the app")

    # Optional extras for Connect and board ID (links.py, boards.py).
    def board(self) -> dict | None:
        """Which board this is and its serial ports (boards.py shapes it).
        None until known."""
        return None

    def live_ports(self) -> dict[int, dict] | None:
        """Bytes moving on each serial port right now, by SERIAL number.
        None if the firmware can't tell."""
        return None

    def can_devices(self, bus: int, seconds: float = 3.0) -> list[dict]:
        """Devices answering on CAN port ``bus`` (1 or 2): ``{id, name, health,
        mode, uptime, software, hardware, uid}``. Only looks, changes nothing."""
        raise CommandError("This drone can't list its CAN devices")

    def set_forward(self, target: tuple[str, int] | None) -> None:
        """Copy everything the drone sends to a backup ground station at
        (host, port) over UDP. Watch only: nothing comes back in."""
        raise CommandError("This drone can't forward to another ground station")

    def forward_stats(self) -> dict | None:
        return None

    # --- flight -----------------------------------------------------------
    @abc.abstractmethod
    def set_mode(self, mode: str, timeout: float = 3.0) -> None: ...

    @abc.abstractmethod
    def arm(self, timeout: float = 5.0) -> None: ...

    @abc.abstractmethod
    def disarm_on_ground(self, timeout: float = 5.0) -> None:
        """Disarm. Refused by the FC if flying; Core never forces it."""

    @abc.abstractmethod
    def takeoff(self, altitude: float, timeout: float = 5.0) -> None: ...

    @abc.abstractmethod
    def land(self, timeout: float = 3.0) -> None: ...

    @abc.abstractmethod
    def hold(self, timeout: float = 3.0) -> None:
        """Stop moving and hover in place."""

    @abc.abstractmethod
    def goto_local(self, north: float, east: float, altitude: float) -> None:
        """Fly to a point in metres from the EKF origin (altitude up)."""

    @abc.abstractmethod
    def set_speed(self, metres_per_second: float) -> None:
        """Limit horizontal speed for the moves that follow."""

    def set_yaw(self, degrees: float, relative: bool = True) -> None:
        """Turn on the spot. Relative: + is clockwise. Absolute: 0 = north."""
        raise CommandError("This drone can't turn on command")

    @abc.abstractmethod
    def set_ekf_origin(self, lat: float, lon: float, alt_m: float) -> None:
        """Needed before GPS-free Guided or Loiter flight."""
