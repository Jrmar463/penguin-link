"""The settings engine: every change to the drone's settings goes through here.

Pages, Blockly and student Python never write a setting themselves. They ask
Core, Core asks the safety gate (``SafetyGate.check_settings``), and then this
engine writes the change, checks the flight controller stored it, and records
it in the drone's history so it can be undone.

Designed from the source tools:
  * Mission Planner (ConfigRawParams, ParamFile, ParamCompare): changes are
    reviewed as "old -> new" before writing, ``*_ENABLE`` settings are written
    last, read-only and out-of-range values are caught, a restart warning is
    shown for settings that need one, loading a file shows a compare list with
    tick boxes, and counters/calibration values are skipped when loading.
  * QGroundControl (ParameterManager): the parameter file format (tab
    separated, with vehicle and component IDs) for save and load.
  * Betaflight Configurator (Backups tab): named backups per drone, restore
    with a list of what failed.
Penguin Link adds: every change is recorded and can be undone (including
Undo itself, which is Redo), a change set is all or nothing, an automatic
backup before every restore, and changes made by other tools are noticed.

All methods block (they talk to the flight controller). Core runs them in a
worker thread.
"""
from __future__ import annotations

import json
import logging
import math
import re
import struct
import threading
import time
from pathlib import Path

from .adapters.base import CommandError, FirmwareAdapter

log = logging.getLogger(__name__)

FORMAT = "penguin-link-backup"
HISTORY_MAX = 500

# Counters and ground readings that change by themselves. Mission Planner
# skips these when loading a file (ParamFile.loadParamFile), and so do we.
NEVER_RESTORE = {
    "SYSID_SW_MREV", "WP_TOTAL", "CMD_TOTAL", "FENCE_TOTAL", "SYS_NUM_RESETS",
    "ARSPD_OFFSET", "GND_ABS_PRESS", "GND_TEMP", "BARO1_GND_PRESS",
    "BARO2_GND_PRESS", "BARO3_GND_PRESS", "BARO_GND_TEMP", "CMD_INDEX",
    "LOG_LASTFILE", "FORMAT_VERSION",
}
NEVER_RESTORE_PREFIX = ("STAT_",)  # flight statistics


class SettingsError(Exception):
    """A change was refused or failed. ``problems`` lists each setting's issue;
    ``can_override`` means every problem is a warning the teacher may accept."""

    def __init__(self, text: str, problems: list[dict] | None = None, can_override: bool = False):
        super().__init__(text)
        self.problems = problems or []
        self.can_override = can_override


def f32(v: float) -> float:
    """The value as the flight controller stores it (32-bit float)."""
    try:
        return struct.unpack("f", struct.pack("f", v))[0]
    except (OverflowError, struct.error):
        return v


