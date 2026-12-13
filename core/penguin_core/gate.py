"""The safety gate: every command from every source passes through here.

Step 1 holds the structure and the basic flight-box rules. Step 2 adds rate
limits, the no-controller mode, the teacher PIN and the heartbeat chain.
Rules can only refuse or tighten a command; nothing here can loosen what the
flight controller itself enforces.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .adapters.base import VehicleState

COMMANDS = {"arm", "disarm", "takeoff", "land", "hold", "goto"}


@dataclass
class FlightBox:
    """Allowed space, metres from the EKF origin. Set per lesson."""

    half_width_north: float = 1.5  # 3 m x 3 m box by default
    half_width_east: float = 1.5
    max_altitude: float = 1.5
    min_altitude: float = 0.3


@dataclass
class Decision:
    allowed: bool
    reason: str = ""
    args: dict = field(default_factory=dict)  # possibly tightened arguments


class SafetyGate:
    def __init__(self, box: FlightBox | None = None):
        self.box = box or FlightBox()

    def check(self, name: str, args: dict, state: VehicleState) -> Decision:
        if name not in COMMANDS:
            return Decision(False, f"Unknown command '{name}'")
        # Land and hold are always allowed: stopping must never be blocked.
        if name in ("land", "hold"):
            return Decision(True, args=dict(args))
        if not state.link_ok:
            return Decision(False, "The drone is not connected")
        handler = getattr(self, f"_check_{name}")
        return handler(dict(args), state)

    def _check_arm(self, args: dict, state: VehicleState) -> Decision:
        if state.armed:
            return Decision(False, "Already armed")
        return Decision(True, args=args)

    def _check_disarm(self, args: dict, state: VehicleState) -> Decision:
        # The apps never disarm in the air; that drops the drone.
        if state.flying:
            return Decision(False, "Can't turn motors off while flying. Use Land.")
        return Decision(True, args=args)

    def _check_takeoff(self, args: dict, state: VehicleState) -> Decision:
        if not state.armed:
            return Decision(False, "Arm the drone before take-off")
        try:
            alt = float(args.get("altitude", 1.0))
        except (TypeError, ValueError):
            return Decision(False, "Take-off height must be a number")
        alt = min(max(alt, self.box.min_altitude), self.box.max_altitude)
        return Decision(True, args={"altitude": alt})

    def _check_goto(self, args: dict, state: VehicleState) -> Decision:
        if not state.flying:
            return Decision(False, "Take off before moving")
        if not state.position_ok:
            return Decision(False, "The drone doesn't know where it is yet")
        try:
            n = float(args["north"])
            e = float(args["east"])
            alt = float(args.get("altitude", state.altitude))
        except (KeyError, TypeError, ValueError):
            return Decision(False, "Move needs north, east and altitude in metres")
        b = self.box
        if abs(n) > b.half_width_north or abs(e) > b.half_width_east:
            return Decision(False, "That point is outside the flight box")
        if not b.min_altitude <= alt <= b.max_altitude:
            return Decision(
                False,
                f"Height must be between {b.min_altitude} and {b.max_altitude} m",
            )
        return Decision(True, args={"north": n, "east": e, "altitude": alt})
