#!/usr/bin/env python3
"""Black-box HTTPS + fake-slack + RBAC isolation smoke test suite for AegisPM M1."""

from __future__ import annotations

import argparse
import os
import pathlib
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AegisPM M1 smoke test suite")
    parser.add_argument("--base-url", default="https://127.0.0.1:8443")
    parser.add_argument("--ca-cert", default="infra/certs/aegis-root-ca.crt")
    parser.add_argument("--fake-slack-url", default="http://127.0.0.1:9090")
    args = parser.parse_args()

    ca_path = pathlib.Path(args.ca_cert)
    if not ca_path.is_file():
        print(f"SMOKE_FAIL missing CA cert at {ca_path}", file=sys.stderr)
        return 1

    base = args.base_url.rstrip("/")
    slack_base = args.fake_slack_url.rstrip("/")
    seed_pw = os.environ.get("INITIAL_ADMIN_PASSWORD", "AegisDevSeed#2026!")
    passed = 0

    with httpx.Client(base_url=base, verify=str(ca_path), timeout=10.0) as client:
        # 1. /healthz
        r1 = client.get("/healthz")
        assert r1.status_code == 200, f"/healthz -> {r1.status_code}"
        assert r1.json().get("status") == "ok", r1.text
        passed += 1

        # 2. /readyz
        r2 = client.get("/readyz")
        assert r2.status_code == 200, f"/readyz -> {r2.status_code} {r2.text}"
        d2 = r2.json()
        assert d2.get("db") == "ok" and d2.get("migrations") == "current" and d2.get("storage") == "ok", d2
        passed += 1

        # 3. SPA root & OWASP security headers
        r3 = client.get("/")
        assert r3.status_code == 200, f"/ -> {r3.status_code}"
        assert "AegisPM" in r3.text
        for hdr in (
            "strict-transport-security",
            "content-security-policy",
            "x-content-type-options",
            "x-frame-options",
            "referrer-policy",
        ):
            assert hdr in r3.headers, f"Missing security header: {hdr}"
        assert r3.headers["x-content-type-options"] == "nosniff"
        assert r3.headers["x-frame-options"] == "DENY"
        passed += 1

        # 4. /metrics blocked externally by Caddy
        r4 = client.get("/metrics")
        assert r4.status_code == 403, f"/metrics expected 403, got {r4.status_code}"
        passed += 1

        # 5. Setup status reports initialized=True after bootstrap-admin
        r5 = client.get("/api/v1/setup/status")
        assert r5.status_code == 200, f"/api/v1/setup/status -> {r5.status_code}"
        assert r5.json().get("initialized") is True, r5.text
        passed += 1

        # 6. Live login as dev.arjun + strict 404 isolation on non-member DES project
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "dev.arjun@office.local", "password": seed_pw},
        )
        assert login.status_code == 200, f"login failed: {login.status_code} {login.text}"
        assert "__Host-aegis_session" in client.cookies, f"Missing __Host-aegis_session cookie: {client.cookies}"
        core_resp = client.get("/api/v1/projects/CORE")
        assert core_resp.status_code == 200, f"CORE expected 200, got {core_resp.status_code}"
        des_resp = client.get("/api/v1/projects/DES")
        assert des_resp.status_code == 404, f"DES expected 404 isolation, got {des_resp.status_code}"
        passed += 1

    # 7. fake-slack isolation check
    with httpx.Client(base_url=slack_base, timeout=10.0) as fs:
        fs.post("/_admin/reset").raise_for_status()
        auth = fs.get("/api/auth.test")
        assert auth.status_code == 200 and auth.json().get("ok") is True
        post = fs.post("/api/chat.postMessage", json={"channel": "C_CORE_01", "text": "[SMOKE] CORE isolated"})
        assert post.status_code == 200 and post.json().get("ok") is True
        c_core = fs.get("/_admin/messages", params={"channel": "C_CORE_01"}).json()
        c_des = fs.get("/_admin/messages", params={"channel": "C_DES_01"}).json()
        assert c_core["count"] == 1 and c_des["count"] == 0, f"Leak detected: core={c_core}, des={c_des}"
        fs.post("/_admin/reset").raise_for_status()
        passed += 1

    print(f"SMOKE_SUITE_PASS ({passed}/7 assertions passed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
