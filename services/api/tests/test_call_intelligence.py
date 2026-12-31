"""Unit tests for Call Intelligence rules (Instant-Skip, ring time, Smart Hangup).

P0 2026-12-28: the one-ring mode is gone, the ring time is 45 s (never under 25 s), smart hang-up is
off by default, and sad / off-topic remarks never end a call."""

import json

import pytest

from app import call_intelligence_ava as ci
from app.call_intelligence_ava import (
    CallIntelligenceStore,
    evaluate_dial_skip,
    evaluate_smart_disqualification,
    settings_from_saved,
)


def test_defaults_no_one_ring_full_ring_time_smart_hangup_off(tmp_path):
    store = CallIntelligenceStore(str(tmp_path), app_name="nida-ai")
    s = store.get_settings()
    assert s["instant_skip_enabled"] is True
    assert s["fast_ring_timeout_s"] == 45.0
    assert not any(k.startswith("one_ring") for k in s)
    assert s["dead_air_timeout_s"] == 30.0
    assert s["hangup_on_not_interested"] is False
    assert s["hangup_on_offtopic_emotional"] is False
    assert "offtopic_strike_limit" not in s
    assert not hasattr(ci, "evaluate_one_ring_cutoff")
    assert "one_ring_pings_count" not in store.get_status()["metrics"]


def test_one_ring_cannot_be_switched_on(tmp_path):
    store = CallIntelligenceStore(str(tmp_path), app_name="nida-ai")
    out = store.update_settings({"one_ring_hangup_enabled": True, "one_ring_duration_s": 4.5})
    assert not any(k.startswith("one_ring") for k in out)


def test_old_saved_settings_are_made_safe():
    """Settings saved before the fix (12 s ring, smart hang-up on, one-ring on) load safely."""
    old = {
        "settings": {
            "fast_ring_timeout_s": 12.0,
            "one_ring_hangup_enabled": True,
            "one_ring_duration_s": 4.5,
            "hangup_on_not_interested": True,
            "hangup_on_offtopic_emotional": True,
            "offtopic_strike_limit": 2,
        }
    }
    s = settings_from_saved(old)
    assert s["fast_ring_timeout_s"] == 45.0
    assert s["hangup_on_not_interested"] is False and s["hangup_on_offtopic_emotional"] is False
    assert not any(k.startswith("one_ring") for k in s) and "offtopic_strike_limit" not in s
    # A company that turns smart hang-up on again after the fix keeps its choice.
    new = settings_from_saved({"settings": {**s, "hangup_on_not_interested": True}})
    assert new["hangup_on_not_interested"] is True
    json.dumps(new)


@pytest.mark.parametrize("asked,got", [(12, 25.0), (6, 25.0), (30, 30.0), (45, 45.0), (300, 60.0)])
def test_ring_time_is_never_cut_short(tmp_path, asked, got):
    store = CallIntelligenceStore(str(tmp_path), app_name="nida-ai")
    assert store.update_settings({"fast_ring_timeout_s": asked})["fast_ring_timeout_s"] == got


def test_instant_skip_busy_voicemail_and_ring_timeout():
    cfg = {"instant_skip_enabled": True, "instant_skip_voicemail": True}
    assert evaluate_dial_skip(modem_event="BUSY", ring_elapsed_s=1.0, settings=cfg)["skip"] is True
    assert (
        evaluate_dial_skip(modem_event="", ring_elapsed_s=2.0, is_voicemail=True, settings=cfg)["skip"]
        is True
    )
    assert evaluate_dial_skip(modem_event="", ring_elapsed_s=12.5, settings=cfg)["skip"] is False
    assert evaluate_dial_skip(modem_event="", ring_elapsed_s=45.5, settings=cfg)["skip"] is True
    # Even an old 12 s value never cuts the ring before 25 s.
    old = {**cfg, "fast_ring_timeout_s": 12.0}
    assert evaluate_dial_skip(modem_event="", ring_elapsed_s=20.0, settings=old)["skip"] is False


