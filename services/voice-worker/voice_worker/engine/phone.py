"""The AI agent on a real phone call: the "agent" call handler of the phone bridge.

The phone bridge (`voice_worker.telephony`) hands us a `CallSession` (8 kHz audio in/out, hang up,
transcript). We run the very same `ConversationEngine` as the browser "Talk to it" test:

    phone 8 kHz --(VAD + resample to 16 kHz)--> engine --(24 kHz -> 8 kHz)--> phone

* The compiled agent comes with the call context from the API (`context["agent"]`): greeting with
  the AI disclosure / company + reason / recording notice already applied per the compliance flags.
* Outbound calls wait for the customer's "ألو" before greeting (wait-for-caller); inbound calls
  greet at once.
* Barge-in: when the customer talks over the AI, `flush()` drops the queued audio at once.
* The AI hangs up by itself after its goodbye (`[END_CALL]`, silence, or the time limit).
* Every line said goes to `session.add_transcript` ("customer" / "agent"), sent with the final call
  event so the after-call AI can summarise it.
* Phase 3 call tools (`agent_tools.CallTools`): with live voice the AI can look up free times, book a
  meeting and send a WhatsApp message *during* the call. Every tool is one call to the API with this
  call's id, so opt-out, consent and the WhatsApp window are checked there.

`install()` registers the handler; `CALL_HANDLER=auto` (default) then uses it for every call.
"""

import asyncio
import contextlib
import logging
from array import array
from collections.abc import Callable
from dataclasses import dataclass, field

from voice_worker.engine.conversation import IN_RATE, OUT_RATE, ConversationEngine, Providers
from voice_worker.telephony import handlers
from voice_worker.telephony.audio import FRAME_MS, PHONE_RATE, resample
from voice_worker.telephony.session import CallSession

log = logging.getLogger("nida.phone")

ROLES = {"user": "customer", "assistant": "agent"}


# ---------------------------------------------------------------------- voice activity detection
class EnergyVAD:
    """Tiny loudness-based VAD. Used in tests and when Silero (onnxruntime) is not available."""

    def __init__(self, threshold: int = 500, start_frames: int = 3, stop_frames: int = 20):
        self.threshold, self.start_frames, self.stop_frames = threshold, start_frames, stop_frames
        self.speaking = False
        self._loud = 0
        self._quiet = 0

    async def feed(self, frame: bytes) -> str | None:
        a = array("h")
        a.frombytes(frame[: len(frame) - len(frame) % 2])
        level = (sum(x * x for x in a) / len(a)) ** 0.5 if a else 0
        if level >= self.threshold:
            self._loud, self._quiet = self._loud + 1, 0
        else:
            self._quiet, self._loud = self._quiet + 1, 0
        if not self.speaking and self._loud >= self.start_frames:
            self.speaking = True
            return "start"
        if self.speaking and self._quiet >= self.stop_frames:
            self.speaking = False
            return "stop"
        return None


class SileroVAD:
    """Silero VAD (through Pipecat, BSD-2) on the 8 kHz phone audio, same settings as the browser."""

    def __init__(self):
        from pipecat.audio.vad.silero import SileroVADAnalyzer
        from pipecat.audio.vad.vad_analyzer import VADParams, VADState

        self._quiet = VADState.QUIET
        self._speaking_states = {VADState.SPEAKING, VADState.STOPPING}
        self.analyzer = SileroVADAnalyzer(
            sample_rate=PHONE_RATE, params=VADParams(confidence=0.7, start_secs=0.2, stop_secs=0.7)
        )
        self.analyzer.set_sample_rate(PHONE_RATE)  # Pipecat normally does this on its StartFrame
        self.speaking = False

    async def feed(self, frame: bytes) -> str | None:
        state = await self.analyzer.analyze_audio(frame)
        if not self.speaking and state in self._speaking_states:
            self.speaking = True
            return "start"
        if self.speaking and state == self._quiet:
            self.speaking = False
            return "stop"
        return None


def default_vad():
    try:
        return SileroVAD()
    except Exception as exc:  # noqa: BLE001 - never lose a call over the VAD model
        log.warning("Silero VAD unavailable (%s); using the loudness VAD", exc)
        return EnergyVAD()


# ---------------------------------------------------------------------- engine <-> phone line
class PhoneIO:
    """`EngineIO` on top of a phone `CallSession`."""

    def __init__(self, session: CallSession):
        self.session = session
        self.events: list[dict] = []
        self.hung_up = False
        self.engine: ConversationEngine | None = None

    async def play(self, pcm: bytes) -> None:
        await self.session.play(resample(pcm, OUT_RATE, PHONE_RATE))
        await self.sync_playback()

    async def sync_playback(self) -> None:
        """Tell the engine when its audio really starts / stops playing on the line (the engine
        counts caller silence and allows barge-in only while it is actually talking)."""
        engine = self.engine
        if engine is None or engine._closed:
            return
        if self.session.playing and not engine._playing:
            await engine.on_bot_started()
        elif not self.session.playing and engine._playing:
            await engine.on_bot_stopped()

    async def flush(self) -> None:
        await self.session.flush()  # barge-in: drop everything not yet played

    async def event(self, data: dict) -> None:
        self.events.append(data)
        if data.get("type") == "transcript":
            self.session.add_transcript(
                ROLES.get(data.get("role", ""), data.get("role", "")), data.get("text", "")
            )
        await self.session.event(data)

    async def hang_up(self) -> None:
        """The AI ends the call: let the goodbye finish playing, then hang up."""
        if self.hung_up:
            return
        self.hung_up = True
        await self.session.finish_playing()
        await self.session.wait_played(timeout=20)
        await self.session.hangup("ai", "completed")


