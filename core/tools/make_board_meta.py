"""Build core/penguin_core/data/ardupilot_boards.json from an ArduPilot checkout.

    python core/tools/make_board_meta.py <ardupilot>      # Copter-4.6.3

ArduPilot tells a ground station which board it runs on with one number: the
board ID in AUTOPILOT_VERSION (``board_version >> 16``, GCS_Common.cpp). The
same number is in each board's hwdef.dat (``APJ_BOARD_ID``) and in
Tools/AP_Bootloader/board_types.txt. This script reads every flight
controller's hwdef.dat (following ``include`` and ``undef`` like ArduPilot's
own chibios_hwdef.py) and keeps what Penguin Link needs to name the board and
its serial ports:

* the MCU, and the USB manufacturer string;
* SERIAL_ORDER: which chip UART is SERIAL0, SERIAL1, ...;
* each UART's TX/RX (and RTS/CTS) pins, and whether it has DMA;
* a label for each port (Telem1, GPS, RC input...) from the board's README
  or from the comment above its pins in hwdef.dat;
* the default protocol the board sets for each port.

AP_Periph boards (CAN sensors, not flight controllers) are left out.
"""
from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "penguin_core" / "data" / "ardupilot_boards.json"

# AP_SerialManager.cpp: what each SERIALn does when the board doesn't say.
STANDARD_DEFAULTS = {0: 2, 1: 2, 2: 2, 3: 5, 4: 5}
# ArduPilot's docs call SERIAL1 to SERIAL4 by these names on every board.
STANDARD_LABELS = {1: "Telem1", 2: "Telem2", 3: "GPS1", 4: "GPS2"}
UART_RE = re.compile(r"^(USART|UART|LPUART)(\d+)_(TX|RX|RTS|CTS)$")


def protocol_values(ap: Path) -> dict[str, int]:
    text = (ap / "libraries/AP_SerialManager/AP_SerialManager.h").read_text()
    return {m[1]: int(m[2]) for m in re.finditer(r"SerialProtocol_(\w+)\s*=\s*(-?\d+)", text)}


def board_types(ap: Path) -> dict[str, int]:
    ids: dict[str, int] = {}
    for line in (ap / "Tools/AP_Bootloader/board_types.txt").read_text().splitlines():
        parts = line.split("#")[0].split()
        if len(parts) >= 2 and parts[1].isdigit():
            ids[parts[0]] = int(parts[1])
    return ids


class Hwdef:
    """Just enough of chibios_hwdef.py's reading to find the serial ports."""

    def __init__(self) -> None:
        self.config: dict[str, list[str]] = {}
        self.pins: dict[str, dict] = {}  # "PA9" -> {label, extra, comment}
        self.defines: dict[str, str] = {}
        self.env: dict[str, str] = {}
        self.comment = ""

    def read(self, path: Path, depth: int = 0) -> None:
        if depth > 8:
            return
        for raw in path.read_text(errors="replace").splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                self.comment = line.lstrip("#").strip()
                continue
            body, _, tail = line.partition("#")
            try:
                a = shlex.split(body, posix=False)
            except ValueError:
                a = body.split()
            if not a:
                continue
            if a[0] == "include":
                self.read((path.parent / a[1]).resolve(), depth + 1)
                continue
            if a[0] == "undef":
                for u in a[1:]:
                    self.config.pop(u, None)
                    self.defines.pop(u, None)
                    for pin in [p for p, d in self.pins.items() if p == u or d["label"] == u or d["type"] == u]:
                        del self.pins[pin]
                continue
            if a[0] == "define" and len(a) >= 2:
                self.defines[a[1]] = " ".join(a[2:])
                continue
            if a[0] == "env" and len(a) >= 2:
                self.env[a[1]] = " ".join(a[2:])
                continue
            if re.match(r"^P[A-K]\d+$", a[0]) and len(a) >= 3:
                if any(x.startswith("ALT(") for x in a[3:]):
                    continue  # alternative pin set, not the default
                self.pins[a[0]] = {
                    "label": a[1], "type": a[2], "extra": a[3:],
                    "comment": tail.strip() or self.comment,
                }
                continue
            self.config[a[0]] = a[1:]


