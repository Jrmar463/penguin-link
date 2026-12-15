"""End-to-end: the settings engine on ArduCopter SITL (F1's "done when")."""
import asyncio
import time

import pytest

from penguin_core.settings import same

from test_sitl_flight import running_core

pytestmark = pytest.mark.sitl


async def loaded(core, timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if core.settings.loaded:
            return
        await asyncio.sleep(0.5)
    raise AssertionError(f"settings never loaded: {core.state()['settings']}")


async def test_change_history_undo_backup_restore_on_sitl(sitl, tmp_path):
    async with running_core(sitl, data_dir=tmp_path) as core:
        await loaded(core)
        s = core.state()["settings"]
        assert s["count"] == s["total"] > 1000 and s["drone"]["key"].startswith("ardupilot-")
        listing = await core.settings_op("list")
        assert listing["info"]["FENCE_ALT_MAX"]["u"] == "m"
        before = core.adapter.get_params()["FENCE_ALT_MAX"]

        # A change shows in the history, and Undo puts it back on the FC.
        r = await core.settings_op("write", {"changes": {"FENCE_ALT_MAX": 42}, "label": "Ceiling"})
        assert r["ok"], r
        assert await asyncio.to_thread(core.adapter.request_param, "FENCE_ALT_MAX") == 42
        h = (await core.settings_op("history"))["history"]
        assert h[0]["label"] == "Ceiling" and h[0]["changes"][0]["new"] == 42
        u = await core.settings_op("undo", {"entry": h[0]["id"]})
        assert u["ok"], u
        core.adapter._params.pop("FENCE_ALT_MAX")  # read it fresh from the FC
        assert same(await asyncio.to_thread(core.adapter.request_param, "FENCE_ALT_MAX"), before)

        # Whole numbers, read-only settings and restart warnings come from the FC and ArduPilot's docs.
        r = await core.settings_op("write", {"changes": {"FRAME_CLASS": 1.5, "STAT_BOOTCNT": 3}})
        assert {p["kind"] for p in r["problems"]} == {"whole", "readonly"}
        r = await core.settings_op("write", {"changes": {"SERIAL2_PROTOCOL": 1}})
        assert r["ok"] and r["entry"]["reboot"] == ["SERIAL2_PROTOCOL"]

        # Backup, change two settings, restore them in one undoable step.
        b = (await core.settings_op("backup", {"name": "SITL"}))["backup"]
        await core.settings_op("write", {"changes": {"FENCE_ALT_MAX": 55, "FENCE_RADIUS": 120}})
        c = await core.settings_op("compare", {"against": "backup", "id": b["id"]})
        picked = {row["name"]: row["want"] for row in c["rows"] if row["pick"]}
        assert set(picked) == {"FENCE_ALT_MAX", "FENCE_RADIUS"}
        r = await core.settings_op("apply", {"changes": picked, "label": "Restore SITL", "kind": "restore"})
        assert r["ok"], r
        assert (await core.settings_op("compare", {"against": "backup", "id": b["id"]}))["rows"] == []

        # The Penguin baseline goes on in one step, and then nothing differs.
        c = await core.settings_op("compare", {"against": "baseline"})
        want = {row["name"]: row["want"] for row in c["rows"] if row["pick"]}
        r = await core.settings_op("apply", {"changes": want, "label": "Penguin baseline", "kind": "baseline"})
        assert r["ok"], r
        assert [row for row in (await core.settings_op("compare", {"against": "baseline"}))["rows"] if row["pick"]] == []
