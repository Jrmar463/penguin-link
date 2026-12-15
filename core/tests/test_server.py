"""API smoke test with a fake drone (no simulator needed)."""
from fastapi.testclient import TestClient

from penguin_core.adapters.base import Capabilities, Firmware, FirmwareAdapter, VehicleState
from penguin_core.core import Core
from penguin_core.gate import ClassRules, SafetyGate
from penguin_core.server import create_app


class FakeAdapter(FirmwareAdapter):
    firmware = Firmware.ARDUPILOT
    capabilities = Capabilities(True, True, True, True, True, True)

    def __init__(self):
        self.calls = []
        self.state = VehicleState(link_ok=True, radio_required=True, prearm_ok=True)

    def start(self): pass
    def stop(self): pass
    def snapshot(self): return VehicleState(**{**self.state.__dict__})
    def get_params(self): return {}
    def fetch_params(self, timeout=60): return {}
    def request_param(self, name, timeout=3): return None
    def set_param(self, name, value, timeout=3): self.calls.append(("param", name)); return value
    def set_mode(self, mode, timeout=3): self.calls.append(("mode", mode))
    def arm(self, timeout=5): self.calls.append(("arm",)); self.state.armed = True
    def disarm_on_ground(self, timeout=5): self.calls.append(("disarm",))
    def takeoff(self, altitude, timeout=5): self.calls.append(("takeoff", altitude))
    def land(self, timeout=3): self.calls.append(("land",))
    def hold(self, timeout=3): self.calls.append(("hold",))
    def goto_local(self, n, e, alt): self.calls.append(("goto", n, e, alt))
    def set_speed(self, v): self.calls.append(("speed", v))
    def set_ekf_origin(self, lat, lon, alt): pass


def make(pin=None):
    fake = FakeAdapter()
    core = Core(fake, SafetyGate(rules=ClassRules(teacher_pin=pin)))
    return fake, TestClient(create_app(core))


def test_ws_arm_needs_checklist_then_works():
    fake, client = make()
    with client, client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["protocol"] == "penguin-link/1" and hello["client"]
        ws.send_json({"type": "ping"})
        ws.send_json({"type": "command", "id": 1, "name": "arm", "args": {}})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "result")
        assert not r["ok"] and "checklist" in r["error"]
        ws.send_json({"type": "command", "id": 2, "name": "arm", "args": {"checklist_done": True}})
        r = next(m for m in iter(ws.receive_json, None) if m["type"] == "result")
        assert r["ok"] and ("arm",) in fake.calls


def test_http_cannot_arm_but_can_land():
    fake, client = make()
    with client:
        r = client.post("/api/command", json={"name": "arm", "args": {"checklist_done": True}}).json()
        assert not r["ok"]
        assert client.post("/api/command", json={"name": "land"}).json()["ok"]
        assert ("land",) in fake.calls


def test_pin_protects_settings_and_stop_page_role():
    fake, client = make(pin="4321")
    with client:
        assert client.put("/api/params/FS_GCS_TIMEOUT", json={"value": 2}).status_code == 403
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "join", "role": "teacher_stop", "pin": "0000"})
            m = next(m for m in iter(ws.receive_json, None) if m["type"] == "joined")
            assert not m["ok"]
            ws.send_json({"type": "join", "role": "teacher_stop", "pin": "4321"})
            m = next(m for m in iter(ws.receive_json, None) if m["type"] == "joined")
            assert m["ok"]
        assert client.get("/stop").status_code == 200


def test_pin_set_in_the_app_is_kept(tmp_path):
    def cmd(ws, i, name, **args):
        ws.send_json({"type": "command", "id": i, "name": name, "args": args})
        return next(m for m in iter(ws.receive_json, None) if m["type"] == "result" and m["id"] == i)

    core = Core(FakeAdapter(), SafetyGate(rules=ClassRules()), data_dir=str(tmp_path))
    client = TestClient(create_app(core))
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "ping"})
        assert not client.post("/api/command", json={"name": "set_pin", "args": {"pin": "9999"}}).json()["ok"]
        assert cmd(ws, 1, "set_pin", pin="2468")["ok"]
        assert core.unlocked  # the teacher who set it stays unlocked
        assert cmd(ws, 2, "lock")["ok"]
        r = cmd(ws, 3, "set_pin", pin=None)
        assert not r["ok"] and "teacher" in r["error"]
    # A new Core on the same computer remembers it.
    again = Core(FakeAdapter(), SafetyGate(rules=ClassRules()), data_dir=str(tmp_path))
    assert again.gate.rules.teacher_pin == "2468"
    assert again.state()["pin_required"]
    # A PIN given at start-up wins over the saved one.
    fixed = Core(FakeAdapter(), SafetyGate(rules=ClassRules(teacher_pin="1111", pin_fixed=True)), data_dir=str(tmp_path))
    assert fixed.gate.rules.teacher_pin == "1111"


def test_foreign_web_page_cannot_drive():
    fake, client = make()
    with client:
        r = client.post("/api/command", json={"name": "land"},
                        headers={"origin": "https://evil.example"})
        assert r.status_code == 403
        r = client.post("/api/command", json={"name": "land"},
                        headers={"origin": "tauri://localhost"})
        assert r.json()["ok"]
        import pytest
        from starlette.websockets import WebSocketDisconnect
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws", headers={"origin": "https://evil.example"}) as ws:
                ws.receive_json()
