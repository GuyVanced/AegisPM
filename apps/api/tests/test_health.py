"""Health and liveness endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from aegispm.main import app


def test_healthz_returns_ok() -> None:
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert resp.headers.get("X-Request-ID", "").startswith("req_")


def test_metrics_returns_prometheus_text() -> None:
    client = TestClient(app)
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "aegis_up 1" in resp.text
