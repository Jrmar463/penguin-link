"""End-to-end: Core flies ArduCopter SITL through the safety gate."""
import asyncio
import contextlib
import time

import pytest

from penguin_core.adapters.ardupilot import ArduPilotAdapter
from penguin_core.baseline import safety_params
from penguin_core.core import Core

pytestmark = pytest.mark.sitl
CHECKED = {"checklist_done": True}


async def wait_for(core, pred, timeout, what):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = core.adapter.snapshot()
        if pred(s):
            return s
        await asyncio.sleep(0.25)
    raise AssertionError(f"timed out waiting for {what}: {core.state()}")


def rel(core):
    st = core.state()
    return st["x_north"], st["x_east"]


@contextlib.asynccontextmanager
async def running_core(sitl, **kw):
    core = Core(ArduPilotAdapter(sitl), **kw)
    await core.start()
    try:
        await wait_for(core, lambda s: s.link_ok, 20, "link")
        yield core
    finally:
        await core.stop()


@contextlib.asynccontextmanager
async def app(core, client="app", role="student"):
    """A connected app that keeps sending heartbeats until stopped."""
    core.join(client, role)

    async def beat():
        while True:
            core.ping(client)
            await asyncio.sleep(0.5)

    task = asyncio.create_task(beat())
    try:
        yield task
    finally:
        task.cancel()


async def apply(core, params):
    for name, value in params.items():
        # The baseline's indoor values sit below ArduPilot's usual ranges.
        await core.set_param(name, value, allow_out_of_range=True)


async def take_off(core, client="app", altitude=1.2):
    await wait_for(core, lambda s: s.prearm_ok and s.position_ok, 120, "ready to arm")
    r = await core.command("arm", CHECKED, client=client)
    assert r["ok"], r
    r = await core.command("takeoff", {"altitude": altitude}, client=client)
    assert r["ok"], r
    await wait_for(core, lambda s: s.altitude > r["args"]["altitude"] - 0.2, 30, "climb")
    return r


async def test_arm_takeoff_move_hold_land(sitl):
    async with running_core(sitl) as core, app(core):
        assert core.state()["firmware_version"].startswith("4.")
        await wait_for(core, lambda s: s.rc_present and s.radio_required, 10, "radio mode")
        await wait_for(core, lambda s: s.prearm_ok and s.position_ok, 120, "ready to arm")

        # Gate refuses unsafe requests before the FC sees them.
        r = await core.command("goto", {"north": 0, "east": 0, "altitude": 1}, client="app")
        assert not r["ok"] and "Take off" in r["error"]
        r = await core.command("arm", CHECKED)  # no app heartbeat (plain HTTP)
        assert not r["ok"]

        assert (await core.command("arm", CHECKED, client="app"))["ok"]
        r = await core.command("takeoff", {"altitude": 9}, client="app")
        assert r["ok"] and r["args"]["altitude"] == 1.5, r  # clamped to the box
        await wait_for(core, lambda s: s.altitude > 1.3, 30, "climb")

        assert not (await core.command("disarm", client="app"))["ok"]
        assert not (await core.command("goto", {"north": 5, "east": 0, "altitude": 1}, client="app"))["ok"]

        # Positions are metres from the take-off point.
        assert (await core.command("goto", {"north": 1.0, "east": 0.5, "altitude": 1.2}, client="app"))["ok"]
        await wait_for(core, lambda s: abs(rel(core)[0] - 1.0) < 0.3 and abs(rel(core)[1] - 0.5) < 0.3,
                       30, "reach point")

        r = await core.command("stop", client="app")  # first Stop = hover
        assert r["ok"] and r["did"] == "hold"
        held = rel(core)
        await asyncio.sleep(3)
        now = rel(core)
        assert abs(now[0] - held[0]) < 0.3 and abs(now[1] - held[1]) < 0.3

        await core.command("stop", client="app")
        r = await core.command("stop", client="app")  # quick second Stop = land
        assert r["did"] == "land"
        await wait_for(core, lambda s: not s.armed, 60, "land and auto-disarm")


async def test_params_roundtrip(sitl):
    async with running_core(sitl) as core:
        params = await core.fetch_params()
        assert len(params) > 500 and "FS_GCS_ENABLE" in params
        assert await core.set_param("FS_GCS_TIMEOUT", 3) == 3
        # Every baseline parameter exists and is accepted by this firmware.
        for no_rc in (False, True):
            for name, value in safety_params(no_rc).items():
                assert name in params, name
                assert await core.set_param(name, value, allow_out_of_range=True) == pytest.approx(value), name


async def test_app_lost_holds_then_lands(sitl):
    async with running_core(sitl, pilot_lost_hold=1.0, pilot_lost_land=6.0) as core:
        beat_ctx = app(core)
        beat = await beat_ctx.__aenter__()
        await take_off(core)
        beat.cancel()  # the app vanishes (laptop Wi-Fi drops)
        await wait_for(core, lambda s: any(e["text"].startswith("Lost the app. Holding")
                                           for e in core.events), 6, "hold event")
        start = rel(core)
        await asyncio.sleep(2)
        assert abs(rel(core)[0] - start[0]) < 0.3  # it is hovering in place
        assert core.adapter.snapshot().armed and core.adapter.snapshot().flying
        await wait_for(core, lambda s: s.mode == "LAND", 10, "land after timeout")
        await wait_for(core, lambda s: not s.armed, 60, "landed")


async def test_core_frozen_fc_lands_by_itself(sitl):
    async with running_core(sitl) as core, app(core):
        await apply(core, safety_params(no_controller=False))
        await take_off(core)
        core.adapter.pause_heartbeat = True  # Core hangs: no heartbeats to the FC
        s = await wait_for(core, lambda s: s.mode == "LAND", 10, "FC lost-GCS failsafe")
        assert s.armed
        await wait_for(core, lambda s: not s.armed, 60, "landed")


async def test_no_controller_mode(sitl_no_radio):
    async with running_core(sitl_no_radio) as core, app(core):
        await apply(core, safety_params(no_controller=True))
        await wait_for(core, lambda s: s.prearm_ok and s.position_ok, 120, "ready to arm")
        assert core.state()["no_controller"]

        r = await core.command("arm", CHECKED, client="app")
        assert not r["ok"] and "Stop page" in r["error"]

        async with app(core, client="teacher-phone", role="teacher_stop"):
            await asyncio.sleep(0.6)
            r = await take_off(core, altitude=5)
            box = core.state()["flight_box"]
            assert r["args"]["altitude"] == box["max_altitude"] < 1.5

            # Without a radio the FC still lands if Core freezes (2 s timeout).
            core.adapter.pause_heartbeat = True
            await wait_for(core, lambda s: s.mode == "LAND", 8, "FC lost-GCS failsafe")
            await wait_for(core, lambda s: not s.armed, 60, "landed")


async def test_turn_on_the_spot(sitl):
    async with running_core(sitl) as core, app(core):
        await take_off(core)
        start = core.adapter.snapshot().yaw
        r = await core.command("turn", {"degrees": 90}, client="app")
        assert r["ok"], r
        await wait_for(core, lambda s: abs(((s.yaw - start - 90) + 180) % 360 - 180) < 8, 20, "turn 90")
        assert not (await core.command("set_box", {"box": {"half_width_north": 1}}, client="app"))["ok"]
        await core.command("land", client="app")
        await wait_for(core, lambda s: not s.armed, 60, "landed")
