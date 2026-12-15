"""Connect and board ID (segment F2), with no drone and no simulator."""
import os
import struct
import time

os.environ.setdefault("MAVLINK20", "1")
from fastapi.testclient import TestClient
from pymavlink.dialects.v20 import ardupilotmega as mavlink

from penguin_core import boards, msp, usb
from penguin_core.adapters.nolink import NoLinkAdapter
from penguin_core.adapters.practice import PracticeAdapter
from penguin_core.core import Core
from penguin_core.links import LinkError, LinkManager, parse_spec, spec_from_cli
from penguin_core.probe import ProbeResult, probe
from penguin_core.server import create_app

import pytest

# ---------------------------------------------------------------- USB names


def test_usb_ids_name_what_is_plugged_in():
    assert usb.classify(0x1209, 0x5740, "ArduPilot", "MatekH743")[0::2] == (usb.FLIGHT_CONTROLLER, "ardupilot")
    assert usb.board_from_product("MatekH743", usb.FLIGHT_CONTROLLER) == "MatekH743"
    assert usb.classify(0x1209, 0x5741, "ArduPilot", "MatekH743-BL")[0] == usb.BOOTLOADER
    assert usb.classify(0x0483, 0x5740, "Betaflight", "Betaflight STM32H743")[2] == "betaflight"
    assert usb.classify(0x0483, 0xDF11)[0] == usb.DFU
    assert usb.classify(0x0403, 0x6015)[0] == usb.RADIO
    assert usb.classify(0x1A86, 0x7523)[0] == usb.ADAPTER  # a CH340 cable: could be anything
    assert usb.classify(0x1D6B, 0x0104)[0] == usb.PI
    assert usb.classify(None, None)[0] == usb.OTHER
    assert usb.board_from_product("STM32 Virtual ComPort", usb.FLIGHT_CONTROLLER) == ""


def test_one_interface_per_board_and_no_bootloaders_for_auto():
    a = usb.Port("/dev/ttyACM0", usb.FLIGHT_CONTROLLER, "x", vid=0x1209, pid=0x5740, serial_number="S1", location="1-1:1.0")
    b = usb.Port("/dev/ttyACM1", usb.FLIGHT_CONTROLLER, "x", vid=0x1209, pid=0x5740, serial_number="S1", location="1-1:1.2")
    bl = usb.Port("/dev/ttyACM2", usb.BOOTLOADER, "x", vid=0x1209, pid=0x5741)
    cable = usb.Port("/dev/ttyUSB0", usb.ADAPTER, "x", vid=0x1A86, pid=0x7523)
    usb.mark_primary([b, a, bl, cable])
    assert a.primary and not b.primary
    assert [usb.is_auto_candidate(p) for p in (a, b, bl, cable)] == [True, False, False, False]


# ---------------------------------------------------------------- boards


def test_ardupilot_board_id_names_board_and_uarts():
    b = boards.ardupilot_board(1013, "MatekH743")
    assert b["name"] == "MatekH743" and b["mcu"] == "STM32H743" and "MatekH743-bdshot" in b["variants"]
    ports = {p["n"]: p for p in b["ports"]}
    assert ports[0]["usb"] and ports[1]["uart"] == "UART7" and ports[1]["label"] == "Telem1" and ports[1]["flow"]
    assert ports[3]["default"] == "GPS" and ports[1]["tx"] == "PE8"
    # Variants share a board ID: the USB product string picks the exact one.
    assert boards.ardupilot_board(1013, "MatekH743-bdshot")["name"] == "MatekH743-bdshot"
    # A board ID we don't know is still an ArduPilot board.
    assert boards.ardupilot_board(999999) is None
    assert boards.unknown_ardupilot(999999)["firmware"] == "ardupilot"


def test_cube_orange_from_its_board_id():
    b = boards.ardupilot_board(140)
    assert b["name"] == "CubeOrange" and b["maker"] == "Hex/ProfiCNC"


def test_betaflight_name_suggests_ardupilot_target():
    assert boards.ardupilot_targets_for("MATEKH743") == ["MatekH743"]
    assert boards.ardupilot_targets_for("") == []


