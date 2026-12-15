"""Just enough MSP (MultiWii Serial Protocol) to recognise a Betaflight board.

Penguin Link's Betaflight adapter comes in segment X2. Until then Core uses
MSP only to answer "what is plugged in?": firmware, version, board, and its
serial ports. Read-only: nothing here changes the board.

Message layouts are from Betaflight Configurator (js/msp/MSPHelper.ts,
MSPCodes.ts, composables/ports/portNames.ts).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

MSP_API_VERSION = 1
MSP_FC_VARIANT = 2
MSP_FC_VERSION = 3
MSP_BOARD_INFO = 4
MSP_CF_SERIAL_CONFIG = 54
MSP_UID = 160
MSP2_COMMON_SERIAL_CONFIG = 0x1009

VARIANTS = {"BTFL": "betaflight", "INAV": "inav", "CLFL": "cleanflight", "EMUF": "emuflight", "QUIK": "quicksilver"}

# serialPortIdentifier_e -> name (portNames.ts)
PORT_NAMES = {i: f"UART{i + 1}" for i in range(10)}
PORT_NAMES.update({20: "USB", 30: "SOFTSERIAL1", 31: "SOFTSERIAL2", 40: "LPUART1"})
PORT_NAMES.update({50 + i: f"UART{i}" for i in range(16)})

# serialPortFunction_e bits (MSPHelper SERIAL_PORT_FUNCTIONS), plain words
FUNCTIONS = {
    0: "Configurator (MSP)", 1: "GPS", 2: "FrSky telemetry", 3: "HoTT telemetry", 4: "LTM telemetry",
    5: "SmartPort telemetry", 6: "Receiver", 7: "Blackbox", 9: "MAVLink telemetry", 10: "ESC sensor",
    11: "SmartAudio (video)", 12: "IBUS telemetry", 13: "Tramp (video)", 14: "RunCam", 15: "Lidar",
    16: "FrSky OSD", 17: "VTX (MSP)", 18: "Gimbal", 19: "OSD custom text",
}
BAUDS = ["auto", "9600", "19200", "38400", "57600", "115200", "230400", "250000", "400000", "460800",
         "500000", "921600", "1000000", "1500000", "2000000", "2470000"]


def crc8_dvb_s2(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0xD5) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def request(cmd: int, payload: bytes = b"") -> bytes:
    """MSP v1 for codes below 255, MSP v2 above."""
    if cmd < 255:
        body = bytes([len(payload), cmd]) + payload
        ck = 0
        for b in body:
            ck ^= b
        return b"$M<" + body + bytes([ck])
    body = struct.pack("<BHH", 0, cmd, len(payload)) + payload
    return b"$X<" + body + bytes([crc8_dvb_s2(body)])


class Parser:
    """Feed bytes in; get (cmd, ok, payload) replies out. Skips anything that
    isn't an MSP reply (MAVLink, text) and frames with a bad checksum."""

    def __init__(self) -> None:
        self.buf = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, bool, bytes]]:
        self.buf += data
        out = []
        while True:
            i = self.buf.find(b"$")
            if i < 0:
                self.buf.clear()
                return out
            del self.buf[:i]
            if len(self.buf) < 3:
                return out
            kind, direction = self.buf[1:2], self.buf[2:3]
            if kind not in (b"M", b"X") or direction not in (b">", b"!"):
                del self.buf[:1]
                continue
            if kind == b"M":
                if len(self.buf) < 6:
                    return out
                size, cmd = self.buf[3], self.buf[4]
                end = 5 + size
                if len(self.buf) < end + 1:
                    return out
                ck = 0
                for b in self.buf[3:end]:
                    ck ^= b
                good = ck == self.buf[end]
                payload = bytes(self.buf[5:end])
                del self.buf[: end + 1]
            else:
                if len(self.buf) < 8:
                    return out
                _flag, cmd, size = struct.unpack_from("<BHH", self.buf, 3)
                end = 8 + size
                if len(self.buf) < end + 1:
                    return out
                good = crc8_dvb_s2(bytes(self.buf[3:end])) == self.buf[end]
                payload = bytes(self.buf[8:end])
                del self.buf[: end + 1]
            if good:
                out.append((cmd, direction == b">", payload))


