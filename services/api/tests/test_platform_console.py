"""Owner (platform super-admin) console: access control, plan changes, suspend/unsuspend, health."""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import create_app
from app.models import AuditLog, Role
from tests.helpers import add_user, login, make_org
from tests.phase5 import signup, signup_verified

FAKE_ID = "00000000-0000-0000-0000-000000000001"


def _platform_routes() -> list[tuple[str, str]]:
    spec = create_app().openapi()["paths"]
    out = []
    for path, ops in spec.items():
        if path.startswith("/platform"):
            for method in ops:
                concrete = (
                    re.sub(r"\{[^}]+\}", FAKE_ID, path).replace(FAKE_ID, "growth", 1)
                    if "{code}" in path
                    else re.sub(r"\{[^}]+\}", FAKE_ID, path)
                )
                out.append((method.upper(), concrete))
    return out


def test_route_inventory_is_complete():
    routes = _platform_routes()
    assert len(routes) >= 14  # if a new /platform route appears it is covered by the tests below


@pytest.mark.parametrize("role", [Role.owner, Role.admin, Role.agent, Role.viewer])
def test_org_users_can_never_reach_the_console(role):
    org_id, _ = make_org("Org A", "first@a.com")
    if role == Role.owner:
        client = login("first@a.com")
    else:
        add_user(org_id, f"{role.value}@a.com", role)
        client = login(f"{role.value}@a.com")
    for method, path in _platform_routes():
        r = client.request(method, path, json={})
        assert r.status_code == 403, (role, method, path, r.status_code)
        assert r.json()["detail"] == "platform_owner_only"


def test_self_serve_owner_cannot_reach_console():
    c = signup_verified("self@x.sa", "Self")
    for method, path in _platform_routes():
        assert c.request(method, path, json={}).status_code == 403, (method, path)


def test_anonymous_gets_401():
    c = TestClient(create_app())
    for method, path in _platform_routes():
        assert c.request(method, path, json={}).status_code == 401, (method, path)


def test_org_owner_cannot_promote_anyone_to_platform_owner():
    org_id, _ = make_org("Org A", "owner@a.com")
    uid = add_user(org_id, "agent@a.com", Role.agent)
    owner = login("owner@a.com")
    owner.patch(f"/users/{uid}", json={"is_platform_owner": True})
    owner.post("/users", json={"email": "n@a.com", "password": "0123456789ab", "is_platform_owner": True})
    assert all(not u["is_platform_owner"] for u in owner.get("/users").json())


@pytest.fixture
def root():
    make_org("Platform", "root@nida.sa", platform_owner=True)
    return login("root@nida.sa")


def _org_id(client):
    return client.get("/auth/me").json()["org"]["id"]


def test_console_lists_orgs_with_plan_status_and_usage(root):
    a = signup_verified("a@x.sa", "Clinic A")
    rows = {o["name"]: o for o in root.get("/platform/orgs").json()}
    assert rows["Clinic A"]["status"] == "trialing" and rows["Clinic A"]["plan_code"] == "trial"
    assert rows["Clinic A"]["signup_source"] == "self_serve" and rows["Clinic A"]["owner_email"] == "a@x.sa"
    assert rows["Platform"]["status"] == "none"
    assert [o["name"] for o in root.get("/platform/orgs?q=clinic").json()] == ["Clinic A"]
    detail = root.get(f"/platform/orgs/{_org_id(a)}").json()
    assert detail["billing"]["plan"]["code"] == "trial" and detail["users"][0]["email"] == "a@x.sa"
    assert any(x["action"] == "signup.completed" for x in detail["audit"])


def test_change_plan_overrides_and_audit(root):
    a = signup_verified("a@x.sa", "A")
    org = _org_id(a)
    r = root.put(
        f"/platform/orgs/{org}/subscription",
        json={"plan_code": "scale", "period_days": 30, "limit_overrides": {"minutes": 9000, "seats": None}},
    )
    assert r.status_code == 200, r.text
    s = a.get("/billing/summary").json()
    assert s["status"] == "active" and s["plan"]["code"] == "scale"
    assert s["limits"] == {"minutes": 9000, "lines": 12, "seats": None}
    assert root.put(f"/platform/orgs/{org}/subscription", json={"plan_code": "x"}).status_code == 404
    bad = root.put(
        f"/platform/orgs/{org}/subscription", json={"plan_code": "scale", "limit_overrides": {"cpu": 1}}
    )
    assert bad.status_code == 422
    # extend the trial instead
    root.put(f"/platform/orgs/{org}/subscription", json={"plan_code": "trial", "trial_days": 30})
    assert a.get("/billing/summary").json()["trial_days_left"] >= 29
    with SessionLocal() as db:
        actions = [
            x.action for x in db.execute(select(AuditLog).where(AuditLog.action.like("platform.%"))).scalars()
        ]
    assert actions.count("platform.plan_changed") == 2


