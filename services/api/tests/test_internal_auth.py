"""Every `/internal/*` route refuses callers without the shared token, and refuses everyone
(503) while no token is configured. The route list is enumerated from the live app, so a new
internal route added without `require_internal` fails here instead of shipping open.

Auth runs before any handler, so no payload is needed: a missing/wrong token must answer
401 (or 503 when disabled) before FastAPI even looks at the body.
"""

import re
import uuid

import pytest

from app.config import get_settings
from tests.calls_helpers import INTERNAL

TOKEN = INTERNAL["X-Internal-Token"]


def _internal_routes(app) -> list[tuple[set[str], str]]:
    """(methods, path) for every /internal/* route, incl. FastAPI's _IncludedRouter wrappers."""
    out: list[tuple[set[str], str]] = []
    for r in app.routes:
        if type(r).__name__ == "_IncludedRouter":
            prefix = r.include_context.prefix or ""
            subs = r.original_router.routes
        else:
            prefix, subs = "", [r]
        for sub in subs:
            path = prefix + getattr(sub, "path", "")
            if path.startswith("/internal"):
                out.append((set(getattr(sub, "methods", []) or []), path))
    return sorted(out, key=lambda x: x[1])


def _fill(path: str) -> str:
    """Replace {params} with harmless dummies so routing matches the real handler."""
    return re.sub(r"\{[^}]+\}", lambda m: str(uuid.uuid4()), path)


def _call(client, method: str, path: str, headers: dict | None = None):
    fn = client.get if method == "GET" else client.put if method == "PUT" else client.post
    return fn(_fill(path), headers=headers or {})


@pytest.fixture
def routes(client):
    found = _internal_routes(client.app)
    assert len(found) >= 40, f"expected the full internal surface, got {len(found)}"
    return found


def test_internal_routes_refuse_missing_token(client, routes, internal_token):
    for methods, path in routes:
        for method in methods - {"HEAD", "OPTIONS"}:
            r = _call(client, method, path)
            assert r.status_code == 401, f"{method} {path} without token -> {r.status_code}"


def test_internal_routes_refuse_wrong_token(client, routes, internal_token):
    for methods, path in routes:
        for method in methods - {"HEAD", "OPTIONS"}:
            r = _call(client, method, path, headers={"X-Internal-Token": "not-the-token"})
            assert r.status_code == 401, f"{method} {path} with wrong token -> {r.status_code}"


def test_internal_routes_disabled_without_configured_token(client, routes, monkeypatch):
    monkeypatch.setattr(get_settings(), "internal_api_token", "")
    for methods, path in routes:
        for method in methods - {"HEAD", "OPTIONS"}:
            # Even the "right-looking" header gets 503: with no token configured, internal is off.
            r = _call(client, method, path, headers={"X-Internal-Token": TOKEN})
            assert r.status_code == 503, f"{method} {path} with token unset -> {r.status_code}"
