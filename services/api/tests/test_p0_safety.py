"""P0 safety fixes (2026-12-28).

* the same number is never rung on two lines at once (campaigns, callbacks, test calls),
* add-on secrets are never left on disk as plain JSON (encrypted database only), old files migrate,
* /google/status gives the app code and return link to the platform owner only,
* call settings: no one-ring keys reach the voice-worker; the ring time is never under 25 s.
"""

import json
import os
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.calls.dialer import run_tick
from app.models import Call, Callback, CampaignLead, OrgAddonSettings
from tests.calls_helpers import INTERNAL, OPEN, FakeDispatcher, add_campaign, add_contacts, add_line, scoped
from tests.helpers import login, make_org

pytestmark = pytest.mark.usefixtures("internal_token")


# ------------------------------------------------------------------ no duplicate dialing
def test_same_number_in_two_campaigns_is_never_called_twice_at_once(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id, "quectel0")
    add_line(org_id, "quectel1")
    [contact] = add_contacts(org_id, 1)
    c1 = add_campaign(org_id, [contact])
    c2 = add_campaign(org_id, [contact])
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert [p["to"] for p in d.originated] == ["+966500000000"]  # one line only
    with scoped(org_id) as db:
        waiting = db.execute(select(CampaignLead).where(CampaignLead.status == "pending")).scalars().all()
        assert len(waiting) == 1 and str(waiting[0].campaign_id) in (c1, c2)
        assert waiting[0].next_attempt_at == OPEN + timedelta(minutes=2)  # retried soon, not blocked
    # Once the first call ended, the other campaign may call.
    client.post(
        f"/internal/calls/{d.originated[0]['call_id']}/events",
        json={"status": "no_answer"},
        headers=INTERNAL,
    )
    run_tick(OPEN + timedelta(minutes=3), d)
    assert len(d.originated) == 2


def test_callback_waits_while_the_number_is_on_a_call(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id, "quectel0")
    add_line(org_id, "quectel1")
    [contact] = add_contacts(org_id, 1)
    add_campaign(org_id, [contact])
    with scoped(org_id) as db:
        db.add(Callback(contact_id=contact, due_at=OPEN - timedelta(minutes=1), source="manual"))
        db.commit()
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert len(d.originated) == 1
    with scoped(org_id) as db:
        cb = db.execute(select(Callback)).scalar_one()
        lead = db.execute(select(CampaignLead)).scalar_one()
        # The callback went first; the campaign lead for the same number waits.
        assert cb.status == "calling" and lead.status == "pending"


def test_test_call_refuses_a_number_already_on_a_call(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id, "quectel0")
    l2 = add_line(org_id, "quectel1")
    add_campaign(org_id, add_contacts(org_id, 1))
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert len(d.originated) == 1
    r = login("owner@org.com").post("/calls/test", json={"line_id": l2, "to": "+966500000000"})
    assert r.status_code == 409 and r.json()["detail"] == "number_on_a_call"
    with scoped(org_id) as db:
        assert len(db.execute(select(Call)).scalars().all()) == 1


# ------------------------------------------------------------------ add-on secrets
def test_addon_secrets_never_stay_on_disk_in_plain_text(client, tmp_path):
    from app.routers import customer_care

    org_id, _ = make_org("Org", "owner@org.com")
    c = login("owner@org.com")
    r = c.post("/api/v1/customer-care/settings", json={"calcom_api_key": "cal_live_SECRET_123"})
    assert r.status_code == 200, r.text
    folder = customer_care._CARE.dir_for(org_id)
    on_disk = os.listdir(folder) if os.path.isdir(folder) else []
    assert "customer_care_settings.json" not in on_disk  # the settings file is gone between calls
    for root, _, files in os.walk(folder):
        for f in files:
            assert b"cal_live_SECRET_123" not in open(os.path.join(root, f), "rb").read()
    with scoped(org_id) as db:
        row = db.execute(
            select(OrgAddonSettings).where(OrgAddonSettings.addon == "customer_care")
        ).scalar_one()
        assert "enc" in row.data and "files" not in row.data
        assert "cal_live_SECRET_123" not in json.dumps(row.data)
    # Still works: the saved key is used (masked on screen) after the files were wiped.
    customer_care._CARE.reset()
    got = c.get("/api/v1/customer-care/settings").json()
    assert got.get("calcom_api_key") and got["calcom_api_key"] != "cal_live_SECRET_123"


def test_old_plain_secret_files_are_moved_into_the_encrypted_store(client):
    from app.routers import customer_care

    org_id, _ = make_org("Org", "owner@org.com")
    customer_care._CARE.reset()
    folder = customer_care._CARE.dir_for(org_id)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "customer_care_settings.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"calcom_api_key": "cal_old_PLAIN_9"}, fh)
    got = login("owner@org.com").get("/api/v1/customer-care/settings").json()
    assert got.get("calcom_api_key")  # kept (masked)
    assert not os.path.exists(path)  # the plain file is gone
    with scoped(org_id) as db:
        row = db.execute(
            select(OrgAddonSettings).where(OrgAddonSettings.addon == "customer_care")
        ).scalar_one()
        assert "enc" in row.data and "cal_old_PLAIN_9" not in json.dumps(row.data)


# ------------------------------------------------------------------ Google status
def test_google_status_hides_setup_details_from_companies(client):
    make_org("Acme", "owner@acme.com")
    make_org("Nida HQ", "root@nida.sa", platform_owner=True)
    s = login("owner@acme.com").get("/google/status").json()
    assert s["client_id"] == "" and s["redirect_uri"] == "" and s["can_set_platform"] is False
    root = login("root@nida.sa").get("/google/status").json()
    assert root["can_set_platform"] is True and root["redirect_uri"].endswith("/api/google/oauth/callback")


# ------------------------------------------------------------------ call settings reaching the line
def test_call_settings_api_has_no_one_ring_and_a_full_ring_time(client):
    make_org("Org", "owner@org.com")
    c = login("owner@org.com")
    s = c.get("/call-intelligence/settings").json()["settings"]
    assert not any(k.startswith("one_ring") for k in s)
    assert s["fast_ring_timeout_s"] == 45.0 and s["hangup_on_not_interested"] is False
    out = c.post(
        "/call-intelligence/settings", json={"fast_ring_timeout_s": 12, "one_ring_hangup_enabled": True}
    )
    got = out.json()["settings"]
    assert got["fast_ring_timeout_s"] == 25.0 and "one_ring_hangup_enabled" not in got
    assert "one_ring" not in json.dumps(c.post("/call-intelligence/dial-eval", json={}).json())
