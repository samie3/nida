"""The Grafana dashboard and Prometheus alerts only use metrics the API really serves."""

import json
import os
import re

import pytest

from app import metrics

yaml = pytest.importorskip("yaml")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
MON = os.path.join(ROOT, "deploy", "monitoring")
NAME = re.compile(r"\bnida_[a-z_]+\b")


def _served() -> set[str]:
    return {line.split()[0] for line in metrics.render().splitlines() if line and not line.startswith("#")}


def test_dashboard_uses_served_metrics():
    with open(os.path.join(MON, "grafana", "dashboards", "nida-overview.json"), encoding="utf-8") as f:
        dash = json.load(f)
    assert dash["uid"] == "nida-overview"
    assert dash["timezone"] == "Asia/Riyadh"
    exprs = [t["expr"] for p in dash["panels"] for t in p.get("targets", [])]
    assert exprs
    used = {m for e in exprs for m in NAME.findall(e)}
    assert used and used <= _served()
    for p in dash["panels"]:
        for t in p.get("targets", []):
            assert t["datasource"]["uid"] == "nida-prometheus"


def test_prometheus_scrapes_api_and_alerts_use_served_metrics():
    with open(os.path.join(MON, "prometheus.yml"), encoding="utf-8") as f:
        prom = yaml.safe_load(f)
    job = prom["scrape_configs"][0]
    assert job["metrics_path"] == "/metrics"
    assert job["static_configs"][0]["targets"] == ["api:8000"]
    with open(os.path.join(MON, "alerts.yml"), encoding="utf-8") as f:
        rules = yaml.safe_load(f)["groups"][0]["rules"]
    assert {r["alert"] for r in rules} == {"NidaApiDown", "NidaCallFailuresHigh", "NidaCampaignQueueStuck"}
    used = {m for r in rules for m in NAME.findall(r["expr"])}
    assert used <= _served()
    with open(
        os.path.join(MON, "grafana", "provisioning", "datasources", "prometheus.yml"), encoding="utf-8"
    ) as f:
        ds = yaml.safe_load(f)["datasources"][0]
    assert ds["uid"] == "nida-prometheus" and ds["url"] == "http://prometheus:9090"
