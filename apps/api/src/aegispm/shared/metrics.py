"""In-process Prometheus metrics collector and error redaction helpers (zero domain imports)."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict

_START_TIME = time.monotonic()
_LOCK = threading.Lock()
_HTTP_REQUESTS: dict[tuple[str, str], int] = defaultdict(int)
_HTTP_DURATION_SUM: dict[str, float] = defaultdict(float)
_HTTP_DURATION_COUNT: dict[str, int] = defaultdict(int)

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"xox[abp]-[A-Za-z0-9-]+"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"xapp-[A-Za-z0-9-]+"), "[REDACTED_SLACK_APP_TOKEN]"),
    (re.compile(r"aegis_pat_[A-Za-z0-9_-]+"), "[REDACTED_PAT]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.IGNORECASE), "Bearer [REDACTED]"),
    (
        re.compile(r"(password|passwd|secret|token|cookie)\s*[:=]\s*[^\s,;]+", re.IGNORECASE),
        r"\1=[REDACTED]",
    ),
]


def redact_error_message(raw: str) -> str:
    cleaned = raw.strip()
    for pattern, repl in _SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned[:1000]


def process_uptime_seconds() -> float:
    return round(max(0.0, time.monotonic() - _START_TIME), 2)


def record_http_request(method: str, status_code: int, duration_seconds: float) -> None:
    status_class = f"{status_code // 100}xx"
    m = method.upper()
    with _LOCK:
        _HTTP_REQUESTS[(m, status_class)] += 1
        _HTTP_DURATION_SUM[m] += max(0.0, duration_seconds)
        _HTTP_DURATION_COUNT[m] += 1


def render_prometheus_metrics(
    *,
    app_version: str,
    git_sha: str,
    outbox_counts: dict[str, int],
    error_count: int,
) -> str:
    lines = [
        "# HELP aegis_up Process up indicator",
        "# TYPE aegis_up gauge",
        "aegis_up 1",
        "# HELP aegis_info Build metadata",
        "# TYPE aegis_info gauge",
        f'aegis_info{{version="{app_version}",git_sha="{git_sha}"}} 1',
        "# HELP aegis_uptime_seconds API process uptime in seconds",
        "# TYPE aegis_uptime_seconds gauge",
        f"aegis_uptime_seconds {process_uptime_seconds()}",
        "# HELP aegis_outbox_queue_depth Current Slack outbox rows by status",
        "# TYPE aegis_outbox_queue_depth gauge",
    ]
    for status in ("pending", "retrying", "dlq", "config_error"):
        lines.append(f'aegis_outbox_queue_depth{{status="{status}"}} {outbox_counts.get(status, 0)}')

    lines.extend(
        [
            "# HELP aegis_app_errors_unique Unique deduplicated unhandled application errors",
            "# TYPE aegis_app_errors_unique gauge",
            f"aegis_app_errors_unique {error_count}",
            "# HELP aegis_http_requests_total Total HTTP requests handled by status class",
            "# TYPE aegis_http_requests_total counter",
        ]
    )
    with _LOCK:
        for (method, status_class), count in sorted(_HTTP_REQUESTS.items()):
            lines.append(
                f'aegis_http_requests_total{{method="{method}",status_class="{status_class}"}} {count}'
            )
        lines.extend(
            [
                "# HELP aegis_http_request_duration_seconds_sum Cumulative HTTP request duration",
                "# TYPE aegis_http_request_duration_seconds_sum counter",
            ]
        )
        for method, total_dur in sorted(_HTTP_DURATION_SUM.items()):
            lines.append(
                f'aegis_http_request_duration_seconds_sum{{method="{method}"}} {total_dur:.6f}'
            )
        lines.extend(
            [
                "# HELP aegis_http_request_duration_seconds_count Total HTTP requests timed",
                "# TYPE aegis_http_request_duration_seconds_count counter",
            ]
        )
        for method, cnt in sorted(_HTTP_DURATION_COUNT.items()):
            lines.append(f'aegis_http_request_duration_seconds_count{{method="{method}"}} {cnt}')

    return "\n".join(lines) + "\n"
