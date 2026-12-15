"""The settings engine: gate, all-or-nothing writes, history, Undo, backups."""
import json

import pytest
from fastapi.testclient import TestClient

from penguin_core.adapters.base import CommandError
from penguin_core.adapters.practice import PracticeAdapter
from penguin_core.core import Core
from penguin_core.gate import ClassRules, SafetyGate
from penguin_core.server import create_app
from penguin_core.settings import SettingsEngine, f32, parse_settings_file, same, tidy


def practice(**kw):
    a = PracticeAdapter(**kw)
    a.start = lambda: setattr(a._s, "link_ok", True)  # no background thread
    a.start()
    return a


def make(pin=None, data_dir=None, adapter=None):
    a = adapter or practice()
    core = Core(a, SafetyGate(rules=ClassRules(teacher_pin=pin)), data_dir=data_dir)
    return a, core


async def op(core, opname, client=None, **args):
    return await core.settings_op(opname, args, client)


async def test_list_has_real_ardupilot_settings_with_descriptions():
    a, core = make()
    r = await op(core, "list")
    assert r["ok"] and len(r["params"]) > 1000
    assert r["info"]["FENCE_ALT_MAX"]["n"] == "Fence Maximum Altitude"
    assert r["info"]["FRAME_CLASS"]["reboot"] == 1


async def test_change_shows_in_history_and_undo_puts_it_back():
    a, core = make()
    before = a.get_params()["FENCE_ALT_MAX"]
    r = await op(core, "write", changes={"fence_alt_max": 35}, label="Safety: ceiling")
    assert r["ok"], r
    assert a.get_params()["FENCE_ALT_MAX"] == 35
    h = (await op(core, "history"))["history"]
    assert h[0]["label"] == "Safety: ceiling"
    assert h[0]["changes"] == [{"name": "FENCE_ALT_MAX", "old": before, "new": 35}]
    u = await op(core, "undo", entry=h[0]["id"])
    assert u["ok"], u
    assert same(a.get_params()["FENCE_ALT_MAX"], before)
    h = (await op(core, "history"))["history"]
    assert h[0]["label"] == "Undo: Safety: ceiling" and h[0]["undo_of"] == h[1]["id"]
    assert h[1]["undone_by"] == h[0]["id"]
    # Undo of the Undo is Redo.
    r = await op(core, "undo", entry=h[0]["id"])
    assert r["ok"] and r["entry"]["label"] == "Redo: Safety: ceiling"
    assert a.get_params()["FENCE_ALT_MAX"] == 35
    assert not (await op(core, "undo", entry=h[1]["id"]))["ok"]  # already undone


async def test_undo_warns_when_the_setting_moved_since():
    a, core = make()
    e = (await op(core, "write", changes={"FENCE_ALT_MAX": 30}))["entry"]
    await op(core, "write", changes={"FENCE_ALT_MAX": 40})
    r = await op(core, "undo", entry=e["id"])
    assert not r["ok"] and r["can_override"] and "changed again" in r["error"]
    assert a.get_params()["FENCE_ALT_MAX"] == 40
    assert (await op(core, "undo", entry=e["id"], force=True))["ok"]
    assert a.get_params()["FENCE_ALT_MAX"] == e["changes"][0]["old"]


async def test_bad_values_are_refused_with_a_reason_each():
    a, core = make()
    r = await op(core, "write", changes={"NOPE_X": 1, "STAT_BOOTCNT": 9, "FRAME_CLASS": 1.5})
    assert not r["ok"] and not r["can_override"]
    kinds = {p["name"]: p["kind"] for p in r["problems"]}
    assert kinds == {"NOPE_X": "unknown", "STAT_BOOTCNT": "readonly", "FRAME_CLASS": "whole"}
    assert (await op(core, "history"))["history"] == []


async def test_out_of_range_needs_an_ok():
    a, core = make()
    r = await op(core, "write", changes={"FENCE_ALT_MAX": 5000})
    assert not r["ok"] and r["can_override"] and "usual range" in r["error"]
    r = await op(core, "write", changes={"FENCE_ALT_MAX": 5000}, allow_out_of_range=True)
    assert r["ok"] and a.get_params()["FENCE_ALT_MAX"] == 5000


async def test_nothing_to_change_makes_no_history():
    a, core = make()
    v = a.get_params()["FENCE_ALT_MAX"]
    r = await op(core, "write", changes={"FENCE_ALT_MAX": v})
    assert r["ok"] and r["entry"] is None


class Flaky(PracticeAdapter):
    """Refuses one setting, and records the order of writes."""

    def __init__(self, bad):
        super().__init__()
        self.bad = bad
        self.order = []

    def set_param(self, name, value, timeout=3.0):
        self.order.append(name)
        if name == self.bad:
            raise CommandError("no answer from the flight controller")
        return super().set_param(name, value, timeout)


