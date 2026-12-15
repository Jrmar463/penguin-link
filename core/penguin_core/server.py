"""HTTP + WebSocket API that the desktop app (and the Pi-served web mode) use.

Protocol "penguin-link/1", documented in docs/core-protocol.md.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .adapters.base import CommandError
from .core import ROLES, Core
from .gate import HARD_MAX

STOP_PAGE = Path(__file__).parent / "static" / "stop.html"

PROTOCOL = "penguin-link/1"
# The desktop app's own pages (Tauri on Windows and macOS/Linux) and the
# UI dev server. Web mode is served from Core itself, so it needs none.
APP_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
STATE_HZ = 5
log = logging.getLogger(__name__)


def origin_ok(origin: str | None, host: str | None) -> bool:
    """Only our own app may drive the drone. A random web page open in the
    same browser must not, so check where the request comes from. No Origin
    header means a non-browser client (student Python, tests)."""
    if not origin:
        return True
    return origin in APP_ORIGINS or (
        host is not None and origin in (f"http://{host}", f"https://{host}")
    )


class CommandIn(BaseModel):
    name: str
    args: dict = {}


class ParamIn(BaseModel):
    value: float
    allow_out_of_range: bool = False


def create_app(
    core: Core, manage_lifecycle: bool = True, ui_dir: str | Path | None = None
) -> FastAPI:
    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        if manage_lifecycle:
            await core.start()
        yield
        if manage_lifecycle:
            await core.stop()

    app = FastAPI(title="Penguin Core", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=APP_ORIGINS,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["content-type"],
    )

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS") and not origin_ok(
            request.headers.get("origin"), request.headers.get("host")
        ):
            return JSONResponse({"detail": "Not allowed from this page"}, 403)
        return await call_next(request)

    def hello() -> dict:
        a = core.adapter
        return {
            "type": "hello",
            "protocol": PROTOCOL,
            "firmware": a.firmware.value,
            "capabilities": a.capabilities.__dict__,
            "flight_box": core.gate.box.__dict__,
            "pin_required": core.gate.rules.teacher_pin is not None,
            "practice": bool(getattr(a, "practice", False)),
            "hard_max_box": HARD_MAX.__dict__,
            "connected": not getattr(a, "no_link", False),
            "link_rev": core.link.rev,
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
            value = await core.set_param(name, body.value, allow_out_of_range=body.allow_out_of_range)
        except CommandError as e:
            raise HTTPException(403, str(e)) from e
        return {"name": name.upper(), "value": value}

    @app.get("/api/settings/history")
    async def get_history():
        return await core.settings_op("history")

    @app.post("/api/settings/{op}")
    async def post_settings(op: str, body: dict | None = None):
        """Same requests as the WebSocket "settings" message (core-protocol.md)."""
        return await core.settings_op(op, body or {})

    @app.post("/api/link/{op}")
    async def post_link(op: str, body: dict | None = None):
        """Same requests as the WebSocket "link" message (core-protocol.md)."""
        return await core.link_op(op, body or {})

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        if not origin_ok(sock.headers.get("origin"), sock.headers.get("host")):
            await sock.close(code=1008)
            return
        await sock.accept()
        client = uuid.uuid4().hex[:8]
        core.join(client, "student")
        await sock.send_json({**hello(), "client": client})

        async def push_state():
            rev = core.link.rev
            while True:
                if core.link.rev != rev:
                    # A different drone (or none): its firmware and abilities changed.
                    rev = core.link.rev
                    await sock.send_json({**hello(), "client": client})
                await sock.send_json({"type": "state", **core.state()})
                await asyncio.sleep(1 / STATE_HZ)

        jobs: set[asyncio.Task] = set()

        async def settings_reply(msg: dict):
            result = await core.settings_op(str(msg.get("op", "")), msg.get("args"), client=client)
            with contextlib.suppress(Exception):
                await sock.send_json({"type": "settings", "id": msg.get("id"), **result})

        async def link_reply(msg: dict):
            result = await core.link_op(str(msg.get("op", "")), msg.get("args"), client=client)
            with contextlib.suppress(Exception):
                await sock.send_json({"type": "link", "id": msg.get("id"), **result})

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
                        await sock.send_json({"type": "joined", "id": msg.get("id"), "ok": False})
                        continue
                    core.join(client, role)
                    await sock.send_json(
                        {"type": "joined", "id": msg.get("id"), "ok": True, "role": role}
                    )
                elif kind == "settings":
                    # Reading every setting can take a while: answer in the
                    # background so pings (and Stop) keep flowing.
                    core.ping(client)
                    task = asyncio.create_task(settings_reply(msg))
                    jobs.add(task)
                    task.add_done_callback(jobs.discard)
                elif kind == "link":
                    # Connecting probes the port for a few seconds: answer in
                    # the background so pings keep flowing.
                    core.ping(client)
                    task = asyncio.create_task(link_reply(msg))
                    jobs.add(task)
                    task.add_done_callback(jobs.discard)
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
            for task in jobs:
                task.cancel()
            core.leave(client)

    if ui_dir:
        # Web mode: the built app, served last so the API routes win.
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app
