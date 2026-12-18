"""FastAPI + WebSocket fake Slack server for offline dev, isolation, and chaos testing."""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel


@dataclass
class ChannelRecord:
    id: str
    name: str
    is_private: bool = True
    is_member: bool = True
    is_archived: bool = False
    members: list[str] = field(default_factory=lambda: ["U_AEGIS_BOT"])


@dataclass
class FaultConfig:
    status_code: int = 200
    error_code: str | None = None
    retry_after: int | None = None
    remaining: int = 0


class FakeSlackState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.channels: dict[str, ChannelRecord] = {
            "C_CORE_01": ChannelRecord(id="C_CORE_01", name="proj-core-private", is_private=True, is_member=True),
            "C_DES_01": ChannelRecord(id="C_DES_01", name="proj-des-private", is_private=True, is_member=True),
            "C_OPS_01": ChannelRecord(id="C_OPS_01", name="proj-ops-private", is_private=True, is_member=True),
        }
        self.users_by_email: dict[str, dict[str, Any]] = {
            "admin@office.local": {"id": "U_ADMIN_01", "name": "admin", "real_name": "System Admin"},
            "dev.arjun@office.local": {"id": "U_ARJUN_01", "name": "arjun", "real_name": "Arjun"},
            "qa.priya@office.local": {"id": "U_PRIYA_01", "name": "priya", "real_name": "Priya"},
        }
        self.messages: list[dict[str, Any]] = []
        self.faults: dict[str, FaultConfig] = {}


state = FakeSlackState()
app = FastAPI(title="AegisPM Fake Slack", version="0.1.0")


class FaultInjectRequest(BaseModel):
    endpoint: str = "chat.postMessage"
    status_code: int = 200
    error_code: str | None = None
    retry_after: int | None = None
    count: int = 1


def _maybe_fault(endpoint: str) -> JSONResponse | None:
    cfg = state.faults.get(endpoint)
    if cfg is None or cfg.remaining <= 0:
        return None
    cfg.remaining -= 1
    headers: dict[str, str] = {}
    if cfg.retry_after is not None:
        headers["Retry-After"] = str(cfg.retry_after)
    if cfg.status_code >= 400:
        return JSONResponse(
            status_code=cfg.status_code,
            content={"ok": False, "error": cfg.error_code or "injected_error"},
            headers=headers,
        )
    if cfg.error_code:
        return JSONResponse(status_code=200, content={"ok": False, "error": cfg.error_code}, headers=headers)
    return None


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "fake-slack"}


@app.api_route("/api/auth.test", methods=["GET", "POST"])
async def auth_test() -> dict[str, Any]:
    return {
        "ok": True,
        "url": "https://fake-slack.local/",
        "team": "Office Engineering (Fake)",
        "user": "aegispm",
        "team_id": "T_FAKE_01",
        "user_id": "U_AEGIS_BOT",
        "bot_id": "B_AEGIS_BOT",
        "scopes": [
            "chat:write",
            "groups:read",
            "groups:write",
            "channels:read",
            "users:read",
            "users:read.email",
        ],
    }


@app.post("/api/apps.connections.open")
async def apps_connections_open(request: Request) -> dict[str, Any]:
    host = request.headers.get("host", "fake-slack:9090")
    return {"ok": True, "url": f"ws://{host}/ws/socket-mode"}


@app.websocket("/ws/socket-mode")
async def socket_mode_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.send_json(
        {
            "type": "hello",
            "num_connections": 1,
            "debug_info": {"host": "fake-slack", "started": True},
            "connection_info": {"app_id": "A_FAKE_01"},
        }
    )
    try:
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=20.0)
                if "envelope_id" in data:
                    await websocket.send_json({"type": "ack", "envelope_id": data["envelope_id"]})
            except TimeoutError:
                await websocket.send_json({"type": "ping", "ts": time.time()})
    except WebSocketDisconnect:
        return


async def _read_payload(request: Request) -> dict[str, Any]:
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype:
        body = await request.json()
        return dict(body) if isinstance(body, dict) else {}
    form = await request.form()
    return {k: str(v) for k, v in form.items()}


