# HANDOVER — where Nida stands today

_Last updated: 2026-12-31 (Riyadh time). Written in plain words for the owner and for the next AI._

## Read first
1. [docs/WORLD_CLASS_CHECKLIST.md](docs/WORLD_CLASS_CHECKLIST.md): what is left for a world-class release, by priority
2. [docs/MASTER_CHECKLIST.md](docs/MASTER_CHECKLIST.md) · [docs/ROADMAP.md](docs/ROADMAP.md) · [docs/DEVELOPER_HANDOFF.md](docs/DEVELOPER_HANDOFF.md)

## 2026-12-31: sector packs, provider updates and split setup
- **Sector packs:** the platform owner can create, edit, clone, activate/deactivate and delete bilingual packs in the owner console. The original packs remain defaults. Signup and onboarding use the active catalog; database migration `sect_0001` adds sync-compatible pack records. As with other synced unique keys, independently creating the same key on both copies can produce a sync conflict.
- **MiniMax:** the key check uses its documented, read-only models endpoint. SILMA now publishes a public TTS v2 API: preview and voice-worker adapters are implemented and tested with mocked responses, but a live SILMA synthesis still needs an owner's real key and incurs usage charges. SILMA key testing remains unsupported without generating billable audio.
- **Split deployment:** `deploy/tailscale/compose.yml` and `remote.yml` plus `docs/TAILSCALE_SETUP.md` describe the PC-worker/SIM Box and remote API/web setup. Compose configuration has been checked; real Windows Docker host binding, tailnet routing and the EC25 modem still need owner-side tests. Render without tailnet connectivity cannot use that topology unchanged.
- **Human transfer:** the API chooses and records a target but does not dial or bridge the human; even an `ok: true` result only means selection. A second modem, bridge implementation and a real call test remain needed. See `docs/HUMAN_TRANSFER.md`.
- **Live check:** on 2026-12-31 at 20:32 Riyadh, `/ar/health`, `/`, `/en`, and both clinic pages returned 200. Arabic `مسار التنقل` and English `Breadcrumb` were observed, confirming the newer localized-breadcrumb fix is live; the exact running commit was not exposed.
- **Owner action:** set Render's `ENCRYPTION_KEY` to the existing derived key using the safe migration order in `docs/OPERATIONS.md`, then manually deploy the new commit. Do not generate a different key over existing encrypted data. Back up/migrate the free Render database before its documented 2027-01-18 expiry and address ephemeral uploads/recordings.
## 2026-12-31 (later): audit fixes — don't-call hangup, frontend loading/errors, CI/security, scheduled ticks

- **"Don't call me" always ends the call (when the polite hang-up setting is on).** `DO_NOT_CALL_RE` was cherry-picked from the old audit branch into `services/api/app/call_intelligence_ava.py`: an explicit "don't call me" now ends the call even when the customer adds a question in the same breath (e.g. "don't call me again — what is this about?"). The setting stays **off by default**; the one-ring idea from that branch stays deleted (removed in the P0 safety pass). Regression test in `tests/test_call_intelligence.py`. The old pull request #3 was closed with a note saying the good part was taken and the rest stays out.
- **Screens no longer go blank or sit spinning:** shared loading/error screens for the whole dashboard and sign-in area, a shared "couldn't load — try again" message with a retry button on the main pages (home, leads, calls, campaigns, social, phones, calendar, integrations, inbox), a "skip to content" link, bigger tap targets on the integrations screen, and the usage table scrolls sideways on phones instead of squeezing. (Arabic wording added too.)
- **CI now also checks the WhatsApp bridge and the online (Render) build**, plus a separate security scan (Python/npm package audits + secret scan) and automatic "new version" notices for packages (Dependabot). `ENCRYPTION_KEY` is now declared explicitly for the online copy — see the rotation warning in `docs/OPERATIONS.md` ("Rotating secrets") before ever changing `SECRET_KEY` online.
- **Two chores now run by themselves** (jobs worker → new `/internal/billing/tick` daily and `/internal/social/tick` every 3 minutes): billing trial/period marking + renewal invoices, and reading new X mentions/DMs. Both were previously manual CLI/button steps. Every `/internal/*` route now has an automatic test proving it refuses callers without the internal token (`tests/test_internal_auth.py`, route list read from the live app).
- **Docs corrected:** ROADMAP phases 3–4 are done in software (not "not started"); the stale "CI is not running / GitHub billing" notes in HANDOVER and DEVELOPER_HANDOFF are replaced (CI is green again); `.env.example` now documents the add-on folders and jobs timing variables the code actually reads.
- **Still blocked on the owner/hardware:** Manual Deploy on Render and the existing-derived `ENCRYPTION_KEY` (safe order in OPERATIONS.md), real provider/payment/Meta/X/Google keys, EC25/SIM hardware test, WhatsApp QR scan and a human-transfer second modem and bridge implementation.

## 2026-12-31: body-size caps + test/doc fixes (full takeover audit)

- **Oversized bodies refused early (413), never buffered unbounded:** JSON bodies over 2 MB in the NUL-scan middleware (`services/api/app/main.py`, streamed with early abort + bounded replay), the social Meta webhook over 1 MB before signature checks (`routers/social.py`, same cap as WhatsApp), and voice-clone samples over 10 MB both at the upload route and inside `VoiceCloner.upload_sample` (`voice_cloner.py`). Regression tests: `services/api/tests/test_body_limits.py`.
- **Calendar sync test made timezone-proof:** `test_two_way_sync_moves_cancels_and_mirrors` now compares instants (`datetime.fromisoformat(...) == local(...)`) instead of assuming UTC rendering — the old string-prefix assert failed on any server whose Postgres session renders `+03:00` (this was the one real API failure found locally).
- **Pillow floor:** `pillow>=12` added to API and voice-worker requirements (pip-audit CVE-2026-137940 affected older transitive builds; 13.0.0 is current and clean at the floor).
- **Localized breadcrumb label** on sector pages (`nav.breadcrumb` in ar/en site messages; was hard-coded English).
- **Restore docs fixed:** `docs/DEPLOY.md` now starts `db` before `pg_restore`; `docs/OPERATIONS.md` reads `POSTGRES_USER`/`POSTGRES_DB` from the container instead of hard-coding `nida`/`nida`, and notes the manual vs `backup.sh` file naming. Backup retention text now matches `BACKUP_KEEP_DAYS` (template: 30 days).
- **Verified locally:** API targeted suites green (body limits, input hardening, Google sync, social); web lint + typecheck + 109/109 tests + production build green; ruff check/format clean. **CI note (superseded same day):** the `BlobNotFound` log-blob problem belonged to expired logs of older runs; fresh runs on `main` are green (see the 2026-12-31 entry above).

## 2026-12-28: P0 safety fixes (branch `fix/p0-safety`)

- **One-ring removed.** No "ring once and hang up" setting, screen text or code path is left (API call
  settings, voice-worker `telephony/manager.py`, Call rules screen, help article, messages).
- **Campaign pause for review instead of "SIM rest".** Nida no longer rests SIMs or spreads calls over other
  SIMs to look less like an auto-dialer. `services/api/app/calls/reputation.py` pauses a running campaign for a
  person to review when its answer rate falls under 25 % over its last 30 calls (needs at least 15), or after
  5 failed calls in a row on our side (`paused_reason` `low_answer_rate` / `too_many_errors`); the owner is told
  once and the campaign screen shows why. Resuming starts a fresh sample.
- **Blocked SIM detection.** When the network or modem says the SIM is barred or refused (Q.850 cause 8, 52, 53,
  "registration denied", PUK), the line is marked unavailable (`rest_reason = sim_restricted`), nothing is dialled
  on it and the admin gets an alert. Only an admin brings it back with "Check again" on the Phones screen.
- **Recording consent order.** When the recording notice is on, nothing is recorded until the greeting with the
  notice has played in full; if the customer talks over the notice, that call is not recorded.
