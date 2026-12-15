"""Name the board and its serial ports, for any firmware.

ArduPilot: the board ID from AUTOPILOT_VERSION (``board_version >> 16``) is
looked up in data/ardupilot_boards.json (core/tools/make_board_meta.py, read
from ArduPilot's hwdef files). That gives the board's name and, for every
SERIALn, which chip UART it is, its pins and its usual job.

Betaflight: MSP_BOARD_INFO names the board, and the serial config lists its
UARTs. Core also suggests the ArduPilot firmware made for the same board, by
name (the Penguin arrives with Betaflight and gets ArduPilot).

Everything here is plain data for the app. The app never sees MAVLink or MSP.
"""
from __future__ import annotations

import functools
import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

DATA = Path(__file__).parent / "data" / "ardupilot_boards.json"

# SERIALn_PROTOCOL values in plain words (the full list is in the JSON).
FRIENDLY = {
    -1: "Nothing", 1: "MAVLink (ground station or Pi)", 2: "MAVLink (ground station or Pi)", 5: "GPS",
    9: "Rangefinder", 10: "FrSky telemetry", 18: "Flow sensor", 22: "CAN over serial",
    23: "Radio receiver", 29: "Receiver (CRSF / ELRS)", 32: "MSP", 33: "DJI FPV", 37: "SmartAudio (video)",
    16: "ESC telemetry", 26: "RunCam", 28: "Scripting", 42: "MSP DisplayPort (video)", 44: "Tramp (video)",
}


@functools.cache
def _table() -> dict:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("no ArduPilot board list at %s", DATA)
        return {"ids": {}, "boards": {}, "protocols": {}}


def protocol_name(value: int | None) -> str:
    if value is None:
        return ""
    if value in FRIENDLY:
        return FRIENDLY[value]
    raw = _table().get("protocols", {}).get(str(value), f"protocol {value}")
    return raw.replace("_", " ")


def _ports(serial: list[dict]) -> list[dict]:
    out = []
    for s in serial:
        out.append({
            "n": s["n"],
            "name": f"SERIAL{s['n']}",
            "uart": s["uart"],
            "label": s.get("label", ""),
            "usb": bool(s.get("usb")),
            "tx": s.get("tx", ""),
            "rx": s.get("rx", ""),
            "flow": bool(s.get("rts") and s.get("cts")),
            "dma": not s.get("nodma") and not s.get("usb"),
            "default": protocol_name(s.get("proto")),
            "rx_only": bool(s.get("rx") and not s.get("tx")),
            "tx_only": bool(s.get("tx") and not s.get("rx")),
        })
    return out


def ardupilot_board(board_id: int | None, usb_product: str = "") -> dict | None:
    """The board for an ArduPilot board ID. Several boards can share an ID
    (variants like "-bdshot"); the USB product string (the hwdef name) picks
    the exact one when we have it."""
    t = _table()
    names = t["ids"].get(str(board_id), []) if board_id else []
    product = re.sub(r"-BL$", "", usb_product or "")
    if product in t["boards"] and (not names or product in names):
        name = product
    elif names:
        name = names[0]
    else:
        return None
    b = t["boards"][name]
    return {
        "name": name,
        "firmware": "ardupilot",
        "source": "board_id" if names else "usb",
        "board_id": b["id"],
        "variants": [n for n in t["ids"].get(str(b["id"]), []) if n != name],
        "mcu": b.get("mcu", "").replace("xx", ""),
        "maker": b.get("maker", ""),
        "known": True,
        "ports": _ports(b["serial"]),
        "data_from": t.get("source", ""),
    }


