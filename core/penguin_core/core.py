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
import logging
import time
from dataclasses import dataclass

from .adapters.base import CommandError, FirmwareAdapter
from .gate import Context, SafetyGate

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
    ):
        """``origin`` is for GPS-free drones like the Penguin. Leave it None
        when the drone has GPS, so Core never overrides a real origin."""
        self.adapter = adapter
        self.gate = gate or SafetyGate()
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
        await asyncio.to_thread(self.adapter.start)
        self._tasks.append(asyncio.create_task(self._supervisor()))
        self._tasks.append(asyncio.create_task(self._read_safety_setup()))
        if self.origin is not None:
            self._tasks.append(asyncio.create_task(self._origin_keeper()))

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.to_thread(self.adapter.stop)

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
        d["teacher_stop_present"] = self._teacher_stop_present()
        d["events"] = self.events[-5:]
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

    # Parameter writes need the teacher unlock (or no PIN configured).
    async def fetch_params(self) -> dict[str, float]:
        return await asyncio.to_thread(self.adapter.fetch_params)

    async def set_param(self, name: str, value: float) -> float:
        if self.gate.rules.teacher_pin is not None and not self.unlocked:
            raise CommandError("Ask your teacher to unlock settings")
        return await asyncio.to_thread(self.adapter.set_param, name, value)
