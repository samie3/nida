# Copy-paste prompts for the owner

How to use: open the repo in **Claude Code** or **Cursor**. Paste one prompt. Wait until it says done and tests pass. Test it yourself as described. Then go to the next prompt. If something breaks, paste: _"Something is broken: [what you saw]. Read AGENTS.md and HANDOVER.md, find the cause, fix it with a test, and explain simply."_

---
**Prompt 1 (Step 1.1)**
> Read AGENTS.md, HANDOVER.md, docs/MASTER_SPEC.md and docs/ARCHITECTURE.md. Do Phase 1 Step 1.1 from docs/ROADMAP.md: create the monorepo skeleton (apps/web Next.js+TS+Tailwind+shadcn/ui with next-intl AR/EN RTL, services/api FastAPI, services/voice-worker, services/jobs, PostgreSQL+pgvector, Redis, docker-compose, GitHub Actions CI with lint+tests). It must start on Windows with Docker Desktop using one command. Add a health page. Write tests. Update HANDOVER.md. Then tell me in simple words how to run and check it.

**Prompt 2 (Step 1.2)**
> Continue with Phase 1 Step 1.2: multi-tenant auth (orgs, users, roles Owner/Admin/Agent/Viewer), org_id on every table, Apple-clean + Windows-11-style design system, dark/light, Arabic RTL. Prove with a test that org A can never read org B's data. Update HANDOVER.md and explain simply.

**Prompt 3 (Step 1.3)**
> Continue with Phase 1 Step 1.3: Business Workspace (profile, services/products with prices, instructions, knowledge uploads with pgvector search, team) and Import (Excel/CSV/paste/Google Sheets later) with smart column matching, duplicate merge and consent column. Tests. Update HANDOVER.md.

**Prompt 4 (Step 1.4)**
> Continue with Phase 1 Step 1.4: Integrations & Keys screen and our own small key_manager (no LiteLLM): many encrypted keys per provider, automatic rotation on 429/5xx/timeout, provider fallback order, health lights, usage/cost meter. Adapters for Gemini, Groq, OpenRouter, OpenAI, ElevenLabs, Cartesia, SILMA, Fish, MiniMax, Azure. Tests with fake providers. Update HANDOVER.md.

**Prompt 5 (Step 1.5)**
> Continue with Phase 1 Step 1.5: Agent Studio and Voice Studio, plus a "Talk to it" browser test using Pipecat in voice-worker (Gemini Live primary, pipeline fallback). Behaviors: wait for caller to speak first, barge-in, natural fillers, polite close, dialect mirror switch default OFF. Voice preview, voice cloning upload, MP3 background/hold sounds. Tests. Update HANDOVER.md.

_Prompts for Phase 2+ will be added to this file as we go._