async def test_change_set_is_all_or_nothing_and_enable_goes_last():
    a = Flaky("FENCE_RADIUS")
    a.start = lambda: setattr(a._s, "link_ok", True)
    a.start()
    _, core = make(adapter=a)
    before = a.get_params()
    r = await op(core, "write", changes={"FENCE_ENABLE": 0, "FENCE_ALT_MAX": 30, "FENCE_RADIUS": 50})
    assert not r["ok"] and "Nothing was changed" in r["error"]
    assert a.get_params()["FENCE_ALT_MAX"] == before["FENCE_ALT_MAX"]
    assert a.order[-1] == "FENCE_ALT_MAX"  # rolled back
    assert "FENCE_ENABLE" not in a.order  # never reached: it goes last
    assert (await op(core, "history"))["history"] == []


async def test_gate_teacher_pin_and_motors_off():
    a, core = make(pin="1234")
    assert (await op(core, "list"))["ok"]  # reading is fine
    r = await op(core, "write", changes={"FENCE_ALT_MAX": 30})
    assert not r["ok"] and "teacher" in r["error"]
    core.unlocked = True
    a._s.armed = True
    r = await op(core, "write", changes={"FENCE_ALT_MAX": 30})
    assert not r["ok"] and "landing" in r["error"]
    a._s.armed = False
    assert (await op(core, "write", changes={"FENCE_ALT_MAX": 30}))["ok"]


async def test_old_http_param_route_goes_through_history():
    a, core = make()
    assert await core.set_param("FENCE_ALT_MAX", 30.0) == 30
    assert (await op(core, "history"))["history"][0]["changes"][0]["name"] == "FENCE_ALT_MAX"


async def test_backups_saved_per_drone_on_disk(tmp_path):
    a, core = make(data_dir=tmp_path)
    b = (await op(core, "backup", name="Before the lesson"))["backup"]
    assert b["name"] == "Before the lesson" and b["count"] > 1000
    assert (tmp_path / "drones" / "practice" / "backups" / f"{b['id']}.json").exists()
    await op(core, "write", changes={"FENCE_ALT_MAX": 30})
    # A new Core (app restarted) finds the same history and backups.
    a2, core2 = make(data_dir=tmp_path)
    assert (await op(core2, "backups"))["backups"][0]["id"] == b["id"]
    assert (await op(core2, "history"))["history"][0]["changes"][0]["new"] == 30
    assert (await op(core2, "rename_backup", id=b["id"], name="Class 5B"))["backup"]["name"] == "Class 5B"
    f = (await op(core2, "get_backup", id=b["id"]))["file"]
    assert f["format"] == "penguin-link-backup" and f["drone"]["key"] == "practice"
    assert (await op(core2, "delete_backup", id=b["id"]))["ok"]
    assert (await op(core2, "backups"))["backups"] == []
    assert not (await op(core2, "get_backup", id="../../x"))["ok"]


async def test_restore_a_backup_in_one_undoable_step():
    a, core = make()
    b = (await op(core, "backup", name="good"))["backup"]
    await op(core, "write", changes={"FENCE_ALT_MAX": 30})
    await op(core, "write", changes={"FENCE_RADIUS": 80})
    c = await op(core, "compare", against="backup", id=b["id"])
    assert {r["name"] for r in c["rows"] if r["pick"]} == {"FENCE_ALT_MAX", "FENCE_RADIUS"}
    picked = {r["name"]: r["want"] for r in c["rows"] if r["pick"]}
    r = await op(core, "apply", changes=picked, label="Restore: good", kind="restore")
    assert r["ok"] and r["entry"]["kind"] == "restore" and len(r["entry"]["changes"]) == 2
    assert (await op(core, "compare", against="backup", id=b["id"]))["rows"] == []
    # It made a safety backup first, and the whole restore undoes in one go.
    assert (await op(core, "backups"))["backups"][0]["name"] == "Before: Restore: good"
    assert (await op(core, "undo", entry=r["entry"]["id"]))["ok"]
    assert a.get_params()["FENCE_RADIUS"] == 80


async def test_compare_with_penguin_baseline():
    a, core = make(adapter=practice(radio=False))
    c = await op(core, "compare", against="baseline")
    assert c["source"]["mode"] == "no_controller"
    rows = {r["name"]: r for r in c["rows"]}
    assert rows["FS_GCS_ENABLE"]["want"] == 5 and rows["FS_GCS_TIMEOUT"]["want"] == 2
    r = await op(core, "apply", changes={k: v["want"] for k, v in rows.items()}, label="Penguin baseline", kind="baseline")
    assert r["ok"], r
    assert (await op(core, "compare", against="baseline"))["rows"] == []