- **Polite hang-up off by default**; when turned on, the customer always hears a short goodbye first.
- **Add-on secrets encrypted only.** Add-ons holding passwords or keys keep them only in the encrypted
  database row; files exist only during one call and are wiped; older plain files are moved in and deleted
  (`services/api/app/addon_scope.py`).
- **Ring time 45 s** by default; a company may shorten it but never below 25 s (the old 12 s cut people off).
- **No duplicate dialing.** The same number is never rung on two lines at once (campaigns, callbacks, test
  calls); a busy number is tried again 2 minutes later (`dialer.number_on_a_call`).
- **Google status:** `/google/status` returns the app code and return link to the platform owner only.
- **Tests:** API `tests/test_p0_safety.py`, voice-worker `tests/test_p0_safety.py`, web `tests/p0-safety.test.ts`.
  Gates: API 721, voice-worker 180, simbox 34, jobs 38, web 109; typecheck, eslint and ruff clean.

## 2026-12-28: reliability + design audit (branch `hark/audit-28dec`)

- **How it was checked:** every API route called with no sign-in (only health, public plans/sectors/config,
  compliance cities, auth status/logout answer; internal routes 503 without the internal key), then signed in
  with wrong values (wrong types, NUL characters, broken dates, huge numbers), then as a *viewer* with every
  change route (nothing changed except reading a campaign preview and marking own notifications read).
  Playwright on a local stack: all screens, ar + en, 1440 + 390, light + dark (43 addresses, 344 page loads): no console errors, no failed requests, no sideways overflow, correct lang/dir; the only flags are the deliberate 404 test address and `/go` (the launcher probes the PC copy and then moves on, so its check request is cut on purpose).
- **Fixed (were 500 errors):**
  1. A NUL character (`%00` / `\u0000`) in a search or a saved text crashed Postgres queries (customers board,
     owner console companies, lead knowledge): now a plain 400 `invalid_characters` (`app/main.py`).
  2. Customer care availability / booking with a missing or wrong start time or length: 422
     `invalid_start_time` / `invalid_duration` (5 to 240 minutes); texts trimmed to 2000.
  3. Voice clone: a body that is not an object, bad base64, or an unknown voice: 400 / 404, not 500;
     preview speed kept between 0.5x and 2x, preview text cut at 500.
  4. Social outreach search plan: `limit` kept between 1 and 100 (was unlimited and crashed on text).
  5. Add-on routes (`/api/v1/...`, `/api/addons/...`): a leftover wrong-type error is a logged 422
     `invalid_input`; elsewhere a logged 500 `server_error` with a plain sentence.
- **Business-ready wording:** 38 API error codes had no sentence and showed "something went wrong"
  (e.g. file too large, wrong confirm word, sign-up link expired, account suspended); all now have plain Arabic
  and English text. A web test compares the API's codes with the message files so a new code without text fails.
  Google not-ready text no longer promises "coming soon" (it says to contact support); a test blocks
  "coming soon" texts.
- **Design:** cards 14 px corners (as in DECISIONS, code had 12 px); empty states less tall (py-10) with a
  compact variant inside cards (billing invoices); billing usage with no limit shows the number used and no
  empty bar; Arabic "يتجدّد كل بضع ثوانٍ" (refreshes) instead of "يتحدث" (talks); consent filter "كل الموافقات"
  (was cut on phones).
- **Tests:** API `tests/test_input_hardening.py`; web `tests/audit-28dec.test.ts`. Gates: web lint + typecheck + build OK, web 104 tests; API 703 passed; jobs 38, voice-worker 168, simbox 33; ruff check + format clean.
- Screenshots (local, not in the repo): `work/shots-nida-28dec/` in the Hark workspace.

## 2026-12-27: Google screen in plain words + real return link on Render (branch `fix/google-plain-language`)

- **Return link**: `APP_URL` now falls back to `RENDER_EXTERNAL_URL` (set by Render) when it is empty or still
  localhost, in both `services/api/app/config.py` (validator; covers the Google/social OAuth redirect,
  e-mail unsubscribe/verify links, billing return links) and `deploy/render/start.sh`. Tests:
  `services/api/tests/test_public_app_url.py` (no database needed: `pytest --noconftest`).
- **Integrations → Google Workspace**: when Google is not turned on, company users and admins see one
  sentence ("ربط Google غير متاح بعد. سيتم تفعيله قريبًا.") and no buttons. The "own Google Cloud app"
  section is only for the platform owner (`can_set_platform`), behind a quiet "Advanced options" link.
  Error texts companies can see no longer mention Client ID / secret / redirect URL / consent screen.
- **Owner console → Settings → Google**: plain labels ("App code", "App secret code", "Return links")
  with Google's own names in the hints, plus a 4-step list.
- **Social settings**: the developer app-keys card is hidden from non-admin users.
- Test: `apps/web/tests/google-plain-language.test.ts`.
- Still needed to make Google work: the platform owner creates a Google OAuth client (Web application)
  and pastes it in the console with the return link `https://<site>/api/google/oauth/callback`.

## 2026-12-27: customer-care settings screen (branch `hark/customer-care-screen`)
- **New:** Settings > Advanced > **Customer care** (خدمة العملاء: المواعيد والمتابعة والعروض), link `/settings?tab=care`.
  Appointments: remind before the appointment + minutes (5 to 120), check the calendar is free before booking, add an
  online meeting link. Follow-ups: gentle reminders, every 3 or 5 days, review first or send automatically. Quotes: send
  the company profile and quote automatically after the call, by WhatsApp and/or email (at least one), review first or
  send automatically, company name and website on quotes (empty = workspace profile). Voice: everyday Saudi speech.
  Admins edit; others see it read-only. Save sends **only the changed keys** (`src/lib/customer-care.ts` `carePatch`),
  so calendar keys, sync, voices and the price list are never touched. No provider names on the screen.
- **API hardening** (`customer_care.py` `update_settings`): send modes only `approve_first`/`auto_send`, quote channels
  only whatsapp/email, company name/website trimmed to 200, every on/off setting stored as true/false (`BOOL_SETTINGS`).
- **Checked end to end** on a local stack with Playwright: ar and en at 1440 and 390, no overflow, no console errors,
  /ar screen pure Arabic; changing 5 days, send automatically, Saudi speech off and the company name then Save showed
  "تم حفظ إعدادات خدمة العملاء" and the API returned exactly those values.
- Still API-only (on purpose, they name providers or need keys): calendar provider and keys, Sheets/Contacts sync,
  Apps Script webhook, voice priority list, price list (the Workspace products are used for quotes).
- Tests: web `tests/customer-care-settings.test.ts` (92 web tests), API `tests/test_customer_care_settings.py` (692 passed).

## 2026-12-27: design check of the inner pages (branch `hark/inner-pages-design`)
- **Checked:** deals, pipeline, campaigns (list, new, detail), inbox, social, agent studio (list + agent), voice studio,
  automations (list + editor) in ar and en at 1440 and 390 wide with Playwright, on a local stack with Arabic sample data:
  48 screens, no horizontal overflow, no console errors, no failed requests, correct `lang`/`dir`.
- **Fixed:**
  1. Money on Arabic screens printed the formal "ر.س." (browser SAR format) → everyday **ريال** everywhere
     (`f.sar`, billing, plans, owner console; `src/lib/currency.ts` `sarUnit`, common `sar` message).
  2. Campaign calling window showed "10:00–20:00" on /ar → "١٠:٠٠–٢٠:٠٠" (`f.clock`) on the list, detail and new-campaign review.
  3. Tab counts (e.g. campaign detail "الكل 5") were Latin while the cards beside them were Arabic → locale digits in `ui/tabs.tsx` (every tab bar).
  4. Automation "new customer" trigger asked for typed English codes ("import أو manual أو whatsapp"; whatsapp never fires
     it) → two chips, أُضيف من الشاشة / من ملف استيراد (older custom labels still show and can be removed).
  5. Message placeholders were English on Arabic screens ({{first_name}}) → the API now also reads Arabic names
     ({{الاسم}}, {{الاسم الكامل}}, {{الشركة}}, {{المدينة}}, {{الجوال}}, {{الإيميل}}) in `messaging/service.py` `render`;
     Arabic recipes, the automation message hint and the templates hint use them. English names keep working.
  6. Automation step number in Latin digits → locale digits; the step header wraps on phones so the action name is not cut.
