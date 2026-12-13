"""End-to-end: Core flies ArduCopter SITL through the safety gate."""
import asyncio
import time

import pytest

from penguin_core.adapters.ardupilot import ArduPilotAdapter
from penguin_core.core import Core

pytestmark = pytest.mark.sitl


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


async def test_arm_takeoff_move_hold_land(sitl):
    core = Core(ArduPilotAdapter(sitl))
    await core.start()
    try:
        await wait_for(core, lambda s: s.link_ok, 20, "link")
        assert core.state()["firmware_version"].startswith("4.")
        await wait_for(core, lambda s: s.prearm_ok and s.position_ok, 90, "ready to arm")

        # Gate refuses unsafe requests before the FC sees them.
        r = await core.command("goto", {"north": 0, "east": 0, "altitude": 1})
        assert not r["ok"] and "Take off" in r["error"]

        assert (await core.command("arm"))["ok"]
        r = await core.command("takeoff", {"altitude": 9})
        assert r["ok"] and r["args"]["altitude"] == 1.5, r  # clamped to the box
        await wait_for(core, lambda s: s.altitude > 1.3, 30, "climb")

        r = await core.command("disarm")
        assert not r["ok"]  # never disarm in the air

        r = await core.command("goto", {"north": 5, "east": 0, "altitude": 1})
        assert not r["ok"]  # outside the 3 m box

        # Positions are metres from the take-off point.
        assert (await core.command("goto", {"north": 1.0, "east": 0.5, "altitude": 1.2}))["ok"]
        await wait_for(core, lambda s: abs(rel(core)[0] - 1.0) < 0.3 and abs(rel(core)[1] - 0.5) < 0.3, 30, "reach point")

        assert (await core.command("hold"))["ok"]
        held = core.adapter.snapshot()
        await asyncio.sleep(3)
        now = core.adapter.snapshot()
        assert abs(now.north - held.north) < 0.3 and abs(now.east - held.east) < 0.3

        assert (await core.command("land"))["ok"]
        await wait_for(core, lambda s: not s.armed, 60, "land and auto-disarm")
    finally:
        await core.stop()


async def test_params_roundtrip(sitl):
    core = Core(ArduPilotAdapter(sitl))
    await core.start()
    try:
        await wait_for(core, lambda s: s.link_ok, 20, "link")
        params = await core.fetch_params()
        assert len(params) > 500 and "FS_GCS_ENABLE" in params
        assert await core.set_param("FS_GCS_TIMEOUT", 3) == 3
        assert core.adapter.get_params()["FS_GCS_TIMEOUT"] == 3
    finally:
        await core.stop()