def same(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return math.isclose(f32(a), f32(b), rel_tol=1e-6, abs_tol=1e-6)


def tidy(v: float) -> float | int:
    """A clean number for people that is still exactly what the flight
    controller stores: 0.30000001 -> 0.3, 4.0 -> 4, 2753035 stays 2753035
    (device IDs must survive a backup and restore)."""
    v = float(f32(v))
    if not math.isfinite(v):
        return v
    if v.is_integer():
        return int(v)
    for digits in range(6, 10):  # shortest text that gives the same 32-bit value
        r = float(f"{v:.{digits}g}")
        if f32(r) == v:
            return r
    return v


def skipped_on_restore(name: str, info: dict) -> str:
    """Why a setting is never restored from a file, or ''."""
    if name in NEVER_RESTORE or name.startswith(NEVER_RESTORE_PREFIX):
        return "The drone keeps count of this by itself"
    if info.get("readonly"):
        return "Read-only: the drone sets this itself"
    if info.get("volatile"):
        return "The drone changes this by itself"
    return ""


# ---------------------------------------------------------------- files
def parse_settings_file(text: str) -> tuple[dict[str, float], dict]:
    """Read a settings file: a Penguin Link backup (JSON), a QGroundControl
    .params file (tab separated) or a Mission Planner / MAVProxy .param file
    (NAME,VALUE or NAME VALUE). Returns (settings, details about the file)."""
    text = text.lstrip("﻿")
    if text.lstrip().startswith("{"):
        try:
            doc = json.loads(text)
        except ValueError as e:
            raise SettingsError("This file isn't a Penguin Link backup (it can't be read)") from e
        if doc.get("format") != FORMAT or not isinstance(doc.get("params"), dict):
            raise SettingsError("This file isn't a Penguin Link backup")
        try:
            params = {str(k).upper(): float(v) for k, v in doc["params"].items()}
        except (TypeError, ValueError) as e:
            raise SettingsError("This backup has a setting that isn't a number") from e
        meta = {k: doc.get(k) for k in ("name", "created", "drone", "firmware", "firmware_version")}
        meta["kind"] = "penguin-link"
        return params, meta
    params: dict[str, float] = {}
    kind = "param"
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tabs = raw.strip().split("\t")
        if len(tabs) == 5 and tabs[0].strip().isdigit() and tabs[1].strip().isdigit():
            name, value = tabs[2].strip(), tabs[3].strip()  # QGroundControl
            kind = "qgc"
        else:
            parts = [p for p in re.split(r"[ ,\t]+", line) if p]
            if len(parts) < 2:
                continue
            name, value = parts[0], parts[1]
        if not re.fullmatch(r"[A-Za-z0-9_]{1,16}", name):
            raise SettingsError(f"Line {n}: '{name}' isn't a setting name")
        try:
            v = float(value)
        except ValueError as e:
            raise SettingsError(f"Line {n}: {name} isn't set to a number ({value})") from e
        if not math.isfinite(v):
            raise SettingsError(f"Line {n}: {name} isn't set to a number ({value})")
        params[name.upper()] = v
    if not params:
        raise SettingsError("No settings found in this file")
    return params, {"kind": kind}


# ---------------------------------------------------------------- storage
class Store:
    """Where one drone's history and backups live. ``root`` None keeps them in
    memory only (the practice drone, tests)."""

    def __init__(self, root: Path | None):
        self.root = root
        self._mem: dict[str, object] = {}
        if root:
            (root / "backups").mkdir(parents=True, exist_ok=True)

    def load(self, name: str, default):
        if not self.root:
            return json.loads(json.dumps(self._mem.get(name, default)))
        p = self.root / name
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except ValueError:
            log.warning("settings: %s is damaged; starting it again", p)
            p.rename(p.with_suffix(p.suffix + ".damaged"))
            return default

    def save(self, name: str, data) -> None:
        if not self.root:
            self._mem[name] = json.loads(json.dumps(data))
            return
        p = self.root / name
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        tmp.replace(p)  # a crash mid-write never leaves half a file

    def delete(self, name: str) -> None:
        if not self.root:
            self._mem.pop(name, None)
        else:
            (self.root / name).unlink(missing_ok=True)

    def names(self, prefix: str) -> list[str]:
        if not self.root:
            return sorted(k for k in self._mem if k.startswith(prefix))
        folder = self.root / prefix.rstrip("/")
        return sorted(f"{prefix}{p.name}" for p in folder.glob("*.json"))


# ---------------------------------------------------------------- engine
class SettingsEngine:
    def __init__(self, adapter: FirmwareAdapter, data_dir: str | Path | None = None):
        self.adapter = adapter
        self.data_dir = Path(data_dir) if data_dir else None
        self._lock = threading.RLock()
        self._drone: dict | None = None
        self._store: Store | None = None
        self._history: list[dict] = []
        self._next_id = 1
        self._seen: dict[str, float] = {}
        self.loaded = False
        self.rev = 0  # goes up on every change to history or backups
        # Settings that need a restart: name -> the value it had at start-up.
        # Undoing back to that value means no restart is needed after all.
        self._restart: dict[str, float] = {}
        self._boot_count: float | None = None

    # ------------------------------------------------------------ drone
    @property
    def drone(self) -> dict | None:
        return self._drone

    def _ensure_drone(self) -> None:
        """Open the history of the connected drone (each drone has its own)."""
        ident = self.adapter.identity()
        if not ident:
            raise SettingsError("Still getting to know this drone. Try again in a moment.")
        if self._drone and self._drone["key"] == ident["key"]:
            return
        key = re.sub(r"[^A-Za-z0-9_.-]", "_", ident["key"])
        root = self.data_dir / "drones" / key if self.data_dir else None
        self._drone = dict(ident)
        self._store = Store(root)
        hist = self._store.load("history.json", {"next_id": 1, "entries": []})
        self._history = hist.get("entries", [])
        self._next_id = hist.get("next_id", 1)
        self._seen = self._store.load("last_seen.json", {})
        self.loaded = False
        self._restart = {}
        self.rev += 1

    def _save_history(self) -> None:
        self._history = self._history[-HISTORY_MAX:]
        self._store.save("history.json", {"next_id": self._next_id, "entries": self._history})
        self.rev += 1

    def _remember(self, params: dict[str, float]) -> None:
        self._seen = {k: tidy(v) for k, v in params.items()}
        self._store.save("last_seen.json", self._seen)

    # ------------------------------------------------------------ reading
    @property
    def reboot_needed(self) -> list[str]:
        current = self.adapter.get_params()
        return sorted(n for n, boot in self._restart.items() if not same(current.get(n), boot))

    def info(self) -> dict[str, dict]:
        return self.adapter.param_info()

    def params(self) -> dict[str, float]:
        return {k: tidy(v) for k, v in self.adapter.get_params().items()}

    def summary(self) -> dict:
        have, total = self.adapter.param_progress()
        return {
            "loaded": self.loaded,
            "count": have,
            "total": total,
            "rev": self.rev,
            "reboot_needed": self.reboot_needed,
            "drone": self._drone,
        }

    def refresh(self) -> dict:
        """Read every setting from the flight controller. Settings that differ
        from what Penguin Link last saw were changed by another tool (or by
        the drone itself), so they go into the history and can be undone."""
        with self._lock:
            self._ensure_drone()
            try:
                params = self.adapter.fetch_params()
            except CommandError as e:
                raise SettingsError(f"Couldn't read the settings: {e}") from e
            params = {k: tidy(v) for k, v in params.items()}
            info = self.info()
            boots = params.get("STAT_BOOTCNT")
            if boots is not None and self._boot_count is not None and boots != self._boot_count:
                self._restart.clear()  # it restarted, so they took effect
            self._boot_count = boots
            entry = self._note_outside(params)
            self._remember(params)
            self.loaded = True
            self.rev += 1
            return {"count": len(params), "outside": entry}

    def _note_outside(self, params: dict[str, float]) -> dict | None:
        """Record settings that changed since Penguin Link last looked: another
        app (QGroundControl, Mission Planner), the radio, or the drone itself."""
        if not self._seen:
            return None
        info = self.info()
        outside = []
        for name, new in sorted(params.items()):
            old = self._seen.get(name)
            if old is None or same(old, new) or skipped_on_restore(name, info.get(name, {})):
                continue
            outside.append({"name": name, "old": old, "new": tidy(new)})
        if not outside:
            return None
        return self._record("outside", "Changed outside Penguin Link", "another app or the drone", outside)

    def drone_rebooted(self) -> None:
        """Core calls this when the link comes back after a drop."""
        with self._lock:
            self.loaded = False

    # ------------------------------------------------------------ checks
    def plan(self, changes: dict, allow_out_of_range: bool = False) -> list[dict]:
        """Check a change set. Returns [{name, old, new}] for settings that
        actually change, or raises SettingsError listing every problem."""
        current = self.adapter.get_params()
        if not current:
            raise SettingsError("The drone's settings are still loading. Try again in a moment.")
        info = self.info()
        problems: list[dict] = []
        plan: list[dict] = []
        hard = False
        for raw_name, raw_value in changes.items():
            name = str(raw_name).upper()
            meta = info.get(name, {})
            label = meta.get("n") or name
            if name not in current:
                problems.append({"name": name, "kind": "unknown", "text": f"This drone has no setting called {name}"})
                hard = True
                continue
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                value = math.nan
            if not math.isfinite(value):
                problems.append({"name": name, "kind": "number", "text": f"{label} must be a number"})
                hard = True
                continue
            old = current[name]
            if same(old, value):
                continue
            if meta.get("readonly"):
                problems.append({"name": name, "kind": "readonly", "text": f"{label} is read-only: the drone sets it itself"})
                hard = True
                continue
            if self.adapter.param_is_integer(name) and not float(value).is_integer():
                problems.append({"name": name, "kind": "whole", "text": f"{label} needs a whole number"})
                hard = True
                continue
            warn = out_of_range(value, meta)
            if warn and not allow_out_of_range:
                problems.append({"name": name, "kind": "range", "text": f"{label}: {warn}"})
            plan.append({"name": name, "old": tidy(old), "new": tidy(value)})
        if problems:
            n = len(problems)
            text = problems[0]["text"] if n == 1 else f"{n} settings need a look before saving"
            raise SettingsError(text, problems, can_override=not hard)
        return plan

    # ------------------------------------------------------------ writing
    def write(
        self,
        changes: dict,
        label: str = "",
        who: str = "",
        kind: str = "change",
        allow_out_of_range: bool = False,
        undo_of: int | None = None,
    ) -> dict | None:
        """Write a change set, all or nothing, and record it. Returns the
        history entry, or None if nothing needed to change."""
        with self._lock:
            self._ensure_drone()
            plan = self.plan(changes, allow_out_of_range)
            if not plan:
                return None
            if self._note_outside(self.adapter.get_params()):
                self._remember(self.adapter.get_params())
            # Mission Planner writes *_ENABLE settings last, so a feature's
            # details are in place before it is switched on or off.
            plan.sort(key=lambda c: c["name"].endswith("_ENABLE"))
            done: list[dict] = []
            for c in plan:
                try:
                    stored = self.adapter.set_param(c["name"], c["new"])
                except CommandError as e:
                    stuck = self._roll_back(done)
                    label_ = self.info().get(c["name"], {}).get("n") or c["name"]
                    text = f"Couldn't change {label_}: {e}."
                    text += (
                        f" Also couldn't put back {', '.join(stuck)}. Check them."
                        if stuck
                        else " Nothing was changed."
                    )
                    raise SettingsError(text, [{"name": c["name"], "kind": "failed", "text": str(e)}]) from e
                done.append({**c, "new": tidy(stored)})
            if not label:
                label = (
                    f"Changed {done[0]['name']}" if len(done) == 1 else f"Changed {len(done)} settings"
                )
            entry = self._record(kind, label, who, done, undo_of=undo_of)
            self._after_write()
            return entry

    def _roll_back(self, done: list[dict]) -> list[str]:
        stuck = []
        for c in reversed(done):
            try:
                self.adapter.set_param(c["name"], c["old"])
            except CommandError:
                stuck.append(c["name"])
        return stuck

    def _after_write(self) -> None:
        params = self.adapter.get_params()
        self._remember(params)
        # Turning a feature on can add settings (Mission Planner refreshes
        # the whole list when the count changes). Re-read on the next poll.
        have, total = self.adapter.param_progress()
        if total and total != have:
            self.loaded = False

    def _record(self, kind, label, who, changes, undo_of=None) -> dict:
        info = self.info()
        reboot = sorted(c["name"] for c in changes if info.get(c["name"], {}).get("reboot"))
        for c in changes:
            if c["name"] in reboot:
                self._restart.setdefault(c["name"], c["old"])
        entry = {
            "id": self._next_id,
            "t": round(time.time(), 3),
            "kind": kind,
            "label": label,
            "who": who,
            "changes": changes,
            "reboot": reboot,
            "undo_of": undo_of,
            "undone_by": None,
        }
        self._next_id += 1
        self._history.append(entry)
        self._save_history()
        return entry

    # ------------------------------------------------------------ undo
    def history(self) -> list[dict]:
        with self._lock:
            self._ensure_drone()
            return list(reversed(self._history))

    def undo(self, entry_id: int, who: str = "", force: bool = False) -> dict | None:
        """Put back the settings one history entry changed, as a new entry
        (so Undo can itself be undone: that's Redo)."""
        with self._lock:
            self._ensure_drone()
            entry = next((e for e in self._history if e["id"] == entry_id), None)
            if entry is None:
                raise SettingsError("That change isn't in this drone's history any more")
            if entry["undone_by"] is not None:
                raise SettingsError("That change was already undone")
            current = self.adapter.get_params()
            info = self.info()
            missing = [c["name"] for c in entry["changes"] if c["name"] not in current]
            moved = [
                c for c in entry["changes"]
                if c["name"] in current and not same(current[c["name"]], c["new"])
            ]
            if moved and not force:
                problems = [
                    {
                        "name": c["name"],
                        "kind": "moved",
                        "text": f"{info.get(c['name'], {}).get('n') or c['name']} was changed again since "
                        f"(it is {tidy(current[c['name']])} now). Undo puts it back to {c['old']}.",
                    }
                    for c in moved
                ]
                text = problems[0]["text"] if len(problems) == 1 else (
                    f"{len(moved)} of these settings were changed again since"
                )
                raise SettingsError(text, problems, can_override=True)
            changes = {c["name"]: c["old"] for c in entry["changes"] if c["name"] not in missing}
            if entry["kind"] == "undo":
                original = entry["label"].removeprefix("Undo: ")
                label = f"Redo: {original}"
            else:
                label = f"Undo: {entry['label']}"
            new = self.write(changes, label, who, kind="undo", allow_out_of_range=True, undo_of=entry_id)
            entry["undone_by"] = new["id"] if new else 0
            self._save_history()
            return new

    # ------------------------------------------------------------ backups
    def make_backup(self, name: str = "", who: str = "", auto: bool = False) -> dict:
        with self._lock:
            self._ensure_drone()
            params = self.params()
            if not params:
                raise SettingsError("No settings read yet, so there is nothing to back up")
            snap = self.adapter.snapshot()
            now = time.time()
            bid = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f"-{int(now * 1000) % 1000:03d}"
            doc = {
                "format": FORMAT,
                "version": 1,
                "id": bid,
                "name": name.strip() or time.strftime("Backup %d %b %Y, %H:%M", time.localtime(now)),
                "created": round(now, 3),
                "auto": auto,
                "who": who,
                "drone": self._drone,
                "firmware": snap.firmware,
                "firmware_version": snap.firmware_version,
                "params": params,
            }
            self._store.save(f"backups/{bid}.json", doc)
            self.rev += 1
            return self._backup_row(doc)

    @staticmethod
    def _backup_row(doc: dict) -> dict:
        return {k: doc.get(k) for k in ("id", "name", "created", "auto", "who", "firmware", "firmware_version")} | {
            "count": len(doc.get("params", {}))
        }

    def backups(self) -> list[dict]:
        with self._lock:
            self._ensure_drone()
            rows = [self._store.load(n, None) for n in self._store.names("backups/")]
            return sorted((self._backup_row(d) for d in rows if d), key=lambda r: -r["created"])

    def backup(self, bid: str) -> dict:
        with self._lock:
            self._ensure_drone()
            if not re.fullmatch(r"[0-9-]+", str(bid)):
                raise SettingsError("No such backup")
            doc = self._store.load(f"backups/{bid}.json", None)
            if not doc:
                raise SettingsError("That backup isn't here any more")
            return doc

    def rename_backup(self, bid: str, name: str) -> dict:
        with self._lock:
            doc = self.backup(bid)
            if not name.strip():
                raise SettingsError("Give the backup a name")
            doc["name"] = name.strip()[:80]
            self._store.save(f"backups/{bid}.json", doc)
            self.rev += 1
            return self._backup_row(doc)

    def delete_backup(self, bid: str) -> None:
        with self._lock:
            self.backup(bid)
            self._store.delete(f"backups/{bid}.json")
            self.rev += 1

    # ------------------------------------------------------------ compare
    def compare(self, wanted: dict[str, float], source_key: str | None = None, check_range: bool = True) -> dict:
        """What would change if these settings were loaded. Mission Planner's
        ParamCompare: one row per difference, each with a tick box."""
        with self._lock:
            self._ensure_drone()
            current = self.params()
            info = self.info()
            other_drone = source_key is not None and source_key != self._drone["key"]
            rows, same_count = [], 0
            for name, want in sorted(wanted.items()):
                meta = info.get(name, {})
                row = {"name": name, "now": current.get(name), "want": tidy(want), "pick": True, "why": ""}
                if name not in current:
                    row.update(pick=False, status="missing", why="This drone doesn't have this setting")
                elif same(current[name], want):
                    same_count += 1
                    continue
                elif why := skipped_on_restore(name, meta):
                    row.update(pick=False, status="skip", why=why)
                elif meta.get("calibration") and other_drone:
                    row.update(
                        pick=False,
                        status="calibration",
                        why="Calibration from a different drone. Usually leave this as it is.",
                    )
                else:
                    row["status"] = "change"
                    warn = out_of_range(want, meta) if check_range else ""
                    if warn:
                        row["why"] = warn
                rows.append(row)
            return {"rows": rows, "same": same_count, "other_drone": other_drone}

    def apply(self, changes: dict, label: str, who: str, kind: str, allow_out_of_range: bool = False) -> dict | None:
        """Write a restore or baseline: a backup first, then one change set,
        so the whole thing can be undone in one step."""
        with self._lock:
            self._ensure_drone()
            if not changes:
                return None
            self.plan(changes, allow_out_of_range)  # refuse before making the backup
            self.make_backup(f"Before: {label}", who, auto=True)
            return self.write(changes, label, who, kind=kind, allow_out_of_range=allow_out_of_range)


def out_of_range(value: float, meta: dict) -> str:
    """'' if the value is one the firmware documents, else a short warning."""
    r = meta.get("r")
    if r and not (r[0] - 1e-6 <= value <= r[1] + 1e-6):
        return f"{tidy(value)} is outside the usual range, {tidy(r[0])} to {tidy(r[1])}"
    values = meta.get("v")
    if values and not meta.get("b") and not r:
        if not any(_num(k) is not None and same(_num(k), value) for k in values):
            return f"{tidy(value)} isn't one of the listed choices"
    bits = meta.get("b")
    if bits and float(value).is_integer() and value >= 0:
        known = sum(1 << int(b) for b in bits if str(b).isdigit())
        if int(value) & ~known:
            return f"{tidy(value)} turns on options this setting doesn't have"
    return ""


def _num(s: str) -> float | None:
    try:
        return float(s)
    except ValueError:
        return None