def unknown_ardupilot(board_id: int | None, usb_product: str = "") -> dict:
    """An ArduPilot board that isn't in our list (newer than our copy, or a
    custom build). We still know it's ArduPilot; S1 reads its ports live."""
    name = re.sub(r"-BL$", "", usb_product) if usb_product else (f"ArduPilot board {board_id}" if board_id else "ArduPilot board")
    return {"name": name, "firmware": "ardupilot", "source": "board_id", "board_id": board_id or None,
            "variants": [], "mcu": "", "maker": "", "known": False, "ports": []}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def ardupilot_targets_for(name: str) -> list[str]:
    """ArduPilot boards made for the same hardware as a Betaflight board name,
    best first: same name, then names that start the same way."""
    if not name:
        return []
    want = _norm(name)
    boards = _table()["boards"]
    exact = [n for n in boards if _norm(n) == want]
    if exact:
        return exact
    near = [n for n in boards if _norm(n).startswith(want) or (len(_norm(n)) >= 6 and want.startswith(_norm(n)))]
    return sorted(near, key=lambda n: (abs(len(_norm(n)) - len(want)), n))[:3]


def betaflight_board(info) -> dict:
    """The board for a Betaflight (or INAV) flight controller, from MSP."""
    name = info.board_name or info.board_id or "Betaflight board"
    ports = []
    for p in info.ports:
        ports.append({
            "n": p["id"], "name": p["uart"], "uart": p["uart"], "label": ", ".join(p["functions"]),
            "usb": p["uart"] == "USB", "tx": "", "rx": "", "flow": False, "dma": True,
            "default": "", "functions": p["functions"], "baud": p["baud"],
        })
    targets = ardupilot_targets_for(info.board_name or "")
    return {
        "name": name,
        "firmware": info.firmware or "betaflight",
        "firmware_version": info.version,
        "source": "msp",
        "board_id": info.board_id,
        "variants": [],
        "mcu": info.target,
        "maker": info.manufacturer,
        "known": bool(info.board_name),
        "ports": ports,
        "ardupilot_targets": targets,
        "uid": info.uid,
    }


def practice_board() -> dict:
    """The practice drone pretends to be a Matek H743, so the Ports page has
    real ports to show."""
    b = ardupilot_board(1013, "MatekH743") or unknown_ardupilot(None)
    return {**b, "source": "practice", "practice": True}


def parse_uarts(text: str) -> dict[int, dict]:
    """ArduPilot's @SYS/uarts.txt (Util::uart_info): live bytes per port.

        UARTV1
        SERIAL0 OTG1  TX =    1234 RX =     456 TXBD=   123 RXBD=    45 FlowCtrl=0
        SERIAL1 UART7 TX*=       0 RX*=       0 TXBD=     0 RXBD=     0 FE=0 OE=0 NE=0 FlowCtrl=0

    SITL leaves out the UART and adds where each port goes:
        SERIAL0 TX=    1234 RX=     456 TXBD=   123 RXBD=    45 connected     (tcp:0)
    """
    out: dict[int, dict] = {}
    for line in text.splitlines():
        m = re.match(r"SERIAL(\d+)\s+(?:([A-Z]+\d+)\s+)?TX.?=\s*(\d+)\s+RX.?=\s*(\d+)\s+TXBD=\s*(\d+)\s+RXBD=\s*(\d+)", line)
        if not m:
            continue
        sim = re.search(r"(not connected|connected)\s+\(([^)]*)\)", line)
        errs = {k.lower(): int(v) for k, v in re.findall(r"\b(FE|OE|NE)=(\d+)", line)}
        flow = re.search(r"FlowCtrl=(\d+)", line)
        out[int(m[1])] = {
            "uart": m[2] or "", "tx_bytes": int(m[3]), "rx_bytes": int(m[4]),
            # bytes per second x10 in ArduPilot's own units
            "tx_rate": int(m[5]) / 10, "rx_rate": int(m[6]) / 10,
            "errors": sum(errs.values()), "flow": bool(flow and flow[1] != "0"),
        }
        if sim:
            out[int(m[1])]["sim"] = {"connected": sim[1] == "connected", "path": sim[2]}
    return out


def ports_from_live(live: dict[int, dict]) -> list[dict]:
    """The simulator has no hwdef: its ports are whatever it reports."""
    out = []
    for n in sorted(live):
        sim = live[n].get("sim") or {}
        out.append({"n": n, "name": f"SERIAL{n}", "uart": live[n].get("uart") or "simulated",
                    "label": sim.get("path", ""), "usb": False, "tx": "", "rx": "", "flow": False,
                    "dma": True, "default": "", "rx_only": False, "tx_only": False})
    return out
