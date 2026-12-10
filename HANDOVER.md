# HANDOVER — current state

_Last updated: 2026-12-10 (by Hark)_

## Status
- **Phase 1, steps 1.1–1.4: done** (merged into `main`).
- **Phase 2 (real phone calls): software done, hardware not yet tested** (branch `phase-2`, merged into `main`).
  Everything works end-to-end with a *fake* phone line; the owner now tests the SIM Box (docs/SIMBOX_SETUP.md).
- Phase 1.5 (Agent Studio + live AI voice) and Phase 5 (sign-up/billing) are being built in parallel on their own branches.
- Next: **owner hardware test** (SIM Box steps 1–7), then plug the 1.5 voice engine into the phone bridge (`CALL_HANDLER=auto`).

### Phase 2 — what works now
- **Phones screen:** add each SIM line (Box + Device), daily cap, rest time, direction; live status, signal bars, VoLTE,
  calls today / answer rate (from the SIM Box heartbeat every 30 s); **Test call** button.
- **Campaigns:** list with progress, 4-step wizard (basics → who → when → review) with a live "who can really be called"
  preview (consent, Do-Not-Call, no phone), start / pause / delete, detail page with every lead's status and next try.
- **Calls:** Live board (updates every 3 s, hang up a call), History with filters, Callbacks list, and a call page with
  the **stereo recording player** (seekable), chat-style **transcript**, AI **summary + next step**, outcome, sentiment.
- **Call rules** (Settings → Call rules): allowed hours with the 9am–10pm warning, calling days, prayer-time pause by city
  (own Umm al-Qura calculation), Jumu'ah, Ramadan mode, recording on/off + retention, **today's prayer times**.
- **Stop All** on Home and Calls: two-tap red button → every live call ends, every campaign pauses, incoming calls are
  rejected; admins see **Resume calling**.
- **Contact page:** calls and summaries in the timeline (click → call page), upcoming callbacks and recent calls.
- **Backend (earlier Phase 2 session):** dialer (callbacks first, caps, rest, windows, concurrency), compliance engine
  (hours, prayer, Friday, consent, DNC), after-call AI (summary, outcome, "call me in 10 minutes / بكرة" → exact callback
  outside prayer/quiet hours, "don't call me" → DNC, contact memory).
- **voice-worker phone bridge** (`services/voice-worker/voice_worker/telephony/`): `CallTransport` with `FakeTransport`
  (default) and `AsteriskTransport` (ARI to dial out + AudioSocket server for the audio of every call), stereo recording
  (left = customer, right = AI) uploaded after each call, then the final event; pluggable call handlers (`echo` test,
  `silent`; the 1.5 engine registers `agent`); `/telephony/outbound|hangup|stop-all|status|asterisk/inbound`.
- **jobs worker:** runs the dialer every 10 s and the after-call AI every 30 s through the API's `/internal/*`.
- **SIM Box service** (`services/simbox/`, GPL, separate container, compose profile `simbox`): Ubuntu 24.04 + Asterisk 20
  + chan_quectel (IchthysMaranatha fork), config templates, health reporter.

### How to try Phase 2 without hardware
Set `INTERNAL_API_TOKEN` (any long random text) in `.env`, keep `CALL_TRANSPORT=fake`, `docker compose up -d --build`.
Add a line on Phones; it turns online when the SIM Box (or a test heartbeat) reports. Create a campaign → calls "ring" on
the fake line. Developers answer them with `POST /telephony/fake/simulate {"call_id": "...", "outcome": "answer"}` on the
voice-worker (internal token): the echo handler runs for `ECHO_MAX_SECONDS` and the call appears with its recording.

### How it was tested (build sandbox, 2026-12-10)
| Part | Result |
|---|---|
| API `pytest` (real PostgreSQL 17 + pgvector) | **136 passed** |
| voice-worker `pytest` (fake line, real AudioSocket over TCP, mocked ARI) | **16 passed** |
| jobs `pytest` | **8 passed** |
| SIM Box health reporter `pytest` | **3 passed** |
| `ruff check` + `ruff format --check` (api, jobs, voice-worker, simbox) | clean |
| Web `npm run lint`, `typecheck`, `npm test` (AR/EN parity + proxy Range test), `npm run build` | pass |
| End-to-end (API + voice-worker fake line + web) | dialer tick → voice-worker → last-second compliance check → ringing → answered → echo → stereo WAV uploaded → completed → after-call created the "بكرة بعد العصر" callback, shifted after the Asr pause; Stop All paused the campaign, Resume worked; recording seek = HTTP 206 through the web proxy |
| Screens (headless browser) | Home, Campaigns (list, wizard, detail), Calls (live, history, callbacks, call page), Phones, Call rules, Contact — Arabic light, English dark, phone width |
- **Not run in the sandbox:** Docker itself, the SIM Box image build, anything with a real modem/SIM.

