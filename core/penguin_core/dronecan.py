"""List the DroneCAN devices on a flight controller's CAN bus.

Designed from Mission Planner's DroneCAN page (ConfigDroneCAN.cs): the flight
controller copies CAN frames to the ground station (MAV_CMD_CAN_FORWARD), every
device says it is alive once a second (NodeStatus), and answers when asked for
its name and version (GetNodeInfo). Penguin Core only looks: it never changes
a CAN device's settings or firmware.

This file is just the DroneCAN part (frames in, device list out), with no
MAVLink, so it can be tested on its own.
"""
from __future__ import annotations

import struct
import time

NODE_STATUS = 341  # message uavcan.protocol.NodeStatus
GET_NODE_INFO = 1  # service uavcan.protocol.GetNodeInfo
GET_NODE_INFO_SIGNATURE = 0xEE468A8121C46A9E
OUR_NODE = 127  # the usual number for a ground-station tool (Mission Planner uses it too)
EXTENDED = 1 << 31  # AP_HAL::CANFrame::FlagEFF: a 29-bit frame ID
ASK_AGAIN = 0.7  # s before asking a device for its name again

HEALTH = {0: "ok", 1: "warning", 2: "error", 3: "critical"}
MODE = {0: "working", 1: "starting", 2: "maintenance", 3: "updating", 7: "offline"}


def crc16(data: bytes, crc: int = 0xFFFF) -> int:
    """CRC-16-CCITT, as DroneCAN uses for messages longer than one frame."""
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


class NodeWatcher:
    """Feed it CAN frames; read ``devices()``."""

    def __init__(self) -> None:
        self._nodes: dict[int, dict] = {}
        self._parts: dict[int, dict] = {}  # answers still arriving, by node
        self._asked: dict[int, float] = {}
        self._transfer = 0

    def frame(self, can_id: int, data: bytes) -> None:
        if not can_id & EXTENDED or not data:
            return
        src = can_id & 0x7F
        if not src:
            return  # a device that has no number yet
        body, tail = data[:-1], data[-1]
        if can_id & 0x80:  # a service: is it an answer to our question?
            answer = not can_id & 0x8000
            if (can_id >> 16) & 0xFF == GET_NODE_INFO and answer and (can_id >> 8) & 0x7F == OUR_NODE:
                self._answer(src, body, tail)
        elif (can_id >> 8) & 0xFFFF == NODE_STATUS and len(body) >= 7:
            self._status(src, body)

    def _status(self, node: int, body: bytes) -> None:
        uptime, flags = struct.unpack_from("<IB", body)
        n = self._nodes.setdefault(node, {"id": node, "name": "", "software": "", "hardware": "", "uid": ""})
        n["uptime"] = uptime
        n["health"] = HEALTH[flags >> 6]
        n["mode"] = MODE.get((flags >> 3) & 7, "unknown")

    def _answer(self, node: int, body: bytes, tail: int) -> None:
        start, end, toggle, transfer = tail & 0x80, tail & 0x40, bool(tail & 0x20), tail & 0x1F
        if start:
            self._parts[node] = {"transfer": transfer, "toggle": False, "data": b""}
        p = self._parts.get(node)
        if not p or p["transfer"] != transfer or p["toggle"] != toggle:
            self._parts.pop(node, None)  # a frame went missing: we'll ask again
            return
        p["data"] += body
        p["toggle"] = not p["toggle"]
        if not end:
            return
        data = self._parts.pop(node)["data"]
        if start:
            return  # one frame can't hold a whole answer
        crc, payload = data[0] | data[1] << 8, data[2:]
        if crc16(payload, crc16(struct.pack("<Q", GET_NODE_INFO_SIGNATURE))) == crc:
            self._info(node, payload)

    def _info(self, node: int, p: bytes) -> None:
        # NodeStatus (7), SoftwareVersion (15), HardwareVersion (2 + 16 + certificate), name
        if len(p) < 41:
            return
        self._status(node, p[:7])
        n = self._nodes[node]
        n["software"] = f"{p[7]}.{p[8]}"
        n["hardware"] = f"{p[22]}.{p[23]}"
        n["uid"] = p[24:40].hex()
        n["name"] = p[41 + p[40]:].decode("ascii", "replace").rstrip("\0")

    def requests(self, now: float | None = None) -> list[tuple[int, bytes]]:
        """Frames to send now: ask each device we can't name yet who it is."""
        now = time.monotonic() if now is None else now
        out = []
        for node, n in self._nodes.items():
            if n["name"] or now - self._asked.get(node, -ASK_AGAIN) < ASK_AGAIN:
                continue
            self._asked[node] = now
            self._transfer = (self._transfer + 1) & 0x1F
            can_id = 30 << 24 | GET_NODE_INFO << 16 | 0x8000 | node << 8 | 0x80 | OUR_NODE
            out.append((can_id | EXTENDED, bytes([0xC0 | self._transfer])))
        return out

    def devices(self) -> list[dict]:
        return [self._nodes[k] for k in sorted(self._nodes)]