def test_live_uart_stats_from_sys_uarts_txt():
    text = (
        "UARTV1\n"
        "SERIAL0 OTG1  TX =    1234 RX =     456 TXBD=  1230 RXBD=    45 FlowCtrl=0\n"
        "SERIAL1 UART7 TX*=     100 RX*=       0 TXBD=     0 RXBD=     0 FE=1 OE=2 NE=0 FlowCtrl=1\n"
    )
    live = boards.parse_uarts(text)
    assert live[0]["tx_rate"] == 123.0 and live[0]["rx_bytes"] == 456
    assert live[1]["errors"] == 3 and live[1]["flow"]


# ---------------------------------------------------------------- MSP


def reply(cmd: int, payload: bytes) -> bytes:
    if cmd < 255:
        body = bytes([len(payload), cmd]) + payload
        ck = 0
        for b in body:
            ck ^= b
        return b"$M>" + body + bytes([ck])
    body = struct.pack("<BHH", 0, cmd, len(payload)) + payload
    return b"$X>" + body + bytes([msp.crc8_dvb_s2(body)])


def text(s: str) -> bytes:
    return bytes([len(s)]) + s.encode()


def betaflight_replies() -> bytes:
    board = b"MTKS" + struct.pack("<HBB", 0, 0, 0) + text("STM32H743") + text("MATEKH743") + text("MTKS") + bytes(32) + bytes([0, 0]) + struct.pack("<HI", 0, 0)
    ports = bytes([3]) + bytes([20]) + struct.pack("<I", 1) + bytes([5, 0, 0, 0]) \
        + bytes([0]) + struct.pack("<I", 1 << 6) + bytes([0, 0, 0, 0]) \
        + bytes([1]) + struct.pack("<I", 1 << 1) + bytes([0, 5, 0, 0])
    return b"".join([
        reply(msp.MSP_API_VERSION, bytes([0, 1, 46])),
        reply(msp.MSP_FC_VARIANT, b"BTFL"),
        reply(msp.MSP_FC_VERSION, bytes([4, 5, 1])),
        reply(msp.MSP_BOARD_INFO, board),
        reply(msp.MSP_UID, bytes(range(12))),
        reply(msp.MSP2_COMMON_SERIAL_CONFIG, ports),
    ])


def test_msp_reads_betaflight_board_and_ports():
    p = msp.Parser()
    info = msp.BetaflightInfo()
    data = b"junk$" + betaflight_replies()
    for i in range(0, len(data), 7):  # arrives in pieces
        for cmd, ok, payload in p.feed(data[i : i + 7]):
            msp.apply(info, cmd, payload)
    assert info.firmware == "betaflight" and info.version == "4.5.1" and info.api == "1.46"
    assert info.board_name == "MATEKH743" and info.target == "STM32H743"
    assert [x["uart"] for x in info.ports] == ["USB", "UART1", "UART2"]
    assert info.ports[1]["functions"] == ["Receiver"] and info.ports[2]["baud"]["gps"] == "115200"
    b = boards.betaflight_board(info)
    assert b["ardupilot_targets"] == ["MatekH743"] and b["ports"][1]["label"] == "Receiver"


def test_msp_request_frames():
    assert msp.request(msp.MSP_API_VERSION) == b"$M<\x00\x01\x01"
    v2 = msp.request(msp.MSP2_COMMON_SERIAL_CONFIG)
    assert v2.startswith(b"$X<") and v2[-1] == msp.crc8_dvb_s2(v2[3:-1])


# ---------------------------------------------------------------- probe


class FakeSerial:
    """A board on a serial port: speaks MAVLink, MSP, or nothing."""

    def __init__(self, speaks: str):
        self.speaks = speaks
        self.out = bytearray()
        self.closed = False
        self.mav = mavlink.MAVLink(None, srcSystem=1, srcComponent=1)
        self.asked = False
        self.t = 0.0

    def read(self, n):
        time.sleep(0.01)
        if self.speaks == "ardupilot" and time.monotonic() > self.t:
            self.t = time.monotonic() + 0.3
            return self.mav.heartbeat_encode(mavlink.MAV_TYPE_QUADROTOR, mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA, 0, 0, 3).pack(self.mav)
        if self.speaks == "betaflight" and self.asked:
            self.asked = False
            return betaflight_replies()
        return b""

    def write(self, data):
        if b"$M<" in data:
            self.asked = True

    def close(self):
        self.closed = True


