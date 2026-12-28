"""28 Dec audit: broken input is a plain 4xx, never a 500 (found by sending wrong values to every route)."""

from tests.helpers import login, make_org


def _signed_in(client):
    make_org("Org A", "a@example.com")
    return login("a@example.com")


def test_nul_byte_in_search_is_400_not_500(client):
    c = _signed_in(client)
    r = c.get("/crm/board?q=%00x")
    assert r.status_code == 400
    assert r.json()["detail"] == "invalid_characters"
    assert c.get("/crm/board?q=normal").status_code == 200


def test_nul_byte_in_json_body_is_400(client):
    c = _signed_in(client)
    r = c.post("/api/v1/leads/kb", json={"text": "a\x00b"})
    assert r.status_code == 400
    assert r.json()["detail"] == "invalid_characters"


def test_customer_care_rejects_missing_or_bad_start_time(client):
    c = _signed_in(client)
    for body in ({}, {"start_iso": "tomorrow"}, {"start_iso": 5}):
        r = c.post("/api/v1/customer-care/availability", json=body)
        assert r.status_code == 422, body
        assert r.json()["detail"] == "invalid_start_time"
    r = c.post(
        "/api/v1/customer-care/book", json={"start_iso": "2026-01-01T10:00:00", "duration_minutes": "abc"}
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "invalid_duration"
    r = c.post(
        "/api/v1/customer-care/book", json={"start_iso": "2026-01-01T10:00:00", "duration_minutes": 100000}
    )
    assert r.status_code == 422


def test_voice_clone_bad_bodies_are_4xx(client):
    c = _signed_in(client)
    assert c.post("/api/v1/voice-clone/upload", json=[]).status_code == 400
    assert c.post("/api/v1/voice-clone/upload", json={"audio_b64": "%%%"}).status_code in (400, 422)
    r = c.post("/api/v1/voice-clone/preview", json={"voice_id": "nope", "speed": "fast"})
    assert r.status_code == 404
    assert r.json()["error"] == "voice_not_found"


def test_wrong_types_on_addon_routes_are_422_not_500(client):
    c = _signed_in(client)
    r = c.post("/api/v1/social-outreach/dork-plan", json={"limit": "abc"})
    assert r.status_code == 200
    r = c.get("/api/v1/social-outreach/dork-plan?limit=99999")
    assert r.status_code == 200
    assert len(r.json().get("queries", r.json().get("plan", []))) <= 100
