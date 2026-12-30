import pytest

from penguin_core.adapters.base import VehicleState
from penguin_core.gate import BOX_FIELDS, ClassRules, Context, FlightBox, SafetyGate

ALIVE = Context(client="a", client_alive=True, teacher_stop_present=True, unlocked=True)


def st(**kw):
    s = VehicleState(link_ok=True, armed=True, flying=True, position_ok=True,
                     altitude=1.0, radio_required=True)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def ground(**kw):
    return st(armed=False, flying=False, **kw)


def gate(**rules):
    return SafetyGate(FlightBox(), ClassRules(max_commands_per_second=100, **rules))


def test_unknown_command_refused():
    assert not gate().check("flip", {}, st(), ALIVE).allowed


def test_stopping_is_never_blocked():
    g = SafetyGate(rules=ClassRules(max_commands_per_second=0))  # even rate-limited
    for name in ("land", "hold", "stop"):
        assert g.check(name, {}, VehicleState(link_ok=False), Context()).allowed


def test_no_link_refuses_arm():
    d = gate().check("arm", {"checklist_done": True}, VehicleState(), ALIVE)
    assert not d.allowed and "not connected" in d.reason


def test_never_disarm_in_air():
    assert not gate().check("disarm", {}, st(), ALIVE).allowed
    assert gate().check("disarm", {}, st(flying=False), ALIVE).allowed


def test_takeoff_height_is_clamped():
    d = gate().check("takeoff", {"altitude": 50}, st(flying=False), ALIVE)
    assert d.allowed and d.args["altitude"] == 1.5
    d = gate().check("takeoff", {"altitude": 0}, st(flying=False), ALIVE)
    assert d.args["altitude"] == 0.3


def test_takeoff_needs_arm():
    assert not gate().check("takeoff", {}, ground(), ALIVE).allowed


def test_goto_outside_box_refused():
    g = gate()
    assert not g.check("goto", {"north": 2, "east": 0, "altitude": 1}, st(), ALIVE).allowed
    assert not g.check("goto", {"north": 0, "east": 0, "altitude": 3}, st(), ALIVE).allowed
    assert g.check("goto", {"north": 1, "east": -1, "altitude": 1}, st(), ALIVE).allowed


def test_goto_bad_input_refused():
    assert not gate().check("goto", {"north": "far"}, st(), ALIVE).allowed


# "nan" compares False with everything, so it must never reach the limit checks.
NOT_REAL = ["nan", "inf", "-inf", float("nan"), float("inf"), float("-inf"), 10**400]


@pytest.mark.parametrize("bad", NOT_REAL, ids=lambda v: f"{v!r:.8}")
def test_numbers_must_be_real(bad):
    g = gate()
    on_ground = st(flying=False)
    assert not g.check("takeoff", {"altitude": bad}, on_ground, ALIVE).allowed
    ok = {"north": 0, "east": 0, "altitude": 1}
    for key in ok:
        assert not g.check("goto", {**ok, key: bad}, st(), ALIVE).allowed, key
    for relative in (True, False):
        assert not g.check("turn", {"degrees": bad, "relative": relative}, st(), ALIVE).allowed
    for scope in ("student", "class"):
        for key in BOX_FIELDS:
            d = g.check("set_box", {"scope": scope, "box": {key: bad}}, ground(), ALIVE)
            assert not d.allowed and "numbers" in d.reason, (scope, key)


def test_goto_needs_position():
    assert not gate().check("goto", {"north": 0, "east": 0}, st(position_ok=False), ALIVE).allowed


# --- class rules ----------------------------------------------------------

def test_arm_needs_checklist():
    d = gate().check("arm", {}, ground(), ALIVE)
    assert not d.allowed and "checklist" in d.reason
    assert gate().check("arm", {"checklist_done": True}, ground(), ALIVE).allowed


def test_arm_needs_live_app():
    ctx = Context(client=None, teacher_stop_present=True)
    d = gate().check("arm", {"checklist_done": True}, ground(), ctx)
    assert not d.allowed and "app" in d.reason


def test_teacher_pin():
    g = gate(teacher_pin="4321")
    locked = Context(client="a", client_alive=True, teacher_stop_present=True)
    d = g.check("arm", {"checklist_done": True}, ground(), locked)
    assert not d.allowed and "teacher" in d.reason
    assert not g.check("unlock", {"pin": "0000"}, ground(), locked).allowed
    assert g.check("unlock", {"pin": "4321"}, ground(), locked).allowed


def test_set_pin_from_the_app():
    locked = Context(client="a", client_alive=True)
    # No PIN yet: anyone may set one, but only 4 to 8 digits.
    g = gate()
    assert g.check("set_pin", {"pin": "1234"}, ground(), locked).args == {"pin": "1234"}
    assert not g.check("set_pin", {"pin": "12"}, ground(), locked).allowed
    assert not g.check("set_pin", {"pin": "abcd"}, ground(), locked).allowed
    assert not g.check("set_pin", {"pin": "1234"}, st(), locked).allowed  # motors on
    # With a PIN: changing or clearing it needs the unlock.
    g = gate(teacher_pin="4321")
    d = g.check("set_pin", {"pin": None}, ground(), locked)
    assert not d.allowed and "teacher" in d.reason
    assert g.check("set_pin", {"pin": None}, ground(), ALIVE).args == {"pin": None}
    # A PIN given when Core started can't be changed from the app.
    g = gate(teacher_pin="4321", pin_fixed=True)
    assert not g.check("set_pin", {"pin": "5555"}, ground(), ALIVE).allowed


def test_rate_limit():
    g = SafetyGate(rules=ClassRules(max_commands_per_second=3, require_checklist=False))
    results = [g.check("goto", {"north": 0, "east": 0}, st(), ALIVE).allowed for _ in range(5)]
    assert results == [True, True, True, False, False]
    # ...but Stop still works
    assert g.check("stop", {}, st(), ALIVE).allowed


# --- no-controller mode ---------------------------------------------------

def test_no_controller_needs_teacher_stop_page():
    ctx = Context(client="a", client_alive=True, teacher_stop_present=False)
    d = gate().check("arm", {"checklist_done": True}, ground(radio_required=False), ctx)
    assert not d.allowed and "Stop page" in d.reason
    assert gate().check("arm", {"checklist_done": True}, ground(radio_required=False), ALIVE).allowed


def test_no_controller_can_be_forbidden():
    d = gate(allow_no_controller=False).check(
        "arm", {"checklist_done": True}, ground(radio_required=False), ALIVE)
    assert not d.allowed and "radio" in d.reason


def test_no_controller_box_is_smaller_and_slower():
    g = gate()
    radio = g.active_box(st())
    none = g.active_box(st(radio_required=False))
    assert none.half_width_north < radio.half_width_north
    assert none.max_altitude < radio.max_altitude
    assert none.max_speed <= 0.5
    # 1.2 m north is fine with a radio, outside the box without one
    assert g.check("goto", {"north": 1.2, "east": 0, "altitude": 0.8}, st(), ALIVE).allowed
    assert not g.check("goto", {"north": 1.2, "east": 0, "altitude": 0.8},
                       st(radio_required=False), ALIVE).allowed
    d = g.check("takeoff", {"altitude": 5}, st(flying=False, radio_required=False), ALIVE)
    assert d.args["altitude"] == none.max_altitude and d.args["speed"] == none.max_speed
