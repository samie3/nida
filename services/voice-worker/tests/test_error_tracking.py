import sentry_sdk

from voice_worker import error_tracking as et


def test_off_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    called = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: called.append(kw))
    assert et.init("x") is False
    assert called == []


def test_on_with_dsn_and_private(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "https://public@glitchtip.example/1")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "5")
    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: seen.update(kw))
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda *a: None)
    assert et.init("svc") is True
    assert seen["send_default_pii"] is False
    assert seen["include_local_variables"] is False
    assert seen["max_request_body_size"] == "never"
    assert seen["environment"] == "production"
    assert seen["traces_sample_rate"] == 1.0  # clamped
    assert seen["server_name"] == "svc"


def test_scrub_masks_phones_emails_and_secrets():
    event = {
        "message": "call to +966 55 123 4567 failed for sara@example.com on 2026-12-27 10:30",
        "user": {"ip_address": "1.2.3.4"},
        "request": {"data": {"phone": "0551234567"}, "cookies": "s=1", "url": "/x"},
        "extra": {"api_key": "abc", "items": ["0551234567", 42]},
    }
    out = et.before_send(event)
    assert out["message"] == "call to [phone] failed for [email] on 2026-12-27 10:30"
    assert "user" not in out
    assert "data" not in out["request"] and "cookies" not in out["request"]
    assert out["extra"]["api_key"] == "[filtered]"
    assert out["extra"]["items"] == ["[phone]", 42]
