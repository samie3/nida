"""Streaming text-to-speech: every provider returns raw 16-bit mono PCM at the requested rate.

Cartesia, ElevenLabs, OpenAI, Azure and Fish stream; Gemini, MiniMax and SILMA return the clip at once.
"""

import base64
import io
import re
import wave
from collections.abc import AsyncIterator
from xml.sax.saxutils import escape

from voice_worker.engine.speech import resample
from voice_worker.errors import ProviderError
from voice_worker.providers.http import bearer, check, client, wrap

DEFAULT_MODEL = {
    "gemini": "gemini-2.5-flash-preview-tts",
    "openai": "gpt-4o-mini-tts",
    "elevenlabs": "eleven_flash_v2_5",
    "cartesia": "sonic-2",
    "fish": "speech-1.5",
    "minimax": "speech-02-turbo",
}
# Voices that exist for every account (used when an agent has no voice chosen for a fallback provider).
STOCK_DEFAULT_VOICE = {
    "azure": "ar-SA-ZariyahNeural",
    "openai": "alloy",
    "gemini": "Kore",
}
EL_RATES = {16000, 22050, 24000, 44100}
ARABIC = re.compile(r"[\u0600-\u06FF]")
# Voices that take a spoken-style instruction get a Saudi / Gulf accent for Arabic text by default
# (a key's settings can override it with "tts_style"; an empty value turns it off).
GULF_STYLE = (
    "Speak in natural Saudi (Gulf) Arabic, the way people talk in Riyadh and Jeddah: warm, clear and "
    "friendly, at a relaxed phone pace. Do not use Egyptian or Levantine pronunciation."
)


def arabic_style(config: dict, text: str) -> str:
    """The accent instruction for this sentence ("" for non-Arabic text or when switched off)."""
    if not ARABIC.search(text):
        return ""
    style = config.get("tts_style")
    return GULF_STYLE if style is None else str(style).strip()


def gemini_text(config: dict, text: str) -> str:
    """Gemini voices take the style in the text itself ("Say ...: <words>"); it is not read aloud."""
    style = arabic_style(config, text)
    if not style:
        return text
    if style == GULF_STYLE:
        return f"Say in a warm, natural Saudi (Gulf) Arabic accent: {text}"
    return f"{style.rstrip(':. ')}: {text}"


async def _stream(c, method, url, *, rate_in: int, rate_out: int, **kw) -> AsyncIterator[bytes]:
    req = c.build_request(method, url, **kw)
    resp = await c.send(req, stream=True)
    try:
        await check(resp)
        carry = b""
        async for chunk in resp.aiter_bytes():
            data = carry + chunk
            cut = len(data) - (len(data) % 2)
            carry = data[cut:]
            if cut:
                yield resample(data[:cut], rate_in, rate_out)
    finally:
        await resp.aclose()