- **Left on purpose:** phone numbers stay Latin, left-to-right (`<Phone>`), as before; STOP / إيقاف on the inbox is the
  literal opt-out keyword; the ⌘K hint shows the key name "Ctrl".
- **Owner decision needed:** Voice Studio lists provider names (Google Gemini, OpenAI, ElevenLabs, Azure …) and every
  provider voice (Kore, Puck …) because it is where keys are added and voices compared. The rules say never show provider
  names and approved voices only; tell us whether to hide this page from company users, rename providers, or keep it admin-only.
- Tests: web `tests/inner-pages-design.test.ts`, API `tests/test_placeholders_arabic.py`.

## 2026-12-27: Grafana dashboard + free error tracking (branch `hark/monitoring-errors`)
- **Dashboard:** compose profile `monitoring` (`docker compose --profile monitoring up -d`, needs `METRICS_ENABLED=true`):
  Prometheus 3.1 (local :9090, 30-day history) reads the API's `/metrics`; Grafana OSS 11.4 (local :3001, admin /
  `GRAFANA_ADMIN_PASSWORD`) opens with the provisioned "Nida overview" dashboard (API up, calls started/failed 24 h and per
  hour, failure rate, leads waiting, alert list; Asia/Riyadh). Alerts in `deploy/monitoring/alerts.yml`: API down 2 min,
  over 30% of calls failing (15 min, 5+ attempts), leads waiting with no call for 45 min. Checked with the real
  Prometheus and Grafana binaries (scrape up=1, every panel query returns, rules load, datasource healthy); not yet run
  through Docker on the owner PC. Test `services/api/tests/test_monitoring_config.py` keeps dashboard/alerts in step with
  what `/metrics` serves.
- **Error tracking:** `sentry-sdk` (MIT) in API, jobs and voice-worker (`error_tracking.py` in each), off unless
  `SENTRY_DSN` is set (GlitchTip self-hosted or Sentry free plan). PDPL-safe: phone numbers and emails masked in messages,
  exceptions and breadcrumbs; no request bodies, cookies, user IPs or local variables; traces off by default. A real event
  sent to a local DSN arrived masked with its service name. Tests `test_error_tracking.py` in all three services.
- Settings documented in `.env.example` (`GRAFANA_ADMIN_PASSWORD`, `SENTRY_DSN`, `SENTRY_ENVIRONMENT`,
  `SENTRY_TRACES_SAMPLE_RATE`) and `docs/OPERATIONS.md` "Monitoring and error alerts".
- Gates: API ruff + format + 686 passed, alembic one head `soc_c22_0001`; jobs 38, voice-worker 168, SIM Box 33 (ruff clean).
  Web code unchanged in this batch (last run: lint, tsc, 83 tests, build green).
- **Owner:** run the monitoring profile once and paste a free GlitchTip/Sentry DSN. **Next:** inner-page design check.

## 2026-12-27: gates re-run + Arabic normalizer dates and names (branch `hark/normalizer-dates-names`)
- **Gates on main `5396ae5`, all green:** API ruff + format + pytest (681 passed) on Postgres 17 + pgvector, alembic one head
  (`soc_c22_0001`); jobs 35, voice-worker 144, SIM Box 33 (ruff clean in all); web lint, tsc, 83 tests, `next build`.
- **Docker smoke not run:** the build machine has no Docker. Still needs the owner's PC (`scripts/smoke.sh` or the Windows installer).
- **Voice normalizer, dates:** `2026-12-27`, `27/12/2026`, `٢٧-١٢-٢٠٢٦` → "سبعة وعشرين ديسمبر ألفين وستة وعشرين";
  `15/9/1448هـ` → "خمسة عشر رمضان ألف وأربعمية وثمانية وأربعين هجري" (Hijri month names for هـ or years 1300-1600);
  `2019م` → "... ميلادي"; "يوم 5/1" → "خمسة يناير" (a day/month without a year only after a date word, so "3/4" stays a number).
- **Voice normalizer, names:** titles `د.` / `م/` / `أ.` → دكتور / مهندس / أستاذ (feminine form before common women's names:
  مهندسة سارة); "م" right after a number stays PM. Common names in English letters inside an Arabic sentence → Arabic
  letters (Mohammed → محمد, Noura → نورة), so a lead's imported name is said right; family names and brands stay as written,
  English sentences untouched. Code `services/voice-worker/voice_worker/engine/arabic_speech.py`, tests
  `tests/test_arabic_speech.py` (voice-worker 165 passed). Not yet heard over the real GSM line.
- **Next:** Grafana dashboard for `/metrics` + free error tracking (GlitchTip/Sentry free), inner-page design check,
  customer-care settings screen. Docker smoke and hardware rows need the owner.

## 2026-12-26: end-to-end audit (branch `hark/e2e-audit-26dec`)
- **All gates green:** web lint, typecheck, 83 web tests (incl. 3 new in `tests/e2e-audit.test.ts`), `next build`; API ruff + format + pytest on Postgres 17 + pgvector
  (678 passed, 1 skipped); jobs 35, voice-worker 115 (1 skipped), SIM Box 30; ruff clean in all four services.
- **Browser sweep:** every page (37 addresses incl. lead/campaign/agent/company detail) in ar + en at 1440 and 390 wide:
  no console errors, no failed requests, no horizontal overflow, correct `dir`/`lang`.
- **Fixed:** (1) any unknown address (`/ar/whatever`) showed Next's plain English "404 This page could not be found" with no
  `lang`/`dir`; now the branded, translated not-found screen (`app/[locale]/[...rest]/page.tsx`). (2) The landing page's demo
  form read `/api/workspace/profile` for visitors and logged a 401 in the console; the public form now uses a fixed region
  (`PhoneInput region="SA"`). (3) Render build baked `https://nida.onrender.com` (not this service) into canonical links,
  sitemap, robots and social cards; the Dockerfile now uses `NEXT_PUBLIC_SITE_URL`, else Render's `RENDER_EXTERNAL_URL`,
  else `https://nida-8yqc.onrender.com`.

## 2026-12-25: developer handoff (read this first, any AI or developer)
- **New developer? Start with `docs/DEVELOPER_HANDOFF.md`**: what Nida is, architecture, run locally, settings, gates,
  deploy (Render free, DB expires 2027-01-18, no backups), conventions, remaining work in order, owner-only blockers.
- **Quote PDF prints Arabic now** (it printed blanks for Arabic names/items): embedded font `services/api/app/fonts/DejaVuSans.ttf`
  (+ license), `arabic-reshaper` joins letters, `visual_line` orders right-to-left, `reportlab` writes the PDF (both added to
  `services/api/requirements.txt`, BSD/MIT). Test `tests/test_quote_pdf_arabic.py`. The quote is now pure Arabic
  when the client wrote in Arabic (labels, ريال, right-aligned) and pure English otherwise; `lang="ar"|"en"` forces one.
- **Company quote language (new setting):** customer-care setting `quote_language` = `auto` (default, follow the client's
  language) | `ar` | `en`, set via `POST /api/v1/customer-care/settings`; a bad value falls back to `auto`. An explicit
  `lang=` on `generate_quotation_pdf` still wins. Test in `tests/test_quote_pdf_arabic.py`. **Web control added:**
  Settings > Advanced > Company > "Quote language" (rounded segmented control; تلقائي / عربي / إنجليزي on /ar,
  Automatic / Arabic / English on /en; tooltip; saved/error toast; admins only; hidden if the add-on API is unreachable).
  Web test `apps/web/tests/quote-language.test.ts`. Other customer-care settings are still API-only.
