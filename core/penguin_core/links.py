"""Connect: one flow for USB, Wi-Fi (UDP), TCP and the practice drone.

Designed from the source tools:
  * QGroundControl (LinkManager, SerialAutoConnect): auto-connect watches the
    port list every second, gives a new port a moment to settle, skips
    bootloaders and second interfaces, and also listens for drones on UDP
    14550. Manual links: serial port + baud, UDP port, TCP host + port.
  * Betaflight Configurator (port picker, serial_backend): auto-connect to a
    newly plugged flight controller, ask the board who it is (MSP) before
    showing anything.
  * Mission Planner (connect button, AUTO baud): open the port, wait for a
    heartbeat, then read the board's identity.
Penguin Link adds: the link can only change on the ground with the motors
off (never mid-flight), every failure has a plain reason the app turns into
a help card, and a Betaflight or PX4 board is named even before its adapter
exists.

Everything here blocks; Core calls it from worker threads.
"""
from __future__ import annotations

import logging
import re
import socket
import threading
import time
from dataclasses import dataclass, field

from . import boards, usb
from .adapters.base import FirmwareAdapter
from .probe import ProbeResult, probe

log = logging.getLogger(__name__)

SETTLE = 1.0  # s a new port waits before auto-connect opens it (QGC)
RETRY_AFTER = 10.0  # s before auto-connect tries a port that said nothing again
NO_HEARTBEAT = 6.0  # s after opening a network link with no drone = tell the user
UDP_PORT = 14550  # where drones and routers send MAVLink by default (QGC)
SERIAL_RE = re.compile(r"^(COM\d{1,3}|/dev/(tty|cu)[\w.\-]+)$", re.I)
HOST_RE = re.compile(r"^[A-Za-z0-9.\-:]{1,253}$")
BAUDS = (9600, 19200, 38400, 57600, 115200, 230400, 460800, 500000, 921600, 1500000, 2000000)


class LinkError(Exception):
    """A connect request that can't work (bad address, not now)."""


@dataclass
class Problem:
    code: str
    text: str
    device: str = ""

    def to_dict(self) -> dict:
        return {"code": self.code, "text": self.text, "device": self.device}


def problem_text(code: str, device: str = "", **k) -> Problem:
    texts = {
        "busy": f"Another program is using {device}.",
        "permission": f"This computer won't let Penguin Link open {device}.",
        "gone": f"{device} isn't there any more.",
        "open_failed": f"{device} wouldn't open.",
        "silent": f"{device} opened, but no flight controller answered.",
        "no_heartbeat": f"No drone is talking at {device} yet.",
        "px4_later": "This is a PX4 drone. Penguin Link connects to PX4 drones in a later update.",
        "betaflight_later": f"This flight controller runs {k.get('firmware', 'Betaflight')}. Penguin Link names it now; flying and settings for it come in a later update.",
        "unplugged": f"{device} was unplugged.",
        "udp_busy": f"Another program is already listening for drones on UDP port {k.get('port', UDP_PORT)}.",
        "start_failed": f"Couldn't start the link to {device}.",
    }
    return Problem(code, texts.get(code, code), device)


def parse_spec(raw: dict) -> dict:
    """Check a connect request from the app. Returns a clean spec."""
    kind = str(raw.get("kind", ""))
    if kind == "practice":
        return {"kind": "practice", "radio": bool(raw.get("radio", True))}
    if kind == "serial":
        device = str(raw.get("device", "")).strip()
        if not SERIAL_RE.match(device):
            raise LinkError(f"'{device}' is not a serial port name like COM3")
        baud = int(raw.get("baud") or 115200)
        if baud not in BAUDS:
            raise LinkError(f"{baud} is not a speed a flight controller uses")
        return {"kind": "serial", "device": device, "baud": baud}
    if kind == "udp":
        port = int(raw.get("port") or UDP_PORT)
        if not 1024 <= port <= 65535:
            raise LinkError("Pick a UDP port between 1024 and 65535")
        return {"kind": "udp", "port": port}
    if kind == "tcp":
        host = str(raw.get("host", "")).strip()
        port = int(raw.get("port") or 5760)
        if not HOST_RE.match(host) or not 1 <= port <= 65535:
            raise LinkError("That address doesn't look right. Try 192.168.4.1 and port 5760")
        return {"kind": "tcp", "host": host, "port": port}
    raise LinkError("Connect to a USB port, Wi-Fi (UDP), TCP or the practice drone")


