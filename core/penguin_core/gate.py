"""The safety gate: every command from every source passes through here.

Rules can only refuse or tighten a command. Nothing here can loosen what the
flight controller itself enforces (its failsafes and fence are the layer
below, and the teacher's radio, when there is one, is the layer above).

Two modes, read from the flight controller's own setup (FS_THR_ENABLE):
  * radio mode: the FC requires the teacher's radio, refuses to arm without
    it and lands if it is lost. The radio can take over at any time.
  * no-controller mode (or setup not read yet): every stop travels over
    Wi-Fi, so the box is smaller, the drone is slower, and arming needs the
    teacher's Stop page open.
The mode comes from the FC's configuration, not from whether radio signals
are arriving, because a receiver that stops can look alive for a while.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .adapters.base import VehicleState

COMMANDS = {"arm", "disarm", "takeoff", "land", "hold", "goto", "stop", "unlock", "lock"}
ALWAYS_ALLOWED = {"land", "hold", "stop", "lock"}  # stopping is never blocked


@dataclass
class FlightBox:
    """Allowed space in metres from the take-off point. Set per lesson."""

    half_width_north: float = 1.5  # 3 m x 3 m box by default
    half_width_east: float = 1.5
    max_altitude: float = 1.5
    min_altitude: float = 0.3
    max_speed: float = 1.0  # m/s

    def tightened(self, factor: float, max_speed: float) -> "FlightBox":
        return FlightBox(
            self.half_width_north * factor,
            self.half_width_east * factor,
            max(self.min_altitude, self.max_altitude * factor),
            self.min_altitude,
            min(self.max_speed, max_speed),
        )


@dataclass
class ClassRules:
    teacher_pin: str | None = None  # None = no PIN needed (home use)
    require_checklist: bool = True
    # No-controller mode: box shrinks to this fraction, speed capped.
    no_controller_box_factor: float = 2 / 3
    no_controller_max_speed: float = 0.5
    allow_no_controller: bool = True
    # Command rate limit per client (stop commands are exempt).
    max_commands_per_second: float = 5.0


@dataclass
class Context:
    """Facts about the room, supplied by Core alongside the drone state."""

    client: str | None = None  # who is asking
    client_alive: bool = False  # that client is sending heartbeats
    teacher_stop_present: bool = False  # a teacher stop page is connected
    unlocked: bool = False  # teacher PIN entered


@dataclass
class Decision:
    allowed: bool
    reason: str = ""
    args: dict = field(default_factory=dict)  # possibly tightened arguments


class SafetyGate:
    def __init__(self, box: FlightBox | None = None, rules: ClassRules | None = None):
        self.box = box or FlightBox()
        self.rules = rules or ClassRules()
        self._recent: dict[str, list[float]] = {}

    def active_box(self, state: VehicleState) -> FlightBox:
        if state.radio_required:
            return self.box
        r = self.rules
        return self.box.tightened(r.no_controller_box_factor, r.no_controller_max_speed)

    def check(
        self, name: str, args: dict, state: VehicleState, ctx: Context | None = None
    ) -> Decision:
        ctx = ctx or Context()
        if name not in COMMANDS:
            return Decision(False, f"Unknown command '{name}'")
        if name in ALWAYS_ALLOWED:
            return Decision(True, args=dict(args))
        if not self._rate_ok(ctx.client):
            return Decision(False, "Too many commands. Slow down.")
        if name == "unlock":
            return self._check_unlock(dict(args))
        if not state.link_ok:
            return Decision(False, "The drone is not connected")
        handler = getattr(self, f"_check_{name}")
        return handler(dict(args), state, ctx)

    def _rate_ok(self, client: str | None) -> bool:
        key = client or "-"
        now = time.monotonic()
        recent = [t for t in self._recent.get(key, []) if now - t < 1.0]
        ok = len(recent) < self.rules.max_commands_per_second
        if ok:
            recent.append(now)
        self._recent[key] = recent
        return ok

    def _check_unlock(self, args: dict) -> Decision:
        pin = self.rules.teacher_pin
        if pin is not None and str(args.get("pin", "")) != pin:
            return Decision(False, "That PIN is not right")
        return Decision(True)

    def _check_arm(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
        r = self.rules
        if state.armed:
            return Decision(False, "Already armed")
        if r.teacher_pin is not None and not ctx.unlocked:
            return Decision(False, "Ask your teacher to unlock flying")
        if r.require_checklist and not args.get("checklist_done"):
            return Decision(False, "Finish the pre-flight checklist first")
        if not ctx.client_alive:
            # Arming must come from an app that keeps sending heartbeats,
            # so Core can hold and land if that app disappears.
            return Decision(False, "Arm from the Penguin Link app")
        if not state.radio_required:
            if not r.allow_no_controller:
                return Decision(False, "Turn on the radio controller first")
            if not ctx.teacher_stop_present:
                return Decision(
                    False,
                    "No radio controller. Open the teacher Stop page before flying.",
                )
        return Decision(True, args=args)

    def _check_disarm(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
        # The apps never disarm in the air; that drops the drone.
        if state.flying:
            return Decision(False, "Can't turn motors off while flying. Use Land.")
        return Decision(True, args=args)

    def _check_takeoff(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
        if not state.armed:
            return Decision(False, "Arm the drone before take-off")
        box = self.active_box(state)
        try:
            alt = float(args.get("altitude", 1.0))
        except (TypeError, ValueError):
            return Decision(False, "Take-off height must be a number")
        alt = min(max(alt, box.min_altitude), box.max_altitude)
        return Decision(True, args={"altitude": alt, "speed": box.max_speed})

    def _check_goto(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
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
        b = self.active_box(state)
        if abs(n) > b.half_width_north or abs(e) > b.half_width_east:
            return Decision(False, "That point is outside the flight box")
        if not b.min_altitude <= alt <= b.max_altitude:
            return Decision(
                False,
                f"Height must be between {b.min_altitude:g} and {b.max_altitude:g} m",
            )
        return Decision(
            True, args={"north": n, "east": e, "altitude": alt, "speed": b.max_speed}
        )
