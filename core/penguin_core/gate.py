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

import math
import time
from dataclasses import dataclass, field

from .adapters.base import VehicleState

COMMANDS = {
    "arm", "disarm", "takeoff", "land", "hold", "goto", "turn", "stop",
    "unlock", "lock", "set_box", "set_pin",
}
ALWAYS_ALLOWED = {"land", "hold", "stop", "lock"}  # stopping is never blocked


def _number(value) -> float:
    """``value`` as a real number, or ValueError.

    float() also accepts "nan" and "inf". Every comparison with nan is False,
    so a nan would slip past the limit checks below."""
    try:
        v = float(value)
    except OverflowError:  # a whole number too big for a float
        raise ValueError("number too big") from None
    if not math.isfinite(v):
        raise ValueError("not a real number")
    return v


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


    def within(self, other: "FlightBox") -> "FlightBox":
        """This box, never bigger than ``other`` on any side."""
        return FlightBox(
            min(self.half_width_north, other.half_width_north),
            min(self.half_width_east, other.half_width_east),
            min(self.max_altitude, other.max_altitude),
            max(self.min_altitude, other.min_altitude),
            min(self.max_speed, other.max_speed),
        )


# The biggest box any lesson may set: 40 ft x 40 ft x 40 ft (competition
# venues vary). Speed tops out at a walking pace.
HARD_MAX = FlightBox(6.096, 6.096, 12.192, 0.3, 2.0)
BOX_FIELDS = ("half_width_north", "half_width_east", "max_altitude", "min_altitude", "max_speed")


@dataclass
class ClassRules:
    teacher_pin: str | None = None  # None = no PIN needed (home use)
    # The PIN was given when Core started (--pin), so the app can't change it.
    pin_fixed: bool = False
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
        self.student_box: FlightBox | None = None  # can only shrink the class box
        self._recent: dict[str, list[float]] = {}

    def lesson_box(self) -> FlightBox:
        """The teacher's box, tightened by the student's own box if set."""
        box = self.box.within(HARD_MAX)
        return self.student_box.within(box) if self.student_box else box

    def active_box(self, state: VehicleState) -> FlightBox:
        box = self.lesson_box()
        if state.radio_required:
            return box
        r = self.rules
        return box.tightened(r.no_controller_box_factor, r.no_controller_max_speed)

    def apply_box(self, scope: str, box: FlightBox | None) -> None:
        """Store a box that ``check('set_box', ...)`` already allowed."""
        if scope == "class":
            self.box = box or FlightBox()
            if self.student_box:
                self.student_box = self.student_box.within(self.box)
        else:
            self.student_box = box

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
        if name == "set_box":
            return self._check_set_box(dict(args), state, ctx)
        if name == "set_pin":
            return self._check_set_pin(dict(args), state, ctx)
        if not state.link_ok:
            return Decision(False, "The drone is not connected")
        handler = getattr(self, f"_check_{name}")
        return handler(dict(args), state, ctx)

    def check_settings(self, state: VehicleState, ctx: Context | None = None) -> Decision:
        """May this client change the drone's settings right now?

        Reading is always allowed. Writing (a change, Undo, a restore or a
        restart) needs the teacher unlock when a PIN is set, a live link, and
        the motors off: a setting that changes mid-flight can surprise the
        pilot, and some only take effect after a restart anyway."""
        ctx = ctx or Context()
        if self.rules.teacher_pin is not None and not ctx.unlocked:
            return Decision(False, "Ask your teacher to unlock settings")
        if not state.link_ok:
            return Decision(False, "The drone is not connected")
        if state.armed:
            return Decision(False, "Change settings after landing, with the motors off")
        return Decision(True)

    def check_link(self, state: VehicleState) -> Decision:
        """May the app change which drone Core talks to? Never with the
        motors on: dropping the link mid-flight would leave the pilot app
        blind and start the drone's lost-link failsafe."""
        if state.armed:
            return Decision(False, "Land and turn the motors off before changing the connection")
        return Decision(True)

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

    def _check_set_pin(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
        """Set, change or clear the teacher PIN from the app.

        With no PIN yet anyone may set one (the room is in home use until
        then). Changing or clearing it needs the teacher unlock. A PIN given
        when Core started stays fixed."""
        if not ctx.client_alive:
            return Decision(False, "Set the PIN from the Penguin Link app")
        if self.rules.pin_fixed:
            return Decision(False, "This PIN was set when Penguin Core started, so change it there")
        if self.rules.teacher_pin is not None and not ctx.unlocked:
            return Decision(False, "Ask your teacher to unlock settings")
        if state.armed:
            return Decision(False, "Change the PIN after landing, with the motors off")
        pin = args.get("pin")
        if pin is None or pin == "":
            return Decision(True, args={"pin": None})
        pin = str(pin).strip()
        if not (pin.isdigit() and 4 <= len(pin) <= 8):
            return Decision(False, "A PIN is 4 to 8 numbers")
        return Decision(True, args={"pin": pin})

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
            alt = _number(args.get("altitude", 1.0))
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
            n = _number(args["north"])
            e = _number(args["east"])
            alt = _number(args.get("altitude", state.altitude))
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

    def _check_turn(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
        if not state.flying:
            return Decision(False, "Take off before turning")
        try:
            deg = _number(args["degrees"])
        except (KeyError, TypeError, ValueError):
            return Decision(False, "Turn needs degrees, like 90 or -90")
        relative = bool(args.get("relative", True))
        if relative and not -360 <= deg <= 360:
            return Decision(False, "Turn between -360 and 360 degrees")
        if not relative:
            deg %= 360
        return Decision(True, args={"degrees": deg, "relative": relative})

    def _check_set_box(self, args: dict, state: VehicleState, ctx: Context) -> Decision:
        scope = args.get("scope", "student")
        if scope not in ("class", "student"):
            return Decision(False, "Box scope must be class or student")
        if state.armed:
            return Decision(False, "Change the flight area after landing")
        if scope == "class" and self.rules.teacher_pin is not None and not ctx.unlocked:
            return Decision(False, "Only your teacher can change the class flight area")
        raw = args.get("box")
        if raw is None:
            if scope == "class":
                return Decision(False, "The class flight area needs a size")
            return Decision(True, args={"scope": scope, "box": None})
        base = self.box if scope == "student" else FlightBox()
        try:
            vals = {k: _number(raw.get(k, getattr(base, k))) for k in BOX_FIELDS}
        except (AttributeError, TypeError, ValueError):
            return Decision(False, "Flight area sizes must be numbers")
        if any(v <= 0 for v in vals.values()):
            return Decision(False, "Flight area sizes must be more than zero")
        if vals["min_altitude"] >= vals["max_altitude"]:
            return Decision(False, "The ceiling must be above the lowest height")
        limit = HARD_MAX if scope == "class" else self.box.within(HARD_MAX)
        box = FlightBox(**vals).within(limit)
        return Decision(True, args={"scope": scope, "box": box})