def test_suspend_and_unsuspend(root):
    a = signup_verified("a@x.sa", "A")
    org = _org_id(a)
    r = root.post(f"/platform/orgs/{org}/suspend", json={"reason": "unpaid"})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert a.get("/auth/me").status_code == 403  # existing session stops working immediately
    rows = {o["name"]: o for o in root.get("/platform/orgs").json()}
    assert rows["A"]["suspended_reason"] == "unpaid"
    assert root.post(f"/platform/orgs/{_org_id(root)}/suspend", json={}).status_code == 400  # not yourself
    assert root.post(f"/platform/orgs/{org}/unsuspend").json()["is_active"] is True
    assert a.get("/auth/me").status_code == 200
    assert root.post(f"/platform/orgs/{FAKE_ID}/suspend", json={}).status_code == 404


def test_plans_editable_and_health(root):
    plans = root.get("/platform/plans").json()
    assert "trial" in [p["code"] for p in plans]
    r = root.patch("/platform/plans/starter", json={"price_monthly": 34900, "minutes": None})
    assert r.json()["price_monthly"] == 34900 and r.json()["minutes"] is None
    r = root.post(
        "/platform/plans",
        json={
            "code": "clinic-pro",
            "name_ar": "عيادة",
            "name_en": "Clinic Pro",
            "price_monthly": 49900,
            "seats": 5,
        },
    )
    assert r.status_code == 201
    assert (
        root.post("/platform/plans", json={"code": "clinic-pro", "name_ar": "x", "name_en": "x"}).status_code
        == 409
    )
    public = [p["code"] for p in TestClient(create_app()).get("/public/plans").json()]
    assert "clinic-pro" in public
    signup_verified("p@x.sa", "P")
    ov = root.get("/platform/overview").json()
    assert ov["orgs"] == 2 and ov["by_status"]["trialing"] == 1 and ov["by_status"]["none"] == 1
    assert ov["health"]["database"] is True and ov["health"]["billing_provider"] == "fake"


def test_demo_requests_in_console(root):
    TestClient(create_app()).post(
        "/public/demo", json={"name": "Sara", "email": "s@c.sa", "sector": "clinic"}
    )
    rows = root.get("/platform/demo-requests").json()
    assert rows[0]["name"] == "Sara" and rows[0]["status"] == "new"
    assert (
        root.patch(f"/platform/demo-requests/{rows[0]['id']}", json={"status": "contacted"}).json()["status"]
        == "contacted"
    )
    assert root.get("/platform/overview").json()["new_demo_requests"] == 0


def test_payments_log_visible_to_owner_only(root):
    c = signup_verified("pay@x.sa", "Pay")
    inv = c.post("/billing/checkout", json={"plan_code": "starter"}).json()["invoice_id"]
    c.post("/billing/fake-pay", json={"invoice_id": inv})
    events = root.get("/platform/payments").json()
    assert events[0]["outcome"] == "paid" and events[0]["provider"] == "fake"
    assert root.get("/platform/overview").json()["mrr"] == 29900


def test_sector_pack_crud_and_custom_signup_catalog(root):
    defaults = {row["key"]: row for row in root.get("/platform/sector-packs").json()}
    assert defaults["clinic"]["pack"]["name"] == {"ar": "عيادة", "en": "Clinic"}
    assert len(defaults["clinic"]["pack"]["services"]) == 3
    assert defaults["clinic"]["built_in"] is True and defaults["clinic"]["is_active"] is True

    pack = {
        "name": {"ar": "صالون", "en": "Salon"},
        "tone": {"ar": "ودود", "en": "Friendly"},
        "services": [
            {
                "name": {"ar": "قص شعر", "en": "Haircut"},
                "description": {"ar": "قص وتصفيف", "en": "Cut and style"},
                "price": 85,
                "faqs": [
                    {"q": {"ar": "كم السعر؟", "en": "How much?"}, "a": {"ar": "٨٥ ريالًا", "en": "SAR 85"}}
                ],
            }
        ],
        "instructions": [
            {
                "kind": "goal",
                "title": {"ar": "الهدف", "en": "Goal"},
                "body": {"ar": "احجز موعدًا", "en": "Book an appointment"},
            }
        ],
    }
    created = root.post("/platform/sector-packs", json={"key": "salon", "pack": pack})
    assert created.status_code == 201, created.text
    assert created.json()["built_in"] is False
    assert root.post("/platform/sector-packs", json={"key": "salon", "pack": pack}).status_code == 409
    public = {
        row["key"]: row["name"] for row in TestClient(create_app()).get("/public/sectors?locale=en").json()
    }
    assert public["salon"] == "Salon"

    company, response = signup("salon@x.sa", "Salon Co", sector="salon", locale="en")
    assert response.status_code == 201, response.text
    state = company.get("/onboarding").json()
    assert state["sector"] == "salon" and state["services"][0]["name"] == "Haircut"
    assert state["instructions"][0]["title"] == "Goal"

    updated_pack = pack | {"tone": {"ar": "راقي", "en": "Polished"}}
    saved = root.put("/platform/sector-packs/salon", json={"pack": updated_pack}).json()
    assert saved["pack"]["tone"]["en"] == "Polished"
    with SessionLocal() as db:
        actions = {a.action for a in db.query(AuditLog).all()}
    assert "platform.sector_pack_created" in actions

    assert root.delete("/platform/sector-packs/salon").status_code == 204
    assert "salon" not in {
        row["key"] for row in TestClient(create_app()).get("/public/sectors?locale=en").json()
    }
    _, inactive = signup("inactive@x.sa", "Inactive", sector="salon", locale="en")
    assert inactive.status_code == 422 and inactive.json()["detail"] == "unknown_sector"