@dataclass
class BetaflightInfo:
    variant: str = ""  # BTFL, INAV
    firmware: str = ""  # betaflight, inav
    api: str = ""
    version: str = ""
    board_id: str = ""  # 4 letters, e.g. "SB7H"
    target: str = ""  # e.g. "STM32H743"
    board_name: str = ""  # e.g. "SPEEDYBEEF7V3"
    manufacturer: str = ""  # e.g. "SPBE"
    uid: str = ""
    ports: list[dict] = field(default_factory=list)


class _Reader:
    def __init__(self, data: bytes):
        self.d, self.i = data, 0

    def u8(self) -> int:
        v = self.d[self.i]
        self.i += 1
        return v

    def u16(self) -> int:
        v = struct.unpack_from("<H", self.d, self.i)[0]
        self.i += 2
        return v

    def u32(self) -> int:
        v = struct.unpack_from("<I", self.d, self.i)[0]
        self.i += 4
        return v

    def text(self) -> str:
        n = self.u8()
        s = self.d[self.i : self.i + n].decode("ascii", "replace")
        self.i += n
        return s

    def left(self) -> int:
        return len(self.d) - self.i


def _functions(mask: int) -> list[str]:
    return [FUNCTIONS.get(bit, f"function {bit}") for bit in range(32) if mask >> bit & 1]


def apply(info: BetaflightInfo, cmd: int, payload: bytes) -> None:
    """Read one MSP reply into ``info``. Short or odd payloads are skipped."""
    r = _Reader(payload)
    try:
        if cmd == MSP_API_VERSION:
            r.u8()
            info.api = f"{r.u8()}.{r.u8()}"
        elif cmd == MSP_FC_VARIANT:
            info.variant = payload[:4].decode("ascii", "replace")
            info.firmware = VARIANTS.get(info.variant, info.variant.lower())
        elif cmd == MSP_FC_VERSION:
            major = r.u8()
            info.version = f"{major}.{r.u8()}.{r.u8()}" if major < 10 else (r.u16(), r.text())[1]
        elif cmd == MSP_BOARD_INFO:
            info.board_id = payload[:4].decode("ascii", "replace")
            r.i = 4
            r.u16()  # hardware revision
            r.u8()  # board type (OSD etc.)
            if r.left():
                r.u8()  # target capabilities
                info.target = r.text()
            if r.left():
                info.board_name = r.text()
                info.manufacturer = r.text()
        elif cmd == MSP_UID:
            info.uid = payload[:12].hex()
        elif cmd == MSP2_COMMON_SERIAL_CONFIG:
            count = r.u8()
            size = (len(payload) - 1) // count if count else 0
            info.ports = []
            for k in range(count):
                r.i = 1 + k * size
                ident, mask = r.u8(), r.u32()
                info.ports.append(_port(ident, mask, [r.u8() for _ in range(4)]))
        elif cmd == MSP_CF_SERIAL_CONFIG and not info.ports:
            for k in range(len(payload) // 7):
                r.i = k * 7
                ident, mask = r.u8(), r.u16()
                info.ports.append(_port(ident, mask, [r.u8() for _ in range(4)]))
    except (IndexError, struct.error):
        pass


def _port(ident: int, mask: int, bauds: list[int]) -> dict:
    return {
        "id": ident,
        "uart": PORT_NAMES.get(ident, f"port {ident}"),
        "functions": _functions(mask),
        "baud": {k: BAUDS[b] if b < len(BAUDS) else "?" for k, b in zip(("msp", "gps", "telemetry", "blackbox"), bauds)},
    }


PROBE = [MSP_API_VERSION, MSP_FC_VARIANT, MSP_FC_VERSION, MSP_BOARD_INFO, MSP_UID, MSP2_COMMON_SERIAL_CONFIG, MSP_CF_SERIAL_CONFIG]
