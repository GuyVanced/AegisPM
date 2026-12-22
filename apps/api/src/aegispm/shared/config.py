"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AegisPM"
    app_env: str = "dev"
    app_version: str = "0.4.0-m4"
    app_git_sha: str = "dev"
    app_base_url: str = "https://127.0.0.1:8443"

    database_url: str = "postgresql+psycopg://aegis_app:devpass@localhost:54329/aegispm"
    app_encryption_key: str = ""
    session_secret: str = ""

    blob_storage_dir: Path = Path("/var/lib/aegispm/blobs")
    org_name: str = "Office Engineering"
    org_default_timezone: str = "Asia/Kathmandu"

    initial_admin_email: str = "admin@office.local"
    initial_admin_name: str = "System Admin"
    initial_admin_password: str = ""

    slack_mode: str = "fake"
    slack_api_base_url: str = "http://fake-slack:9090/api"
    slack_socket_url: str = "ws://fake-slack:9090/ws/socket-mode"
    slack_bot_token: str = ""
    slack_app_token: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
