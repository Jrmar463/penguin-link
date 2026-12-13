"""HTTP + WebSocket API that the desktop app (and the Pi-served web mode) use.

Protocol "penguin-link/1", documented in docs/core-protocol.md.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from .core import Core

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
        }

    @app.get("/api/hello")
    async def get_hello():
        return hello()

    @app.get("/api/state")
    async def get_state():
        return core.state()

    @app.post("/api/command")
    async def post_command(cmd: CommandIn):
        return await core.command(cmd.name, cmd.args)

    @app.get("/api/params")
    async def get_params():
        return core.adapter.get_params()

    @app.post("/api/params/fetch")
    async def fetch_params():
        params = await core.fetch_params()
        return {"count": len(params)}

    @app.put("/api/params/{name}")
    async def put_param(name: str, body: ParamIn):
        return {"name": name.upper(), "value": await core.set_param(name, body.value)}

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        await sock.send_json(hello())

        async def push_state():
            while True:
                await sock.send_json({"type": "state", **core.state()})
                await asyncio.sleep(1 / STATE_HZ)

        pusher = asyncio.create_task(push_state())
        try:
            while True:
                msg = await sock.receive_json()
                if msg.get("type") == "command":
                    result = await core.command(msg.get("name", ""), msg.get("args"))
                    await sock.send_json(
                        {"type": "result", "id": msg.get("id"), **result}
                    )
        except WebSocketDisconnect:
            pass
        finally:
            pusher.cancel()

    return app