async def synthesize(
    provider: str, key: str, config: dict, text: str, voice: str, speed: float = 1.0, sample_rate: int = 24000
) -> AsyncIterator[bytes]:
    config = config or {}
    model = config.get("tts_model") or DEFAULT_MODEL.get(provider, "")
    if provider != "silma":
        voice = voice or STOCK_DEFAULT_VOICE.get(provider, "")
    if not voice and provider != "silma":
        raise ProviderError("bad_request", "no voice selected for this provider")
    try:
        async with client(30.0) as c:
            if provider == "cartesia":
                async for b in _stream(
                    c,
                    "POST",
                    "https://api.cartesia.ai/tts/bytes",
                    rate_in=sample_rate,
                    rate_out=sample_rate,
                    headers={"X-API-Key": key, "Cartesia-Version": "2024-06-10"},
                    json={
                        "model_id": model,
                        "transcript": text,
                        "voice": {"mode": "id", "id": voice},
                        "language": config.get("language", "ar"),
                        "output_format": {
                            "container": "raw",
                            "encoding": "pcm_s16le",
                            "sample_rate": sample_rate,
                        },
                    },
                ):
                    yield b
            elif provider == "elevenlabs":
                rate = sample_rate if sample_rate in EL_RATES else 24000
                async for b in _stream(
                    c,
                    "POST",
                    f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/stream",
                    rate_in=rate,
                    rate_out=sample_rate,
                    params={"output_format": f"pcm_{rate}"},
                    headers={"xi-api-key": key},
                    json={
                        "text": text,
                        "model_id": model,
                        "voice_settings": {"speed": speed},
                        # v2.5 models take a language hint: keeps short Arabic replies in Arabic.
                        **({"language_code": "ar"} if ARABIC.search(text) and "v2_5" in model else {}),
                    },
                ):
                    yield b
            elif provider == "openai":
                async for b in _stream(
                    c,
                    "POST",
                    "https://api.openai.com/v1/audio/speech",
                    rate_in=24000,
                    rate_out=sample_rate,
                    headers=bearer(key),
                    json={
                        "model": model,
                        "voice": voice,
                        "input": text,
                        "response_format": "pcm",
                        "speed": speed,
                        # gpt-4o voices follow a spoken-style instruction (Saudi / Gulf accent for Arabic).
                        **(
                            {"instructions": arabic_style(config, text)}
                            if model.startswith("gpt-4o") and arabic_style(config, text)
                            else {}
                        ),
                    },
                ):
                    yield b
            elif provider == "azure":
                region = config.get("region", "").strip()
                if not region or not region.replace("-", "").isalnum():
                    raise ProviderError("bad_request", "Azure needs a region")
                rate = f"{round((speed - 1) * 100):+d}%"
                ssml = (
                    f"<speak version='1.0' xml:lang='ar-SA'><voice name='{escape(voice)}'>"
                    f"<prosody rate='{rate}'>{escape(text)}</prosody></voice></speak>"
                )
                async for b in _stream(
                    c,
                    "POST",
                    f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                    rate_in=24000,
                    rate_out=sample_rate,
                    headers={
                        "Ocp-Apim-Subscription-Key": key,
                        "Content-Type": "application/ssml+xml",
                        "X-Microsoft-OutputFormat": "raw-24khz-16bit-mono-pcm",
                    },
                    content=ssml.encode(),
                ):
                    yield b
            elif provider == "fish":
                async for b in _stream(
                    c,
                    "POST",
                    "https://api.fish.audio/v1/tts",
                    rate_in=sample_rate,
                    rate_out=sample_rate,
                    headers={**bearer(key), "model": model},
                    json={"text": text, "reference_id": voice, "format": "pcm", "sample_rate": sample_rate},
                ):
                    yield b
            elif provider == "minimax":
                group = config.get("group_id", "")
                r = await c.post(
                    "https://api.minimax.io/v1/t2a_v2",
                    params={"GroupId": group} if group else None,
                    headers=bearer(key),
                    json={
                        "model": model,
                        "text": text,
                        "stream": False,
                        "voice_setting": {"voice_id": voice, "speed": speed},
                        "audio_setting": {"format": "pcm", "sample_rate": sample_rate},
                    },
                )
                await check(r)
                audio = (r.json().get("data") or {}).get("audio")
                if not audio:
                    raise ProviderError("server", "no audio")
                yield bytes.fromhex(audio)
            elif provider == "silma":
                if len(text) > 1000:
                    raise ProviderError("bad_request", "SILMA text must be at most 1000 characters")
                model_id = config.get("tts_model") or (
                    "silma-tts-v2-ksa" if ARABIC.search(text) else "silma-tts-v2-english"
                )
                voice = voice or ("noura" if ARABIC.search(text) else "james")
                r = await c.post(
                    "https://api.silma.ai/tts/v2/generate",
                    headers={"apiKey": key, "Accept": "audio/wav, application/json"},
                    json={
                        "model_id": model_id,
                        "text": text,
                        "voice_id": voice,
                        "speech_rate": max(0.7, min(1.4, speed)),
                        "response_format": "wav",
                    },
                )
                await check(r)
                content_type = r.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type != "audio/wav":
                    raise ProviderError("server", "unexpected audio content type")
                try:
                    with wave.open(io.BytesIO(r.content), "rb") as audio_file:
                        if (
                            audio_file.getnchannels() != 1
                            or audio_file.getsampwidth() != 2
                            or audio_file.getcomptype() != "NONE"
                        ):
                            raise ProviderError("server", "unexpected audio format")
                        rate = audio_file.getframerate()
                        frames = audio_file.getnframes()
                        pcm = audio_file.readframes(frames)
                        if len(pcm) != frames * 2:
                            raise ProviderError("server", "invalid audio")
                except ProviderError:
                    raise
                except Exception as exc:  # noqa: BLE001 - malformed provider WAVs must not escape unchecked
                    raise ProviderError("server", "invalid audio") from exc
                if rate <= 0 or not pcm:
                    raise ProviderError("server", "no audio")
                try:
                    output = resample(pcm, rate, sample_rate)
                except Exception as exc:  # noqa: BLE001 - malformed audio must remain a provider failure
                    raise ProviderError("server", "invalid audio") from exc
                if not output:
                    raise ProviderError("server", "no audio")
                yield output
            elif provider == "gemini":
                r = await c.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key},
                    json={
                        "contents": [{"parts": [{"text": gemini_text(config, text)}]}],
                        "generationConfig": {
                            "responseModalities": ["AUDIO"],
                            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
                        },
                    },
                )
                await check(r)
                try:
                    data = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                except (KeyError, IndexError) as exc:
                    raise ProviderError("server", "no audio") from exc
                yield resample(base64.b64decode(data), 24000, sample_rate)
            else:
                raise ProviderError("unsupported", f"{provider} TTS is not available yet")
    except ProviderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise wrap(exc) from exc