- **Teal polish:** the offline page was still blue (old accent) → teal tokens with readable button text in dark mode;
  browser bar colour and app manifest background now match the redesign's page background. Web lint, tsc, 74 tests, build green.
- **Design check (first pass, 6 main sections, ar/en, 1440/390):** no overflow or mid-word wrapping found; added tooltips to
  3 icon-only buttons, locale digits on the Calls readiness count, clearer hide label. Remaining items in handoff 9.3.
- **2026-12-26: Arabic digits inside Arabic text** on /ar (Calls call-intelligence cards showed "12 ثانية", "30 ث"; also
  agent knowledge count, automation delay, knowledge preview, magic-fill count) now use `f.number()`. Test
  `apps/web/tests/arabic-digits.test.ts`; web lint, tsc, 80 tests, build green.
- **Next, in order:** `docs/DEVELOPER_HANDOFF.md` section 9 (Docker smoke on a real machine first).

## 2026-12-24 21:30: main merged into `hark/upgrade-24dec` (pull request #4)
- The owner's audit commit on main (`5da1ffd`, inner-form validation, service error paths, `.env.example`) was merged into the
  redesign branch before merging the pull request. Both sides kept: the owner's checks (`automation-checks.ts`, `fieldsOk`,
  service error paths) run inside the redesigned screens and the lazy-loaded Smart tools; the new message keys
  (`errors.name_required`, phase3 `minutes_before`) sit in namespaces the route groups already ship (`tests/namespaces.test.ts`).
- Only this file conflicted in text; both entries are kept below, newest first.

## 2026-12-24 21:15: Final pass (same branch `hark/upgrade-24dec`, same pull request #4)
- Three commits on top of the redesign: "Final pass 1/3" (GitHub `9c51953`), "2/3" (`5f14d11`), "3/3" (`6e0c05b`).
  **`9c51953` and `5f14d11` must be merged together** (1/3 moves `(app)/layout.tsx` and `(auth)/layout.tsx` to
  `app-frame.tsx` / `auth-frame.tsx`; 2/3 adds the new small layouts back). That is fine as part of the pull request;
  just don't cherry-pick 1/3 alone.
- **Time zone (open item from 18:00 is closed):** every date and time follows the company's time zone (`me.org.timezone`),
  with **Asia/Riyadh as the fallback** when none is saved or the name is not a real zone. `src/lib/timezone.ts`
  (`safeTimeZone`, `ymdIn`, `tzOffsetMs`, `zonedMidnight`, daylight-saving safe) + `useOrgTimeZone()`; used by shared date
  formatting, call clocks, the reports date range, the calendar, the inbox and the home greeting. Test: `tests/timezone.test.ts`.
- **Lighter pages:** each route group ships only the message namespaces it uses (`src/i18n/namespaces.ts`;
  `tests/namespaces.test.ts` fails if a group uses one that is not shipped; `scripts/message-namespaces.mjs` prints the lists).
  Sign-in page HTML 68 → 14 KB gzipped; app routes ~2 KB smaller; Smart tools page 213.5 → 194.9 KB first load.
  The ⌘K palette is fetched when the page is idle or on first ⌘K; Smart tools, Settings and Social load each tool's code
  when it is opened. Cache headers: icons 1 day (+ stale-while-revalidate), offline page 1 hour, `sw.js` always re-checked.
- **Layout fixes:** sidebar background now runs the full height of the page; lead notes and knowledge notes use
  `dir="auto"` so mixed Arabic/English text reads the right way; calendar week view stacks the day and Hijri date so
  neither wraps mid-word.
- Checked: website lint, type check, **72/72 tests**, production build. API: 669 passed, 1 skipped, 0 failed (local Postgres 17).

## 2026-12-24 18:00: Redesign (same branch `hark/upgrade-24dec`, same pull request #4)
- Website look only: **no feature, route, screen or API call removed.** Commits "Redesign 1/6" … "6/6".
- **Design tokens** (`apps/web/src/app/globals.css`): new light + dark colours (`--bg`, `--bg-subtle`, `--surface`,
  `--surface-hover`, `--sidebar`, `--border`/`--border-strong`, `--text`/`--text-muted`/`--text-subtle`, `--accent-soft`,
  `--success/warning/danger/info` + `-soft`, `--shadow`, `--shadow-pop`, `--ring`, `--overlay`). Muted and subtle text pass
  WCAG AA (4.5:1) on page and card backgrounds in both themes.
- **Components** (`src/components/ui/*`): buttons/inputs 36 px (40 px large), visible focus ring, side panels (`sheet.tsx`)
  keep keyboard focus inside and close on Esc, toasts stack max 3 with a close button, one badge/tab/card style.
- **Sidebar**: labelled 236 px sidebar by default, collapsible to an icon rail (choice remembered), search field that opens
  ⌘K / Ctrl+K; the loading frame matches it (`components/shell/app-shell.tsx`, `(app)/layout.tsx`).
- **Sign-in screens**: brand panel on the left (desktop), clean single card on phones (`(auth)/layout.tsx`, `auth-card.tsx`).
- **Screens**: Home KPI cards link to their lists + setup counter; **all 9 lists use one table style**; phone numbers shown
  readable (`lib/format.tsx`); inbox, campaigns, pipeline board, settings, billing, integrations tidied.