## Next step
1. **Owner:** follow `docs/SIMBOX_SETUP.md` (EC25 + STC VoLTE SIM, AT commands, `--profile simbox`, manual call, echo test in and out). Send the AI the output of any step that does not match.
2. **Engineer (after 1.5 merges):** register the 1.5 conversation engine as the `agent` call handler (`voice_worker.telephony.register_handler("agent", fn)`): resample 8 kHz phone audio to the engine's 16 kHz in / 24 kHz out (`telephony/audio.resample`), feed VAD, write lines with `session.add_transcript`. Then `CALL_HANDLER=auto`.
3. Phase 3 (SMS/WhatsApp/email + inbox, automations, calendar, live listen/whisper/take-over).

## Known issues / not done yet
- **Hardware untested:** chan_quectel build in Docker, EC25 serial vs USB (UAC) audio, VoLTE detection in the heartbeat, STC dialing format (`SIMBOX_DIAL_FORMAT`). All marked ⚠️ in docs/SIMBOX_SETUP.md.
- Outbound "busy" and "no answer" can't be told apart yet (the ARI channel just disappears); both show as **No answer**.
- The AI voice engine is not wired to phone calls yet (step 1.5 builder; the hook is ready). Until then the `echo` handler answers.
- Live listen / whisper / take over and warm transfer: Phase 3.4 (warm transfer needs a **second modem**).
- SIM Box at the office ↔ Nida in the cloud: works over Tailscale, but a ready-made split compose file is still to do.
- `docker compose up` was not executed in the sandbox (no Docker there).
- Leads kanban, deals and companies screens; Google Sheets/Contacts import (Phase 3).
- Login rate limit is per API process (move to Redis when scaling).

### Step 1.5 details
- **Phase 1 is done: steps 1.1–1.5** are on `main`. All automated tests pass (see "How it was tested").
- Next: **Phase 2** (SIM Box telephony, campaigns, calls screen). See `docs/ROADMAP.md` and `docs/VIBE_CODING_PROMPTS.md`.
- Hardware (EC25 modem / SIM Box) was not touched; the owner tests it in Phase 2.

