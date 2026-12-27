from fastapi.testclient import TestClient

from app import metrics


def test_metrics_off_by_default(monkeypatch):
    monkeypatch.delenv("METRICS_ENABLED", raising=False)
    from app.main import create_app

    assert TestClient(create_app()).get("/metrics").status_code == 404


def test_metrics_on(monkeypatch):
    monkeypatch.setenv("METRICS_ENABLED", "true")
    monkeypatch.setattr(metrics, "queue_size", lambda: 7)
    from app.main import create_app

    metrics.inc("nida_calls_started_total")
    metrics.inc("nida_calls_failed_total", 2)
    r = TestClient(create_app()).get("/metrics")
    assert r.status_code == 200
    body = r.text
    assert "# TYPE nida_calls_started_total counter" in body
    assert "nida_campaign_queue_size 7" in body
    assert "nida_calls_failed_total" in body
