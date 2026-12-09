# HANDOVER — current state

_Last updated: 2026-12-09 (by Hark)_

## Status
- **Phase 1, steps 1.1–1.4: done** (branch `phase-1`, merged into `main`). All automated tests pass (see "How it was tested").
- Next: **Phase 1, step 1.5** (Agent Studio + Voice Studio + "Talk to it" in the browser).
- Hardware (EC25 modem / SIM Box) was not touched; the owner tests it in Phase 2.

### What works now
- **1.1 Skeleton:** `docker compose up --build -d` starts web (http://localhost:3000), api, jobs (arq worker), voice-worker (health + adapter interfaces), Postgres 16 + pgvector, Redis. Public health page `/ar/health`. GitHub Actions CI: ruff + pytest (api, jobs, voice-worker) and lint + typecheck + test + build (web).
- **1.2 Auth + multi-tenancy:** first-run setup page, login/logout, roles owner/admin/agent/viewer, Argon2id passwords, httpOnly session cookie, login rate limit, change password (signs out other devices), platform owner can create companies (Settings → Platform), `python -m app.cli create-platform-owner`. Every table has `org_id`; isolation is automatic (`services/api/app/tenancy.py`) and proven by tests.
- **1.3 Business Workspace + CRM + Import:** profile + weekly hours, services & prices (SAR, offers, FAQs), instructions (must say / never say / goal), knowledge upload (PDF/DOCX/TXT/MD/CSV text extraction → chunks table with pgvector column) and pasted notes, team for transfers. CRM: contacts, companies, tags, pipeline stages, deals (API), consents with proof, Do-Not-Call list, contact memory, timeline. Import from Excel/CSV/paste with Arabic+English column matching, +966 E.164 normalization (Arabic digits too), duplicate merge by phone/email, consent column, tag-all, import history. Screens: Home, Business Workspace, Leads, Contact page, Import, Integrations & Keys, Settings; other screens show a clean "coming in Phase X" page.
- **1.4 Integrations & Keys:** many encrypted keys per provider per org, editable fallback order per capability (live voice / LLM / speech-to-text / text-to-speech), automatic rotation + cooldown on 429/5xx/timeout/rejected key, health lights (green/yellow/red), "Test key" button (read-only call) for Gemini, OpenAI, Groq, OpenRouter, ElevenLabs, Cartesia, Fish, Azure; MiniMax + SILMA registered as clearly-marked stubs. Usage & cost meter.

### How it was tested (in the build sandbox)
- API: `pytest` → **58 passed** against real PostgreSQL 17 + pgvector 0.8 (CI uses Postgres 16 + pgvector). Includes: org A cannot read/modify org B (users, settings, contacts, tags, stages, deals, products, knowledge, keys); 1,000 leads + 100 duplicates import → 1,000 contacts; key rotation, cooldown growth, provider fallback, "turning off a key shows yellow and the next key is used".
- jobs: 3 passed. voice-worker: 2 passed. `ruff check` + `ruff format --check` clean.
- Web: `npm run lint`, `npm run typecheck`, `npm test` (AR/EN message parity), `npm run build` all pass. Ran the production web server + API locally and checked every Phase-1 screen in Arabic/English, light/dark, desktop/phone with a headless browser.
- **Not run in the sandbox:** `docker compose up` itself (no Docker there). Each service was run directly instead. First real Docker run is on the owner's PC (docs/RUN_ON_WINDOWS.md).

## Next step
**Phase 1, Step 1.5:** Agent Studio + Voice Studio + "Talk to it" browser test using Pipecat in `services/voice-worker` (Gemini Live primary, pipeline fallback through `key_manager`). Behaviours: wait for caller to speak first, barge-in, natural fillers, polite close, dialect mirror switch (default OFF, flag already exists). Voice preview, voice-clone upload, MP3 background/hold sounds. Also: generate embeddings for `knowledge_chunks` and add knowledge search. See `docs/VIBE_CODING_PROMPTS.md`, Prompt 5.

## Known issues / not done yet
- `docker compose up` was not executed in the build sandbox (no Docker). Expect the first run on Windows to take 5–10 minutes. If a container fails, run `docker compose logs --tail 100` and paste the output to the AI.
- Leads **kanban** view, deals screen and companies screen are not built yet (APIs exist; table view works).
- Knowledge embeddings are not generated yet (column ready; step 1.5).
- MiniMax and SILMA adapters are stubs (keys can be saved and ordered; no test call).
- Login rate limit is per API process (fine for one container; move to Redis when scaling).
- "Stop All" on Home is a disabled placeholder until calls exist (Phase 2).
- Google Sheets / Google Contacts import: Phase 3.
- CI uses actions/checkout@v4 & setup-*@v5 (GitHub shows a Node 20 deprecation warning; harmless for now).

## Key decisions so far
See `docs/DECISIONS.md` (newest first). Highlights: multi-company SaaS; own key_manager (no LiteLLM); own CRM (no n8n/Twenty/EspoCRM); automatic tenant isolation; web proxies the API; dialect mirror OFF by default; SIM Box via EC25-EUX + STC.

## Repo
- GitHub: https://github.com/samie3/nida — `main` (stable) and `phase-1` (this work).
- How to run: `docs/RUN_ON_WINDOWS.md`. How to develop/test: `docs/DEVELOPMENT.md`.

## Open questions for the owner
- Product name (Nida AI is a placeholder).
- Does the owner have a Commercial Registration (CR)? Needed for official business numbers and for selling.
- Which SIM operator for the first test (STC recommended).

## Known risks
- EC25 VoLTE on Mobily/Zain is unverified; STC has a firmware profile.
- Carriers may block SIMs doing bulk automated calls; legality of GSM gateways in KSA is unverified. Ask CST/a lawyer before selling the SIM Box.
