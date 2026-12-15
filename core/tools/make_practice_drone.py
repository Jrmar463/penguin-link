"""Build the practice drone's settings from a real ArduCopter.

The practice drone (in Core and in the preview app) has the same settings
as a fresh ArduCopter, so the settings pages can be tried without a drone.

    # with ArduCopter SITL running on tcp:127.0.0.1:5760
    python core/tools/make_practice_drone.py core/penguin_core/data/practice_drone.json

The simulator's own SIM_* settings are left out: a real drone doesn't have them.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from pymavlink import mavutil

from penguin_core.settings import tidy

META = Path(__file__).parents[1] / "penguin_core" / "data" / "ardupilot_copter_params.json"
REAL = (mavutil.mavlink.MAV_PARAM_TYPE_REAL32, mavutil.mavlink.MAV_PARAM_TYPE_REAL64)


def read_all(url: str) -> tuple[dict, dict, str]:
    m = mavutil.mavlink_connection(url, source_system=254)
    hb = m.wait_heartbeat(timeout=20)
    m.mav.param_request_list_send(m.target_system, m.target_component)
    params, types = {}, {}
    end = time.time() + 60
    while time.time() < end:
        msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=3)
        if not msg:
            break
        params[msg.param_id] = msg.param_value
        types[msg.param_id] = msg.param_type
        if len(params) >= msg.param_count:
            break
    return params, types, str(hb.autopilot)


def build(params: dict, types: dict, meta: dict, source: str) -> dict:
    keep = sorted(k for k in params if not k.startswith("SIM_"))
    return {
        "source": source,
        "params": {k: tidy(params[k]) for k in keep},
        "integer": [k for k in keep if types[k] not in REAL],
        "info": {k: meta[k] for k in keep if k in meta},
    }


if __name__ == "__main__":
    params, types, _ = read_all(sys.argv[2] if len(sys.argv) > 2 else "tcp:127.0.0.1:5760")
    meta = json.loads(META.read_text(encoding="utf-8"))
    doc = build(params, types, meta, "ArduCopter 4.6.3 SITL, default settings")
    Path(sys.argv[1]).write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    print(f"{len(doc['params'])} settings -> {sys.argv[1]}")
