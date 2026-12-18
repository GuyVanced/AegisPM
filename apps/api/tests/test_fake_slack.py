"""Offline unit tests for tools/fake-slack isolation and fault injection."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
from typing import Any

from fastapi.testclient import TestClient


def _load_fake_slack_app() -> Any:
    root = pathlib.Path(__file__).resolve().parents[3]
    app_path = root / "tools" / "fake-slack" / "src" / "fake_slack" / "app.py"
    spec = importlib.util.spec_from_file_location("fake_slack_app", app_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fake_slack_app"] = mod
    spec.loader.exec_module(mod)
    return mod.app


def test_fake_slack_channel_isolation_and_fault_injection() -> None:
    fs_app = _load_fake_slack_app()
    client = TestClient(fs_app)
    client.post("/_admin/reset")

    auth = client.get("/api/auth.test")
    assert auth.status_code == 200
    assert auth.json()["ok"] is True

    # Post to CORE private channel only
    post = client.post("/api/chat.postMessage", json={"channel": "C_CORE_01", "text": "CORE-1 blocked"})
    assert post.status_code == 200
    assert post.json()["ok"] is True

    core_msgs = client.get("/_admin/messages", params={"channel": "C_CORE_01"}).json()
    des_msgs = client.get("/_admin/messages", params={"channel": "C_DES_01"}).json()
    assert core_msgs["count"] == 1
    assert des_msgs["count"] == 0

    # Fault inject 429 Retry-After
    client.post(
        "/_admin/fault-inject",
        json={
            "endpoint": "chat.postMessage",
            "status_code": 429,
            "error_code": "ratelimited",
            "retry_after": 3,
            "count": 1,
        },
    )
    rl = client.post("/api/chat.postMessage", json={"channel": "C_CORE_01", "text": "retry me"})
    assert rl.status_code == 429
    assert rl.headers.get("Retry-After") == "3"

    # Subsequent call recovers
    ok = client.post("/api/chat.postMessage", json={"channel": "C_CORE_01", "text": "recovered"})
    assert ok.status_code == 200
    assert ok.json()["ok"] is True
