# HANDOVER — where Nida stands today

_Last updated: 2026-12-18 (Riyadh time). Written in plain words for the owner and for the next AI._

## Newest (2026-12-18, branch `featC`): Nida runs in Docker, ready for a real server
- **Docker packaging.** The api, jobs and voice-worker images were built and started with `docker compose` and their
  health checks went green. Fixed along the way: the jobs worker was calling the API at the wrong address inside
  Docker (nothing timed ever ran), the API was not shutting down cleanly, images were bigger than needed, no image had
  a health check of its own. `scripts/smoke.sh` checks every service, the pages, and a full sign-up + log-in through
  the website. Still to prove: the web image build and a full `scripts/smoke.sh` pass on the whole stack (see the
  "Status" line in `docs/MASTER_CHECKLIST.md` 13.5). CI has the job but GitHub Actions does not run until the
  account's billing is fixed.
- **One command makes the settings file with strong secrets:** `scripts/gen-env.sh` (Mac/Linux/server) or
  `scripts/gen-env.ps1` (Windows). `docs/RUN_ON_WINDOWS.md` uses it now.
- **Put it on the internet:** `docs/DEPLOY.md` (rent a server, point the domain, one command, automatic HTTPS
  with Caddy, nightly backups with `scripts/backup.sh`, updates). Files: `docker-compose.prod.yml`, `deploy/Caddyfile`.
- **Reports → Google Sheets (8.4):** a "Google Sheets" button on the Reports screen writes the summary,
  per-campaign and per-day tables (with the chosen filters, Arabic or English titles) to a spreadsheet in the
  company's Google account; next time it updates the same spreadsheet. Companies connected to Google before today
  press **Connect** once more (Sheets ticked) to allow it.
- **Known:** billing sweep/renew still need a nightly cron line on the server (in `docs/DEPLOY.md`); the SIM Box image
  is built only in CI/with hardware (`docker compose --profile simbox build simbox`).

## What Nida is
Nida is a website that a business uses to let an **AI make and answer phone calls** for it, in Arabic first
(English too). The calls go through the business's **own SIM card** in a small modem box (the "SIM Box"), not
through a paid phone service. Nida keeps a simple customer list (CRM), runs calling campaigns on a schedule,
records every call, writes a summary after each call, and follows the Saudi calling rules (hours, prayer times,
consent, "don't call me" list). Many companies can use one Nida (each sees only its own data), so it can be sold
as a monthly service.

## What works today (all of this is on `main` and passes its automated tests)
- **Sign up and log in**, company setup wizard, team roles (owner, admin, agent, viewer), Arabic and English,
  light and dark look, works on a phone screen.
- **Business Workspace:** company profile, opening hours, services and prices, instructions, knowledge files
  (PDF, Word, text) that the AI reads.
- **Customers (CRM):** contact list, tags, stages, consent, "don't call me" list, import from Excel / CSV /
  copy-paste with duplicates merged.
- **AI keys:** add many keys per AI company; if one key or company fails, Nida moves to the next one by itself.
  Health lights and a usage/cost meter.
- **Agent Studio:** build the AI caller (personality, script, objections, goodbye, behaviour switches, voice,
  knowledge), with version history. **"Talk to it"** lets you speak to it in the browser.
- **Voice Studio:** listen to voices, save favourites, clone a voice (with consent), upload your own sounds.
- **Phone calls (new today):** the AI agent now talks on real phone calls. It waits for the customer to say
  "ألو" on calls Nida makes, greets at once on calls the customer makes, says it is a digital assistant, says the
  company name and the reason for the call, says the call is recorded (only when recording is on), stops talking
  the moment the customer talks, and hangs up by itself after a polite goodbye. The words of both sides are
  saved with the call. Nida can now tell **busy** apart from **no answer**.
- **Campaigns:** pick who to call and when; Nida calls them one by one within the allowed hours, pauses for
  prayer and Jumu'ah, respects daily limits per SIM and rest time between calls, and retries no-answers.
