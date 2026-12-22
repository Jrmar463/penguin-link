"""Build Core's ArduPilot setting descriptions from ArduPilot's own metadata.

ArduPilot documents every setting in its source code (@DisplayName, @Range,
@RebootRequired, ...). Its param_parse.py collects them into apm.pdef.json.
This script keeps the parts Penguin Link uses, in a smaller file:

    cd <ardupilot>/Tools/autotest/param_metadata
    python param_parse.py --vehicle ArduCopter --format json
    python core/tools/make_param_meta.py <that folder>/apm.pdef.json \
        core/penguin_core/data/ardupilot_copter_params.json

Rebuild it when Penguin Link moves to a new ArduPilot version.
"""
from __future__ import annotations

import json
import re
import sys


# ArduPilot opens its serial ports once, at start-up (AP_SerialManager::init), so
# a new speed needs a restart too. Its notes forget to say so.
NEEDS_REBOOT = re.compile(r"^SERIAL\d+_BAUD$")


def trim(pdef: dict) -> dict:
    out: dict[str, dict] = {}
    for group in pdef.values():
        if not isinstance(group, dict):
            continue
        for name, p in group.items():
            if not isinstance(p, dict):
                continue
            m: dict = {"n": p.get("DisplayName", name)}
            if p.get("Description"):
                m["d"] = " ".join(p["Description"].split())
            if p.get("Units"):
                m["u"] = p["Units"]
            r = p.get("Range")
            if r:
                try:
                    m["r"] = [float(r["low"]), float(r["high"])]
                except (KeyError, ValueError):
                    pass
            if p.get("Increment"):
                try:
                    m["i"] = float(p["Increment"])
                except ValueError:
                    pass
            if p.get("Values"):
                m["v"] = p["Values"]
            if p.get("Bitmask"):
                m["b"] = p["Bitmask"]
            for key, short in (
                ("RebootRequired", "reboot"),
                ("ReadOnly", "readonly"),
                ("Calibration", "calibration"),
                ("Volatile", "volatile"),
            ):
                if str(p.get(key, "")).lower() in ("true", "1"):
                    m[short] = 1
            if p.get("User") == "Advanced":
                m["advanced"] = 1
            if NEEDS_REBOOT.match(name):
                m["reboot"] = 1
            out[name] = m
    return dict(sorted(out.items()))


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        meta = trim(json.load(f))
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(meta, f, separators=(",", ":"), ensure_ascii=False)
    print(f"{len(meta)} settings -> {dst}")
