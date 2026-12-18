"""Pytest session fixtures: dedicated aegispm_test Postgres database & Windows event loop."""

from __future__ import annotations

import asyncio
import os
import pathlib
import selectors
import subprocess
import sys
from collections.abc import Coroutine, Generator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from aegispm.main import app
from aegispm.shared.config import get_settings
from aegispm.shared.db import reset_db_engine


def _load_env_if_needed() -> None:
    if os.environ.get("DATABASE_URL"):
        return
    repo_root = pathlib.Path(__file__).resolve().parents[3]
    env_vals: dict[str, str] = {}
    for fname in (".env", ".env.secrets"):
        fpath = repo_root / fname
        if fpath.is_file():
            for line in fpath.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s and not s.startswith("#") and "=" in s:
                    k, v = s.split("=", 1)
                    env_vals[k.strip()] = v.strip()
    pg_port = env_vals.get("AEGIS_PG_PORT", "54329")
    db_user = env_vals.get("POSTGRES_USER", "aegis_app")
    db_pass = env_vals.get("DB_PASSWORD", "")
    db_name = env_vals.get("POSTGRES_DB", "aegispm")
    if db_pass:
        os.environ["DATABASE_URL"] = f"postgresql+psycopg://{db_user}:{db_pass}@127.0.0.1:{pg_port}/{db_name}"
        os.environ.setdefault("APP_ENCRYPTION_KEY", env_vals.get("APP_ENCRYPTION_KEY", ""))
        os.environ.setdefault("SESSION_SECRET", env_vals.get("SESSION_SECRET", ""))


_load_env_if_needed()

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def _replace_db_name(dsn: str, new_db: str) -> str:
    base, _old = dsn.rsplit("/", 1)
    return f"{base}/{new_db}"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    base_url = os.environ.get("DATABASE_URL", "")
    if not base_url:
        raise RuntimeError("DATABASE_URL must be set")
    test_url = _replace_db_name(base_url, "aegispm_test")
    sync_admin = _replace_db_name(base_url.replace("postgresql+psycopg://", "postgresql://"), "postgres")

    with psycopg.connect(sync_admin, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = 'aegispm_test'")
        if cur.fetchone() is None:
            cur.execute("CREATE DATABASE aegispm_test")

    api_dir = pathlib.Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["DATABASE_URL"] = test_url
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=api_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Test DB migration failed:\n{res.stdout}\n{res.stderr}"
    return test_url


@pytest.fixture()
def client(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    reset_db_engine()
    with TestClient(app) as tc:
        yield tc
    reset_db_engine()
    get_settings.cache_clear()


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    if sys.platform == "win32":
        return asyncio.run(
            coro,
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
        )
    return asyncio.run(coro)