def readme_labels(path: Path) -> dict[int, str]:
    """README lines like "SERIAL1 -> USART1 (Telem1) (DMA)" or "| SERIAL2 | UART7 | Telem2 |"."""
    out: dict[int, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(errors="replace").splitlines():
        m = re.search(r"SERIAL(\d+)\s*(?:->|=|:|\|)\s*(.*)", line)
        if not m:
            continue
        n, rest = int(m[1]), m[2]
        rest = re.sub(r"\b(?:OTG\d|USB|U?S?ART\d+|LPUART\d+)\b", " ", rest, flags=re.I)
        bits = [b.strip(" -,|") for b in re.findall(r"\(([^)]*)\)|\|([^|]*)", rest) for b in b if b]
        if not bits:
            bits = [rest.strip(" -,|()")]
        words = [b for b in bits if b and not re.search(r"\bDMA\b|^NO ?DMA|capable", b, re.I)]
        if words and n not in out:
            out[n] = words[0][:40]
    return out


def tidy_label(text: str) -> str:
    """'USART1 (telem2)' -> 'Telem2'; 'UART4 (spare)' -> 'Spare'."""
    m = re.search(r"\(([^)]+)\)", text)
    s = m[1] if m else ""
    s = re.sub(r"\bSERIAL\d+\b,?", "", s, flags=re.I).strip(" ,")
    if not s or len(s) > 30:
        return ""
    return s[0].upper() + s[1:]


def defaults_parm(path: Path) -> dict[int, int]:
    out: dict[int, int] = {}
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            m = re.match(r"\s*SERIAL(\d+)_PROTOCOL[\s,]+(-?\d+)", line)
            if m:
                out[int(m[1])] = int(m[2])
    return out


def board(ap: Path, d: Path, types: dict[str, int], protos: dict[str, int]) -> dict | None:
    h = Hwdef()
    h.read(d / "hwdef.dat")
    if "AP_PERIPH" in h.env or any(k.startswith("HAL_PERIPH") for k in h.defines):
        return None
    raw_id = (h.config.get("APJ_BOARD_ID") or [""])[0]
    board_id = int(raw_id) if raw_id.isdigit() else types.get(raw_id)
    order = h.config.get("SERIAL_ORDER")
    if board_id is None or not order:
        return None
    uarts: dict[str, dict] = {}
    for pin, p in h.pins.items():
        m = UART_RE.match(p["label"])
        if not m:
            continue
        u = uarts.setdefault(f"{m[1]}{m[2]}", {"label": ""})
        u[m[3].lower()] = pin
        if "NODMA" in p["extra"]:
            u["nodma"] = True
        if not u["label"]:
            u["label"] = tidy_label(p["comment"])
    readme = readme_labels(d / "README.md")
    parm = defaults_parm(d / "defaults.parm")
    serial = []
    for n, dev in enumerate(order):
        if dev == "EMPTY":
            continue
        entry: dict = {"n": n, "uart": dev}
        if dev.startswith("OTG"):
            entry["usb"] = True
            entry["label"] = "USB" if dev == "OTG1" else "USB (2nd port)"
        else:
            u = uarts.get(dev, {})
            for k in ("tx", "rx", "rts", "cts"):
                if k in u:
                    entry[k] = u[k]
            if u.get("nodma"):
                entry["nodma"] = True
            if "tx" not in u and "rx" not in u:
                entry["nopins"] = True
            label = readme.get(n) or u.get("label", "") or STANDARD_LABELS.get(n, "")
            if label:
                entry["label"] = label
        proto = parm.get(n)
        if proto is None:
            name = h.defines.get(f"DEFAULT_SERIAL{n}_PROTOCOL", "").replace("SerialProtocol_", "")
            proto = protos.get(name) if name else STANDARD_DEFAULTS.get(n, -1 if n > 4 else None)
        if proto is not None:
            entry["proto"] = proto
        serial.append(entry)
    mcu = (h.config.get("MCU") or ["", ""])[1] if len(h.config.get("MCU", [])) > 1 else ""
    maker = " ".join(h.config.get("USB_STRING_MANUFACTURER", [])).strip('"')
    out = {"id": board_id, "mcu": mcu, "serial": serial}
    if maker:
        out["maker"] = maker
    if (d / "README.md").exists():
        out["readme"] = True
    return out


def main() -> None:
    ap = Path(sys.argv[1] if len(sys.argv) > 1 else "../ardupilot").resolve()
    types = board_types(ap)
    protos = protocol_values(ap)
    root = ap / "libraries/AP_HAL_ChibiOS/hwdef"
    boards: dict[str, dict] = {}
    for d in sorted(root.iterdir()):
        if not (d / "hwdef.dat").exists():
            continue
        try:
            b = board(ap, d, types, protos)
        except (OSError, IndexError, ValueError) as e:
            print(f"skipped {d.name}: {e}", file=sys.stderr)
            continue
        if b:
            boards[d.name] = b
    by_id: dict[str, list[str]] = {}
    for name, b in boards.items():
        by_id.setdefault(str(b["id"]), []).append(name)
    # Variants (-bdshot, -ODID...) share their board's ID: the shortest name first.
    for names in by_id.values():
        names.sort(key=lambda n: (len(n), n))
    version = (ap / "ArduCopter/version.h").read_text()
    m = re.search(r'#define THISFIRMWARE "([^"]+)"', version)
    doc = {
        "source": m[1] if m else "ArduPilot",
        "note": "Made by core/tools/make_board_meta.py from ArduPilot's hwdef files. Do not edit by hand.",
        "protocols": {str(v): k for k, v in sorted(protos.items(), key=lambda kv: kv[1])},
        "ids": by_id,
        "boards": boards,
    }
    OUT.write_text(json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n")
    print(f"{len(boards)} boards, {len(by_id)} board IDs -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
