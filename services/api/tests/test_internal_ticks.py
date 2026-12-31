"""Scheduled ticks behind the jobs worker: billing (sweep + renewals) and social X polling.
Both run with the fake providers; the auth side is covered for every route (incl. these two)
by test_internal_auth.py's enumeration.
"""

from app.crypto import encrypt
from app.models import SocialAccount
from app.social.platforms import FAKE_SOCIAL, Incoming
from tests.calls_helpers import INTERNAL, scoped
from tests.helpers import make_org


def test_billing_tick_empty_db(client, internal_token):
    r = client.post("/internal/billing/tick", headers=INTERNAL)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sweep"] == {"expired": 0, "past_due": 0, "canceled": 0}
    assert body["renewals"] == {"created": 0, "skipped": 0, "failed": 0}


def test_billing_tick_requires_token(client, internal_token):
    assert client.post("/internal/billing/tick").status_code == 401


def test_social_tick_no_connected_accounts(client, internal_token):
    make_org("No Social Co", "owner@no-social.com")  # a company, but nothing connected
    r = client.post("/internal/social/tick", headers=INTERNAL)
    assert r.status_code == 200, r.text
    assert r.json() == {"orgs": 0, "dms": 0, "comments": 0, "skipped": 0, "errors": 0}


def test_social_tick_polls_connected_x_and_respects_rate_limit(client, internal_token):
    org_id, _ = make_org("X Co", "owner@x-co.com")
    with scoped(org_id) as db:
        db.add(
            SocialAccount(
                platform="x",
                status="connected",
                access_token_enc=encrypt("tok"),
                external_id="x-own",
                handle="shopx",
                meta={},
            )
        )
        db.commit()

    FAKE_SOCIAL.inbox.append(Incoming("comment", "c-1", "u-1", "fan", "nice post"))
    r = client.post("/internal/social/tick", headers=INTERNAL)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["orgs"] == 1 and body["errors"] == 0
    assert body["comments"] == 1  # stored as a comment decision by engine.poll

    # Second tick right away: engine.poll's 90-second per-account limit skips it.
    r2 = client.post("/internal/social/tick", headers=INTERNAL)
    assert r2.json()["skipped"] == 1


def test_social_tick_requires_token(client, internal_token):
    assert client.post("/internal/social/tick").status_code == 401