@app.post("/api/chat.postMessage")
async def chat_post_message(request: Request) -> JSONResponse:
    fault = _maybe_fault("chat.postMessage")
    if fault is not None:
        return fault

    payload = await _read_payload(request)
    channel_id = str(payload.get("channel", ""))
    ch = state.channels.get(channel_id)
    if ch is None:
        return JSONResponse(status_code=200, content={"ok": False, "error": "channel_not_found"})
    if ch.is_archived:
        return JSONResponse(status_code=200, content={"ok": False, "error": "is_archived"})
    if not ch.is_member:
        return JSONResponse(status_code=200, content={"ok": False, "error": "not_in_channel"})

    ts = f"{int(time.time())}.{uuid.uuid4().hex[:6]}"
    msg = {
        "ts": ts,
        "channel": channel_id,
        "text": payload.get("text", ""),
        "blocks": payload.get("blocks", []),
        "thread_ts": payload.get("thread_ts"),
        "created_at": time.time(),
    }
    state.messages.append(msg)
    return JSONResponse(status_code=200, content={"ok": True, "channel": channel_id, "ts": ts, "message": msg})


@app.api_route("/api/conversations.info", methods=["GET", "POST"])
async def conversations_info(request: Request, channel: str | None = None) -> JSONResponse:
    cid = channel
    if not cid:
        payload = await _read_payload(request)
        cid = str(payload.get("channel", ""))
    ch = state.channels.get(cid or "")
    if ch is None:
        return JSONResponse(status_code=200, content={"ok": False, "error": "channel_not_found"})
    return JSONResponse(
        status_code=200,
        content={
            "ok": True,
            "channel": {
                "id": ch.id,
                "name": ch.name,
                "is_private": ch.is_private,
                "is_member": ch.is_member,
                "is_archived": ch.is_archived,
            },
        },
    )


@app.api_route("/api/conversations.list", methods=["GET", "POST"])
async def conversations_list() -> dict[str, Any]:
    return {
        "ok": True,
        "channels": [
            {
                "id": c.id,
                "name": c.name,
                "is_private": c.is_private,
                "is_member": c.is_member,
                "is_archived": c.is_archived,
            }
            for c in state.channels.values()
        ],
    }


@app.post("/api/conversations.create")
async def conversations_create(request: Request) -> JSONResponse:
    payload = await _read_payload(request)
    name = str(payload.get("name", "")).strip().lower()
    if not name:
        return JSONResponse(status_code=200, content={"ok": False, "error": "invalid_name_required"})
    for ch in state.channels.values():
        if ch.name == name:
            return JSONResponse(status_code=200, content={"ok": False, "error": "name_taken"})
    is_private = str(payload.get("is_private", "true")).lower() in {"true", "1"}
    cid = f"C_{uuid.uuid4().hex[:8].upper()}"
    ch = ChannelRecord(id=cid, name=name, is_private=is_private, is_member=True)
    state.channels[cid] = ch
    return JSONResponse(
        status_code=200,
        content={
            "ok": True,
            "channel": {"id": ch.id, "name": ch.name, "is_private": ch.is_private, "is_member": ch.is_member},
        },
    )


@app.api_route("/api/users.lookupByEmail", methods=["GET", "POST"])
async def users_lookup_by_email(request: Request, email: str | None = None) -> JSONResponse:
    target = email
    if not target:
        payload = await _read_payload(request)
        target = str(payload.get("email", ""))
    user = state.users_by_email.get((target or "").lower())
    if user is None:
        return JSONResponse(status_code=200, content={"ok": False, "error": "users_not_found"})
    return JSONResponse(status_code=200, content={"ok": True, "user": user})


@app.post("/_admin/fault-inject")
async def admin_fault_inject(body: FaultInjectRequest) -> dict[str, Any]:
    state.faults[body.endpoint] = FaultConfig(
        status_code=body.status_code,
        error_code=body.error_code,
        retry_after=body.retry_after,
        remaining=body.count,
    )
    return {"ok": True, "endpoint": body.endpoint, "remaining": body.count}


@app.post("/_admin/channels/{channel_id}/membership")
async def admin_set_membership(channel_id: str, is_member: bool = True, is_archived: bool = False) -> dict[str, Any]:
    ch = state.channels.get(channel_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="channel not found")
    ch.is_member = is_member
    ch.is_archived = is_archived
    return {"ok": True, "channel_id": channel_id, "is_member": is_member, "is_archived": is_archived}


@app.get("/_admin/messages")
async def admin_messages(channel: str | None = Query(default=None)) -> dict[str, Any]:
    msgs = [m for m in state.messages if channel is None or m["channel"] == channel]
    return {"ok": True, "count": len(msgs), "messages": msgs}


@app.post("/_admin/reset")
async def admin_reset() -> dict[str, bool]:
    state.reset()
    return {"ok": True}
