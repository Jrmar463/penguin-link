"""Penguin Core: owns the adapter and the safety gate.

Nothing else may talk to the flight controller. Apps, Blockly and student
Python all call ``Core.command``.

Heartbeat chain (framework doc):
  app -> Core every second: if the app that armed goes quiet while flying,
      Core holds position, then lands if it stays quiet.
  Core -> FC every second: if Core goes quiet, the FC's own lost-GCS
      failsafe lands the drone (see baseline.py).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass

from .adapters.base import CommandError, FirmwareAdapter
from .baseline import safety_params
from .boards import ports_from_live
from .gate import Context, SafetyGate
from .links import LinkError, LinkManager, parse_spec
from .settings import SettingsEngine, SettingsError, parse_settings_file

log = logging.getLogger(__name__)

CLIENT_TIMEOUT = 2.0  # s without a ping = client gone
PILOT_LOST_HOLD = 2.0  # s after losing the pilot app: hold
PILOT_LOST_LAND = 10.0  # s after losing the pilot app: land
DOUBLE_STOP = 3.0  # s window in which a second Stop means Land
ROLES = {"student", "teacher", "teacher_stop"}


@dataclass
class Origin:
    """Fixed EKF origin sent at every boot so GPS-free flight works."""

    lat: float = 0.0
    lon: float = 0.0
    alt_m: float = 0.0


@dataclass
class Client:
    role: str
    last_ping: float


class Core:
    def __init__(
        self,
        adapter: FirmwareAdapter,
        gate: SafetyGate | None = None,
        origin: Origin | None = None,
        pilot_lost_hold: float = PILOT_LOST_HOLD,
        pilot_lost_land: float = PILOT_LOST_LAND,
        data_dir: str | None = None,
    ):
        """``origin`` is for GPS-free drones like the Penguin. Leave it None
        when the drone has GPS, so Core never overrides a real origin.
        ``data_dir`` keeps each drone's settings history and backups (None:
        in memory only, as for the practice drone)."""
        self.adapter = adapter
        self.data_dir = data_dir
        self.settings = SettingsEngine(adapter, data_dir)
        self.link = LinkManager(swap=self._swap, armed=lambda: self.adapter.snapshot().armed,
                                adapter_now=lambda: self.adapter)
        self._swap_lock = threading.Lock()
        self.first_link: dict | None = None  # opened by start() (the --connect option)
        self.gate = gate or SafetyGate()
        self._pin_file = os.path.join(data_dir, "teacher_pin.json") if data_dir else None
        self._load_pin()
        self.origin = origin
        self.pilot_lost_hold = pilot_lost_hold
        self.pilot_lost_land = pilot_lost_land
        # The flight box is centred where the drone was armed, so (0, 0) is
        # always "where I took off", whatever the EKF origin is.
        self.box_center: tuple[float, float, float] | None = None  # n, e, down
        self.clients: dict[str, Client] = {}
        self.pilot: str | None = None  # client that armed
        self.unlocked = False
        self.events: list[dict] = []  # recent safety events, newest last
        self._last_stop = 0.0
        self._pilot_action = ""  # "", "hold" or "land": what we did so far
        self._tasks: list[asyncio.Task] = []

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if not getattr(self.adapter, "no_link", False):
            await asyncio.to_thread(self.adapter.start)
        self._tasks.append(asyncio.create_task(self._supervisor()))
        self._tasks.append(asyncio.create_task(self._link_loop()))
        self._tasks.append(asyncio.create_task(self._read_safety_setup()))
        self._tasks.append(asyncio.create_task(self._settings_loader()))
        if self.origin is not None:
            self._tasks.append(asyncio.create_task(self._origin_keeper()))
        if self.first_link:
            r = await self.link_op("connect", self.first_link)
            if not r.get("ok"):
                log.warning("couldn't connect to %s: %s", self.first_link, r)
        elif self.link.auto:
            self.link.set_auto(True)

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.to_thread(self.adapter.stop)

    # ------------------------------------------------------------ links
    def _data_for(self, adapter: FirmwareAdapter) -> str | None:
        """The practice drone starts fresh every time: its history stays in memory."""
        return None if getattr(adapter, "practice", False) else self.data_dir

    def _swap(self, adapter: FirmwareAdapter, spec: dict | None) -> None:
        """Change which drone Core talks to (links.py decides; the gate has
        already said the motors are off). Blocks: runs in a worker thread."""
        with self._swap_lock:
            old = self.adapter
            if old.snapshot().armed:
                raise CommandError("Land and turn the motors off before changing the connection")
            try:
                old.stop()
            except Exception:
                log.exception("stopping the old link failed")
            adapter.start()
            self.adapter = adapter
            self.settings = SettingsEngine(adapter, self._data_for(adapter))
            self.box_center, self.pilot, self._pilot_action = None, None, ""
            self._event("link", f"Connected: {spec_label(spec)}" if spec else "Disconnected")

    async def _link_loop(self) -> None:
        """Auto-connect, and notice a board being unplugged."""
        while True:
            try:
                await asyncio.to_thread(self.link.tick)
            except Exception:
                log.exception("link loop error")
            await asyncio.sleep(1.0)

    async def link_op(self, op: str, args: dict | None = None, client: str | None = None) -> dict:
        """One Connect request from an app (docs/core-protocol.md, "Connect").
        Changing the link passes the safety gate: never with the motors on."""
        args = args or {}
        if op in LINK_CHANGES:
            decision = self.gate.check_link(self.adapter.snapshot())
            if not decision.allowed:
                return {"ok": False, "error": decision.reason}
        if op in LINK_TEACHER and self.gate.rules.teacher_pin is not None and not self.unlocked:
            return {"ok": False, "error": "Ask your teacher to unlock settings"}
        try:
            if op == "ports":
                ports = await asyncio.to_thread(self.link.scan)
                return {"ok": True, "ports": [p.to_dict() for p in ports]}
            if op == "connect":
                spec = parse_spec(args)
                r = await asyncio.to_thread(self.link.connect, spec)
                return {"ok": True, **r, "link": self.link.summary()}
            if op == "disconnect":
                await asyncio.to_thread(self.link.disconnect)
                return {"ok": True, "link": self.link.summary()}
            if op == "auto":
                await asyncio.to_thread(self.link.set_auto, bool(args.get("on", True)))
                return {"ok": True, "link": self.link.summary()}
            if op == "board":
                board = self.link.summary()["board"]
                live = None
                if self.link.status == "on" and args.get("live", True):
                    live = await asyncio.to_thread(self.adapter.live_ports)
                if board and live and not board.get("ports"):
                    board = {**board, "ports": ports_from_live(live)}
                return {"ok": True, "board": board, "live": live}
            if op == "can":
                bus = int(args.get("bus", 1))
                if bus not in (1, 2):
                    return {"ok": False, "error": "Pick CAN port 1 or 2"}
                if self.adapter.snapshot().armed:
                    return {"ok": False, "error": "Look for CAN devices after landing, with the motors off"}
                return {"ok": True, "bus": bus, "devices": await asyncio.to_thread(self.adapter.can_devices, bus)}
            if op == "forward":
                target = None
                if args.get("host"):
                    host, port = str(args["host"]).strip(), int(args.get("port") or 14550)
                    if not re.match(r"^[A-Za-z0-9.\-]{1,253}$", host) or not 1024 <= port <= 65535:
                        return {"ok": False, "error": "That address doesn't look right. Try 192.168.1.20 and port 14550"}
                    target = (host, port)
                await asyncio.to_thread(self.link.set_forward, target)
                self._event("forward", f"Sending a copy to {target[0]}:{target[1]}" if target else "Stopped sending a copy")
                return {"ok": True, "link": self.link.summary()}
        except LinkError as e:
            return {"ok": False, "error": str(e)}
        except CommandError as e:
            return {"ok": False, "error": str(e)}
        except (TypeError, ValueError) as e:
            log.info("link %s: bad request %r", op, e)
            return {"ok": False, "error": "That connect request was missing something"}
        return {"ok": False, "error": f"Unknown connect request '{op}'"}

    # ------------------------------------------------------------ teacher PIN
    def _load_pin(self) -> None:
        """A PIN set from the app is kept on this computer between restarts.
        A PIN given on the command line wins."""
        rules = self.gate.rules
        if rules.pin_fixed or rules.teacher_pin is not None or not self._pin_file:
            return
        try:
            with open(self._pin_file, encoding="utf-8") as f:
                pin = json.load(f).get("pin")
        except (OSError, ValueError, AttributeError):
            return
        if isinstance(pin, str) and pin.isdigit() and 4 <= len(pin) <= 8:
            rules.teacher_pin = pin

    def _save_pin(self) -> None:
        if not self._pin_file:
            return
        pin = self.gate.rules.teacher_pin
        try:
            if pin is None:
                if os.path.exists(self._pin_file):
                    os.remove(self._pin_file)
                return
            os.makedirs(os.path.dirname(self._pin_file), exist_ok=True)
            fd = os.open(self._pin_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pin": pin}, f)
        except OSError:
            log.exception("couldn't save the teacher PIN")

    # ------------------------------------------------------------ clients
    def join(self, client: str, role: str) -> None:
        if role not in ROLES:
            raise ValueError(f"unknown role {role}")
        self.clients[client] = Client(role, time.monotonic())

    def ping(self, client: str) -> None:
        if client in self.clients:
            self.clients[client].last_ping = time.monotonic()

    def leave(self, client: str) -> None:
        self.clients.pop(client, None)

    def _alive(self, client: str | None) -> bool:
        c = self.clients.get(client) if client else None
        return bool(c and time.monotonic() - c.last_ping < CLIENT_TIMEOUT)

    def _teacher_stop_present(self) -> bool:
        return any(
            c.role == "teacher_stop" and self._alive(cid)
            for cid, c in self.clients.items()
        )

    def _event(self, kind: str, text: str) -> None:
        log.warning("%s: %s", kind, text)
        self.events = (self.events + [{"t": time.time(), "kind": kind, "text": text}])[-20:]

    # ------------------------------------------------------------ state
    def state(self) -> dict:
        snap = self.adapter.snapshot()
        d = snap.to_dict()
        # Apps and students see position relative to the take-off point.
        cn, ce, _ = self.box_center or (d["north"], d["east"], 0.0)
        d["x_north"] = round(d["north"] - cn, 2)
        d["x_east"] = round(d["east"] - ce, 2)
        d["no_controller"] = not snap.radio_required
        d["flight_box"] = self.gate.active_box(snap).__dict__
        d["class_box"] = self.gate.box.__dict__
        d["student_box"] = self.gate.student_box.__dict__ if self.gate.student_box else None
        d["practice"] = bool(getattr(self.adapter, "practice", False))
        d["unlocked"] = self.unlocked
        d["pin_required"] = self.gate.rules.teacher_pin is not None
        d["teacher_stop_present"] = self._teacher_stop_present()
        d["events"] = self.events[-5:]
        d["settings"] = self.settings.summary()
        d["link"] = self.link.summary()
        return d

    # ------------------------------------------------------------ background
    async def _origin_keeper(self) -> None:
        """Send the fixed origin until the FC confirms it has one."""
        while True:
            s = self.adapter.snapshot()
            if s.link_ok and not s.ekf_origin_set:
                try:
                    await asyncio.to_thread(
                        self.adapter.set_ekf_origin,
                        self.origin.lat,
                        self.origin.lon,
                        self.origin.alt_m,
                    )
                except CommandError:
                    pass
            await asyncio.sleep(5)

    async def _read_safety_setup(self) -> None:
        """Read the FC's radio failsafe setting once connected (decides the
        radio / no-controller mode). Re-read if a reboot clears it."""
        while True:
            s = self.adapter.snapshot()
            if s.link_ok and "FS_THR_ENABLE" not in self.adapter.get_params():
                try:
                    await asyncio.to_thread(self.adapter.request_param, "FS_THR_ENABLE")
                except CommandError:
                    pass
            await asyncio.sleep(2)

    async def _settings_loader(self) -> None:
        """Read every setting once connected, like QGroundControl does, and
        again after the link comes back (the FC may have restarted)."""
        was_ok = False
        while True:
            ok = self.adapter.snapshot().link_ok
            if was_ok and not ok:
                self.settings.drone_rebooted()
            was_ok = ok
            if ok and not self.settings.loaded and not self.adapter.snapshot().armed:
                try:
                    await asyncio.to_thread(self.settings.refresh)
                except SettingsError as e:
                    log.info("settings: %s", e)
                    await asyncio.sleep(3)
            await asyncio.sleep(1)

    async def _supervisor(self) -> None:
        """Watch the pilot app's heartbeats while the drone flies."""
        lost_since: float | None = None
        while True:
            await asyncio.sleep(0.1)
            try:
                s = self.adapter.snapshot()
                if not s.armed:
                    self.pilot, lost_since, self._pilot_action = None, None, ""
                    continue
                if not s.flying or self._alive(self.pilot):
                    if lost_since is not None and self._pilot_action:
                        self._event("pilot_back", "The app is back. The drone stays put.")
                    lost_since, self._pilot_action = None, ""
                    continue
                now = time.monotonic()
                if lost_since is None:
                    lost_since = now
                gone = now - lost_since
                if gone >= self.pilot_lost_land and self._pilot_action != "land":
                    self._pilot_action = "land"
                    self._event("pilot_lost", "Lost the app for too long. Landing.")
                    await asyncio.to_thread(self.adapter.land)
                elif gone >= self.pilot_lost_hold and not self._pilot_action:
                    self._pilot_action = "hold"
                    self._event("pilot_lost", "Lost the app. Holding position.")
                    await asyncio.to_thread(self.adapter.hold)
            except CommandError as e:
                log.warning("supervisor: %s", e)
            except Exception:
                log.exception("supervisor error")

    # ------------------------------------------------------------ commands
    async def command(
        self, name: str, args: dict | None = None, client: str | None = None
    ) -> dict:
        """Run one command through the gate. Returns {ok, error, args}."""
        args = args or {}
        snap = self.adapter.snapshot()
        if self.box_center is not None:
            snap.north -= self.box_center[0]
            snap.east -= self.box_center[1]
        ctx = Context(
            client=client,
            client_alive=self._alive(client),
            teacher_stop_present=self._teacher_stop_present(),
            unlocked=self.unlocked,
        )
        decision = self.gate.check(name, args, snap, ctx)
        if not decision.allowed:
            log.info("gate refused %s %s: %s", name, args, decision.reason)
            return {"ok": False, "error": decision.reason}
        if name == "stop":
            # Stop means hover; a second Stop soon after means land.
            now = time.monotonic()
            name = "land" if now - self._last_stop < DOUBLE_STOP else "hold"
            self._last_stop = now
        if name == "unlock":
            self.unlocked = True
            return {"ok": True}
        if name == "lock":
            self.unlocked = False
            return {"ok": True}
        if name == "set_pin":
            pin = decision.args["pin"]
            self.gate.rules.teacher_pin = pin
            # Whoever set it stays unlocked, so a new PIN never locks them out.
            self.unlocked = pin is not None
            self._save_pin()
            self._event("pin", "Teacher PIN set" if pin else "Teacher PIN removed")
            return {"ok": True, "did": name, "args": {"pin_required": pin is not None}}
        if name == "set_box":
            self.gate.apply_box(decision.args["scope"], decision.args["box"])
            box = decision.args["box"]
            return {"ok": True, "did": name,
                    "args": {"scope": decision.args["scope"], "box": box and box.__dict__}}
        try:
            await asyncio.to_thread(self._run, name, decision.args)
        except CommandError as e:
            return {"ok": False, "error": str(e)}
        if name == "arm":
            self.pilot = client
        return {"ok": True, "did": name, "args": decision.args}

    def _run(self, name: str, args: dict) -> None:
        a = self.adapter
        if name == "arm":
            # Code-driven flight starts in GUIDED; the radio can always take over.
            a.set_mode("GUIDED")
            a.arm()
            s = a.snapshot()
            self.box_center = (s.north, s.east, s.down)
        elif name == "disarm":
            a.disarm_on_ground()
        elif name == "takeoff":
            a.takeoff(args["altitude"])
        elif name == "land":
            a.land()
        elif name == "hold":
            a.hold()
        elif name == "goto":
            if self.box_center is None:
                raise CommandError("No take-off point recorded; arm first")
            cn, ce, ground_down = self.box_center
            a.set_speed(args["speed"])
            # altitude is height above the take-off point; the adapter wants
            # height above the EKF origin.
            a.goto_local(
                cn + args["north"], ce + args["east"], args["altitude"] - ground_down
            )
        elif name == "turn":
            a.set_yaw(args["degrees"], args["relative"])
        else:  # gate already rejects unknown names
            raise CommandError(f"Unknown command {name}")

    # ------------------------------------------------------------ settings
    async def fetch_params(self) -> dict[str, float]:
        await asyncio.to_thread(self.settings.refresh)
        return self.settings.params()

    async def set_param(
        self, name: str, value: float, client: str | None = None, allow_out_of_range: bool = False
    ) -> float:
        """One setting, through the gate and into the history."""
        r = await self.settings_op(
            "write", {"changes": {name: value}, "allow_out_of_range": allow_out_of_range}, client
        )
        if not r["ok"]:
            raise CommandError(r["error"])
        return self.settings.params()[name.upper()]

    def _who(self, client: str | None) -> str:
        c = self.clients.get(client) if client else None
        return c.role if c else "python"

    async def settings_op(self, op: str, args: dict | None = None, client: str | None = None) -> dict:
        """One settings request from an app or student code. Reads are always
        allowed; anything that writes passes the safety gate first. Returns
        {ok, error, problems, can_override, ...result}."""
        args = args or {}
        handler = SETTINGS_OPS.get(op)
        if handler is None:
            return {"ok": False, "error": f"Unknown settings request '{op}'"}
        if op in SETTINGS_TEACHER and self.gate.rules.teacher_pin is not None and not self.unlocked:
            return {"ok": False, "error": "Ask your teacher to unlock settings"}
        if op in SETTINGS_WRITES:
            ctx = Context(client=client, client_alive=self._alive(client), unlocked=self.unlocked)
            decision = self.gate.check_settings(self.adapter.snapshot(), ctx)
            if not decision.allowed:
                return {"ok": False, "error": decision.reason}
        try:
            result = await asyncio.to_thread(handler, self, args, self._who(client))
        except SettingsError as e:
            return {"ok": False, "error": str(e), "problems": e.problems, "can_override": e.can_override}
        except CommandError as e:
            return {"ok": False, "error": str(e)}
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            log.info("settings %s: bad request %r", op, e)
            return {"ok": False, "error": "That settings request was missing something"}
        return {"ok": True, **(result or {})}

    # Each handler runs in a worker thread: (core, args, who) -> dict.
    def _op_list(self, a, who):
        """Every setting. With ``info`` (the default) also what each one means;
        apps that have that already pass ``info: false``."""
        params = self.settings.params()
        out = {"params": params, **self.settings.summary()}
        if a.get("info", True):
            info = self.settings.info()
            out["info"] = {k: info[k] for k in params if k in info}
        return out

    def _op_refresh(self, a, who):
        return self.settings.refresh()

    def _op_write(self, a, who):
        entry = self.settings.write(
            dict(a["changes"]), str(a.get("label", ""))[:120], who,
            allow_out_of_range=bool(a.get("allow_out_of_range")),
        )
        return {"entry": entry}

    def _op_undo(self, a, who):
        return {"entry": self.settings.undo(int(a["entry"]), who, force=bool(a.get("force")))}

    def _op_history(self, a, who):
        return {"history": self.settings.history()}

    def _op_backups(self, a, who):
        return {"backups": self.settings.backups()}

    def _op_backup(self, a, who):
        return {"backup": self.settings.make_backup(str(a.get("name", ""))[:80], who)}

    def _op_get_backup(self, a, who):
        return {"file": self.settings.backup(str(a["id"]))}

    def _op_rename_backup(self, a, who):
        return {"backup": self.settings.rename_backup(str(a["id"]), str(a["name"]))}

    def _op_delete_backup(self, a, who):
        self.settings.delete_backup(str(a["id"]))
        return {}

    def _op_compare(self, a, who):
        """Compare the drone with: the Penguin baseline, a saved backup, or a
        settings file the user picked."""
        src = a.get("against", "baseline")
        source_key, meta, check_range = None, {}, True
        if src == "baseline":
            mode = a.get("mode") or ("radio" if self.adapter.snapshot().radio_required else "no_controller")
            wanted = safety_params(no_controller=mode == "no_controller")
            meta = {"kind": "baseline", "mode": mode}
            check_range = False  # its indoor values are low on purpose
        elif src == "backup":
            doc = self.settings.backup(str(a["id"]))
            wanted = {k: float(v) for k, v in doc["params"].items()}
            source_key = (doc.get("drone") or {}).get("key")
            meta = {"kind": "backup", "name": doc.get("name")}
        elif src == "file":
            wanted, meta = parse_settings_file(str(a["text"]))
            source_key = (meta.get("drone") or {}).get("key") if meta.get("drone") else ""
        else:
            raise SettingsError("Compare with the baseline, a backup or a file")
        return {**self.settings.compare(wanted, source_key, check_range), "source": meta}

    def _op_apply(self, a, who):
        kind = a.get("kind", "restore")
        if kind not in ("restore", "baseline"):
            raise SettingsError("Apply is for a restore or the baseline")
        # The baseline is Penguin Link's own choice: some of its values are
        # meant for indoor flying and sit below ArduPilot's usual range
        # (FENCE_ALT_MAX 2 m, FENCE_MARGIN 0.5 m), so they need no extra OK.
        entry = self.settings.apply(
            dict(a["changes"]), str(a.get("label", "Restore"))[:120], who, kind,
            allow_out_of_range=kind == "baseline" or bool(a.get("allow_out_of_range")),
        )
        return {"entry": entry}

    def _op_reboot(self, a, who):
        self.adapter.reboot()
        self.settings.drone_rebooted()
        return {}


LINK_CHANGES = {"connect", "disconnect", "auto"}  # change which drone Core talks to
LINK_TEACHER = {"forward"}  # teacher unlock only


def spec_label(spec: dict | None) -> str:
    from .links import label

    return label(spec)


SETTINGS_OPS = {
    name.removeprefix("_op_"): fn for name, fn in vars(Core).items() if name.startswith("_op_")
}
SETTINGS_WRITES = {"write", "undo", "apply", "reboot"}  # change the drone: full gate check
SETTINGS_TEACHER = {"rename_backup", "delete_backup"}  # teacher unlock only
