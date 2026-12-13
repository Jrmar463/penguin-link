"""Run Penguin Core.

    python -m penguin_core --connect udpin:0.0.0.0:14551        # on the Pi
    python -m penguin_core --connect tcp:127.0.0.1:5760          # ArduPilot SITL
    python -m penguin_core --connect COM5 --baud 115200          # USB on Windows
"""
from __future__ import annotations

import argparse
import logging

import uvicorn

from .adapters.ardupilot import ArduPilotAdapter
from .core import Core, Origin
from .gate import ClassRules, SafetyGate
from .server import create_app


def main() -> None:
    p = argparse.ArgumentParser(prog="penguin_core")
    p.add_argument("--connect", required=True, help="pymavlink connection string")
    p.add_argument("--baud", type=int, default=921600)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument(
        "--origin",
        default=None,
        help="fixed EKF origin lat,lon,alt_m for GPS-free drones (the Penguin)."
        " Leave out when the drone has GPS.",
    )
    p.add_argument("--pin", default=None, help="teacher PIN (unlocks arming and settings)")
    p.add_argument(
        "--no-controller",
        choices=["allow", "forbid"],
        default="allow",
        help="allow flying without a radio (with stricter limits) or forbid it",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO)
    origin = None
    if a.origin:
        lat, lon, alt = (float(x) for x in a.origin.split(","))
        origin = Origin(lat, lon, alt)
    rules = ClassRules(teacher_pin=a.pin, allow_no_controller=a.no_controller == "allow")
    core = Core(
        ArduPilotAdapter(a.connect, a.baud), gate=SafetyGate(rules=rules), origin=origin
    )
    uvicorn.run(create_app(core), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
