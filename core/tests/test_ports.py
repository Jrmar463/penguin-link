"""The Ports page's Core side (segment S1): CAN devices and the practice wiring."""
import asyncio
import threading
import time

import dronecan
import pytest
from dronecan.transport import Transfer

from penguin_core.adapters.ardupilot import ArduPilotAdapter
from penguin_core.adapters.base import CommandError
from penguin_core.adapters.practice import PracticeAdapter
from penguin_core.core import Core
from penguin_core.dronecan import OUR_NODE, NodeWatcher, EXTENDED


def frames(payload, source, dest=None, service=True, transfer_id=3):
    """CAN frames made by the DroneCAN project's own library."""
    kw = {"service_not_message": True, "request_not_response": False, "dest_node_id": dest} if service else {}
    t = Transfer(payload=payload, source_node_id=source, transfer_id=transfer_id, transfer_priority=30, **kw)
    return [(f.message_id | EXTENDED, bytes(f.bytes)) for f in t.to_frames()]


def status(cls=None, uptime=12, health=0, mode=0):
    s = (cls or dronecan.uavcan.protocol.NodeStatus)()
    s.uptime_sec, s.health, s.mode = uptime, health, mode
    return s


def info(name="org.ardupilot.MatekL431-GPS"):
    r = dronecan.uavcan.protocol.GetNodeInfo.Response()
    r.status = status(uptime=99, health=1)
    r.software_version.major, r.software_version.minor = 1, 7
    r.hardware_version.major, r.hardware_version.minor = 2, 3
    r.hardware_version.unique_id = list(range(16))
    r.name = name
    return r


def test_names_a_device_from_real_dronecan_frames():
    w = NodeWatcher()
    for f in frames(status(), 42, service=False):
        w.frame(*f)
    assert w.devices()[0] | {} == {"id": 42, "name": "", "software": "", "hardware": "", "uid": "",
                                   "uptime": 12, "health": "ok", "mode": "working"}
    # It asks for the name once, not on every loop.
    (can_id, data), = w.requests(now=10)
    want = Transfer(payload=dronecan.uavcan.protocol.GetNodeInfo.Request(), source_node_id=OUR_NODE, dest_node_id=42,
                    transfer_id=1, transfer_priority=30, service_not_message=True, request_not_response=True).to_frames()[0]
    assert (can_id, data) == (want.message_id | EXTENDED, bytes(want.bytes))
    assert w.requests(now=10.1) == [] and len(w.requests(now=11)) == 1
    for f in frames(info(), 42, OUR_NODE):
        w.frame(*f)
    d, = w.devices()
    assert d["name"] == "org.ardupilot.MatekL431-GPS" and d["software"] == "1.7" and d["hardware"] == "2.3"
    assert d["health"] == "warning" and d["uptime"] == 99 and d["uid"] == bytes(range(16)).hex()
    assert w.requests(now=20) == []


def test_ignores_lost_frames_and_answers_to_others():
    w = NodeWatcher()
    for f in frames(status(), 42, service=False):
        w.frame(*f)
    good = frames(info(), 42, OUR_NODE)
    for f in good[:3] + good[4:]:
        w.frame(*f)
    broken = [(i, bytes([d[0] ^ 1]) + d[1:]) if n == 2 else (i, d) for n, (i, d) in enumerate(good)]
    for f in broken + frames(info(), 42, 99):
        w.frame(*f)
    w.frame(EXTENDED | 341 << 8, b"")
    assert w.devices()[0]["name"] == ""


async def practice_core():
    a = PracticeAdapter()
    a.start = lambda: setattr(a._s, "link_ok", True)
    a.start()
    core = Core(a)
    core.link.status = "on"
    await asyncio.to_thread(core.settings.refresh)
    return a, core


async def test_practice_drone_is_wired_like_a_penguin():
    a, core = await practice_core()
    live = (await core.link_op("board"))["live"]
    assert all(live[n]["rx_rate"] > 0 and not live[n]["errors"] for n in (1, 5, 6))
    # The wrong speed turns the Pi into noise, and needs a restart like the real one.
    r = await core.settings_op("write", {"changes": {"SERIAL1_BAUD": 57}, "label": "Ports: test"})
    assert r["ok"] and r["entry"]["reboot"] == ["SERIAL1_BAUD"]
    a._started -= 10
    live = a.live_ports()
    assert live[1]["rx_rate"] == 0 and live[1]["errors"] > 0 and live[6]["rx_rate"] > 0


async def test_can_devices_only_on_the_ground():
    a, core = await practice_core()
    assert (await core.link_op("can", {"bus": 1}))["devices"] == []  # CAN is off out of the box
    a.set_param("CAN_P1_DRIVER", 1)
    assert [d["id"] for d in (await core.link_op("can", {"bus": 1}))["devices"]] == [10, 42]
    assert not (await core.link_op("can", {"bus": 3}))["ok"]
    a._s.armed = True
    r = await core.link_op("can", {"bus": 1})
    assert not r["ok"] and "motors off" in r["error"]


def test_a_late_answer_does_not_fail_a_write():
    # Undo then save again quickly: the answer to an earlier read can land
    # after the new write is sent, still carrying the old value.
    a = ArduPilotAdapter("tcp:127.0.0.1:1")
    a._require_link = lambda: 1

    def answers(*values):
        def send(name, *args):
            def later():
                for v in values:
                    time.sleep(0.02)
                    with a._cond:
                        a._params["SERIAL6_BAUD"] = v
                        a._cond.notify_all()
            threading.Thread(target=later, daemon=True).start()
        return send

    a._send = answers(57.0, 115.0)
    assert a.set_param("SERIAL6_BAUD", 115) == 115
    a._send = answers(57.0)  # the drone really kept the old value
    with pytest.raises(CommandError, match="stored as 57"):
        a.set_param("SERIAL6_BAUD", 115, timeout=0.6)
