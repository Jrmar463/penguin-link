"""Penguin Core: owns the adapter and the safety gate.

Nothing else may talk to the flight controller. Apps, Blockly and student
Python all call ``Core.command``.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from .adapters.base import CommandError, FirmwareAdapter
from .gate import SafetyGate

log = logging.getLogger(__name__)


@dataclass
class Origin:
    """Fixed EKF origin sent at every boot so GPS-free flight works."""

    lat: float = 0.0
    lon: float = 0.0
    alt_m: float = 0.0


class Core:
    def __init__(
        self,
        adapter: FirmwareAdapter,
        gate: SafetyGate | None = None,
        origin: Origin | None = None,
    ):
        """``origin`` is for GPS-free drones like the Penguin. Leave it None
        when the drone has GPS, so Core never overrides a real origin."""
        self.adapter = adapter
        self.gate = gate or SafetyGate()
        self.origin = origin
        # The flight box is centred where the drone was armed, so (0, 0) is
        # always "where I took off", whatever the EKF origin is.
        self.box_center: tuple[float, float, float] | None = None  # n, e, down
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        await asyncio.to_thread(self.adapter.start)
        if self.origin is not None:
            self._tasks.append(asyncio.create_task(self._origin_keeper()))

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.to_thread(self.adapter.stop)

    def state(self) -> dict:
        d = self.adapter.snapshot().to_dict()
        # Apps and students see position relative to the take-off point.
        cn, ce, _ = self.box_center or (d["north"], d["east"], 0.0)
        d["x_north"] = round(d["north"] - cn, 2)
        d["x_east"] = round(d["east"] - ce, 2)
        return d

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

    async def command(self, name: str, args: dict | None = None) -> dict:
        """Run one command through the gate. Returns {ok, error, args}."""
        args = args or {}
        snap = self.adapter.snapshot()
        if self.box_center is not None:
            snap.north -= self.box_center[0]
            snap.east -= self.box_center[1]
        decision = self.gate.check(name, args, snap)
        if not decision.allowed:
            log.info("gate refused %s %s: %s", name, args, decision.reason)
            return {"ok": False, "error": decision.reason}
        try:
            await asyncio.to_thread(self._run, name, decision.args)
        except CommandError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "args": decision.args}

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
            # altitude is height above the take-off point; the adapter wants
            # height above the EKF origin.
            a.goto_local(
                cn + args["north"], ce + args["east"], args["altitude"] - ground_down
            )
        else:  # gate already rejects unknown names
            raise CommandError(f"Unknown command {name}")

    # Parameters go straight through for now; step 3 puts the teacher PIN
    # in front of writes.
    async def fetch_params(self) -> dict[str, float]:
        return await asyncio.to_thread(self.adapter.fetch_params)

    async def set_param(self, name: str, value: float) -> float:
        return await asyncio.to_thread(self.adapter.set_param, name, value)