### What works now
- **1.1 Skeleton:** `docker compose up --build -d` starts web (http://localhost:3000), api, jobs (arq worker), voice-worker, Postgres 16 + pgvector, Redis. Public health page `/ar/health`. GitHub Actions CI: ruff + pytest (api, jobs, voice-worker) and lint + typecheck + test + build (web).
- **1.2 Auth + multi-tenancy:** first-run setup page, login/logout, roles owner/admin/agent/viewer, Argon2id passwords, httpOnly session cookie, login rate limit, change password, platform owner can create companies, `python -m app.cli create-platform-owner`. Every table has `org_id`; isolation is automatic (`services/api/app/tenancy.py`) and proven by tests.
- **1.3 Business Workspace + CRM + Import:** profile + hours, services & prices, instructions, knowledge upload (PDF/DOCX/TXT/MD/CSV) and pasted notes, team. CRM: contacts, companies, tags, stages, deals (API), consents, Do-Not-Call, contact memory, timeline. Import from Excel/CSV/paste with Arabic+English column matching, +966 normalization, duplicate merge, consent column.
- **1.4 Integrations & Keys:** many encrypted keys per provider, editable fallback order per capability, automatic rotation + cooldown, health lights, "Test key", usage & cost meter.
- **1.5 Agent Studio + Voice Studio + "Talk to it":**
  - **Agent Studio** (`/agent-studio`): list of agents, editor with tabs Persona · Script (greeting, instructions, objections, goodbye) · Behaviour (wait for caller, barge-in, fillers, dialect mirror – OFF by default, AI disclosure – ON, recording notice, silence handling) · Voice (engine auto/live/pipeline, providers, voice, speed, model, sounds) · Knowledge (which files) · History (every save is a version; restore = new version; "What the AI reads" shows the compiled prompt). Sticky save bar with an optional version note.
  - **Talk to it** (right panel): **Voice** – press the call button, speak like answering a phone; live transcript, state (listening / thinking / speaking), engine badge (Live voice or Pipeline), mute, hang up. **Text** – chat with the same prompt, knowledge and provider fallback; shows provider, latency and which knowledge was used.
  - **Voice Studio** (`/voice-studio`): browse every provider's voices with preview (your own sample sentence), save favourites, **clone a voice** (10–60 s sample + required consent checkbox), **sound library** (hold / thinking / background / greeting / closing MP3/WAV).
  - **Integrations:** new capability **Knowledge search (embeddings)** with its own fallback order; optional per-key model fields ("Advanced") and a key-settings sheet.
  - **Voice worker** (`services/voice-worker`, Pipecat 1.18.0): `/ws/talk` WebSocket (origin check, single-use 2-minute ticket), Gemini Live first, automatic switch to STT → LLM → TTS if live voice fails or drops mid-call, every provider call through the key_manager (rotation + fallback + usage), knowledge search per question, polite apology if everything is down.
  - Knowledge embeddings + search (Gemini/OpenAI through key_manager; keyword fallback when no embedding key).

### How it was tested (in the build sandbox)
| Suite | Result |
|---|---|
| API `pytest` (real PostgreSQL 17 + pgvector) | **78 passed** |
| voice-worker `pytest` (no network/audio; includes a full session through the real Pipecat pipeline) | **25 passed** |
| jobs `pytest` | 3 passed |
| Web `npm test` (AR/EN message parity + PCM audio helpers) | 6 passed |
| ruff check + format, web lint + typecheck + build | clean |
- Ran API + voice worker + production web server locally and screenshotted every new screen (Arabic/English, light/dark, desktop/phone). A real voice test from the browser (fake microphone) went browser → web → API ticket → voice worker → API → live voice (failed: fake key) → pipeline → greeting transcript → "no voice provider" message, proving the wiring and the fallback path end to end.
- **Not run in the sandbox:** `docker compose up` itself, and real provider calls (no real keys in the sandbox). First real voice test is on the owner's PC with real keys.

### How the owner tests 1.5
1. In `.env` set `INTERNAL_API_TOKEN` to a long random value (see `docs/RUN_ON_WINDOWS.md`, section 3, point 5), then `docker compose up --build -d`.
2. Integrations & Keys → add a Gemini key (and, for backup, a Groq + Cartesia or Azure key).
3. Agent Studio → New agent → fill Persona/Script → Save. In "Talk to it" press the green call button, allow the microphone, say "ألو؟". Use headphones.
4. Voice Studio → pick a provider → press play on a few voices → Save the one you like → choose it in the agent's Voice tab.

## Next step
**Phase 2:** SIM Box telephony (Asterisk + chan_quectel → AudioSocket into the same voice-worker engine), campaigns with schedules/caps/prayer-time pauses, Calls screen. See `docs/VIBE_CODING_PROMPTS.md`.

## Known issues / not done yet
- `docker compose up` was not executed in the build sandbox (no Docker there). Expect the first run on Windows to take 5–10 minutes (the voice worker downloads Pipecat + onnxruntime).
- Real provider calls (Gemini Live, OpenAI Realtime, Cartesia, ElevenLabs, Azure…) were only tested with fakes; message formats follow the providers' public docs. Report any provider error text you see in "Talk to it".
- Voice tickets are remembered in memory: run **one** voice-worker process (scale-out needs Redis, Phase 2+).
- `INTERNAL_API_TOKEN` empty = voice testing is off (the screen says so). Use 32+ random characters.
- SILMA has no public API yet (stub). MiniMax TTS works but has no "test key" call.
- Ambience/hold sounds are played in the browser for the test; mixing them into the phone audio comes with telephony (Phase 2).
- Leads kanban, deals and companies screens are not built yet (APIs exist).
- Login rate limit and voice tickets are per process (fine for one container).
- Google Sheets / Contacts import: Phase 3.

## Key decisions so far
See `docs/DECISIONS.md` (newest first). Highlights: multi-company SaaS; own key_manager (no LiteLLM); own CRM (no n8n/Twenty/EspoCRM); automatic tenant isolation; web proxies the API; dialect mirror OFF by default; SIM Box via EC25-EUX + STC.

## Repo
- GitHub: https://github.com/samie3/nida — `main` (stable); `phase-2` (this work, merged).
- How to run: `docs/RUN_ON_WINDOWS.md`. How to develop/test: `docs/DEVELOPMENT.md`. SIM Box: `docs/SIMBOX_SETUP.md`.

## Open questions for the owner
- Product name (Nida AI is a placeholder).
- Does the owner have a Commercial Registration (CR)? Needed for official business numbers and for selling.
- Which SIM operator for the first test (STC recommended).

## Known risks
- EC25 VoLTE on Mobily/Zain is unverified; STC has a firmware profile.
- Carriers may block SIMs doing bulk automated calls; legality of GSM gateways in KSA is unverified. Ask CST/a lawyer before selling the SIM Box.
