"""P0 safety fixes (2026-12-28), on the fake phone line with fake AI providers.

* no one-ring mode: nothing in the call path hangs up after one ring,
* ring time: the line's 45 s by default, never under 25 s (the old 12 s default is ignored),
* a SIM the network bars (Q.850 8 / 52 / 53) is reported as `line_barred`,
* consent order: nothing is recorded until the greeting with the recording notice has played in full,
  and a notice the customer talked over means no recording at all,
* smart hang-up: off by default; when on, a polite goodbye is spoken before the call ends.
"""

import asyncio
import inspect

from fakes import FakeProviders, agent
from test_phone_agent import FakeApi, dial, run, say, setup, until

from voice_worker.engine.phone import GOODBYE_LINES, goodbye_line
from voice_worker.telephony import manager as manager_mod
from voice_worker.telephony.audio import FRAME_BYTES, SILENCE_FRAME
from voice_worker.telephony.config import TelephonySettings
from voice_worker.telephony.manager import CallManager, notice_required
from voice_worker.telephony.session import CallSession
from voice_worker.telephony.transport import FakeTransport, not_reached_outcome


# ------------------------------------------------------------------ one-ring / ring time / barred SIM
def test_no_one_ring_mode_in_the_call_path():
    src = inspect.getsource(manager_mod)
    assert "one_ring" not in src and "instant_skip_ring_timeout" not in src


def _manager(ring=45):
    s = TelephonySettings()
    s.ring_timeout_seconds = ring
    return CallManager(s, FakeTransport(), FakeApi(None))


def test_ring_time_is_the_full_setting_and_never_under_25_seconds():
    m = _manager(45)
    assert m.ring_timeout(None) == 45
    assert m.ring_timeout({}) == 45
    assert m.ring_timeout({"instant_skip_enabled": True, "fast_ring_timeout_s": 12.0}) == 25  # old default
    assert m.ring_timeout({"fast_ring_timeout_s": 30}) == 30
    assert m.ring_timeout({"fast_ring_timeout_s": 90}) == 45  # the line's ring time is the limit
    assert m.ring_timeout({"fast_ring_timeout_s": "x"}) == 45


def test_old_12_second_setting_does_not_cut_a_ringing_call():
    async def scenario():
        fake = FakeProviders()
        m, t, api = setup(fake, agent())
        m.s.ring_timeout_seconds = 45

        async def ctx(call_id):
            return {
                "allowed": True,
                "org_id": "o",
                "direction": "out",
                "call_intelligence": {"instant_skip_enabled": True, "fast_ring_timeout_s": 0.05},
            }

        api.context = ctx
        await t.start(m.attach)
        await m.outbound({"call_id": "r1", "org_id": "o", "to": "+966500000001", "line": {"device": "q0"}})
        await until(lambda: "ringing" in api.statuses("r1"))
        await asyncio.sleep(0.3)  # far past the tiny saved value: still ringing
        assert "no_answer" not in api.statuses("r1") and "r1" not in t.hung_up
        await m.close()

    run(scenario())


def test_barred_sim_causes_are_reported_as_line_barred():
    for cause in (8, 52, 53):
        assert not_reached_outcome(cause) == ("failed", "line_barred")
    # 54 / 55 are about the person called, not our SIM
    assert not_reached_outcome(55)[1] != "line_barred"
    assert not_reached_outcome(17) == ("busy", "busy")


# ------------------------------------------------------------------ consent order
class _Link:
    def __init__(self):
        self.sent = []

    async def send_audio(self, frame):
        self.sent.append(frame)

    async def close(self):
        pass


def test_session_records_nothing_before_the_notice():
    async def scenario():
        s = CallSession("c", {}, _Link(), frame_seconds=0.002, record=True, record_after_notice=True)
        s.start()
        for _ in range(10):
            await s.on_audio(b"\x01" * FRAME_BYTES)
        await asyncio.sleep(0.03)
        assert len(s.recorder.customer) == 0 and len(s.recorder.agent) == 0
        assert s.start_recording() is True and s.start_recording() is False
        for _ in range(5):
            await s.on_audio(b"\x01" * FRAME_BYTES)
        assert len(s.recorder.customer) == 5 * FRAME_BYTES
        await s.hangup("ai")

    run(scenario())


def test_notice_required_follows_flags_and_agent():
    assert notice_required({"flags": {"recording_notice": True}})
    assert notice_required({"agent": {"behaviour": {"recording_notice": True}}})
    assert not notice_required({"flags": {"recording_notice": False}})
    assert not notice_required(None)


