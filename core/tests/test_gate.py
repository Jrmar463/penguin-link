from penguin_core.adapters.base import VehicleState
from penguin_core.gate import FlightBox, SafetyGate


def flying_state(**kw):
    s = VehicleState(link_ok=True, armed=True, flying=True, position_ok=True,
                     altitude=1.0)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


gate = SafetyGate(FlightBox())


def test_unknown_command_refused():
    assert not gate.check("flip", {}, flying_state()).allowed


def test_land_and_hold_always_allowed_even_without_link():
    s = VehicleState(link_ok=False)
    assert gate.check("land", {}, s).allowed
    assert gate.check("hold", {}, s).allowed


def test_no_link_refuses_arm():
    d = gate.check("arm", {}, VehicleState(link_ok=False))
    assert not d.allowed and "not connected" in d.reason


def test_never_disarm_in_air():
    assert not gate.check("disarm", {}, flying_state()).allowed
    assert gate.check("disarm", {}, flying_state(flying=False)).allowed


def test_takeoff_height_is_clamped():
    d = gate.check("takeoff", {"altitude": 50}, flying_state(flying=False))
    assert d.allowed and d.args["altitude"] == 1.5
    d = gate.check("takeoff", {"altitude": 0}, flying_state(flying=False))
    assert d.args["altitude"] == 0.3


def test_takeoff_needs_arm():
    assert not gate.check("takeoff", {}, flying_state(armed=False, flying=False)).allowed


def test_goto_outside_box_refused():
    assert not gate.check("goto", {"north": 2, "east": 0, "altitude": 1}, flying_state()).allowed
    assert not gate.check("goto", {"north": 0, "east": 0, "altitude": 3}, flying_state()).allowed
    assert gate.check("goto", {"north": 1, "east": -1, "altitude": 1}, flying_state()).allowed


def test_goto_bad_input_refused():
    assert not gate.check("goto", {"north": "far"}, flying_state()).allowed


def test_goto_needs_position():
    assert not gate.check("goto", {"north": 0, "east": 0}, flying_state(position_ok=False)).allowed