def spec_from_cli(connect: str, baud: int) -> dict | None:
    """--connect values: auto, none, practice, tcp:host:port, udpin:...:port, or a serial port."""
    c = connect.strip()
    if c in ("auto", "none", ""):
        return None
    if c == "practice":
        return {"kind": "practice", "radio": True}
    m = re.match(r"^tcp:([^:]+):(\d+)$", c)
    if m:
        return {"kind": "tcp", "host": m[1], "port": int(m[2])}
    m = re.match(r"^udp(?:in)?:[^:]*:(\d+)$", c)
    if m:
        return {"kind": "udp", "port": int(m[1])}
    device, _, b = c.partition(",")
    return {"kind": "serial", "device": device, "baud": int(b) if b else baud}


def label(spec: dict | None) -> str:
    if not spec:
        return ""
    k = spec["kind"]
    if k == "practice":
        return "Practice drone"
    if k == "serial":
        return f"USB · {spec['device']}"
    if k == "udp":
        return f"Wi-Fi · UDP {spec['port']}"
    return f"TCP · {spec['host']}:{spec['port']}"


def mavlink_url(spec: dict) -> str:
    if spec["kind"] == "serial":
        return spec["device"]
    if spec["kind"] == "udp":
        return f"udpin:0.0.0.0:{spec['port']}"
    return f"tcp:{spec['host']}:{spec['port']}"


def default_factory(spec: dict, found: ProbeResult | None, port: usb.Port | None) -> FirmwareAdapter:
    if spec["kind"] == "practice":
        from .adapters.practice import PracticeAdapter

        return PracticeAdapter(radio=spec.get("radio", True), drift=0.02)
    from .adapters.ardupilot import ArduPilotAdapter

    return ArduPilotAdapter(mavlink_url(spec), spec.get("baud", 115200), usb_product=port.board if port else "")


@dataclass
class _Seen:
    first: float
    tried: float = 0.0
    result: str = ""  # what the last probe found


