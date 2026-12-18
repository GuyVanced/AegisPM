"""Static FastAPI route-auth coverage gate (NFR-010)."""

from __future__ import annotations

from fastapi.routing import APIRoute

from aegispm.main import app
from aegispm.rbac.dependencies import PolicyCheck, get_authenticated_actor

PUBLIC_ALLOWLIST: frozenset[str] = frozenset(
    {
        "/healthz",
        "/readyz",
        "/metrics",
        "/api/docs",
        "/api/docs/oauth2-redirect",
        "/api/redoc",
        "/api/openapi.json",
        "/api/v1/auth/login",
        "/api/v1/auth/redeem-token",
        "/api/v1/setup/status",
        "/api/v1/setup/initialize",
    }
)


def _collect_dep_calls(dependant: object) -> list[object]:
    calls: list[object] = []
    call = getattr(dependant, "call", None)
    if call is not None:
        calls.append(call)
    for sub in getattr(dependant, "dependencies", []):
        calls.extend(_collect_dep_calls(sub))
    return calls


def test_every_non_public_route_has_actor_and_policy_dependency() -> None:
    missing: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path in PUBLIC_ALLOWLIST:
            continue
        calls = _collect_dep_calls(route.dependant)
        has_actor = get_authenticated_actor in calls
        has_policy = any(
            isinstance(getattr(c, "__aegis_policy__", None), PolicyCheck)
            or c is get_authenticated_actor
            and route.path == "/api/v1/auth/csrf"
            for c in calls
        )
        if not (has_actor and has_policy):
            missing.append(f"{','.join(sorted(route.methods or ()))} {route.path}")

    assert not missing, f"Routes missing AuthenticatedActor + PolicyCheck: {missing}"
