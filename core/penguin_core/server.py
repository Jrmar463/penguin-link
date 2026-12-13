"""HTTP + WebSocket API that the desktop app (and the Pi-served web mode) use.

Protocol "penguin-link/1", documented in docs/core-protocol.md.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .adapters.base import CommandError
from .core import ROLES, Core

STOP_PAGE = Path(__file__).parent / "static" / "stop.html"

PROTOCOL = "penguin-link/1"
STATE_HZ = 5
log = logging.getLogger(__name__)


class CommandIn(BaseModel):
    name: str
    args: dict = {}


class ParamIn(BaseModel):
    value: float


def create_app(core: Core, manage_lifecycle: bool = True) -> FastAPI:
    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        if manage_lifecycle:
            await core.start()
        yield
        if manage_lifecycle:
            await core.stop()

    app = FastAPI(title="Penguin Core", lifespan=lifespan)

    def hello() -> dict:
        a = core.adapter
        return {
            "type": "hello",
            "protocol": PROTOCOL,
            "firmware": a.firmware.value,
            "capabilities": a.capabilities.__dict__,
            "flight_box": core.gate.box.__dict__,
            "pin_required": core.gate.rules.teacher_pin is not None,
        }

    @app.get("/api/hello")
    async def get_hello():
        return hello()

    @app.get("/api/state")
    async def get_state():
        return core.state()

    @app.post("/api/command")
    async def post_command(cmd: CommandIn):
        # No heartbeat over plain HTTP, so the gate refuses arm from here.
        return await core.command(cmd.name, cmd.args)

    @app.get("/stop")
    async def stop_page():
        """Teacher Stop page: open on a phone on the drone's Wi-Fi."""
        return FileResponse(STOP_PAGE)

    @app.get("/api/params")
    async def get_params():
        return core.adapter.get_params()

    @app.post("/api/params/fetch")
    async def fetch_params():
        params = await core.fetch_params()
        return {"count": len(params)}

    @app.put("/api/params/{name}")
    async def put_param(name: str, body: ParamIn):
        try:
            value = await core.set_param(name, body.value)
        except CommandError as e:
            raise HTTPException(403, str(e)) from e
        return {"name": name.upper(), "value": value}

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        client = uuid.uuid4().hex[:8]
        core.join(client, "student")
        await sock.send_json({**hello(), "client": client})

        async def push_state():
            while True:
                await sock.send_json({"type": "state", **core.state()})
                await asyncio.sleep(1 / STATE_HZ)

        pusher = asyncio.create_task(push_state())
        try:
            while True:
                msg = await sock.receive_json()
                kind = msg.get("type")
                if kind == "ping":
                    core.ping(client)
                elif kind == "join":
                    role = msg.get("role", "student")
                    pin = core.gate.rules.teacher_pin
                    if role not in ROLES or (
                        role != "student" and pin is not None and msg.get("pin") != pin
                    ):
                        await sock.send_json({"type": "joined", "ok": False})
                        continue
                    core.join(client, role)
                    await sock.send_json({"type": "joined", "ok": True, "role": role})
                elif kind == "command":
                    core.ping(client)
                    result = await core.command(
                        msg.get("name", ""), msg.get("args"), client=client
                    )
                    await sock.send_json(
                        {"type": "result", "id": msg.get("id"), **result}
                    )
        except WebSocketDisconnect:
            pass
        finally:
            pusher.cancel()
            core.leave(client)

    return app