def test_reads_qgc_mission_planner_and_penguin_files():
    qgc = "# Onboard parameters for Vehicle 1\n#\n# Vehicle-Id Component-Id Name Value Type\n1\t1\tFENCE_ALT_MAX\t3.5\t9\n1\t1\tFRAME_CLASS\t1\t2\n"
    p, m = parse_settings_file(qgc)
    assert p == {"FENCE_ALT_MAX": 3.5, "FRAME_CLASS": 1} and m["kind"] == "qgc"
    mp = "#NOTE: 15/12/2026\nFENCE_ALT_MAX,3.5\nFRAME_CLASS 1  # quad\n"
    assert parse_settings_file(mp)[0] == {"FENCE_ALT_MAX": 3.5, "FRAME_CLASS": 1}
    ours = json.dumps({"format": "penguin-link-backup", "version": 1, "params": {"FENCE_ALT_MAX": 3.5}})
    assert parse_settings_file(ours)[0] == {"FENCE_ALT_MAX": 3.5}
    for bad in ("", "FENCE_ALT_MAX,abc", '{"format": "other"}'):
        with pytest.raises(Exception):
            parse_settings_file(bad)


async def test_file_from_another_drone_skips_counters_and_calibration():
    a, core = make()
    text = "STAT_BOOTCNT,99\nINS_ACCOFFS_X,0.2\nFENCE_ALT_MAX,30\nNOT_HERE,1\n"
    c = await op(core, "compare", against="file", text=text)
    rows = {r["name"]: r for r in c["rows"]}
    assert rows["FENCE_ALT_MAX"]["pick"]
    assert not rows["STAT_BOOTCNT"]["pick"] and rows["STAT_BOOTCNT"]["status"] == "skip"
    assert not rows["INS_ACCOFFS_X"]["pick"] and rows["INS_ACCOFFS_X"]["status"] == "calibration"
    assert rows["NOT_HERE"]["status"] == "missing"


async def test_changes_from_other_apps_are_noticed_and_undoable():
    a, core = make()
    await op(core, "refresh")
    old = a.get_params()["FENCE_ALT_MAX"]
    a._params["FENCE_ALT_MAX"] = 70.0  # QGroundControl changed it
    r = await op(core, "refresh")
    e = r["outside"]
    assert e["kind"] == "outside" and e["changes"] == [{"name": "FENCE_ALT_MAX", "old": old, "new": 70}]
    assert (await op(core, "undo", entry=e["id"]))["ok"]
    assert same(a.get_params()["FENCE_ALT_MAX"], old)


async def test_restart_needed_until_the_drone_restarts():
    a, core = make()
    await op(core, "refresh")
    r = await op(core, "write", changes={"FRAME_CLASS": 2})
    assert r["entry"]["reboot"] == ["FRAME_CLASS"]
    assert core.state()["settings"]["reboot_needed"] == ["FRAME_CLASS"]
    assert (await op(core, "reboot"))["ok"]
    assert not a.snapshot().link_ok  # restarting
    a._down_until = 0
    await op(core, "refresh")
    assert core.state()["settings"]["reboot_needed"] == []
    # Undoing back to the start-up value means no restart is needed after all.
    e = (await op(core, "write", changes={"FRAME_CLASS": 1}))["entry"]
    assert core.state()["settings"]["reboot_needed"] == ["FRAME_CLASS"]
    await op(core, "undo", entry=e["id"])
    assert core.state()["settings"]["reboot_needed"] == []


def test_ws_settings_message():
    a = practice()
    core = Core(a, SafetyGate())
    with TestClient(create_app(core, manage_lifecycle=False)) as client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "settings", "id": 5, "op": "write", "args": {"changes": {"FENCE_ALT_MAX": 30}}})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "settings")
        assert r["id"] == 5 and r["ok"] and r["entry"]["who"] == "student"
        ws.send_json({"type": "settings", "id": 6, "op": "nope"})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "settings")
        assert not r["ok"]
        h = client.get("/api/settings/history").json()
        assert h["history"][0]["changes"][0]["new"] == 30


def test_engine_waits_to_know_the_drone():
    class Unknown(PracticeAdapter):
        def identity(self):
            return None

    e = SettingsEngine(Unknown())
    with pytest.raises(Exception, match="getting to know"):
        e.history()


def test_tidy_keeps_exact_values():
    assert tidy(0.30000001192092896) == 0.3
    assert tidy(4.0) == 4 and isinstance(tidy(4.0), int)
    assert tidy(2753035) == 2753035  # a device ID must survive backup and restore
    assert f32(tidy(0.123456789)) == f32(0.123456789)
