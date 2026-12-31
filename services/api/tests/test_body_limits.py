"""Body-size caps (Dec 31 audit): oversized bodies are refused with 413, never buffered unbounded.

- JSON bodies over 2 MB: refused by the NUL-scan middleware before route handling.
- Social Meta webhook over 1 MB: refused before signature checks (same cap as WhatsApp).
- Voice-clone samples over 10 MB: refused in the service and at the upload route.
"""

import base64
import uuid

from app.voice_cloner import VoiceCloner
from tests.helpers import login, make_org


def _signed_in(client):
    make_org("Org A", "a@example.com")
    return login("a@example.com")


def test_oversized_json_body_is_413(client):
    c = _signed_in(client)
    big = {"text": "x" * 2_100_000}
    r = c.post("/api/v1/leads/kb", json=big)
    assert r.status_code == 413
    assert r.json()["detail"] == "too_large"


def test_normal_json_body_still_works(client):
    c = _signed_in(client)
    r = c.post("/api/v1/leads/kb", json={"text": "hello"})
    assert r.status_code != 413


def test_meta_webhook_oversized_body_is_413(client):
    org_id = uuid.uuid4()
    r = client.post(
        f"/webhooks/social/meta/{org_id}",
        content=b"x" * 1_100_000,
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413


def test_voice_clone_upload_sample_rejects_over_10mb(tmp_path):
    cloner = VoiceCloner(data_dir=str(tmp_path))
    big = b"\x00" * (10 * 1024 * 1024 + 1)
    try:
        cloner.upload_sample(name="Sara Voice", audio_bytes=big, filename="sample.wav")
        raise AssertionError("oversized sample was accepted")
    except ValueError as exc:
        assert "too large" in str(exc)


def test_voice_clone_route_rejects_oversized_b64(client):
    c = _signed_in(client)
    # ~11 MB of audio, base64-encoded: must be a plain 4xx, not a 500/OOM path.
    payload = {"audio_b64": base64.b64encode(b"\x00" * (11 * 1024 * 1024)).decode(), "name": "Sara Voice"}
    r = c.post("/api/v1/voice-clone/upload", json=payload)
    assert r.status_code in (400, 413, 422)