def test_sad_or_off_topic_remarks_never_end_the_call():
    on = {"hangup_on_not_interested": True, "hangup_on_offtopic_emotional": True}
    strikes = 0
    for text in ("أنا حزين جدا ومكتئب", "قلبي مكسور", "tell me a joke", "i'm depressed", "sing a song"):
        res = evaluate_smart_disqualification(text, offtopic_strikes=strikes, settings=on)
        assert res["should_hangup"] is False, text
        strikes = res["offtopic_strikes"]
    # Abuse (only with the switch on) ends the call with a polite goodbye.
    res = evaluate_smart_disqualification("shut up you idiot", settings=on)
    assert res["should_hangup"] is True and res["farewell_text"]
    assert evaluate_smart_disqualification("shut up you idiot", settings={})["should_hangup"] is False


def test_every_smart_hangup_has_a_goodbye():
    on = {"hangup_on_not_interested": True, "hangup_on_offtopic_emotional": True}
    for text in ("غير مهتم لا تتصل", "not interested", "ما ابغى"):
        res = evaluate_smart_disqualification(text, settings=on)
        assert res["should_hangup"] is True and res["farewell_text"].strip(), text


def test_smart_hangup_not_interested_offtopic_and_guard(tmp_path):
    store = CallIntelligenceStore(str(tmp_path), app_name="nida-ai")
    assert store.analyze_turn("غير مهتم شكرا لا تتصل")["hangup"]["should_hangup"] is False  # off by default
    store.update_settings({"hangup_on_not_interested": True})
    r_ni = store.analyze_turn("غير مهتم شكرا لا تتصل")
    assert r_ni["hangup"]["should_hangup"] is True
    r_q = store.analyze_turn("غير مهتم بس كم السعر؟")
    assert r_q["hangup"]["should_hangup"] is False


def test_negated_want_is_not_interested_not_a_question():
    """ "ما ابغى" / "ما أبي" / "مو مهتم" end the call; a real question after them keeps it going."""
    from app.call_intelligence_ava import evaluate_turn_hangup, is_continuation

    for text in ("ما ابغى", "ما أبي", "مو مهتم", "لا ما أبي شكرا", "ما ابي"):
        assert not is_continuation(text), text
        res = evaluate_turn_hangup(text, "", turn_index=2, settings={"hangup_on_not_interested": True})
        assert res["should_hangup"] is True, (text, res)
        assert res["farewell_text"].strip(), text
    for text in ("ما ابغى بس كم السعر؟", "مو مهتم، كم السعر", "أبغى التفاصيل", "ابي السعر"):
        assert is_continuation(text), text
        on = {"hangup_on_not_interested": True}
        assert evaluate_turn_hangup(text, "", turn_index=2, settings=on)["should_hangup"] is False, text


def test_do_not_call_always_ends_call_even_with_question():
    """Explicit "don't call me" ends the call even with a following question (PR #3 hunk, adapted).

    Smart hang-up stays OFF by default, so the test passes settings explicitly.
    """
    on = {"hangup_on_not_interested": True}
    assert evaluate_smart_disqualification("غير مهتم بس كم السعر؟", settings=on)["should_hangup"] is False
    assert evaluate_smart_disqualification("غير مهتم شكرا لا تتصل", settings=on)["should_hangup"] is True
    assert (
        evaluate_smart_disqualification("غير مهتم ولا تتصل علي مرة ثانية، كم السعر؟", settings=on)[
            "should_hangup"
        ]
        is True
    )
    assert (
        evaluate_smart_disqualification("not interested, don't call me again. how much?", settings=on)[
            "should_hangup"
        ]
        is True
    )
    # Default OFF: nothing hangs up until the company turns smart hang-up on.
    assert (
        evaluate_smart_disqualification("غير مهتم ولا تتصل علي مرة ثانية، كم السعر؟")["should_hangup"]
        is False
    )