@dataclass
class LinkManager:
    """Owns which drone Core talks to. ``swap(adapter)`` is Core's: it stops
    the old adapter and starts the new one. ``armed()`` says if the drone in
    the air (or ready to be) right now."""

    swap: object
    armed: object
    adapter_now: object
    factory: object = default_factory
    lister: object = usb.list_ports
    prober: object = probe
    auto: bool = False
    listen_udp: bool = True
    status: str = "off"  # off, searching, opening, on, identified
    spec: dict | None = None
    problem: Problem | None = None
    found: dict | None = None  # a board we named but can't drive yet (Betaflight, PX4)
    ports: list[usb.Port] = field(default_factory=list)
    forward_to: tuple[str, int] | None = None
    rev: int = 0  # goes up when the drone or its board changes (apps re-read hello)
    _seen: dict[str, _Seen] = field(default_factory=dict)
    _port: usb.Port | None = None
    _opened: float = 0.0
    _lock: threading.RLock = field(default_factory=threading.RLock)
    _udp: socket.socket | None = None
    _udp_failed: bool = False

    # ------------------------------------------------------------ requests
    def connect(self, spec: dict) -> dict:
        """Connect to one drone (the app's Connect button). Blocks for the probe."""
        with self._lock:
            self.auto = False
            self._close_udp()
            return self._connect(spec)

    def disconnect(self) -> None:
        with self._lock:
            self.auto = False
            self._close_udp()
            self._drop("off")

    def set_auto(self, on: bool) -> None:
        with self._lock:
            self.auto = on
            if not on:
                self._close_udp()
            elif self.status in ("off", "identified") and self.spec is None:
                self.status = "searching"
                self._seen.clear()

    def set_forward(self, target: tuple[str, int] | None) -> None:
        self.forward_to = target
        try:
            self.adapter_now().set_forward(target)
        except Exception:
            pass

    def scan(self) -> list[usb.Port]:
        try:
            self.ports = self.lister()
        except Exception:
            log.exception("port scan failed")
            self.ports = []
        return self.ports

    # ------------------------------------------------------------ the loop
    def tick(self) -> None:
        """Once a second: notice unplugged boards, and auto-connect."""
        with self._lock:
            ports = self.scan()
            now = time.monotonic()
            present = {p.device for p in ports}
            for dev in list(self._seen):
                if dev not in present:
                    del self._seen[dev]  # unplugged: next time it's new again
            if self.found and self.found.get("device") and self.found["device"] not in present:
                self.found = None
                if self.status == "identified":
                    self.status = "searching" if self.auto else "off"
                    self.problem = None
                    self.rev += 1
            if self.status in ("on", "opening") and self.spec and self.spec["kind"] == "serial":
                if self.spec["device"] not in present and not self.armed():
                    dev = self.spec["device"]
                    self._drop("searching" if self.auto else "off")
                    self.problem = problem_text("unplugged", dev)
                    return
            if self.status == "opening" and self.spec and self.spec["kind"] in ("udp", "tcp"):
                if now - self._opened > NO_HEARTBEAT and not self.problem:
                    self.problem = problem_text("no_heartbeat", label(self.spec))
            if self.status == "opening" and self.adapter_now().snapshot().link_ok:
                self._on_link()
            elif self.status == "on" and self.problem and self.problem.code == "no_heartbeat":
                self.problem = None
            if self.auto and self.status in ("off", "searching", "identified") and not self.armed():
                if self.status == "off":
                    self.status = "searching"
                self._auto_step(ports, now)

    def _auto_step(self, ports: list[usb.Port], now: float) -> None:
        for p in ports:
            if not usb.is_auto_candidate(p):
                continue
            seen = self._seen.setdefault(p.device, _Seen(first=now))
            if now - seen.first < SETTLE:
                continue
            if seen.result in ("betaflight", "px4", "inav"):
                continue  # named already; it stays named until unplugged
            if seen.tried and now - seen.tried < RETRY_AFTER:
                continue
            seen.tried = now
            baud = 57600 if p.kind == usb.RADIO else 115200
            r = self._connect({"kind": "serial", "device": p.device, "baud": baud}, port=p)
            seen.result = r.get("firmware") or r.get("problem", "")
            if self.status in ("on", "opening"):
                return
        if self.listen_udp and self.status != "identified":
            self._udp_step()

    def _udp_step(self) -> None:
        """Listen for a drone on UDP 14550 without holding a link open."""
        if self._udp is None and not self._udp_failed:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.bind(("0.0.0.0", UDP_PORT))
                s.setblocking(False)
                self._udp = s
            except OSError:
                self._udp_failed = True  # another ground station has it: fine
                return
        if self._udp is None:
            return
        try:
            data = self._udp.recv(512)
        except OSError:
            return
        if data[:1] in (b"\xfe", b"\xfd"):
            self._close_udp()
            self._connect({"kind": "udp", "port": UDP_PORT})

    def _close_udp(self) -> None:
        if self._udp is not None:
            self._udp.close()
            self._udp = None
        self._udp_failed = False

    # ------------------------------------------------------------ inside
    def _connect(self, raw: dict, port: usb.Port | None = None) -> dict:
        spec = parse_spec(raw)
        if spec["kind"] == "serial" and port is None:
            port = next((p for p in self.scan() if p.device == spec["device"]), None)
        found = None
        if spec["kind"] == "serial":
            self.status = "opening"
            self.problem = None
            # The adapter holding the port now must let go before we probe it.
            if self.spec and self.spec.get("device") == spec["device"]:
                self._drop("opening")
            found = self.prober(spec["device"], spec["baud"])
            if found.problem:
                self.problem = problem_text(found.problem, spec["device"])
                self.status = "searching" if self.auto else "off"
                return {"ok": False, "problem": found.problem}
            if found.firmware in ("betaflight", "inav", "px4"):
                return self._identified(spec, found, port)
        try:
            adapter = self.factory(spec, found, port)
            self.swap(adapter, spec)
        except Exception as e:
            log.exception("link start failed")
            from .probe import open_problem

            code = open_problem(e) if isinstance(e, OSError) else "start_failed"
            self.problem = problem_text(code, spec.get("device") or label(spec))
            self.status = "searching" if self.auto else "off"
            return {"ok": False, "problem": code}
        self.spec, self._port, self.found = spec, port, None
        self.status, self._opened = "opening", time.monotonic()
        if self.forward_to:
            self.set_forward(self.forward_to)
        self.rev += 1
        if spec["kind"] == "practice":
            self._on_link()
        return {"ok": True, "firmware": found.firmware if found else None}

    def _identified(self, spec: dict, found: ProbeResult, port: usb.Port | None) -> dict:
        """A board we can name but not drive yet. Core lets go of the port,
        so Betaflight Configurator or QGC can still open it."""
        if found.betaflight is not None:
            board = boards.betaflight_board(found.betaflight)
            self.problem = problem_text("betaflight_later", spec["device"],
                                        firmware=f"{board['firmware'].title()} {board.get('firmware_version', '')}".strip())
        else:
            board = {"name": port.board if port and port.board else "PX4 flight controller", "firmware": "px4",
                     "source": "usb", "ports": [], "known": False, "variants": [], "mcu": "", "maker": ""}
            self.problem = problem_text("px4_later", spec["device"])
        self.found = {"device": spec["device"], "board": board, "label": label(spec)}
        self.status = "identified"
        self.rev += 1
        return {"ok": False, "firmware": found.firmware, "problem": self.problem.code, "board": board}

    def _on_link(self) -> None:
        a = self.adapter_now()
        if getattr(a, "autopilot", None) == 12:  # MAV_AUTOPILOT_PX4
            spec = self.spec
            self._drop("searching" if self.auto else "off")
            self.found = {"device": spec.get("device", ""), "label": label(spec),
                          "board": {"name": "PX4 flight controller", "firmware": "px4", "source": "mavlink",
                                    "ports": [], "known": False, "variants": [], "mcu": "", "maker": ""}}
            self.problem = problem_text("px4_later", label(spec))
            self.status = "identified"
            return
        self.status, self.problem = "on", None
        self.rev += 1

    def _drop(self, status: str) -> None:
        from .adapters.nolink import NoLinkAdapter

        if self.spec is not None:
            self.swap(NoLinkAdapter(), None)
            self.rev += 1
        self.spec, self._port, self.status, self.problem = None, None, status, None

    # ------------------------------------------------------------ for the app
    def summary(self) -> dict:
        a = self.adapter_now()
        board = None
        if self.status in ("on", "opening"):
            try:
                board = a.board()
            except Exception:
                log.debug("board() failed", exc_info=True)
        elif self.found:
            board = self.found["board"]
        hints = [p.to_dict() for p in self.ports if p.kind in (usb.DFU, usb.BOOTLOADER) or p.driver_problem]
        return {
            "status": self.status,
            "auto": self.auto,
            "spec": self.spec,
            "label": label(self.spec) if self.spec else (self.found or {}).get("label", ""),
            "board": board,
            "problem": self.problem.to_dict() if self.problem else None,
            "hints": hints[:4],
            "forward": a.forward_stats() if self.forward_to else None,
            "forward_to": list(self.forward_to) if self.forward_to else None,
            "rev": self.rev,
        }
