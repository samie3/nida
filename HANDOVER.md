# HANDOVER — current state

_Last updated: 2026-12-10 (by Hark)_

## Status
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
- GitHub: https://github.com/samie3/nida — `main` (stable). Work branches: `phase-1-5` / `phase-1-5-wip` (merged).
- How to run: `docs/RUN_ON_WINDOWS.md`. How to develop/test: `docs/DEVELOPMENT.md`.

## Open questions for the owner
- Product name (Nida AI is a placeholder).
- Does the owner have a Commercial Registration (CR)? Needed for official business numbers and for selling.
- Which SIM operator for the first test (STC recommended).

## Known risks
- EC25 VoLTE on Mobily/Zain is unverified; STC has a firmware profile.
- Carriers may block SIMs doing bulk automated calls; legality of GSM gateways in KSA is unverified. Ask CST/a lawyer before selling the SIM Box.