def test_builtin_clinic_and_hospital_privacy_defaults_remain(root):
    for sector, email in (("clinic", "clinic-default@x.sa"), ("hospital", "hospital-default@x.sa")):
        client, response = signup(email, sector.title(), sector=sector, locale="en")
        assert response.status_code == 201, response.text
        privacy = client.get("/privacy/settings").json()
        assert privacy["sensitive_mode"] is True and privacy["recording_enabled"] is False


def test_sector_pack_validation_rejects_bad_keys_and_content(root):
    assert root.post("/platform/sector-packs", json={"key": "Bad Key", "pack": {}}).status_code == 422
    bad = {
        "key": "invalid-pack",
        "pack": {"name": {"ar": "", "en": "Invalid"}, "tone": {"ar": "A", "en": "B"}},
    }
    assert root.post("/platform/sector-packs", json=bad).status_code == 422
    bad["pack"] = {
        "name": {"ar": "صحيح", "en": "Valid"},
        "tone": {"ar": "هادئ", "en": "Calm"},
        "services": [
            {
                "name": {"ar": "خدمة", "en": "Service"},
                "description": {"ar": "وصف", "en": "Description"},
                "price": -1,
            }
        ],
    }
    assert root.post("/platform/sector-packs", json=bad).status_code == 422


def test_sector_override_is_localized_and_disabled_builtin_cannot_be_selected(root):
    builtins = {row["key"]: row for row in root.get("/platform/sector-packs").json()}
    clinic = builtins["clinic"]["pack"]
    clinic["name"] = {"ar": "عيادة مخصصة", "en": "Custom clinic"}
    clinic["services"][0]["name"] = {"ar": "كشف مخصص", "en": "Custom consultation"}
    clinic["instructions"][0]["title"] = {"ar": "هدف مخصص", "en": "Custom goal"}

    updated = root.put("/platform/sector-packs/clinic", json={"pack": clinic, "is_active": True})
    assert updated.status_code == 200
    assert updated.json()["built_in"] is True
    sectors_en = {
        row["key"]: row["name"] for row in TestClient(create_app()).get("/public/sectors?locale=en").json()
    }
    sectors_ar = {
        row["key"]: row["name"] for row in TestClient(create_app()).get("/public/sectors?locale=ar").json()
    }
    assert sectors_en["clinic"] == "Custom clinic" and sectors_ar["clinic"] == "عيادة مخصصة"

    arabic, response = signup("clinic-ar@x.sa", "Clinic Arabic", sector="clinic", locale="ar")
    english, response_en = signup("clinic-en@x.sa", "Clinic English", sector="clinic", locale="en")
    assert response.status_code == response_en.status_code == 201
    arabic_state = arabic.get("/onboarding").json()
    english_state = english.get("/onboarding").json()
    assert arabic_state["services"][0]["name"] == "كشف مخصص"
    assert arabic_state["instructions"][0]["title"] == "هدف مخصص"
    assert english_state["services"][0]["name"] == "Custom consultation"
    assert set(row["id"] for row in arabic_state["services"]).isdisjoint(
        row["id"] for row in english_state["services"]
    )

    disabled = root.put("/platform/sector-packs/clinic", json={"pack": clinic, "is_active": False})
    assert disabled.status_code == 200 and disabled.json()["is_active"] is False
    assert "clinic" not in {row["key"] for row in TestClient(create_app()).get("/public/sectors").json()}
    _, rejected = signup("clinic-off@x.sa", "Clinic Off", sector="clinic", locale="en")
    assert rejected.status_code == 422 and rejected.json()["detail"] == "unknown_sector"
