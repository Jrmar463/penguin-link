"""The built-in practice drone, driven through Core and the gate."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from penguin_core.adapters.practice import PracticeAdapter
from penguin_core.core import Core
from penguin_core.gate import ClassRules, FlightBox, SafetyGate
from penguin_core.server import create_app


def run(adapter, seconds):
    for _ in range(int(seconds / 0.05)):
        with adapter._lock:
            adapter.step(0.05)


async def flying_core(**kw):
    a = PracticeAdapter(**kw)
    a.start = lambda: setattr(a._s, "link_ok", True)  # no background thread
    core = Core(a, SafetyGate(box=FlightBox(3, 3, 3, 0.3, 1.0)))
    a.start()
    core.join("app", "student")
    r = await core.command("arm", {"checklist_done": True}, client="app")
    assert r["ok"], r
    assert (await core.command("takeoff", {"altitude": 1.5}, client="app"))["ok"]
    run(a, 4)
    return a, core


async def test_takeoff_goto_turn_land():
    a, core = await flying_core()
    s = a.snapshot()
    assert s.flying and abs(s.altitude - 1.5) < 0.01
    r = await core.command("goto", {"north": 2, "east": -1, "altitude": 1.5}, client="app")
    assert r["ok"], r
    run(a, 3)
    st = core.state()
    assert (st["x_north"], st["x_east"]) == (2.0, -1.0)
    assert (await core.command("turn", {"degrees": 90}, client="app"))["ok"]
    run(a, 3)
    assert a.snapshot().yaw == 90
    assert (await core.command("land", {}, client="app"))["ok"]
    run(a, 5)
    s = a.snapshot()
    assert not s.armed and not s.flying and s.altitude == 0


async def test_gate_still_applies():
    a, core = await flying_core()
    r = await core.command("goto", {"north": 9, "east": 0, "altitude": 1}, client="app")
    assert not r["ok"] and "outside" in r["error"]
    r = await core.command("turn", {"degrees": 900}, client="app")
    assert not r["ok"]
    r = await core.command("set_box", {"scope": "student", "box": {"half_width_north": 1}})
    assert not r["ok"] and "after landing" in r["error"]


async def test_student_cannot_remove_the_flight_box_with_nan():
    a = PracticeAdapter()
    a._s.link_ok = True
    core = Core(a, SafetyGate(box=FlightBox(3, 3, 3, 0.3, 1.0), rules=ClassRules(teacher_pin="4321")))
    core.join("app", "student")
    r = await core.command("set_box", {"scope": "student", "box": {"half_width_north": "nan"}}, client="app")
    assert not r["ok"] and "numbers" in r["error"]
    assert core.gate.active_box(a.snapshot()).half_width_north == 3


async def test_stop_twice_lands():
    a, core = await flying_core()
    await core.command("goto", {"north": 2, "east": 0, "altitude": 1.5}, client="app")
    run(a, 1)
    assert (await core.command("stop"))["did"] == "hold"
    n = a.snapshot().north
    run(a, 1)
    assert a.snapshot().north == pytest.approx(n)
    assert (await core.command("stop"))["did"] == "land"
    assert a.snapshot().mode == "LAND"


async def test_auto_disarm_without_takeoff():
    a = PracticeAdapter()
    a._s.link_ok = True
    core = Core(a)
    core.join("app", "student")
    assert (await core.command("arm", {"checklist_done": True}, client="app"))["ok"]
    with a._lock:
        a.step(0.05, now=a._armed_at + 20)
    assert not a.snapshot().armed


def test_no_radio_practice_needs_teacher_stop_page():
    a = PracticeAdapter(radio=False)
    core = Core(a)
    client = TestClient(create_app(core))
    with client, client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["practice"]
        ws.send_json({"type": "ping"})
        ws.send_json({"type": "command", "id": 1, "name": "arm", "args": {"checklist_done": True}})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "result")
        assert not r["ok"] and "Stop page" in r["error"]
