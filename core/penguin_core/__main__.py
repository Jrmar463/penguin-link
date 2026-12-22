"""Run Penguin Core.

    python -m penguin_core                                       # find a drone by itself (USB, UDP 14550)
    python -m penguin_core --connect none                        # wait for the app to pick one
    python -m penguin_core --connect udpin:0.0.0.0:14551        # on the Pi
    python -m penguin_core --connect tcp:127.0.0.1:5760          # ArduPilot SITL
    python -m penguin_core --connect COM5 --baud 115200          # USB on Windows
    python -m penguin_core --connect practice                    # built-in practice drone
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

import uvicorn

from .adapters.nolink import NoLinkAdapter
from .core import Core, Origin
from .links import spec_from_cli
from .gate import ClassRules, SafetyGate
from .server import create_app


def main() -> None:
    p = argparse.ArgumentParser(prog="penguin_core")
    p.add_argument(
        "--connect",
        default="auto",
        help="auto (find a drone by itself), none (wait for the app), 'practice' for the"
        " built-in practice drone, a serial port (COM5, /dev/ttyACM0), tcp:host:port or udpin:0.0.0.0:port",
    )
    p.add_argument(
        "--practice-radio",
        choices=["yes", "no"],
        default="yes",
        help="practice drone: act as if a radio controller is set up (yes) or not (no)",
    )
    p.add_argument("--ui", default=None, help="folder of the built app to serve (web mode)")
    p.add_argument("--baud", type=int, default=921600)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument(
        "--origin",
        default=None,
        help="fixed EKF origin lat,lon,alt_m for GPS-free drones (the Penguin)."
        " Leave out when the drone has GPS.",
    )
    p.add_argument("--pin", default=None, help="teacher PIN (unlocks arming and settings). Without it, a teacher can set one in the app.")
    p.add_argument(
        "--no-controller",
        choices=["allow", "forbid"],
        default="allow",
        help="allow flying without a radio (with stricter limits) or forbid it",
    )
    p.add_argument(
        "--data",
        default=str(Path.home() / ".penguin-link"),
        help="folder for each drone's settings history and backups",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO)
    origin = None
    if a.origin:
        lat, lon, alt = (float(x) for x in a.origin.split(","))
        origin = Origin(lat, lon, alt)
    rules = ClassRules(
        teacher_pin=a.pin, pin_fixed=a.pin is not None, allow_no_controller=a.no_controller == "allow"
    )
    spec = spec_from_cli(a.connect, a.baud)
    if spec and spec["kind"] == "practice":
        spec["radio"] = a.practice_radio == "yes"
        origin = None
    core = Core(NoLinkAdapter(), gate=SafetyGate(rules=rules), origin=origin, data_dir=a.data)
    # A link named on the command line opens when Core starts; otherwise
    # Core looks for a drone by itself (auto) or waits for the app (none).
    core.first_link = spec
    core.link.auto = spec is None and a.connect == "auto"
    uvicorn.run(create_app(core, ui_dir=a.ui), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