def test_probe_finds_ardupilot_betaflight_or_nothing():
    assert probe("COM5", opener=lambda d, b: FakeSerial("ardupilot")).firmware == "ardupilot"
    r = probe("COM5", opener=lambda d, b: FakeSerial("betaflight"), listen=0.2)
    assert r.firmware == "betaflight" and r.betaflight.board_name == "MATEKH743"
    r = probe("COM5", opener=lambda d, b: FakeSerial("nothing"), listen=0.1)
    assert r.firmware is None and r.problem == "silent"


def test_probe_open_problems_are_named():
    def busy(d, b):
        raise OSError(16, "Device or resource busy")

    def denied(d, b):
        raise PermissionError(13, "Permission denied")

    assert probe("/dev/ttyACM0", opener=busy).problem == "busy"
    assert probe("/dev/ttyACM0", opener=denied).problem == "permission"


# ---------------------------------------------------------------- link manager


def test_connect_requests_are_checked():
    assert parse_spec({"kind": "serial", "device": "COM5"}) == {"kind": "serial", "device": "COM5", "baud": 115200}
    assert parse_spec({"kind": "tcp", "host": "127.0.0.1", "port": 5760})["port"] == 5760
    for bad in ({"kind": "serial", "device": "COM5 --host 0.0.0.0"}, {"kind": "serial", "device": "COM5", "baud": 1234},
                {"kind": "udp", "port": 80}, {"kind": "tcp", "host": "a b"}, {"kind": "ftp"}):
        with pytest.raises(LinkError):
            parse_spec(bad)
    assert spec_from_cli("auto", 921600) is None
    assert spec_from_cli("tcp:127.0.0.1:5760", 921600) == {"kind": "tcp", "host": "127.0.0.1", "port": 5760}
    assert spec_from_cli("udpin:0.0.0.0:14551", 921600) == {"kind": "udp", "port": 14551}
    assert spec_from_cli("/dev/serial0", 921600) == {"kind": "serial", "device": "/dev/serial0", "baud": 921600}


class Rig:
    """A LinkManager with pretend ports, probes and adapters."""

    def __init__(self):
        self.ports: list[usb.Port] = []
        self.probes: dict[str, ProbeResult] = {}
        self.adapter = NoLinkAdapter()
        self.is_armed = False
        self.made = []
        self.lm = LinkManager(swap=self.swap, armed=lambda: self.is_armed, adapter_now=lambda: self.adapter,
                              factory=self.factory, lister=lambda: list(self.ports), prober=self.probe,
                              listen_udp=False)

    def probe(self, device, baud):
        return self.probes.get(device, ProbeResult(problem="silent"))

    def factory(self, spec, found, port):
        a = PracticeAdapter()
        self.made.append((spec, port.board if port else ""))
        return a

    def swap(self, adapter, spec):
        self.adapter.stop()
        adapter.start()
        self.adapter = adapter


def fc(device="/dev/ttyACM0", product="MatekH743"):
    return usb.Port(device, usb.FLIGHT_CONTROLLER, "ArduPilot flight controller", board=product, vid=0x1209, pid=0x5740)


def test_auto_connect_waits_to_settle_then_connects(monkeypatch):
    r = Rig()
    r.lm.set_auto(True)
    r.probes["/dev/ttyACM0"] = ProbeResult(firmware="ardupilot")
    r.ports = [fc()]
    r.lm.tick()
    assert r.lm.status == "searching" and not r.made  # just plugged in: let it settle
    r.lm._seen["/dev/ttyACM0"].first -= 2
    r.lm.tick()
    assert r.made == [({"kind": "serial", "device": "/dev/ttyACM0", "baud": 115200}, "MatekH743")]
    r.lm.tick()
    assert r.lm.status == "on" and r.lm.summary()["label"] == "USB · /dev/ttyACM0"