- **Calls screen:** live calls, history, recordings you can play and skip through, transcript, AI summary, next
  step, callbacks list ("call me tomorrow" lands on tomorrow's list at the right time).
- **Stop All:** one red button ends every live call, pauses every campaign and rejects incoming calls.
- **Phone extras (2026-12-18):** your own sounds play on real calls (greeting jingle, "thinking" sound while
  the AI waits, hold sound, closing, quiet office background); the AI notices an **answering machine** and
  hangs up or leaves the campaign's short message; a **missed call** is called back within a minute (within
  your calling rules); a SIM that is rarely answered **rests** by itself; and a **watchdog** checks the system
  every minute, ends stuck calls, restarts a stuck modem and sends you **one** alert per problem. Settings:
  **Phones → Line protection**. The modem restart and the voicemail thresholds still need the real modem.
- **Selling it:** public website (landing, sectors, pricing), plans with limits (call minutes, phone lines,
  team seats), payments through Moyasar / Tap / Stripe (tested with a pretend payment company), invoices, and
  a console for you (the platform owner) to manage companies and plans.

### Important: what has NOT been tried for real yet
Everything above was tested by the computer with **pretend** AI companies and a **pretend** phone line. Nothing
has run yet with real AI keys, a real modem, or real money. Those first real tests are yours (see below).

