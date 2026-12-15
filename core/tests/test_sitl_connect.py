"""End-to-end on ArduCopter SITL: connect from the app, name the board's
ports live, forward to a backup station, switch drones (F2's "done when",
as far as a simulator can show it; a real board adds its board ID)."""
import asyncio
import socket
import time

import pytest

from penguin_core.adapters.nolink import NoLinkAdapter
from penguin_core.core import Core

pytestmark = pytest.mark.sitl


async def until(fn, timeout, what):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        await asyncio.sleep(0.25)
    raise AssertionError(f"timed out waiting for {what}")


async def test_connect_name_ports_forward_and_switch_on_sitl(sitl, tmp_path):
    host, port = sitl.removeprefix("tcp:").split(":")
    core = Core(NoLinkAdapter(), data_dir=str(tmp_path))
    await core.start()
    try:
        assert core.state()["link"]["status"] == "off"
        r = await core.link_op("connect", {"kind": "tcp", "host": host, "port": int(port)})
        assert r["ok"], r
        await until(lambda: core.link.status == "on", 20, "link on")
        s = core.state()
        assert s["link_ok"] and s["link"]["label"] == f"TCP · {host}:{port}"
        board = await until(lambda: core.state()["link"]["board"], 10, "board")
        assert board["sitl"] and board["firmware"] == "ardupilot"

        # Live bytes on each SERIAL port, read from @SYS/uarts.txt over MAVLink FTP.
        r = await core.link_op("board")
        assert r["ok"] and r["live"], r
        assert 0 in r["live"] and r["live"][0]["tx_bytes"] > 0

        # A watch-only copy for a backup ground station.
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", 0))
        rx.settimeout(5)
        r = await core.link_op("forward", {"host": "127.0.0.1", "port": rx.getsockname()[1]})
        assert r["ok"], r
        data = await asyncio.to_thread(rx.recv, 512)
        assert data[:1] in (b"\xfd", b"\xfe")
        assert core.state()["link"]["forward"]["sent"] > 0
        await core.link_op("forward", {})
        rx.close()

        # Switch to the practice drone and back, like changing drones in class.
        assert (await core.link_op("connect", {"kind": "practice"}))["ok"]
        assert core.state()["practice"] and core.link.status == "on"
        assert (await core.link_op("connect", {"kind": "tcp", "host": host, "port": int(port)}))["ok"]
        await until(lambda: core.link.status == "on" and not core.state()["practice"], 20, "back on SITL")

        assert (await core.link_op("disconnect"))["ok"]
        assert core.state()["link"]["status"] == "off" and not core.state()["link_ok"]
    finally:
        await core.stop()
