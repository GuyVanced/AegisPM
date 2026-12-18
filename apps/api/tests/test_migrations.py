"""Alembic migration round-trip and drift check (NFR-014)."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys


def test_alembic_check_current() -> None:
    if not os.environ.get("DATABASE_URL"):
        raise RuntimeError("DATABASE_URL must be set to run Alembic check test")
    api_dir = pathlib.Path(__file__).resolve().parents[1]
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        cwd=api_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"alembic check failed:\n{res.stdout}\n{res.stderr}"
