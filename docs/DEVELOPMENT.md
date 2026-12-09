# Development guide (for engineers and AI coders)

## Layout
```
apps/web               Next.js 16 (App Router) + TypeScript + Tailwind 4 + next-intl (ar default, en) — dashboard
services/api           FastAPI + SQLAlchemy 2 + Alembic — auth, tenancy, CRM, workspace, import, key_manager
services/jobs          arq worker on Redis (placeholder: heartbeat + echo task)
services/voice-worker  FastAPI health + provider adapter interfaces (Pipecat arrives in step 1.5)
docker-compose.yml     db (Postgres 16 + pgvector), redis, api, jobs, voice-worker, web
```

## Rules that the code enforces
- **Tenancy:** every tenant table inherits `OrgScoped` (`org_id NOT NULL`). Request sessions come from
  `deps.get_ctx`, which sets `session.info["org_id"]`; `app/tenancy.py` then adds `org_id = :org` to every ORM
  SELECT/UPDATE/DELETE and blocks writes into another org. **Never use raw SQL in routers.**
  Foreign ids sent by clients are re-checked through the scoped session (`_check_refs`, `crud_router(refs=...)`).
- **Auth:** Argon2id hashes; JWT (HS256) in an httpOnly, SameSite=Lax cookie; `token_version` revokes sessions.
  Login is rate-limited per email and per IP (in-process; move to Redis when the API runs >1 replica).
- **Browser → API:** the browser only talks to the web app; `apps/web/src/app/api/[...path]/route.ts` proxies to
  the API (`API_INTERNAL_URL`), so the cookie stays first-party. CORS is restricted to `CORS_ORIGINS`.
- **Secrets:** provider keys are Fernet-encrypted (`ENCRYPTION_KEY`) and never returned (only a 4-char hint).
- **i18n:** every UI string lives in `apps/web/messages/{ar,en}.json`; a test fails if a key is missing in one.

## Run tests locally (without Docker)
Needs PostgreSQL with the `vector` extension and Redis.
```bash
# API
cd services/api
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql://nida:nida@localhost:5432/nida_test   # db is wiped by the tests
ruff check . && ruff format --check . && pytest

# workers
cd services/jobs && pip install -r requirements-dev.txt && pytest
cd services/voice-worker && pip install -r requirements-dev.txt && pytest

# web
cd apps/web
npm ci && npm run lint && npm run typecheck && npm test && npm run build
```

## Migrations
```bash
cd services/api
DATABASE_URL=postgresql://... alembic revision --autogenerate -m "what changed"
DATABASE_URL=postgresql://... alembic upgrade head
```
The API container runs `alembic upgrade head` on every start.

## key_manager (services/api/app/key_manager)
`KeyManager(db).run(capability, call)` walks the org's fallback order (`provider_settings`), then each provider's
enabled keys by priority, skipping keys in cooldown. 429 / 5xx / timeout / rejected key → cooldown (60s, 120s,
240s… max 15 min; `Retry-After` respected; rejected keys 6 h) and the next key/provider is tried. A 4xx
"bad request" stops immediately. Every attempt is logged in `usage_costs`. `arun` is the async twin with a timeout.
Adapters (`adapters.py`) declare capabilities and a cheap read-only "test key" call. MiniMax and SILMA are
registered but marked `stub` (no public test endpoint yet).