- **Bugs fixed**: inbox conversation overflowed sideways on phones; reports page scrolled sideways in Arabic; call/lead detail
  pages stretched a card to full height; inbox times were always Riyadh (now the company's time zone); buttons nested inside
  links (invalid HTML, double clicks) removed.
- Checked: website lint, type check, 64 tests pass.
- **Open item (closed in the 21:15 final pass):** Riyadh time zone is still hard-coded in shared date formatting (`lib/format.tsx`, `components/calls/shared.tsx`,
  `i18n/request.ts`), the reports date range (`reports/page.tsx`) and the calendar (`calendar/page.tsx`). Only the inbox uses
  the company's time zone so far; the rest should follow `me.org.timezone` the same way.

## 2026-12-24 16:30: Hark upgrade — lighter, bug fixes, ⌘K search, UI polish (read this first, any AI)
- Branch `hark/upgrade-24dec` (from main a48b9ba), one pull request into `main`. **No feature, route or screen removed.**
  Owner asked: lighter/faster, bugs fixed, more useful features, a cleaner "top company" look. Not merged with any other repo.
- **New: one search box for the whole app (⌘K on Mac, Ctrl+K on Windows, or "/").** Search button at the top of the
  desktop rail and in the phone top bar. Finds every page (Arabic or English words: "عملاء", "leads", "agent stu"), quick
  actions (add a lead, new campaign, dark/light, switch language, sign out) and the company's **leads by name, email, city
  or phone** (Arabic digits work). ↑/↓ + Enter, Esc closes. Linear-style jumps: **G then H/L/D/C/M/I/A/S** = Home, Leads,
  Deals, Calls, Campaigns, Inbox, Agent Studio, Settings (never fires while typing in a field).
  Code: `apps/web/src/components/shell/command-palette.tsx`, matching in `src/lib/command-search.ts` (Arabic letter shapes
  أ/إ/آ/ا, ة/ه, ى/ي, harakat, tatweel, optional "ال"), strings in `messages/ui/*.json` → `palette`.
  Test: `apps/web/tests/command-search.test.ts`.
- **New: Workspace → Profile → "Phone country".** The API already stored `phone_region` but no screen could change it, so a
  company outside Saudi could not make "05…" style numbers read as its own country. Now a select (names in the screen's
  language + "+code"); after Save every phone field on screen follows at once (`setPhoneRegion` in `phone-input.tsx`).
- **Bugs fixed:**
  1. **Login rate limit could be dodged** (security): the web proxy passed the browser's own `X-Forwarded-For` to the API, and
     the API trusts its first entry, so anyone could pick a new "IP" per try. Now the proxy sends one address: the **last**
     X-Forwarded-For hop (the one Caddy adds), or the header named in `CLIENT_IP_HEADER`. Render serves through Cloudflare,
     which keeps the visitor's fake list, so `deploy/render/start.sh` sets `CLIENT_IP_HEADER=cf-connecting-ip`.
     Test: `apps/web/tests/proxy.test.ts`. (`.env.example` + `docker-compose.yml` document/pass the setting.)
  2. **Search boxes treated `%` and `_` as wildcards** (typing "50%" listed everything): leads, board, deals, companies,
     inbox, social, owner console. Now taken literally (`services/api/app/search.py` `like_contains`).
  3. **Board/deal search with Arabic digits found nothing** ("٠٥٥…"): the leads list read them, the board did not. One shared
     `contact_search` now does both. **Inbox search by "05…"** now finds "+9665…" numbers too.
     Test: `services/api/tests/test_search_helpers.py`.
  4. Personal-data export said "Exported at (UTC)" but wrote the server's local time; the file name used local time too.
     Both are UTC now. Research memory fallback time is time-zone aware (was naive).
  5. Keyboard focus ring forced rounded corners on every focused element (square rows/pills changed shape). Removed.
- **Lighter / faster:**
  - Cards no longer blur what is behind them (they are 96% opaque, so it was invisible) — only the floating bars (rail, top
    bar, phone tab bar, sticky/fixed panels) still blur. One GPU layer per card is gone: smoother scrolling on long lists/phones.
  - The ambient background is painted once on a fixed layer instead of `background-attachment: fixed` (which repaints the
    page on every scroll).
  - Lists cancel the old request when you type/page (`useApi` aborts it), so the browser stops downloading lists nobody sees.
  - Dead code removed (nothing called it): `get_db`, `new_id`, `org_of`, `sector_keys`, API `sms_parts` (the SIM Box keeps its
    own), web `resetPhoneRegion` (replaced by the working `setPhoneRegion`). `.gitignore` duplicates removed, build files ignored.
  - Dependencies checked one by one: every Python and web package is used; nothing to drop. (knip + vulture scans.)
- **UI polish (tokens only, every screen inherits it):** tighter card corners (18 → 14 px), headings balanced (`text-wrap`),
  slight negative tracking on Latin headings (not Arabic), thin theme-coloured scrollbars, `.kbd` key hints.
- **Checked:** API ruff + format clean; voice-worker / jobs / simbox test suites all pass + ruff clean; web lint (0), typecheck,
  64 tests, production build; `next start` smoke (public pages 200, app pages redirect to login). New API helpers tested
  with `pytest --noconftest tests/test_search_helpers.py` (3 passed).
  **Not run here:** the API suite (needs PostgreSQL, none in this sandbox) and screenshots (no browser libraries in the
  sandbox). Run `pytest` in `services/api` and click ⌘K once in ar + en before merging. GitHub Actions do not run while the
  owner's GitHub billing is failing.
- **Owner to decide:** (1) keep the tighter 14 px corners or go back to 18 px (one line: `--radius-card` in `globals.css`);
  (2) behind Cloudflare on your own server (not Render), set `CLIENT_IP_HEADER=cf-connecting-ip` in `.env`.
## 2026-12-24 18:00: deep audit finished — inner forms, error paths, Docker, installers (read this first, any AI)
- Branch `au24` (from main a48b9ba = local 2a9013c). **No feature or route removed.**
- **Inner forms, bad values (Playwright ar+en, 1440 and 390, `tmp/U/pw/verify.mjs` in the work dir, not in the repo):**
  Automations (blank step, recipe flow, callback "minutes before"), Smart tools (Cost & speed, Best time, Reactivation,
  A/B test, Personal touch retention, Practice), Voice Studio (clone sheet). All 10 checks pass in all 4 runs, no 5xx,
  no console/page errors, messages in the screen's language only. **Bugs found and fixed:**
  1. Automations saved message steps whose text was only spaces, and tasks/alerts titled "   " (API + web). Now every
     step's text is trimmed (`app/automations/engine.py` `clean_actions`); a message with no text or template is
     `message_required`; a blank task/alert title falls back to the automation's name. The editor stops the save itself,
     marks the step red with the reason and scrolls to it (`apps/web/src/lib/automation-checks.ts`).
  2. "Minutes before" of the callback trigger accepted -5 or "abc" (and an unreadable value could break the callback
     tick) → API `minutes_before` error for anything but a whole number 0..1440; the tick reads old bad values as 0;
     inline message in the editor. Tests `services/api/tests/test_automation_inputs.py`, `apps/web/tests/automation-checks.test.ts`.
  3. Smart tools number fields (A/B minimum calls, Best time samples/hours, Reactivation every/max, Cost & speed rate/
     dollar/target, research retention) had no checks: empty became 0 and out-of-range values went to the API and came
     back as a generic error. Saves without a `<form>` now run the same in-form checks (`fieldsOk` in
     `apps/web/src/lib/validity.ts`, messages from ValidationLayer under the field). Cost & speed limits now match the API
     (target 300-10000 ms, rate 0-100, dollar 0.01-100; it allowed 100-299 ms before, which the API refused).
  4. Voice clone accepted a name of only spaces (API) → `name_required` (test in `test_voice_studio.py`).
- **Error paths (voice-worker, jobs, SIM Box), tests in each service's `tests/test_error_paths.py`:** the key service
  down / 5xx / odd answer is now a normal provider error (the call says its fallback line instead of crashing); odd
  (non-JSON) answers from the API or ARI are handled in agent tools, tickets, live-listen, smart calls, call events;
  unreadable number settings fall back to defaults instead of stopping a service (jobs intervals and timeouts,
  `PROVIDER_TIMEOUT_SECONDS`, `VOICE_MAX_SESSION_MINUTES`, `ECHO_MAX_SECONDS`, `HEARTBEAT_SECONDS` (min 5),
  `JOBS_HEALTH_PORT`, `SMS_GATEWAY_PORT`); SIM Box SMS gateway answers 400 to a bad Content-Length, refuses non-text
  SMS, frees a thread after 15 s of a stalled body; the SIM Box reporter never stops on one bad cycle.
- **`.env.example`:** added an "Advanced (optional)" block (all commented, defaults shown) for settings the code reads
  that were not listed. **Windows scripts** (`install-nida.ps1`, `start-nida.ps1/.cmd`, `gen-env.ps1`): static review,
  ASCII only (safe for Windows PowerShell 5.1), no errors found.
- Docker smoke rerun pending (started 2026-12-24 17:34 +03; last full pass 20/20 on earlier main)

## 2026-12-23 22:30: compact pass, part 2 + form-by-form check (read this first, any AI)
- Branch `ux24` (from main 0d0b7fe). **No feature or route removed.**
- **Smart tools: 8 sections → 4** (`apps/web/src/app/[locale]/(app)/smart/page.tsx`): Overview (tiles + switches; *Cost & speed*
  folded under it) · When & who (Best time, Reactivation) · What to say (A/B tests, Personal touch) · Practice & coaching
  (Practice, Coaching). Each tool is a fold: the first one of a section is open, the rest open on tap and only then load
  their data. Old links `?tab=bestTime|reactivation|abTests|personal|practice|coaching|meters` open the right section with
  that tool unfolded (`?tab=<section>&open=<tool>`). Page title is now "Smart tools / أدوات ذكية" (matches the menu).
- **One title per screen:** on a section's top-level page the tabs above already name it, so `PageHeader` keeps the `h1`
  for screen readers only (`TitleShownByTabs` context set in `app-shell.tsx`). Detail pages (a lead, a campaign…) still
  show their own title.
- **Empty Leads:** one primary action — the empty state's *Add lead*; *Import* is a small link under it; the header Add
  button hides while the list is empty (and comes back with the first lead or any filter).
- **Form-by-form check** (Playwright, `tmp/U/pw/forms.mjs` in the work dir — not in the repo): every page/tab/header sheet
  form submitted empty and with bad values, ar+en, 1440 and 390; plus the real flows (add lead, note, tag, consent,
  import CSV, workspace profile/knowledge/product, campaign create+edit, calendar book/move/cancel, phone line, agent,
  team login). **Bugs found and fixed:**
  1. A name of only spaces was saved as an empty agent/company/campaign/line/automation/… (API) → every `name`,
     `org_name`, `full_name` body field now trims first (`app/text.py` `Text`), so "   " is a 422.
     Test `services/api/tests/test_blank_names.py`. Web: a required field holding only spaces now shows "required".
  2. A phone the app cannot read was still sent to the API (companies, do-not-call, leads, phones) and came back as a
     generic "some fields need review" → `PhoneInput` now blocks the submit with "check the number" under the field.
  3. Add lead with no phone and no email went to the API first → now stopped in the form with the same message.
  4. Social → daily limit left empty silently saved 0 (stops all messages) → the field is required.
  No 5xx, console or page errors in any run.
- **Still open:** automations recipe/flow click-through and the voice/A-B/practice forms inside folds were only opened, not
  submitted with every bad value; calendar booking on a Friday/Saturday shows "no times" (by design: working days).

## 2026-12-23 20:45: simpler navigation for non-technical users (read this first, any AI)
- Owner (19:50): "not very user friendly for non-tech, so many things, repeated or not merged, not compact". Branch `ux23`
  (from main b8cf9e2) did one consolidation pass on the web app. **No feature or API route was removed; only where things live.**
- Inventory of what was duplicated and where it went: `docs/UX_INVENTORY.md`.
- **Navigation = 6 sections** (`apps/web/src/components/shell/nav.ts`, `SECTIONS`, one list for everything): Home · Customers
  (Leads [list ⇄ board = `/pipeline`], Deals, Companies, Calendar, Import) · Calls (Calls, Campaigns, Reports) · Messages (Inbox,
  Social) · Agent (Agent Studio, Voice Studio, Smart tools, Automations) · Setup (Your business, Phones, Connections, Settings,
  Billing). Desktop: 84 px icon rail, short label + tooltip, bell + account avatar menu (appearance, language, help, owner
  console, sign out) at the foot. Phone: bottom bar (5 sections) + top bar (bell, Setup gear, avatar). A section's pages show as
  link tabs above the page (`SectionTabs` in `app-shell.tsx`). New page? Add it to `SECTIONS` (test `tests/nav.test.ts` fails
  if an `(app)` folder is not in exactly one section).
- **Merged:** Settings 11 tabs → 4 (Team logins · Call rules + do-not-call list · Privacy · Advanced = folded company/language/
  time zone, feature switches, password, activity log, platform). Settings → Channels moved to **Connections → WhatsApp, email &
  SMS** (`/integrations?tab=channels`); "Fallback order" folded under Connections → Usage; the duplicate channel-status card on
  Connections removed. Settings → Social (switches, daily limit, app keys) moved to **Social → Accounts** (admins). Home: one
  setup list (Quick Launch's phone line + agent steps added to the checklist; checklist hides when all done; "finish setup"
  banner not shown on Home; AI keys card shows one status, no provider names). Icon buttons with tooltips (leads/pipeline
  view toggle, stages, calendar settings, report exports); Smart tools tabs are icon tabs (`Tabs compact`).
- **Old links still work:** `/settings?tab=social|channels|compliance|company|features|security|audit|platform` and
  `/integrations?tab=order` redirect/open the new place (all in-app links and error "fix" links were updated too).
- **API fix found by the click-through:** first-use settings rows (smart, social/channel, calendar, phone, compliance) gave a
  500 when two requests created them at once; now `app/singleton.py` `save_first` (savepoint, reuse the winner's row).
  Test: `services/api/tests/test_settings_first_use_race.py`.
- Copy: no provider names in help/voice hints; Saudi wording for new strings; "Integrations & Keys" is now "Connections"/"الربط".
- **Left for the next pass:** Smart tools still 8 sections; page titles repeat the active tab name on some screens; the empty
  Leads list shows Import + Add while the header also has Add; full flow-by-flow click-through of forms (this pass crawled every
  screen + tab ar/en at 1440 and 390 with no console/HTTP errors).

## 2026-12-23 13:55: where things stand (earlier)
- GitHub `main` has everything Hark built up to 2026-12-23 01:00 +03: per-company add-on settings, URL guards, real Quick Launch,
  the "ماذا تقدّم" magic fill, the Social tab (DMs + auto-comment), add-on defaults from each company's own products/agent.
  All suites green (API, voice-worker, jobs, simbox, web lint/tsc/tests/build). Public mirror `samie3/nida-app` = Render.
- **2026-12-23 16:50 audit progress (branch fE23):** (a) API auth probe: every one of the 325 API paths answers 401/403 without a login except health, public config/plans/sectors, compliance cities, login/signup/verify flows, simbox pairing (token) and billing webhooks (signature) — all expected. (b) The 17 add-on modules are now linted and formatted with the normal ruff config (the exclude list is gone; add-on files get a small per-file ignore list in pyproject.toml). (c) The 4 unused copies in `apps/web/public/*_ui.js` were removed (the API serves its own copies of the A/B, live-call and add-on scripts). **Still to do:** web UI click-through ar+en desktop/mobile (Playwright), voice-worker/jobs/simbox error-path review, alembic down/up, docker smoke, EC25/installer scripts check.
- **Next job: full deep audit & fix (areas below; items above already done).** Areas: (1) API security + tenant isolation on every router incl. add-ons;
  (2) every web page ar+en, desktop + mobile: console errors, broken links, raw i18n keys, mixed language, RTL, empty states
  linking to fixes; (3) voice-worker / simbox / jobs error handling; (4) migrations up/down, Docker build + `scripts/smoke.sh`,
  `.env.example`, Windows installer scripts; (5) lint in the 17 ruff-excluded add-on modules, wire or remove the 4 unwired
  `apps/web/public/*.js`. Finish with commit message "Finalized: Full Audit & Fix Complete".
- Known open items: old shared add-on settings are not copied per company (each starts from defaults); Instant-Skip on by
  default (12 s); X DMs poll by button only; Maps links give name + address only; nothing tested on real accounts/keys/EC25.

## 2026-12-23: add-ons speak for the signed-in company (branch `fD23`, merged, on main 6c7961f)
- **No more sample sales text.** The add-ons (A/B scripts, customer care quotes, KB tone, inbox replies, social
  outreach, lead scoring, call relevance guard, keypad menu) shipped another business's offer, price, agent name
  and keywords as defaults. Now every default comes from the company itself (`app/addon_brand.py`,
  `company_kit` / `current_kit`): its active **products & services** (name, description, price → offer line like
  "X، Y (تبدأ من 45 ريال)", quote price list, keywords), its **workspace profile** (name, website, description,
  tone, branches) and its first active **Agent Studio agent** (name, tone). Cached 30 s per company.
- **No products yet?** Neutral words only (no prices, no business names): e.g. "خدمات تناسب احتياجك",
  price questions answered "الأسعار تختلف حسب اللي تحتاجه…", quotes wait for a price list. A/B status and customer
  care settings return `has_products` / `has_agent` + `setup_href` (`/workspace?tab=products`) / `agent_href`;
  the A/B and customer-care panels (`ab_hormozi_ui.js`, `customer_care_ui.js`) show an empty state linking there.
- **What the company typed still wins** (A/B kb, care price list, inbox/social settings, lead keywords). Lead
  scoring now saves only what was typed, so its keywords keep following the company's products.
- **Old saved defaults are ignored:** settings saved by earlier builds still carry the sample text; those exact
  values are recognised by fingerprint (only hashes are kept in code) and read as empty. Built-in A/B rows still
  holding the old texts are refreshed on start; a row the company edited is kept.
- Call relevance guard: dropped the video/marketing words, added the company's own product words (or
  `business_keywords` in the call settings). Keypad menu's built-in greeting says the company name.
- Not changed (lead-side, not the company's content): the lead scorer still gives a small bonus to leads that
  run an online store (Salla/Zid/Shopify links). The public site's sector demos (`messages/site/*.json`) are
  marketing examples with made-up businesses; one (real-estate) uses a real company name — owner to decide.
- Known limit: the quotation PDF writer prints ASCII only, so Arabic product names show as the item code.
- Tests: `services/api/tests/test_addon_company_defaults.py` (24): two companies get their own name/agent/offer/
  keywords/quotes/replies, no leaks, neutral when empty, typed values win, old samples dropped, no sample words
  left in API / voice worker / public JS.

## 2026-12-22 (later): add-on follow-ups finished (branch `fA22`, merged, on main c2c7ef1)
Everything listed as "still open" in the verification below, except where noted:
- **Add-on settings are per company now.** Call rules (Instant-Skip, smart hang-up; One-Ring was removed 2026-12-28), call controls,
  customer care, inbox, A/B tests, social outreach, EC25 add-ons (MCP, keypad menu, alerts/webhooks, modems),
  lead-scoring rules and pasted keys: each company has its own. They are kept in the database
  (`org_addon_settings`, migration `addon_0001`); the ones holding passwords/keys are stored encrypted. How:
  `services/api/app/addon_scope.py` (the add-on guard binds the company; each add-on engine is built per company
  in `<old folder>/org_<id>`, its settings files restored from / saved to the database). Defaults unchanged.
- **Phone line gets the call's own company rules** (`/internal/calls/{id}/context` reads that company's row).
- **No hard-coded business:** "Yaajes / yaajes.com" removed. The add-ons use the company's own name and website
  from Business Workspace (then the company name, then `BRAND_NAME`); a value typed in an add-on still wins
  (`app/addon_brand.py`).
- **Quick Launch bar is real:** a step is ready only when the company has a phone line / an AI caller / customers;
  each step links to the page that fixes it (Phones, Agent Studio, Customers). Before, it always showed 3/3.
- **Pasted-keys detector** (`/api/v1/keys/auto-detect`) is mounted, behind sign-in (reads any role, adds: admin).
- **Webhook / alert / booking-webhook URLs** may only call public `http(s)` addresses: every DNS answer is checked
  (no server-local, private network or cloud-metadata targets), again right before sending; no redirects
  (`app/net_guard.py`).
- **Phone line:** "ما ابغى" / "ما أبي" / "مو مهتم" count as not interested (they were read as a question because
  of "أبغى / أبي"); "ما ابغى بس كم السعر؟" still keeps the call going. Same in API and voice worker.
- **Saudi wording:** the new Arabic strings with formal tanween (تلقائياً، مجدداً، افتراضياً، حالياً، أولاً…) rewritten
  in everyday Saudi words (call rules screen, spoken goodbye lines, call-control messages, add-on texts).
- **Removed:** `apps/web/public/call_intelligence_ui.js` (the React call-rules panel + Quick Launch bar do its job);
  `services/voice-worker/voice_worker/{customer_care,saudi_norm}.py` (nothing used them). Lint warnings: 0.
- **Still open:** (1) settings saved before this change in the old shared folders are not copied to companies:
  every company starts from the defaults once (re-enter them once). (2) ~~The add-ons still carry sample sales
  text as defaults~~: done 2026-12-23 (`fD23`), defaults come from the company's products/agent. (3) the four unused `apps/web/public/*_ui.js` copies were removed 2026-12-23. (4) Instant-Skip ON by default (12 s) is
  unchanged. (5) The per-company engines are cached per API process (the API runs one process; with more
  processes, a change shows in the others after a restart).
- Tests: `services/api/tests/test_addon_settings_per_company.py`, `tests/test_net_guard.py`, new cases in
  `test_call_intelligence.py` and voice-worker `test_call_intelligence_worker.py`.
## 2026-12-22: Magic fill for the business profile (branch `fB22`, merged, on main c2c7ef1)
- **What the owner sees:** on **Workspace → Profile** and in **onboarding step 2** there is one box + one
  "عبّي / Fill" button. Paste a Google Maps link (also `maps.app.goo.gl` short links), a website, an
  Instagram/TikTok/X link, or type a few words. Nida reads it and fills: what you offer, business name, phone
  (normalised like everywhere else), website, branches, working hours, a tone suggestion, and a ticked list of
  products/services with prices. Filled fields are tinted teal with "Filled for you"; **Undo** puts the form back.
  **Nothing is saved until Save / Next**; ticked products are then added to Services (`source = magic_fill`,
  same name is skipped) so the agent uses them in calls.
- **How it reads:** `services/api/app/services/magic_fill.py`. JSON-LD / Open Graph / meta / headings first
  (works with no AI key), home page + up to 3 likely pages (about / services / menu / prices), then the
  company's own AI key pool (`app.ai.providers.complete_json`, rotation + cool-down, keys never deleted)
  turns the text into the fields: Arabic (everyday Saudi) on the Arabic screen, the page's language otherwise.
  An AI phone or price is kept only if its digits are really on the page.
- **Safety:** `services/api/app/services/safe_fetch.py`: http(s) only, ports 80/443/8080/8443, no
  user:pass@, every DNS answer must be public (blocks loopback, private, link-local/metadata, CGNAT, IPv4-mapped,
  `127.1`-style shorthands), the connection is pinned to the checked address (Host + TLS SNI keep the name),
  checked again on every redirect, ≤ 1.5 MB per page, 22 s in total. Admin only, 12 tries/min per company.
- **No AI key?** It still fills the basics and shows "Add an AI key …" with a button to Integrations & Keys.
- **Known limits:** a Google Maps link only gives name + address (Google shows phone/hours only to its
  JavaScript app or the paid Places API) → the box asks for the website. Instagram usually hides profiles from
  servers behind a login → clear message asking for the website / Maps link instead.
- **Endpoints:** `POST /workspace/magic-fill` `{input, locale}` → `{kind, mode, notice, tip, fields, filled,
  products, sources}` (errors `magic_fill_*`), `POST /workspace/products/bulk`. `PUT /onboarding/business` now
  also takes optional `tone`, `hours`, `locations`. No database migration (reuses `products_services`).
- Tests: API full suite passed (incl. 68 new in `tests/test_magic_fill.py`), ruff clean; web lint (0 errors),
  typecheck, 48 tests (6 new in `tests/magic-fill.test.ts`), production build. Screenshots checked: ar + en,
  desktop 1440×900 + mobile 390×844, profile and onboarding (empty, loading, filled, error).
## 2026-12-22 — Social DMs & auto-commenting (branch `fC22`, merged, on main c2c7ef1)
New **Social** screen in the sidebar (`/social`) and **Settings → Social**. In plain words:
- **One place for DMs** from Instagram, X, TikTok and WhatsApp. They are saved in the same message list as the
  Inbox, so the Inbox shows them too (with the platform icon) and offers "Open in Social" to reply. Reply box,
  **Suggest a reply** (AI writes it from your business info and agent tone; you check it before sending).
- **Auto-commenting rules** per platform: keywords (Arabic-aware: "سعر" matches "السعر"), fixed text with
  `{name}` / `{اسم}` or an AI reply, max per day, quiet hours. "Try a comment" shows which rule would answer.
- **Settings → Social:** on/off per platform for DM auto-reply and for auto-commenting. **Everything starts OFF.**
  Saved per company in Postgres (migration `soc_c22_0001`, after `rec_0001`). Daily safety limit (max 1000),
  hourly limit per platform, **Pause all** button (agents can pause, admins resume). Every automatic action —
  sent, held back (with the reason) or failed — is in the **Activity** tab.
- **Connect = official APIs only, nothing opens a browser on the server.** Instagram: Meta app keys → one click
  → Meta's own consent page → back connected; new DMs/comments arrive on the signed webhook
  `/api/webhooks/social/meta/<company id>` (URL + verify token shown in Settings → Social). X: OAuth 2.0 (PKCE);
  new DMs/mentions are read with the "Check for new messages" button (never more than once per 90 s).
  TikTok: account connects, but TikTok's API has no DMs or comment replies, so the screen says "not available".
  WhatsApp reuses the existing QR / Cloud API channel; its auto-reply switch also lives in Settings → Social.
  Keys: each company can paste its own in Settings → Social (encrypted), or the server owner sets
  `META_APP_ID/SECRET`, `X_CLIENT_ID/SECRET`, `TIKTOK_CLIENT_KEY/SECRET` in `.env` for everyone.
- The old add-on `social_outreach` ("open a sign-in browser on the server") now only does that with
  `SOCIAL_BROWSER_CONNECT=true` (default false) and only for admins.
- **Works without keys:** the whole screen, switches, rules, rule tester, activity log, WhatsApp auto-reply (if
  WhatsApp is set up), pause-all. **Needs keys:** Instagram (Meta app with Instagram messaging + comments
  permissions, app review for other people's accounts), X (developer plan that includes DMs + mentions),
  AI suggestions (an AI key in Integrations, like calls).
- Code: `services/api/app/social/{engine,platforms}.py`, `app/routers/social.py`, `app/models/social.py`;
  web `apps/web/src/app/[locale]/(app)/social/`, `src/components/social/*`, `src/components/settings/social.tsx`,
  `src/lib/social.ts`, `messages/social/*`. Tests: `services/api/tests/test_social.py` (28),
  `apps/web/tests/social.test.ts`. Checked 2026-12-22: API 538 passed + ruff clean; web lint (0 errors) +
  typecheck + 47 tests + build; Alembic head `soc_c22_0001`; ar/en desktop (1440) + mobile (390) screenshots of
  Social, Settings → Social and Inbox with no console errors and no raw keys.
- Next: run X polling from the jobs worker on a timer; first real test with the owner's Meta + X keys.

## 2026-12-22 verification of GitHub `b6452bc` (owner-side redesign + Call Intelligence)
Checked on branch `m22` (not pushed, not merged). Nothing from that push was removed.
- **Fixed — security:** the 9 new API add-on routers (call intelligence, social outreach, customer care,
  smart ops, unified inbox, A/B testing, call controls / voice clone, EC25 add-ons) answered **without a login**
  (93 routes, incl. inbox reply, email test, voice-clone upload, self-heal, webhooks). Now every one needs a
  signed-in user: reads any role, changes admin (call rules: agent, same as the Calls screen). One guard in
  `services/api/app/main.py` + `require_role_by_method` in `app/deps.py`. Test: `tests/test_addon_routes_auth.py`.
- **Fixed — tenant leak:** the Quick Launch bar counted agents/contacts/lines of **all** companies; now only yours.
- **Fixed — tests:** 3 API tests failed (2 new call-intelligence tests, 1 voice-preview test). The voice test
  now expects the new everyday-Saudi text (tanween dropped, owner rule); the API's not-interested check now
  skips questions ("غير مهتم بس كم السعر؟") the same way the live phone line already did.
- **Fixed — checks:** web lint error in `call-intelligence-panel.tsx`; ruff (904 API + 65 voice-worker errors):
  the 17 large add-on modules are listed in `extend-exclude` in each `pyproject.toml` (left as written so later
  pushes merge cleanly; lint them when next changed); the small routers/edited files were fixed.
- ~~**Still open:**~~ fixed 2026-12-22 (`fA22`, per-company `org_addon_settings`). Was: the add-on stores are global files/SQLite under
  `/data/uploads/*` (or `/tmp/nida_*`), **not per company** — on a multi-company server one admin's settings
  (e.g. Instant-Skip) apply to every company. `smart_keys` router is imported but never mounted.
  `apps/web/public/{ab_hormozi_ui,call_intelligence_ui,customer_care_ui,live_call_controls_ui,smart_dock_ui}.js`
  are not loaded by any page (12 lint warnings). `services/voice-worker/voice_worker/{customer_care,saudi_norm}.py`
  are unused copies. The Quick Launch bar always shows 3/3 ready (`or True` in the probe). Hard-coded
  `yaajes.com` defaults in the add-ons break the "no hard-coded business" rule. Instant-Skip ON by default now
  ends unanswered outbound calls after 12 s instead of 45 s (`RING_TIMEOUT_SECONDS`) for every call.
- Tests after the fixes: API 510 passed, voice-worker 103, jobs 26, simbox 26, ruff clean on all four;
  web lint (0 errors) + typecheck + 42 tests + build; one Alembic head `rec_0001`.

## Newest (2026-12-19): everything merged into `main`; Nida runs in Docker, ready for a real server
- **Docker works, for real (proven 2026-12-19).** All images (api, jobs, voice-worker, web) were built, the whole
  stack started with `docker compose up -d`, every container went healthy, and `scripts/smoke.sh` passed: health
  checks, Arabic and English pages, the app-install files, and a new company signing up, logging out and logging in
  through the website. Fixed along the way: the jobs worker called the API at the wrong address inside Docker
  (nothing timed ever ran), it sometimes lost a timed job on a closed connection, the API did not shut down cleanly,
  images were bigger than needed, no image had a health check of its own.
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
- Not yet tried with real AI keys, a real modem/SIM, real payments, a real WhatsApp/email account, or on a real internet server with your domain (owner items above).
- Voicemail thresholds, the modem restart and busy-vs-no-answer have only run on the pretend line; tune them on the real EC25.
- Transfer to a human (and warm handoff) needs a second modem line: the API picks the person, the call is not bridged yet.
- Social DMs (Phase 6): built 2026-12-22 (`fC22`); needs owner Meta/X keys to go live.
- See `docs/MASTER_CHECKLIST.md` → "Next items to build" for the short list.

## Where the code is (2026-12-19)
Every side branch is merged: `platform-wip`, `phase-3-wip` (SMS, WhatsApp, email, Inbox, automations, calendar,
reports, live listen/whisper/take-over), `google-workspace-wip`, `phase-4-wip` (smart upgrades), and the
2026-12-18 work (telephony extras, UI audit fixes + PWA, production Docker files, Sheets report export).
All of it is on **`main`** (merged from branch `phase-release` on 2026-12-19).
One database migration head: `tel_0001`.
Tested locally 2026-12-19 (GitHub Actions is off until the account's billing is fixed): API all tests pass,
voice-worker 89, jobs 20, simbox 11, web lint + typecheck + 19 tests + production build, plus the full Docker smoke test.
The old `-wip` branches and `phase-1…phase-5`, `integ-wip` can now be deleted.

## Continue with Cursor, OpenCode, Claude Code or any AI (if Hark stops)
1. Install **Git** and **GitHub Desktop** (or use Cursor's built-in Git). Sign in as `samie3`.
2. Clone: `git clone https://github.com/samie3/nida.git` and open the folder in Cursor / OpenCode.
3. Paste this to the AI:

> Read AGENTS.md, HANDOVER.md and docs/MASTER_CHECKLIST.md. Run all tests (docs/DEVELOPMENT.md) and keep one Alembic head. Then build the next unchecked items in MASTER_CHECKLIST.md one by one. After every step update HANDOVER.md and MASTER_CHECKLIST.md, commit and push, and tell me in simple words what changed.

4. To get the latest code later: `git pull`.

## Repo
- GitHub (private): https://github.com/samie3/nida — `main` is the only finished branch; it always runs. Old branches `phase-1`, `phase-1-5`, `phase-1-5-wip`, `phase-2`, `phase-5`, `phase-5-wip`, `integ-wip`, `int2-wip` are already inside `main` and can be ignored.

## One-line Windows install (2026-12-21)
PowerShell: `irm https://raw.githubusercontent.com/samie3/nida-app/main/scripts/install-nida.ps1 | iex` — installs Docker Desktop (winget) if missing, downloads to %USERPROFILE%\nida (keeps .env), auto-starts at sign-in, opens the browser. Not run on real Windows yet.
