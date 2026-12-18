"""Alembic migration round-trip (upgrade -> downgrade -1 -> upgrade) and drift check (NFR-014)."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import psycopg


def _replace_db_name(dsn: str, new_db: str) -> str:
    base, _old = dsn.rsplit("/", 1)
    return f"{base}/{new_db}"


def test_alembic_check_and_roundtrip() -> None:
    base_url = os.environ.get("DATABASE_URL", "")
    if not base_url:
        raise RuntimeError("DATABASE_URL must be set to run Alembic check test")

    api_dir = pathlib.Path(__file__).resolve().parents[1]
    mig_url = _replace_db_name(base_url, "aegispm_mig_test")
    sync_admin = _replace_db_name(base_url.replace("postgresql+psycopg://", "postgresql://"), "postgres")

    with psycopg.connect(sync_admin, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS aegispm_mig_test")
        cur.execute("CREATE DATABASE aegispm_mig_test")

    env = dict(os.environ)
    env["DATABASE_URL"] = mig_url

    try:
        for cmd in (
            ["upgrade", "head"],
            ["downgrade", "-1"],
            ["upgrade", "head"],
            ["check"],
        ):
            res = subprocess.run(  # noqa: S603
                [sys.executable, "-m", "alembic", *cmd],
                cwd=api_dir,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            assert res.returncode == 0, f"alembic {' '.join(cmd)} failed:\n{res.stdout}\n{res.stderr}"
    finally:
        with psycopg.connect(sync_admin, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("DROP DATABASE IF EXISTS aegispm_mig_test")
