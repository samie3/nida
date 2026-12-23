"""Dec 23 audit: Call Intelligence sign-in and roles, "don't call me" always ends the call,
and the One-Ring result carries both `hangup_now` and `hangup`."""

from fastapi.testclient import TestClient

from app.call_intelligence_ava import evaluate_one_ring_cutoff, evaluate_smart_disqualification
from app.main import create_app
from app.models import Role
from tests.helpers import add_user, login, make_org


def test_call_intelligence_needs_sign_in():
    anon = TestClient(create_app())
    assert anon.get("/call-intelligence/settings").status_code == 401
    assert anon.post("/call-intelligence/settings", json={"one_ring_hangup_enabled": True}).status_code == 401
    assert anon.get("/call-intelligence/onboarding/status").status_code == 401


def test_call_intelligence_viewer_cannot_change_and_orgs_stay_apart():
    org_a, _ = make_org("Org A", "owner@a.com")
    make_org("Org B", "owner@b.com")
    add_user(org_a, "viewer@a.com", Role.viewer)
    viewer = login("viewer@a.com")
    owner_a = login("owner@a.com")
    owner_b = login("owner@b.com")

    r = viewer.get("/call-intelligence/settings")
    assert r.status_code == 200 and r.json()["settings"]["one_ring_hangup_enabled"] is False
    assert viewer.post("/call-intelligence/settings", json={"one_ring_hangup_enabled": True}).status_code == 403

    r = owner_a.post("/call-intelligence/settings", json={"one_ring_hangup_enabled": True})
    assert r.status_code == 200 and r.json()["settings"]["one_ring_hangup_enabled"] is True
    assert owner_b.get("/call-intelligence/settings").json()["settings"]["one_ring_hangup_enabled"] is False


def test_onboarding_steps_report_ready():
    make_org("Org A", "owner@a.com")
    body = login("owner@a.com").get("/call-intelligence/onboarding/status").json()
    by_id = {s["id"]: s for s in body["steps"]}
    assert by_id["hardware"]["ready"] is (body["counts"]["lines"] > 0)
    assert by_id["kb_leads"]["ready"] is (body["counts"]["contacts"] > 0)


def test_refusal_with_question_keeps_call_but_do_not_call_always_ends_it():
    assert evaluate_smart_disqualification("غير مهتم بس كم السعر؟")["should_hangup"] is False
    assert evaluate_smart_disqualification("غير مهتم شكرا لا تتصل")["should_hangup"] is True
    assert evaluate_smart_disqualification("غير مهتم ولا تتصل علي مرة ثانية، كم السعر؟")["should_hangup"] is True
    assert evaluate_smart_disqualification("not interested, don't call me again. how much?")["should_hangup"] is True


def test_one_ring_result_has_both_keys():
    on = {"one_ring_hangup_enabled": True, "one_ring_duration_s": 4.5, "one_ring_alert_hold_s": 1.8}
    res = evaluate_one_ring_cutoff(dial_elapsed_s=4.6, clcc_state=3, settings=on, alert_elapsed_s=2.0)
    assert res["hangup_now"] is True and res["hangup"] is True
    off = evaluate_one_ring_cutoff(dial_elapsed_s=5.0, clcc_state=3, settings={"one_ring_hangup_enabled": False})
    assert off["hangup_now"] is False and off["hangup"] is False
