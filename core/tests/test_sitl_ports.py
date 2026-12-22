"""The Ports page on ArduCopter SITL (S1's "done when"): the Penguin's ports go
on in one undoable step, survive a restart, and CAN devices are listed."""
import asyncio
import threading

import pytest

from test_sitl_connect import until
from test_sitl_flight import running_core
from test_sitl_settings import loaded

pytestmark = pytest.mark.sitl

# What the page saves for "Set up a Penguin" (app/src/screens/setup/ports/ports.test.ts).
PENGUIN = {"SERIAL1_BAUD": 921, "SERIAL5_PROTOCOL": 23, "SERIAL6_PROTOCOL": 1, "SERIAL6_BAUD": 115, "SERIAL6_OPTIONS": 1024}


async def restart(core):
    r = await core.settings_op("reboot")
    assert r["ok"], r
    await until(lambda: not core.adapter.snapshot().link_ok, 20, "the restart")
    await until(lambda: core.adapter.snapshot().link_ok and core.settings.loaded, 90, "the drone to come back")


async def test_penguin_ports_undo_and_restart(sitl, tmp_path):
    async with running_core(sitl, data_dir=tmp_path) as core:
        await loaded(core)
        before = {k: core.adapter.get_params()[k] for k in PENGUIN}
        r = await core.settings_op("write", {"changes": PENGUIN, "label": "Ports: Penguin parts"})
        assert r["ok"], r
        assert set(r["entry"]["reboot"]) == set(PENGUIN)  # speeds need the restart too
        assert (await core.settings_op("undo", {"entry": r["entry"]["id"]}))["ok"]
        for k, v in before.items():
            assert await asyncio.to_thread(core.adapter.request_param, k) == v
        r = await core.settings_op("write", {"changes": PENGUIN})
        assert r["ok"], r
        await restart(core)
        for k, v in PENGUIN.items():
            core.adapter._params.pop(k)
            assert await asyncio.to_thread(core.adapter.request_param, k) == v, k
        assert {1, 5, 6} <= set(await asyncio.to_thread(core.adapter.live_ports))


def pretend_gps(stop):
    """A DroneCAN device on SITL's pretend CAN bus (UDP multicast)."""
    import dronecan

    info = dronecan.uavcan.protocol.GetNodeInfo.Response()
    info.name = "org.penguinlink.test_gps"
    info.software_version.major, info.software_version.minor = 1, 7
    node = dronecan.make_node("mcast:0", node_id=42, node_info=info)
    while not stop.is_set():
        node.spin(0.1)
    node.close()


async def test_lists_can_devices(sitl, tmp_path):
    async with running_core(sitl, data_dir=tmp_path) as core:
        await loaded(core)
        assert (await core.settings_op("write", {"changes": {"CAN_P1_DRIVER": 1}}))["ok"]
        await restart(core)
        stop = threading.Event()
        t = threading.Thread(target=pretend_gps, args=(stop,), daemon=True)
        t.start()
        try:
            await asyncio.sleep(1)
            r = await core.link_op("can", {"bus": 1})
        finally:
            stop.set()
            t.join()
        assert r["ok"], r
        found = {d["id"]: d for d in r["devices"]}
        assert found[42]["name"] == "org.penguinlink.test_gps" and found[42]["software"] == "1.7"
        assert core.adapter.snapshot().link_ok