def test_recording_starts_only_after_the_greeting_with_the_notice_has_played():
    async def scenario():
        fake = FakeProviders(tts_chunks=20)
        m, t, api = setup(fake, agent(wait_for_callee=True, recording_notice=True), frame_seconds=0.004)
        call_id, session, link = await dial(m, t, api)
        assert session.waiting_for_notice and not session.recording_on
        await say(session)  # "ألو؟": heard before the notice -> not recorded
        await until(lambda: session.playing)  # the greeting (with the notice) is playing
        assert len(session.recorder.customer) == 0 and len(session.recorder.agent) == 0
        await until(lambda: session.recording_on, timeout=8)
        assert not session.playing  # the notice finished first
        await say(session)
        assert len(session.recorder.customer) > 0
        await session.remote_hangup()
        await until(lambda: "completed" in api.statuses(call_id))
        assert call_id in api.recordings
        assert any("recording started after the notice" in x["text"] for x in session.transcript)
        await m.close()

    run(scenario())


def test_notice_talked_over_means_no_recording():
    async def scenario():
        fake = FakeProviders(tts_chunks=200)  # a long greeting the customer talks over
        m, t, api = setup(fake, agent(wait_for_callee=False, recording_notice=True), frame_seconds=0.005)
        call_id, session, link = await dial(m, t, api)
        await say(session, quiet_frames=8)
        await until(lambda: session.playing)
        await asyncio.sleep(0.05)
        await say(session, loud_frames=4, quiet_frames=0)  # interrupts the greeting
        await until(lambda: session.recorder is None)
        assert not session.recording_on
        await say(session)
        await session.remote_hangup()
        await until(lambda: "completed" in api.statuses(call_id))
        assert call_id not in api.recordings
        await m.close()

    run(scenario())


def test_without_a_notice_the_call_is_recorded_from_the_start():
    async def scenario():
        fake = FakeProviders()
        m, t, api = setup(fake, agent(wait_for_callee=True))
        call_id, session, link = await dial(m, t, api)
        assert session.recording_on and not session.waiting_for_notice
        await session.on_audio(SILENCE_FRAME)
        assert len(session.recorder.customer) == FRAME_BYTES
        await session.remote_hangup()
        await m.close()

    run(scenario())


# ------------------------------------------------------------------ smart hang-up with a goodbye
def test_goodbye_line_language():
    assert goodbye_line("مو مهتم") == GOODBYE_LINES["ar"]
    assert goodbye_line("not interested") == GOODBYE_LINES["en"]
    assert goodbye_line("no", {"goodbye_en": "Thanks, bye."}) == "Thanks, bye."


def _with_ci(api, ci):
    base = api.context

    async def ctx(call_id):
        out = await base(call_id)
        out["call_intelligence"] = ci
        return out

    api.context = ctx


def test_not_interested_hears_a_polite_goodbye_before_the_hang_up():
    async def scenario():
        fake = FakeProviders(transcript="مو مهتم لا تتصل", reply="طيب، بس اسمح لي أشرح العرض.")
        m, t, api = setup(fake, agent(wait_for_callee=False))
        _with_ci(api, {"hangup_on_not_interested": True})
        call_id, session, link = await dial(m, t, api)
        await until(lambda: any(x["role"] == "agent" for x in session.transcript))
        await until(lambda: not session.playing)
        await say(session)  # "مو مهتم لا تتصل"
        await until(lambda: "completed" in api.statuses(call_id), timeout=8)
        final = api.final(call_id)
        assert final["hangup_by"] == "ai" and final["end_reason"] == "not_interested"
        said = [x["text"] for x in final["transcript"] if x["role"] == "agent"]
        assert said[-1] == GOODBYE_LINES["ar"], said
        assert "طيب، بس اسمح لي أشرح العرض." not in said  # the sales reply was stopped
        await m.close()

    run(scenario())


def test_smart_hang_up_is_off_unless_the_company_turns_it_on():
    async def scenario():
        fake = FakeProviders(transcript="مو مهتم", reply="ولا يهمك، تحب أرسل لك التفاصيل؟")
        m, t, api = setup(fake, agent(wait_for_callee=False))
        _with_ci(api, {"dead_air_timeout_s": 30})  # company settings without smart hang-up
        call_id, session, link = await dial(m, t, api)
        await until(lambda: not session.playing and any(x["role"] == "agent" for x in session.transcript))
        await say(session)
        await until(lambda: len([x for x in session.transcript if x["role"] == "agent"]) >= 2)
        assert not session.ended.is_set()
        await session.remote_hangup()
        await until(lambda: "completed" in api.statuses(call_id))
        assert api.final(call_id)["hangup_by"] == "customer"
        await m.close()

    run(scenario())
