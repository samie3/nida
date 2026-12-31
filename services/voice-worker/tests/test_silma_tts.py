import asyncio
import io
import json
import wave

import httpx
import pytest
from fakes import FakeProviders, agent, make_engine

from voice_worker.errors import ProviderError
from voice_worker.providers import http, tts


def _wav(rate: int = 24000, *, channels: int = 1, width: int = 2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(rate)
        audio.writeframes(b"\x01\x00" * 240 * channels)
    return buf.getvalue()


def _run_silma(
    monkeypatch,
    *,
    text: str,
    voice: str = "",
    speed: float = 1.0,
    sample_rate: int = 24000,
    config: dict | None = None,
    response: httpx.Response | None = None,
) -> tuple[bytes, list[httpx.Request]]:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if response is not None:
            return response
        return httpx.Response(200, content=_wav(), headers={"content-type": "audio/wav"})

    monkeypatch.setattr(http, "TRANSPORT", httpx.MockTransport(handler))

    async def consume() -> bytes:
        chunks = [
            chunk
            async for chunk in tts.synthesize(
                "silma", "silma-secret", config or {}, text, voice, speed=speed, sample_rate=sample_rate
            )
        ]
        return b"".join(chunks)

    return asyncio.run(consume()), sent


def test_silma_uses_documented_wav_endpoint_and_arabic_model(monkeypatch):
    pcm, sent = _run_silma(monkeypatch, text="أهلًا", speed=1.8, sample_rate=16000)

    request = sent[0]
    payload = json.loads(request.content)
    assert str(request.url) == "https://api.silma.ai/tts/v2/generate"
    assert request.headers["apiKey"] == "silma-secret"
    assert request.headers["accept"] == "audio/wav, application/json"
    assert payload == {
        "model_id": "silma-tts-v2-ksa",
        "text": "أهلًا",
        "voice_id": "noura",
        "speech_rate": 1.4,
        "response_format": "wav",
    }
    assert len(pcm) > 0 and len(pcm) % 2 == 0


def test_silma_uses_english_model_and_voice_when_no_voice_is_configured(monkeypatch):
    _, sent = _run_silma(monkeypatch, text="Hello there")

    payload = json.loads(sent[0].content)
    assert payload["model_id"] == "silma-tts-v2-english"
    assert payload["voice_id"] == "james"


def test_engine_keeps_silma_fallback_without_a_static_voice():
    config = agent()
    config["tts_order"] = ["silma"]
    engine, _, _ = make_engine(config, FakeProviders(), keys={"tts": [("silma", "tts", "key")]})
    assert engine.tts_chain == [("cartesia", "v-1"), ("silma", "")]

    config["voice"] = {"mode": "pipeline", "tts_provider": "silma"}
    engine, _, _ = make_engine(config, FakeProviders(), keys={"tts": [("silma", "tts", "key")]})
    assert engine.tts_chain == [("silma", "")]


def test_silma_preserves_configured_model(monkeypatch):
    _, sent = _run_silma(
        monkeypatch,
        text="أهلًا",
        config={"tts_model": "silma-tts-v2-msa"},
    )

    assert json.loads(sent[0].content)["model_id"] == "silma-tts-v2-msa"


def test_silma_accepts_1000_characters_and_rejects_more_without_request(monkeypatch):
    _, sent = _run_silma(monkeypatch, text="x" * 1000)
    assert len(sent) == 1

    with pytest.raises(ProviderError) as exc:
        _run_silma(monkeypatch, text="x" * 1001)

    assert exc.value.kind == "bad_request"
    assert len(sent) == 1


@pytest.mark.parametrize("content_type", ["application/json", "application/octet-stream", ""])
def test_silma_rejects_non_wav_content_type(monkeypatch, content_type):
    headers = {"content-type": content_type} if content_type else {}
    response = httpx.Response(200, content=_wav(), headers=headers)

    with pytest.raises(ProviderError, match="unexpected audio content type") as exc:
        _run_silma(monkeypatch, text="Hello", response=response)

    assert exc.value.kind == "server"


@pytest.mark.parametrize("body", [b"not a wav file", _wav()[:-8], _wav(channels=2), _wav(width=1)])
def test_silma_maps_invalid_wav_or_audio_format_to_provider_error(monkeypatch, body):
    response = httpx.Response(200, content=body, headers={"content-type": "audio/wav"})

    with pytest.raises(ProviderError) as exc:
        _run_silma(monkeypatch, text="Hello", response=response)

    assert exc.value.kind == "server"