def test_unplugging_drops_the_link_but_never_while_armed():
    r = Rig()
    r.probes["/dev/ttyACM0"] = ProbeResult(firmware="ardupilot")
    r.ports = [fc()]
    r.lm.connect({"kind": "serial", "device": "/dev/ttyACM0"})
    r.lm.tick()
    assert r.lm.status == "on"
    r.ports = []
    r.is_armed = True
    r.lm.tick()
    assert r.lm.status == "on"  # flying: keep trying the same link
    r.is_armed = False
    r.lm.tick()
    assert r.lm.status == "off" and r.lm.problem.code == "unplugged" and isinstance(r.adapter, NoLinkAdapter)


def test_betaflight_board_is_named_not_driven():
    r = Rig()
    info = msp.BetaflightInfo(variant="BTFL", firmware="betaflight", version="4.5.1", board_name="MATEKH743",
                              ports=[{"id": 0, "uart": "UART1", "functions": ["Receiver"], "baud": {}}])
    r.probes["COM7"] = ProbeResult(firmware="betaflight", betaflight=info)
    r.ports = [usb.Port("COM7", usb.FLIGHT_CONTROLLER, "Betaflight flight controller", vid=0x0483, pid=0x5740)]
    res = r.lm.connect({"kind": "serial", "device": "COM7"})
    s = r.lm.summary()
    assert not res["ok"] and s["status"] == "identified" and s["problem"]["code"] == "betaflight_later"
    assert s["board"]["name"] == "MATEKH743" and s["board"]["ardupilot_targets"] == ["MatekH743"]
    assert not r.made  # no adapter: Core let go of the port
    r.ports = []
    r.lm.tick()
    assert r.lm.summary()["board"] is None


def test_silent_and_busy_ports_explain_themselves():
    r = Rig()
    r.probes["COM3"] = ProbeResult(problem="busy")
    r.ports = [fc("COM3")]
    res = r.lm.connect({"kind": "serial", "device": "COM3"})
    assert res == {"ok": False, "problem": "busy"}
    assert "Another program" in r.lm.summary()["problem"]["text"]


# ---------------------------------------------------------------- through Core


def test_connect_from_the_app_and_gate_refuses_while_armed():
    core = Core(NoLinkAdapter())
    client = TestClient(create_app(core))
    with client, client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["connected"] is False and hello["firmware"] == "unknown"
        ws.send_json({"type": "link", "id": 1, "op": "connect", "args": {"kind": "practice"}})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "link")
        assert r["ok"] and r["link"]["status"] == "on"
        hello = next(m for m in iter(ws.receive_json, None) if m["type"] == "hello")
        assert hello["practice"] and hello["connected"]
        st = next(m for m in iter(ws.receive_json, None) if m["type"] == "state")
        assert st["link"]["board"]["name"] == "MatekH743" and st["link"]["board"]["practice"]

        ws.send_json({"type": "link", "id": 2, "op": "board"})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "link")
        assert r["live"]["1"]["rx_rate"] > 0

        core.adapter._s.armed = True
        ws.send_json({"type": "link", "id": 3, "op": "disconnect"})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "link")
        assert not r["ok"] and "Land" in r["error"]
        core.adapter._s.armed = False
        ws.send_json({"type": "link", "id": 4, "op": "disconnect"})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "link")
        assert r["ok"] and r["link"]["status"] == "off"


def test_forwarding_needs_teacher_when_pin_set():
    from penguin_core.gate import ClassRules, SafetyGate

    core = Core(PracticeAdapter(), SafetyGate(rules=ClassRules(teacher_pin="2468")))
    client = TestClient(create_app(core))
    with client:
        r = client.post("/api/link/forward", json={"host": "192.168.1.20", "port": 14550}).json()
        assert not r["ok"] and "teacher" in r["error"]
        r = client.post("/api/link/connect", json={"kind": "serial", "device": "COM1; rm"}).json()
        assert not r["ok"] and "serial port" in r["error"]