## How to run it on your Windows PC
Follow **`docs/RUN_ON_WINDOWS.md`** step by step (install Docker Desktop, download the project, make the `.env`
settings file, run one command, open http://localhost:3000). The first start takes 5–10 minutes.

## What only you (the owner) can provide
1. **AI keys** — at least one Gemini key, plus one backup (for example Groq, and Cartesia or Azure for the voice).
   Add them in the app under **Integrations & Keys**, then try **Agent Studio → Talk to it**.
2. **The phone hardware** — a Quectel **EC25-EUX** modem and an **STC** SIM with VoLTE. Then follow
   **`docs/SIMBOX_SETUP.md`** (echo test first, then the AI agent, then the busy / no-answer check).
3. **The first Docker start on your PC** — `docker compose up --build -d` (we have run it on Linux/ARM; Windows
   Docker Desktop uses the same files). Tell the AI any error text you see.
4. **Settings in `.env`:** run `scripts\gen-env.ps1` once (`docs/RUN_ON_WINDOWS.md`, section 3); it fills every secret.
5. **Later, to sell it:** a Commercial Registration (CR), a payment account (Moyasar or Tap) and its keys,
   a check with CST / a Saudi lawyer about using SIM boxes, and the final product name ("Nida AI" is a
   placeholder).

## How a new AI continues this work
1. Read **`AGENTS.md`** (the rules), then **`docs/MASTER_CHECKLIST.md`** (every request, with its status and proof).
2. Pick the **first unchecked item** in "Next items to build, in order" at the bottom of the checklist.
3. Build it with automated tests on its own branch, make all tests and CI pass, merge into `main`.
4. In the same commit: update its line in `docs/MASTER_CHECKLIST.md`, add any decision to `docs/DECISIONS.md`,
   and update this file. Then tell the owner in plain words what changed and how to try it.
Developer details (commands, test setup): `docs/DEVELOPMENT.md`. Design of the system: `docs/ARCHITECTURE.md`.

## How it was tested (2026-12-11, build computer)
| Part | Result |
|---|---|
| API tests (real PostgreSQL 17 + pgvector) | **219 passed** |
| Voice worker tests (AI engine + phone line, pretend providers and pretend phone) | **47 passed** |
| Background jobs tests | **8 passed** |
| SIM Box reporter tests | **3 passed** |
| Code style checks (ruff) on all Python services | clean |
| Website: lint, type check, tests, production build | pass |
| GitHub automatic checks (CI) on `main` (commit `1694258`) | green |

## Known gaps (also listed in the checklist)
- Not yet tried with real AI keys, a real modem/SIM, real payments, or a real Docker start (owner steps above).
- Busy vs no answer uses an Asterisk "hangup handler" that has not run on the real modem yet.
- Your uploaded sounds (hold music, thinking sound) play in the browser test only, not on phone calls yet.
- Voicemail is not detected yet; transfer to a human needs a second modem (Phase 3).
- SMS, WhatsApp, email, Inbox, automations, calendar, reports, Google Workspace, CRM board, privacy tools, Redis and Phase 4 smart upgrades are **built on side branches but not merged yet** (see the next section).
- Login rate limit and voice tickets live in one server's memory (fine for one server; move to Redis to scale).

## Finished-but-not-merged work (pick this up FIRST)
These branches hold real, tested backend code. Their screens are half-written. None is on `main` yet, and their CI is red until the screens and translations are finished.

| Branch (use the `-wip` one, it is newest) | What is inside | Backend tests | What is left |
|---|---|---|---|
| `phase-3-wip` | SMS (via SIM Box), WhatsApp Cloud API, email (SMTP + unsubscribe), Inbox, opt-out on all channels, automations ("when → then"), built-in calendar + AI booking tool, live listen/whisper/take-over, Reports + Excel export, daily report, 05x/landline import fix | pass | Inbox/Calendar/Reports/Automations screens, Channels settings tab, translations `messages/phase3`, docs, merge |
| `google-workspace-wip` | Google connect (OAuth), Google Calendar 2-way sync + Meet links, Gmail send/receive, Google Contacts + Sheets import, live price sheet, nightly Drive backup | 30 new pass | sheets/backup cards, Integrations tab, `docs/GOOGLE_SETUP.md`, merge (share ONE `meetings` table with phase-3) |
| `platform-wip` | CRM board/deals/companies API, PDPL export + erase, sensitive mode (clinics), Redis rate limits, Docker CI "stack" job, PWA, Help center | 16 new pass | translations `messages/platform`, web build, `docs/TAILSCALE_SETUP.md`, `docs/OPERATIONS.md`, merge |
| `phase-4-wip` | Best time to call, A/B tests, reactivation, pre-call research, sparring, weekly coaching, shadow mode, referral ask, voice per lead, dialect voice, Hijri dates, cost + speed meters | 33 new pass | 3 screen tabs + `/smart` page, call `voice_worker/smart_api.py` from the phone agent handler, merge |

**Update 2026-12-12 afternoon:** all 4 branches now also have their screens and Arabic/English text written (Phase 4 and phase-3 already merged the latest `main` and wired the AI tools + smart features into real phone calls). Each still needs: one full test run, a final look at screenshots, then the merge below. Nothing is lost; the newest code is on the `-wip` branches.

**Merge order:** `platform-wip` → `phase-3-wip` → `google-workspace-wip` → `phase-4-wip`. Each adds one database migration after `p5_0001`; when merging, point each new migration's `down_revision` at the current head so there is only one head (`alembic heads` must show one line). Run all tests, then push `main`.

Still not built at all (see checklist): voicemail detection, your MP3 sounds on phone calls, transfer to a human, SIM rest when answer rate drops, call back missed calls in 60 s, modem watchdog, social DMs (Phase 6).

## Continue with Cursor, OpenCode, Claude Code or any AI (if Hark stops)
1. Install **Git** and **GitHub Desktop** (or use Cursor's built-in Git). Sign in as `samie3`.
2. Clone: `git clone https://github.com/samie3/nida.git` and open the folder in Cursor / OpenCode.
3. Paste this to the AI:

> Read AGENTS.md, HANDOVER.md and docs/MASTER_CHECKLIST.md. Then finish the "Finished-but-not-merged work" table in HANDOVER.md in the merge order given: check out each `-wip` branch, finish its screens and translations, run all tests (docs/DEVELOPMENT.md), merge into main with one Alembic head, push, and make GitHub CI green. After that, build the next unchecked items in MASTER_CHECKLIST.md one by one. After every step update HANDOVER.md and MASTER_CHECKLIST.md, commit and push, and tell me in simple words what changed.

4. To get the latest code later: `git pull`.

## Repo
- GitHub (private): https://github.com/samie3/nida — `main` is the only finished branch; it always runs. Old branches `phase-1`, `phase-1-5`, `phase-1-5-wip`, `phase-2`, `phase-5`, `phase-5-wip`, `integ-wip`, `int2-wip` are already inside `main` and can be ignored.
