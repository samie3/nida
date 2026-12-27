"""APP_URL falls back to Render's own address so public links (Google redirect, e-mails) work."""

from app.config import Settings, _is_local_url


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


def test_localhost_detection():
    assert _is_local_url("")
    assert _is_local_url("http://localhost:3000")
    assert _is_local_url("http://127.0.0.1:8000/x")
    assert _is_local_url("http://0.0.0.0")
    assert _is_local_url("http://[::1]:3000")
    assert not _is_local_url("https://nida-8yqc.onrender.com")
    assert not _is_local_url("https://localhost.example.com")


def test_render_url_used_when_app_url_is_default(monkeypatch):
    monkeypatch.delenv("APP_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://nida-8yqc.onrender.com/")
    s = _settings()
    assert s.app_url == "https://nida-8yqc.onrender.com"
    assert s.public_api_base == "https://nida-8yqc.onrender.com/api"


def test_render_url_used_when_app_url_empty(monkeypatch):
    monkeypatch.setenv("APP_URL", "")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://nida-8yqc.onrender.com")
    assert _settings().app_url == "https://nida-8yqc.onrender.com"


def test_explicit_app_url_wins(monkeypatch):
    monkeypatch.setenv("APP_URL", "https://app.nida.sa")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://nida-8yqc.onrender.com")
    assert _settings().app_url == "https://app.nida.sa"


def test_local_without_render_keeps_localhost(monkeypatch):
    monkeypatch.delenv("APP_URL", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert _settings().app_url == "http://localhost:3000"


def test_google_redirect_uses_render_url(monkeypatch):
    from app import config
    from app.google import oauth

    monkeypatch.delenv("APP_URL", raising=False)
    monkeypatch.delenv("GOOGLE_REDIRECT_BASE", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://nida-8yqc.onrender.com")
    s = _settings()
    monkeypatch.setattr(oauth, "get_settings", lambda: s)
    monkeypatch.setattr(config, "get_settings", lambda: s)
    assert oauth.redirect_uri() == "https://nida-8yqc.onrender.com/api/google/oauth/callback"
    assert oauth.redirect_uris() == ["https://nida-8yqc.onrender.com/api/google/oauth/callback"]