@dataclass
class PhoneDeps:
    """What the handler needs from the outside world; tests pass fakes."""

    keys_factory: Callable | None = None  # (org_id) -> (KeyedCaller, knowledge, close coroutine fn)
    providers: Providers | None = None
    vad_factory: Callable = default_vad
    tick_seconds: float = 0.1
    engine_kwargs: dict = field(default_factory=dict)
    # (call_id) -> (tools or None, close coroutine fn). None = the default: the API's agent tools.
    tools_factory: Callable | None = None


def phone_agent(agent: dict, context: dict, max_seconds: int) -> dict:
    """Adjust the compiled agent for a phone call (who speaks first, time limit)."""
    agent = dict(agent)
    behaviour = dict(agent.get("behaviour") or {})
    outbound = (context.get("direction") or "out") == "out"
    # Outbound: wait for the customer's "ألو" (the API asks for it on every outbound call).
    # Inbound: the customer called us, so the AI greets at once.
    behaviour["wait_for_callee"] = bool(context.get("wait_for_greeting", outbound)) if outbound else False
    agent["behaviour"] = behaviour
    agent["max_session_seconds"] = min(float(agent.get("max_session_seconds") or max_seconds), max_seconds)
    return agent


def _default_keys(org_id: str, agent_id: str):
    import httpx

    from voice_worker.config import get_settings
    from voice_worker.keys import ApiKeySource, KeyedCaller
    from voice_worker.main import ApiKnowledge

    s = get_settings()
    client = httpx.AsyncClient(timeout=5.0, trust_env=False)
    keys = KeyedCaller(
        ApiKeySource(org_id, s.api_internal_url, s.internal_api_token, client),
        timeout=s.provider_timeout_seconds,
    )
    knowledge = ApiKnowledge(client, s.api_internal_url, s.internal_api_token, org_id, agent_id)
    return keys, knowledge, client.aclose


async def _nothing() -> None:
    return None


def _default_tools(call_id: str):
    """The API's call tools (book a meeting, free times, WhatsApp) for this call, when it can be reached."""
    import httpx

    from voice_worker.agent_tools import CallTools
    from voice_worker.config import get_settings

    s = get_settings()
    if not call_id or not s.internal_api_token:
        return None, _nothing
    client = httpx.AsyncClient(timeout=10.0, trust_env=False)
    return CallTools(client, s.api_internal_url, s.internal_api_token, call_id), client.aclose


async def run_agent_call(session: CallSession, deps: PhoneDeps | None = None) -> None:
    deps = deps or PhoneDeps()
    ctx = session.context or {}
    compiled = ctx.get("agent")
    if not compiled:
        log.warning("call %s has no AI agent (create one in Agent Studio); hanging up", session.call_id)
        session.add_transcript("system", "no_agent")
        await session.hangup("system", "no_agent")
        return
    agent = phone_agent(compiled, ctx, session.max_seconds)
    org_id = str(ctx.get("org_id") or compiled.get("org_id") or "")
    keys, knowledge, close = (deps.keys_factory or _default_keys)(org_id, str(compiled.get("agent_id") or ""))
    tools, close_tools = None, _nothing
    if "tools" not in deps.engine_kwargs:
        with contextlib.suppress(Exception):  # never lose a call over the tools
            tools, close_tools = (deps.tools_factory or _default_tools)(str(session.call_id or ""))
    io = PhoneIO(session)
    engine = ConversationEngine(
        agent,
        keys,
        io,
        knowledge=knowledge,
        providers=deps.providers,
        playback_events=True,
        tick_seconds=deps.tick_seconds,
        **({"tools": tools} if tools is not None else {}),
        **deps.engine_kwargs,
    )
    io.engine = engine
    vad = deps.vad_factory()

    async def watch_playback() -> None:
        while not session.ended.is_set():
            await io.sync_playback()
            await asyncio.sleep(session.frame_seconds or FRAME_MS / 1000)

    watcher = asyncio.create_task(watch_playback())
    try:
        await engine.start()
        async for frame in session.frames():
            await engine.on_audio(resample(frame, PHONE_RATE, IN_RATE))
            change = await vad.feed(frame)
            if change == "start":
                await engine.on_user_started()
            elif change == "stop":
                await engine.on_user_stopped()
    finally:
        watcher.cancel()
        if not engine._closed:  # the customer hung up first
            with contextlib.suppress(Exception):
                await engine.hang_up("customer")
        with contextlib.suppress(Exception):
            await close()
        with contextlib.suppress(Exception):
            await close_tools()


async def agent_handler(session: CallSession) -> None:
    await run_agent_call(session)


def install() -> None:
    """Make the AI agent the phone handler (`CALL_HANDLER=auto` or `agent`)."""
    handlers.register_handler("agent", agent_handler)
