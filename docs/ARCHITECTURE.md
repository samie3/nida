# ARCHITECTURE

## Big picture
```
[Customers' phones] ⇄ [SIM Box: EC25 modems + Asterisk + chan_quectel]  ⇄(secure tunnel)⇄  [Nida Cloud]
                                                                                 ├─ web (Next.js): landing + dashboard
                                                                                 ├─ api (FastAPI): CRM, campaigns, settings, auth
                                                                                 ├─ voice-worker (Python + Pipecat): live AI calls
                                                                                 ├─ jobs (Python worker): scheduler, follow-ups, enrichment, reports
                                                                                 ├─ PostgreSQL (+ pgvector for knowledge)
                                                                                 ├─ Redis (queues, live state)
                                                                                 └─ Storage (recordings, files; S3-compatible e.g. MinIO)
```

## Technology (all modern, permissive licenses)
| Layer | Choice | Why |
|---|---|---|
| Front end | Next.js + TypeScript + Tailwind + shadcn/ui, next-intl (AR/EN, RTL), PWA | Fast, beautiful, installable on phone |
| API | Python FastAPI + SQLAlchemy + Alembic | Simple, typed, AI-friendly |
| Voice | Pipecat (BSD) inside `voice-worker` | Barge-in, turn detection, swappable providers |
| Telephony | Asterisk 20 + chan_quectel (separate service on SIM Box), AudioSocket/ARI to voice-worker | Own SIMs, no Twilio |
| DB | PostgreSQL 16 + pgvector | One database for CRM + knowledge search |
| Queue | Redis + our worker (RQ or Arq) | Light, reliable scheduling |
| Auth | Our own (FastAPI + secure sessions) or an open-source library; roles per org | Multi-tenant |
| Deploy | Docker Compose (dev on Windows via Docker Desktop; prod on a Linux cloud server, Saudi region preferred for PDPL) | One command up |
| Remote access | Tailscale / WireGuard between SIM Box and cloud and for admins | Private, no open ports |
| CI | GitHub Actions: lint, tests, build | Nothing broken reaches `main` |

## Provider adapters (with fallbacks)
Every external service implements a small interface: `health()`, `call()`, plus cost reporting.
- **Realtime voice:** Gemini Live → OpenAI Realtime → Pipeline.
- **Pipeline:** STT (Groq Whisper → Deepgram → Azure) + LLM (Gemini → Groq → OpenRouter) + TTS (SILMA → Cartesia → ElevenLabs → Fish/MiniMax → Azure ar-SA).
- **Messaging:** WhatsApp Cloud API (official, default) | Evolution API (optional, unofficial, warns about ban risk); SMS via SIM Box; Email via Gmail API or SMTP.
- **Google Workspace:** OAuth per org: Gmail, Calendar, Contacts, Sheets, Drive.

## key_manager (own module, ~200 lines)
- Stores many keys per provider per org (encrypted).
- Picks the healthy key with free quota; on 429/5xx/timeout it marks the key cooling down and tries the next key, then the next provider.
- Records usage and cost. Exposes health lights to the dashboard.
- One account per provider recommended; never encourage abusing free tiers.

## Data model (core tables, all with org_id)
orgs, users, roles, sectors, business_profile, products_services, instructions, knowledge_docs, knowledge_chunks, contacts, companies, contact_memory, tags, pipeline_stages, deals, campaigns, campaign_leads, calls, recordings, transcripts, messages (sms/whatsapp/email/dm), automations, automation_runs, tasks, meetings, voices, agents (persona/script), providers, api_keys, sim_devices, dnc_list, consents, feature_flags, audit_log, usage_costs.

## Reliability
- Health checks + watchdog restart for every container and modem; WhatsApp alert to the admin.
- Provider failure never means dead air: fallback, then a polite recorded message + callback scheduled.
- Nightly backups (DB + recordings) to Google Drive/S3; restore tested monthly.
- Staging and production environments; database migrations reviewed.
