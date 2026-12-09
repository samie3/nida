# HANDOVER — current state

_Last updated: 2026-12-09 (by Hark, during Phase 1 build)_

## Status
- Phase 1 in progress on branch `phase-1`.
- **1.1 Skeleton: done.** apps/web (Next.js 16, next-intl AR/EN + RTL, Tailwind 4, dark/light, PWA manifest, login/setup/health pages, dashboard shell), services/api (FastAPI, SQLAlchemy 2, Alembic, full Phase-1 schema migration), services/jobs (arq worker placeholder), services/voice-worker (health + adapter interfaces), docker-compose.yml, GitHub Actions CI.
- **1.2 Auth + multi-tenancy: done.** Argon2id passwords, signed httpOnly session cookie, roles owner/admin/agent/viewer, login rate limit, first-run setup page, platform-owner CLI, automatic org_id filter on every query (`services/api/app/tenancy.py`) with tests proving org A cannot read or modify org B.
- **1.3 Business Workspace + CRM + Import: done.** Workspace (profile + weekly hours, services & prices in SAR with offers/FAQs, instructions, knowledge upload with text extraction for txt/pdf/docx + chunks table with pgvector column, team for transfers), CRM (contacts, companies, tags, pipeline stages, deals, consents with proof, DNC list, contact memory, timeline events), Import (Excel/CSV/paste, Arabic+English column matching, +966 E.164 phone normalization, duplicate merge by phone/email, consent column). Screens: Home, Workspace, Leads, Contact page, Import, Settings (company, team logins, features, compliance/DNC, password, activity log, platform companies). Test: 1,000 leads + 100 duplicates import → 1,000 contacts.
- 1.4 Integrations & Keys + key_manager: in progress.

## Key decisions so far
- Product is **multi-company SaaS**, sold to many sectors, not built only for the owner.
- Telephony: owner's own SIM cards via **Quectel EC25-EUX** USB modems (STC VoLTE SIM tested first) → Asterisk + chan_quectel. No Twilio.
- The phone part runs on a small **"SIM Box"** (x86 mini PC, Linux, hidden). The app itself runs in Docker (owner's Windows PC for development, a cloud server for customers).
- Voice: Gemini Live primary. Fallbacks: OpenAI Realtime → pipeline (Groq STT + LLM via OpenRouter/Groq/Gemini + TTS from SILMA / Cartesia / ElevenLabs / Fish / MiniMax / Azure ar-SA).
- Own lightweight `key_manager` for key rotation and fallbacks (no LiteLLM).
- Own built-in CRM and automation engine (no n8n/Twenty, due to licenses).
- Dialect mirror = feature switch, **default OFF**.
- Per-contact memory + callback scheduling ("call me in 10 minutes / tomorrow").

## Repo
- GitHub: https://github.com/samie3/nida

## Next step
- **Phase 1, Step 1.4:** Integrations & Keys + key_manager.

## Open questions for the owner
- Product name (Nida AI is a placeholder).
- Does the owner have a Commercial Registration (CR)? Needed for official business numbers and for selling.
- Which SIM operator for the first test (STC recommended).

## Known risks
- EC25 VoLTE on Mobily/Zain is unverified; STC has a firmware profile.
- Carriers may block SIMs doing bulk automated calls; legality of GSM gateways in KSA is unverified. Ask CST/a lawyer before selling the SIM Box.
