"""Phone-line protection, tested with the pretend voice-worker (FakeDispatcher) and pretend SIM Box:

* 3.10 missed inbound call -> the AI calls back on the next dialer tick (all call rules apply)
* P0   campaign review: low answer rate / errors -> the campaign pauses for a person to review (no SIM
       rest, no moving calls to other lines); a SIM the carrier blocks is taken out of service
* 3.14 watchdog: voice-worker down, SIM Box silent, modem not registered (restart), stuck calls
* 1.8  voicemail: context carries the campaign's action + message; a voicemail result updates the lead
* 1.9  the voice-worker can fetch the agent's sounds for a call (same company only)
"""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.calls import watchdog
from app.calls.dialer import run_tick
from app.messaging.channels import FAKE_OUTBOX
from app.models import (
    Call,
    Callback,
    CampaignLead,
    Consent,
    Contact,
    DncEntry,
    Notification,
    PhoneSettings,
    Role,
    SimLine,
    WatchdogIncident,
)
from tests.calls_helpers import (
    ASR,
    INTERNAL,
    LATE,
    OPEN,
    FakeDispatcher,
    add_campaign,
    add_contacts,
    add_line,
    local,
    scoped,
)
from tests.helpers import add_user, login, make_org

pytestmark = pytest.mark.usefixtures("internal_token")


def _inbound(client, number="0551234567", device="quectel0"):
    r = client.post(
        "/internal/calls/inbound", json={"device": device, "from_number": number}, headers=INTERNAL
    )
    assert r.status_code == 200, r.text
    return r.json()


def _event(client, call_id, status, **kw):
    r = client.post(f"/internal/calls/{call_id}/events", json={"status": status, **kw}, headers=INTERNAL)
    assert r.status_code == 200, r.text
    return r.json()


def _callbacks(org_id):
    with scoped(org_id) as db:
        return list(db.execute(select(Callback).order_by(Callback.due_at)).scalars())


def _settings(org_id, **values):
    from app.calls.alerts import get_phone_settings

    with scoped(org_id) as db:
        s = get_phone_settings(db)
        for k, v in values.items():
            setattr(s, k, v)
        db.commit()


