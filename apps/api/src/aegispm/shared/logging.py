"""Structured JSON logging with secret scrubbing."""

from __future__ import annotations

import logging
import re
from typing import Any

import structlog
from structlog.types import EventDict, WrappedLogger

_SECRET_KEYS = {"password", "token", "authorization", "cookie", "secret", "app_encryption_key"}
_TOKEN_RE = re.compile(r"(xox[baprs]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+)")


def _scrub_value(val: Any) -> Any:
    if isinstance(val, str):
        return _TOKEN_RE.sub("[REDACTED_SLACK_TOKEN]", val)
    if isinstance(val, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in _SECRET_KEYS else _scrub_value(v)) for k, v in val.items()
        }
    if isinstance(val, list):
        return [_scrub_value(item) for item in val]
    if isinstance(val, tuple):
        return tuple(_scrub_value(item) for item in val)
    return val


def scrub_secrets(_logger: WrappedLogger, _method_name: str, event_dict: EventDict) -> EventDict:
    for k in list(event_dict.keys()):
        if k.lower() in _SECRET_KEYS:
            event_dict[k] = "[REDACTED]"
        else:
            event_dict[k] = _scrub_value(event_dict[k])
    return event_dict


def configure_logging(level: int = logging.INFO) -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            scrub_secrets,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
