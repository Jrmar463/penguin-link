"""Flight area: teacher's class box, student's own smaller box, hard max."""
from penguin_core.adapters.base import VehicleState
from penguin_core.gate import HARD_MAX, ClassRules, Context, FlightBox, SafetyGate

GROUND = VehicleState(link_ok=True, radio_required=True)


def set_box(gate, scope, box, unlocked=False, state=GROUND):
    d = gate.check("set_box", {"scope": scope, "box": box}, state, Context(unlocked=unlocked))
    if d.allowed:
        gate.apply_box(d.args["scope"], d.args["box"])
    return d


def test_class_box_needs_teacher_when_pin_set():
    g = SafetyGate(rules=ClassRules(teacher_pin="1234"))
    assert not set_box(g, "class", {"half_width_north": 2}).allowed
    assert set_box(g, "class", {"half_width_north": 2, "half_width_east": 6}, unlocked=True).allowed
    assert g.box.half_width_east == 6


def test_hard_max_is_40_ft():
    g = SafetyGate()
    set_box(g, "class", {"half_width_north": 50, "half_width_east": 50, "max_altitude": 50,
                         "min_altitude": 0.3, "max_speed": 9})
    assert g.box.half_width_north == HARD_MAX.half_width_north == 6.096
    assert g.box.max_altitude == 12.192 and g.box.max_speed == 2.0


def test_student_box_only_shrinks():
    g = SafetyGate(box=FlightBox(3, 3, 3, 0.3, 1))
    set_box(g, "student", {"half_width_north": 5, "half_width_east": 1})
    b = g.active_box(GROUND)
    assert (b.half_width_north, b.half_width_east) == (3, 1)
    # teacher shrinks the class box later: the student box follows
    set_box(g, "class", {"half_width_north": 2, "half_width_east": 2, "max_altitude": 2,
                         "min_altitude": 0.3, "max_speed": 1})
    assert g.active_box(GROUND).half_width_north == 2
    set_box(g, "student", None)
    assert g.active_box(GROUND).half_width_east == 2


def test_box_refused_while_armed_and_bad_values():
    g = SafetyGate()
    armed = VehicleState(link_ok=True, armed=True)
    assert not set_box(g, "student", {"half_width_north": 1}, state=armed).allowed
    assert not set_box(g, "student", {"max_altitude": -1}).allowed
    assert not set_box(g, "student", {"max_altitude": 0.2, "min_altitude": 0.3}).allowed


def test_no_controller_still_tightens_student_box():
    g = SafetyGate(box=FlightBox(3, 3, 3, 0.3, 1))
    set_box(g, "student", {"half_width_north": 1.5})
    b = g.active_box(VehicleState(link_ok=True, radio_required=False))
    assert b.half_width_north == 1.0 and b.max_speed == 0.5