# ============================================================ 3.10 missed call -> callback
def test_missed_inbound_call_is_called_back_on_the_next_dialer_tick(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    res = _inbound(client)
    assert res["action"] == "answer"
    # The audio never connected (e.g. the caller hung up while it was connecting).
    _event(client, res["call_id"], "failed", end_reason="audio_never_connected", hangup_by="system")
    [cb] = _callbacks(org_id)
    assert (cb.source, cb.status, cb.due_at) == ("missed_call", "pending", OPEN)
    d = FakeDispatcher()
    run_tick(OPEN + timedelta(seconds=10), d)  # the dialer ticks every 10 s: well within 60 s
    assert len(d.originated) == 1
    payload = d.originated[0]
    assert payload["to"] == "+966551234567"
    with scoped(org_id) as db:
        call = db.get(Call, payload["call_id"])
        assert call.callback_id == cb.id and call.direction == "out"
        assert call.flags["call_reason"] == "مكالمتك الفائتة لنا"
        assert db.get(Callback, cb.id).status == "calling"
    _event(client, payload["call_id"], "in_progress")
    _event(client, payload["call_id"], "completed", hangup_by="ai", duration=40)
    assert _callbacks(org_id)[0].status == "done"


def test_answered_inbound_conversation_and_stop_all_are_not_missed(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    res = _inbound(client)
    _event(client, res["call_id"], "in_progress")
    transcript = [{"role": "agent", "text": "أهلاً"}, {"role": "customer", "text": "أبي أسأل"}]
    _event(client, res["call_id"], "completed", hangup_by="customer", duration=60, transcript=transcript)
    res2 = _inbound(client, "0559999999")
    _event(client, res2["call_id"], "in_progress")
    _event(client, res2["call_id"], "completed", end_reason="stop_all", hangup_by="system", duration=2)
    assert _callbacks(org_id) == []
    # Answered, but the caller hung up before saying anything (2 s): that one IS called back.
    res3 = _inbound(client, "0558888888")
    _event(client, res3["call_id"], "in_progress")
    _event(client, res3["call_id"], "completed", hangup_by="customer", duration=2, transcript=[])
    assert [c.source for c in _callbacks(org_id)] == ["missed_call"]


def test_one_missed_callback_per_number_per_window(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    _settings(org_id, missed_call_window_minutes=30)
    for _ in range(2):  # two missed calls in a row while the first callback still waits
        res = _inbound(client)
        _event(client, res["call_id"], "no_answer")
    assert len(_callbacks(org_id)) == 1
    d = FakeDispatcher()
    run_tick(OPEN, d)
    _event(client, d.originated[0]["call_id"], "no_answer")  # we couldn't reach them: no retry
    [cb] = _callbacks(org_id)
    assert cb.status == "canceled"
    at(OPEN + timedelta(minutes=10))
    res = _inbound(client)
    _event(client, res["call_id"], "no_answer")
    assert len(_callbacks(org_id)) == 1  # still inside the 30-minute window
    at(OPEN + timedelta(minutes=31))
    res = _inbound(client)
    _event(client, res["call_id"], "no_answer")
    assert len(_callbacks(org_id)) == 2


def test_missed_callback_respects_dnc_revoked_consent_and_the_switch(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    with scoped(org_id) as db:
        db.add(DncEntry(phone="+966551111111", reason="asked", source="manual"))
        c = Contact(full_name="Revoked", phone="+966552222222")
        db.add(c)
        db.flush()
        db.add(Consent(contact_id=c.id, channel="call", status="revoked", proof="sms"))
        db.commit()
    for number in ("0551111111", "0552222222"):
        res = _inbound(client, number)
        _event(client, res["call_id"], "failed", end_reason="audio_never_connected")
    assert _callbacks(org_id) == []
    _settings(org_id, missed_call_callback=False)
    res = _inbound(client, "0553333333")
    _event(client, res["call_id"], "no_answer")
    assert _callbacks(org_id) == []


def test_missed_callback_waits_for_prayer_and_allowed_hours(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    at(ASR)  # during the Asr pause
    res = _inbound(client)
    _event(client, res["call_id"], "no_answer")
    d = FakeDispatcher()
    run_tick(ASR + timedelta(seconds=10), d)
    assert d.originated == []
    run_tick(local(2026, 12, 9, 15, 50), d)  # after the pause
    assert len(d.originated) == 1
    # Late at night: kept for the morning, never dialed outside the allowed hours.
    org2, _ = make_org("Org2", "owner@org2.com")
    add_line(org2, "quectel9", box="box2")
    at(LATE)
    r = client.post(
        "/internal/calls/inbound",
        json={"box": "box2", "device": "quectel9", "from_number": "0554444444"},
        headers=INTERNAL,
    ).json()
    _event(client, r["call_id"], "no_answer")
    d2 = FakeDispatcher()
    run_tick(LATE + timedelta(seconds=10), d2)
    assert d2.originated == []
    run_tick(local(2026, 12, 10, 9, 30), d2)
    assert [p["to"] for p in d2.originated] == ["+966554444444"]


def test_missed_callback_respects_daily_sim_cap_and_needs_an_outbound_line(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id, daily_cap=1)
    with scoped(org_id) as db:
        line = db.execute(select(SimLine)).scalar_one()
        db.add(Call(direction="out", status="completed", line_id=line.id, remote_number="+966500000000"))
        db.commit()
    res = _inbound(client)
    _event(client, res["call_id"], "no_answer")
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert d.originated == []  # the SIM's daily cap is used up
    assert _callbacks(org_id)[0].status == "pending"


def test_outbound_only_line_and_dialplan_fallback_record_missed_calls(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id, direction="outbound")
    add_line(org_id, "quectel1")
    res = _inbound(client)
    assert res == {"action": "reject", "reason": "line_not_inbound"}
    # The voice-worker was unreachable: Asterisk reports the missed call straight to the API.
    r = client.get(
        "/internal/calls/missed",
        params={"device": "quectel1", "box": "main", "from": "0556666666"},
        headers=INTERNAL,
    )
    assert r.status_code == 200 and r.text == "ok"
    assert client.post("/internal/calls/missed", json={"device": "nope"}, headers=INTERNAL).json() == {
        "ok": False,
        "reason": "unknown_line",
    }
    assert client.post("/internal/calls/missed", json={"device": "quectel1"}).status_code == 401
    with scoped(org_id) as db:
        calls = list(db.execute(select(Call).where(Call.direction == "in")).scalars())
        assert sorted(c.end_reason for c in calls) == ["line_outbound_only", "voice_worker_unreachable"]
        assert {c.status for c in calls} == {"no_answer"}
    assert len(_callbacks(org_id)) == 2
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert len(d.originated) == 2


def test_stop_all_blocks_missed_callbacks(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    res = _inbound(client)
    _event(client, res["call_id"], "no_answer")
    with scoped(org_id) as db:
        from app.compliance.engine import get_settings

        get_settings(db).calls_paused = True
        db.commit()
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert d.originated == []
    assert _inbound(client) == {"action": "reject", "reason": "stopped"}


# ============================================================ campaign review (replaced the 3.9 SIM rest)
def _history(
    org_id,
    line_id,
    answered: int,
    missed: int,
    end=OPEN,
    campaign_id=None,
    status_missed="no_answer",
    reason=None,
):
    with scoped(org_id) as db:
        for i in range(answered + missed):
            ok = i < answered
            db.add(
                Call(
                    direction="out",
                    status="completed" if ok else status_missed,
                    end_reason=None if ok else reason,
                    line_id=line_id,
                    campaign_id=campaign_id,
                    remote_number=f"+96659900{i:04d}",
                    answered_at=end - timedelta(minutes=60 - i) if ok else None,
                    ended_at=end - timedelta(minutes=60 - i),
                )
            )
        db.commit()


def _campaign(org_id, camp_id):
    from app.models import Campaign

    with scoped(org_id) as db:
        c = db.get(Campaign, camp_id)
        return c.status, c.paused_reason


def test_low_answer_rate_pauses_the_campaign_for_review_and_never_moves_calls(client, at):
    """P0: a low answer rate pauses the *campaign* for a person to review; no line rests and no call
    moves to another SIM."""
    org_id, _ = make_org("Org", "owner@org.com")
    a = add_line(org_id, "quectel0")
    add_line(org_id, "quectel1")
    _settings(org_id, alert_whatsapp=["+966500000001"], alert_emails=["boss@org.com"])
    camp = add_campaign(org_id, add_contacts(org_id, 5), started_at=OPEN - timedelta(hours=2))
    _history(org_id, a, answered=2, missed=18, campaign_id=camp)  # 10 %
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert d.originated == []  # nothing placed on any line
    assert _campaign(org_id, camp) == ("paused", "low_answer_rate")
    with scoped(org_id) as db:
        assert all(ln.rested_until is None for ln in db.execute(select(SimLine)).scalars())
        [note] = db.execute(select(Notification)).scalars().all()
        assert "Test" in note.title and note.link == "/campaigns"
        assert "10" in note.body
        inc = db.execute(select(WatchdogIncident)).scalar_one()
        assert (inc.kind, inc.target, inc.status) == ("campaign_review", camp, "open")
    assert [m.to for m in FAKE_OUTBOX.items if m.channel == "whatsapp"] == ["+966500000001"]
    # Next tick: still paused, no second alert, still nothing dialled.
    run_tick(OPEN + timedelta(minutes=5), d)
    assert d.originated == []
    with scoped(org_id) as db:
        assert db.execute(select(func.count()).select_from(Notification)).scalar_one() == 1
    # A person reviews and starts it again: fresh sample (old calls no longer count), calls go out.
    at(OPEN + timedelta(minutes=10))
    r = login("owner@org.com").post(f"/campaigns/{camp}/start")
    assert r.status_code == 200, r.text
    run_tick(OPEN + timedelta(minutes=10), d)
    assert len(d.originated) == 1 and _campaign(org_id, camp) == ("running", None)
    with scoped(org_id) as db:
        assert db.execute(select(WatchdogIncident)).scalar_one().status == "resolved"


def test_low_answer_rate_needs_a_minimum_sample_and_can_be_switched_off(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    line = add_line(org_id)
    camp = add_campaign(org_id, add_contacts(org_id, 3), started_at=OPEN - timedelta(hours=2))
    _history(org_id, line, answered=0, missed=14, campaign_id=camp)  # 0 % but only 14 calls (minimum 15)
    run_tick(OPEN, FakeDispatcher())
    assert _campaign(org_id, camp)[0] == "running"
    _settings(org_id, reputation_enabled=False)
    _history(org_id, line, answered=0, missed=5, campaign_id=camp, end=OPEN - timedelta(minutes=1))
    run_tick(OPEN + timedelta(minutes=5), FakeDispatcher())
    assert _campaign(org_id, camp)[0] == "running"
    _settings(org_id, reputation_enabled=True)
    run_tick(OPEN + timedelta(minutes=10), FakeDispatcher())
    assert _campaign(org_id, camp) == ("paused", "low_answer_rate")


def test_error_streak_pauses_the_campaign_with_a_reason(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    line = add_line(org_id)
    camp = add_campaign(org_id, add_contacts(org_id, 3), started_at=OPEN - timedelta(hours=2))
    _history(
        org_id, line, answered=0, missed=5, campaign_id=camp, status_missed="failed", reason="line_error"
    )
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert d.originated == [] and _campaign(org_id, camp) == ("paused", "too_many_errors")
    got = {c["id"]: c for c in login("owner@org.com").get("/campaigns").json()}
    assert got[camp]["paused_reason"] == "too_many_errors"  # the screen shows why


def test_old_sim_rest_is_lifted_and_old_answer_rate_rule_rests_nothing(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    line = add_line(org_id, rested_until=OPEN + timedelta(hours=5), rest_reason="low_answer_rate")
    _history(org_id, line, answered=0, missed=20)  # no campaign: a line is never rested for it
    add_campaign(org_id, add_contacts(org_id, 1))
    d = FakeDispatcher()
    run_tick(OPEN, d)
    assert len(d.originated) == 1
    with scoped(org_id) as db:
        assert db.get(SimLine, line).rested_until is None


def test_barred_sim_is_taken_out_of_service_and_the_admin_is_told(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_user(org_id, "viewer@org.com", Role.viewer)
    a = add_line(org_id, "quectel0")
    add_campaign(org_id, add_contacts(org_id, 3))
    d = FakeDispatcher()
    run_tick(OPEN, d)
    [first] = d.originated
    assert first["line"]["device"] == "quectel0"
    _event(client, first["call_id"], "failed", end_reason="line_barred", hangup_by="system")
    with scoped(org_id) as db:
        line = db.get(SimLine, a)
        assert line.rest_reason == "sim_restricted"
        [inc] = db.execute(select(WatchdogIncident)).scalars().all()
        assert inc.kind == "sim_restricted" and inc.status == "open"
        assert len(db.execute(select(Notification)).scalars().all()) == 1
    run_tick(OPEN + timedelta(minutes=5), d)
    assert len(d.originated) == 1  # nothing more on the blocked line, and no other line takes over
    at(OPEN + timedelta(minutes=5))
    rows = {r["device"]: r for r in login("owner@org.com").get("/lines").json()}
    assert rows["quectel0"]["restricted"] is True and rows["quectel0"]["health"] == "red"
    assert rows["quectel0"]["resting"] is False
    # Only an admin can put it back ("Check again").
    assert login("viewer@org.com").post(f"/lines/{a}/wake").status_code == 403
    r = login("owner@org.com").post(f"/lines/{a}/wake")
    assert r.status_code == 200 and r.json()["restricted"] is False
    run_tick(OPEN + timedelta(minutes=6), d)
    assert len(d.originated) == 2


def test_modem_error_saying_the_sim_is_refused_marks_the_line(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    a = add_line(org_id, "quectel0")
    r = client.post(
        "/internal/lines/heartbeat",
        json={
            "devices": [
                {
                    "device": "quectel0",
                    "status": "online",
                    "error": "registration denied: Registration denied",
                }
            ]
        },
        headers=INTERNAL,
    )
    assert r.status_code == 200, r.text
    with scoped(org_id) as db:
        assert db.get(SimLine, a).rest_reason == "sim_restricted"
    # A healthy report afterwards does not quietly bring it back.
    client.post(
        "/internal/lines/heartbeat",
        json={"devices": [{"device": "quectel0", "status": "online"}]},
        headers=INTERNAL,
    )
    with scoped(org_id) as db:
        assert db.get(SimLine, a).rest_reason == "sim_restricted"


def test_restriction_reasons():
    from app.calls.reputation import restriction_from_error

    assert restriction_from_error("Call barred") == "barred"
    assert restriction_from_error("operator determined barring") == "barred"
    assert restriction_from_error("registration denied: x") == "registration_denied"
    assert restriction_from_error("SIM PUK required") == "sim_blocked"
    assert restriction_from_error("Not connected") is None and restriction_from_error(None) is None


def test_protection_settings_api(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_user(org_id, "viewer@org.com", Role.viewer)
    owner = login("owner@org.com")
    got = owner.get("/lines/protection").json()
    assert got["missed_call_callback"] is True and got["missed_call_window_minutes"] == 60
    assert (got["reputation_min_answer_rate"], got["reputation_min_sample"]) == (25, 15)
    r = owner.put(
        "/lines/protection",
        json={
            "missed_call_window_minutes": 45,
            "reputation_min_answer_rate": 30,
            "alert_whatsapp": ["0501234567", ""],
            "alert_emails": ["Boss@Org.com "],
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["alert_whatsapp"] == ["+966501234567"] and r.json()["alert_emails"] == ["boss@org.com"]
    assert owner.put("/lines/protection", json={"alert_whatsapp": ["hello"]}).status_code == 422
    assert owner.put("/lines/protection", json={"reputation_min_answer_rate": 0}).status_code == 422
    assert (
        owner.put(
            "/lines/protection", json={"reputation_min_sample": 50, "reputation_window_calls": 20}
        ).status_code
        == 422
    )
    viewer = login("viewer@org.com")
    assert viewer.get("/lines/protection").status_code == 200
    assert viewer.put("/lines/protection", json={"missed_call_callback": False}).status_code == 403
    with scoped(org_id) as db:
        assert db.execute(select(PhoneSettings)).scalar_one().missed_call_window_minutes == 45


# ============================================================ 3.14 watchdog
class FakeControl:
    def __init__(self, ok=True):
        self.calls: list[tuple[str, str]] = []
        self.ok = ok

    def restart(self, line, mode):
        self.calls.append((line.device, mode))
        return self.ok, "done"


def _seen(org_id, line_id, at_time, **kw):
    with scoped(org_id) as db:
        line = db.get(SimLine, line_id)
        line.last_seen_at = at_time
        for k, v in kw.items():
            setattr(line, k, v)
        db.commit()


def _incidents(org_id, status=None):
    with scoped(org_id) as db:
        q = select(WatchdogIncident)
        if status:
            q = q.where(WatchdogIncident.status == status)
        return list(db.execute(q).scalars())


def _notes(org_id):
    with scoped(org_id) as db:
        return [n.title for n in db.execute(select(Notification).order_by(Notification.created_at)).scalars()]


def test_watchdog_voice_worker_down_alerts_once_then_resolves(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    line = add_line(org_id)
    _seen(org_id, line, OPEN)
    _settings(org_id, alert_whatsapp=["+966500000001"])
    d = FakeDispatcher()
    for minute in range(5):  # down for five minutes: ONE alert
        _seen(org_id, line, OPEN + timedelta(minutes=minute))
        res = watchdog.run({"ok": False, "error": "connect refused"}, OPEN + timedelta(minutes=minute), d)
        assert res["orgs"] == 1
    [inc] = _incidents(org_id, "open")
    assert inc.kind == "voice_worker_down" and inc.count == 5
    assert len(_notes(org_id)) == 1
    assert len([m for m in FAKE_OUTBOX.items if m.channel == "whatsapp"]) == 1
    ok = {"ok": True, "transport": "fake", "calls": []}
    _seen(org_id, line, OPEN + timedelta(minutes=6))
    watchdog.run(ok, OPEN + timedelta(minutes=6), d)
    assert _incidents(org_id, "open")  # not closed after one good check (no flapping alerts)
    _seen(org_id, line, OPEN + timedelta(minutes=15))
    watchdog.run(ok, OPEN + timedelta(minutes=15), d)
    assert _incidents(org_id, "open") == []
    notes = _notes(org_id)
    assert len(notes) == 2 and notes[1].startswith("عاد للعمل")
    assert len([m for m in FAKE_OUTBOX.items if m.channel == "whatsapp"]) == 1  # recovery: in-app only


def test_watchdog_finishes_stuck_calls_and_frees_the_channel(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    line = add_line(org_id)
    _seen(org_id, line, OPEN)
    with scoped(org_id) as db:
        stuck = Call(
            direction="out",
            status="in_progress",
            line_id=line,
            started_at=OPEN - timedelta(minutes=6),
            answered_at=OPEN - timedelta(minutes=5),
        )
        live = Call(
            direction="out",
            status="in_progress",
            line_id=line,
            started_at=OPEN - timedelta(minutes=6),
            answered_at=OPEN - timedelta(minutes=5),
        )
        fresh = Call(direction="out", status="dialing", line_id=line, started_at=OPEN - timedelta(seconds=30))
        db.add_all([stuck, live, fresh])
        db.commit()
        ids = str(stuck.id), str(live.id), str(fresh.id)
    d = FakeDispatcher()
    res = watchdog.run(
        {"ok": True, "transport": "asterisk", "transport_ok": True, "calls": [ids[1]]}, OPEN, d
    )
    assert res["stuck_ended"] == 1
    assert d.hung_up == [ids[0]]
    with scoped(org_id) as db:
        s = db.get(Call, ids[0])
        assert (s.status, s.end_reason, s.hangup_by) == ("failed", "watchdog_stuck", "system")
        assert db.get(Call, ids[1]).status == "in_progress"
        assert db.get(Call, ids[2]).status == "dialing"
    [inc] = _incidents(org_id, "open")
    assert inc.kind == "stuck_calls" and inc.actions[0]["action"] == "finish"
    # Without a probe (voice-worker not asked), only calls past every time limit count as stuck.
    with scoped(org_id) as db:
        old = Call(direction="out", status="in_progress", line_id=line, answered_at=OPEN - timedelta(hours=2))
        db.add(old)
        db.commit()
    watchdog.run(None, OPEN + timedelta(minutes=1), d)
    with scoped(org_id) as db:
        assert db.get(Call, ids[1]).status == "in_progress"
        assert db.execute(select(func.count()).where(Call.end_reason == "watchdog_stuck")).scalar_one() == 2
    assert len(_notes(org_id)) == 1  # the same incident: one alert


def test_watchdog_restarts_an_unregistered_modem_with_backoff(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    line = add_line(org_id, status="offline")
    _seen(org_id, line, OPEN, last_error="GSM not registered")
    ctl = FakeControl()
    d = FakeDispatcher()
    ok = {"ok": True, "calls": []}
    for minute in (0, 1, 5, 11, 22, 33, 44):
        _seen(org_id, line, OPEN + timedelta(minutes=minute))
        watchdog.run(ok, OPEN + timedelta(minutes=minute), d, ctl)
    assert ctl.calls == [("quectel0", "restart"), ("quectel0", "reset"), ("quectel0", "reset")]
    [inc] = _incidents(org_id, "open")
    assert inc.kind == "line_down" and [a["action"] for a in inc.actions] == ["restart", "reset", "reset"]
    assert "GSM not registered" in inc.detail
    assert len(_notes(org_id)) == 1
    # Registered again (VoLTE on): resolved after the quiet period.
    _seen(org_id, line, OPEN + timedelta(minutes=50), status="online", volte=True, last_error=None)
    watchdog.run(ok, OPEN + timedelta(minutes=50), d, ctl)
    _seen(org_id, line, OPEN + timedelta(minutes=61))
    watchdog.run(ok, OPEN + timedelta(minutes=61), d, ctl)
    assert _incidents(org_id, "open") == []


def test_watchdog_sees_a_silent_simbox_and_unreachable_ari(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    a = add_line(org_id, "quectel0")
    add_line(org_id, "quectel1")  # never reported: not installed yet, ignored
    _seen(org_id, a, OPEN - timedelta(minutes=10))
    _settings(org_id, watchdog_alerts=False)
    ctl = FakeControl()
    watchdog.run({"ok": True, "transport": "asterisk", "transport_ok": False, "calls": []}, OPEN, None, ctl)
    kinds = sorted((i.kind, i.target) for i in _incidents(org_id, "open"))
    assert kinds == [("simbox_silent", "main"), ("simbox_unreachable", "ari")]
    assert ctl.calls == []  # the box is silent: no modem restart attempted
    assert _notes(org_id) == []  # alerts switched off


def test_watchdog_endpoint_and_orgs_without_lines(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    make_org("NoLines", "owner@nolines.com")
    line = add_line(org_id)
    _seen(org_id, line, OPEN)
    assert client.post("/internal/watchdog/run", json={}).status_code == 401
    r = client.post("/internal/watchdog/run", json={"voice_worker": {"ok": False}}, headers=INTERNAL)
    assert r.status_code == 200 and r.json()["orgs"] == 1 and r.json()["opened"] == 1
    owner = login("owner@org.com")
    [inc] = owner.get("/lines/incidents").json()
    assert inc["kind"] == "voice_worker_down" and inc["status"] == "open"


# ============================================================ 1.8 voicemail (API side)
def test_context_carries_voicemail_action_and_message(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    camp = add_campaign(org_id, add_contacts(org_id, 2), voicemail_action="message", reason="عرض الصيف")
    d = FakeDispatcher()
    run_tick(OPEN, d)
    call_id = d.originated[0]["call_id"]
    ctx = client.get(f"/internal/calls/{call_id}/context", headers=INTERNAL).json()
    vm = ctx["voicemail"]
    assert vm["detect"] is True and vm["action"] == "message" and vm["language"] == "ar"
    assert "عرض الصيف" in vm["message"] and "بنعاود الاتصال" in vm["message"]
    owner = login("owner@org.com")
    r = owner.patch(f"/campaigns/{camp}", json={"voicemail_message": "  اتصل علينا على هذا الرقم  "})
    assert r.status_code == 200 and r.json()["voicemail_message"] == "اتصل علينا على هذا الرقم"
    ctx = client.get(f"/internal/calls/{call_id}/context", headers=INTERNAL).json()
    assert ctx["voicemail"]["message"].endswith("اتصل علينا على هذا الرقم")
    assert ctx["voicemail"]["message"].startswith("معك المساعد الرقمي")  # AI disclosure always first


def test_voicemail_result_updates_call_and_lead(client, at):
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id)
    add_campaign(org_id, add_contacts(org_id, 1), voicemail_action="retry", retry_minutes=60)
    d = FakeDispatcher()
    run_tick(OPEN, d)
    call_id = d.originated[0]["call_id"]
    _event(client, call_id, "in_progress")
    out = _event(client, call_id, "voicemail", end_reason="voicemail_retry", hangup_by="ai", duration=6)
    assert out["status"] == "voicemail"
    with scoped(org_id) as db:
        call = db.get(Call, call_id)
        assert (call.outcome, call.end_reason, call.ai_status) == ("voicemail", "voicemail_retry", "none")
        lead = db.execute(select(CampaignLead)).scalar_one()
        assert lead.status == "pending" and lead.next_attempt_at == OPEN + timedelta(minutes=60)
        assert lead.last_outcome == "voicemail"


# ============================================================ 1.9 sounds for the phone line
def test_voice_worker_fetches_the_agents_sounds_for_a_call(client, at):
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x01\x00" * 800)
    org_id, _ = make_org("Org", "owner@org.com")
    other, _ = make_org("Other", "owner@other.com")
    add_line(org_id)
    add_campaign(org_id, add_contacts(org_id, 1))
    sid = (
        login("owner@org.com")
        .post("/voice/sounds", data={"kind": "hold"}, files={"file": ("h.wav", buf.getvalue(), "audio/wav")})
        .json()["id"]
    )
    foreign = (
        login("owner@other.com")
        .post("/voice/sounds", data={"kind": "hold"}, files={"file": ("h.wav", buf.getvalue(), "audio/wav")})
        .json()["id"]
    )
    d = FakeDispatcher()
    run_tick(OPEN, d)
    call_id = d.originated[0]["call_id"]
    r = client.get(f"/internal/calls/{call_id}/sounds/{sid}", headers=INTERNAL)
    assert r.status_code == 200 and r.content == buf.getvalue()
    assert r.headers["x-sound-kind"] == "hold"
    assert client.get(f"/internal/calls/{call_id}/sounds/{foreign}", headers=INTERNAL).status_code == 404
    assert client.get(f"/internal/calls/{call_id}/sounds/{sid}").status_code == 401


def test_rest_gap_counts_only_our_outbound_calls(client, at):
    """A customer calling in must not hold up the call-back by the SIM's rest gap."""
    org_id, _ = make_org("Org", "owner@org.com")
    add_line(org_id, rest=600)
    res = _inbound(client)
    _event(client, res["call_id"], "failed", end_reason="audio_never_connected")
    d = FakeDispatcher()
    run_tick(OPEN + timedelta(seconds=10), d)
    assert len(d.originated) == 1
    _event(client, d.originated[0]["call_id"], "no_answer")
    add_campaign(org_id, add_contacts(org_id, 1))
    run_tick(OPEN + timedelta(minutes=2), d)
    assert len(d.originated) == 1  # our own outbound call just ended: the 10-minute pause applies
