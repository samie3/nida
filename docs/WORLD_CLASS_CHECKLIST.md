# World-class checklist — read this first (next AI / developer)

_Created 2026-12-27 (Riyadh). One table of what Nida needs to be a world-class Arabic AI calling platform, what is already in the code, and the next task for each line._

Related docs: [MASTER_CHECKLIST.md](MASTER_CHECKLIST.md) (full feature list) · [ROADMAP.md](ROADMAP.md) (order of work) · [DEVELOPER_HANDOFF.md](DEVELOPER_HANDOFF.md) (how the code fits together) · [../HANDOVER.md](../HANDOVER.md) (latest state).

## Rules
1. **No feature is marked Done without a real hardware test** (real EC25 modem, real SIM, consenting numbers) unless the line says "code-verified".
2. **Extend existing code, don't rebuild.** Every "Built" item below already exists; find it, test it, improve it.
3. **Skip LiveKit and Celery.** Pipecat (voice-worker) and our own jobs service already cover realtime media and background work.
4. No real calls to real people without written consent; no secrets in git.

## Checklist

| Area | Feature | In Nida now | Developer task | Priority | Status |
|---|---|---|---|---|---|
| Telephony | EC25-EUX + Asterisk + chan_quectel | Built (IchthysMaranatha fork) | Test on EUX firmware; compare yasserboutaleb / GH3a forks; keep the most stable | P0 | Todo |
| Telephony | AT checks: SIM, signal, operator | Built (`services/simbox/modem.py`) | Verify against a real modem; record real outputs in tests | P0 | Todo |
| Telephony | USB audio (UAC) two-way | Config only | Enable UAC via `AT+QCFG="USBCFG"`; test echo and audio dropouts | P0 | Todo |
| Telephony | Modem watchdog | Partial (heartbeat) | Auto-reset modem / restart channel on USB drop | P1 | Done: Watchdog in services/simbox/health_reporter.py (CLI silent / module missing / modem vanished → module reload chan_quectel.so with backoff, WATCHDOG_CYCLES), tests, README; needs one real unplug test on the box |
| Telephony | VoLTE | Missing | Check STC / Mobily VoLTE on EC25; 2G/3G shutdown risk | P1 | Todo |
| Voice AI | Pipecat realtime pipeline | Built (Pipecat 1.18, `services/voice-worker`) | Measure turn latency on real line; target < 800 ms | P0 | Todo |
| Voice AI | Silero VAD + barge-in | Built | Real-call test of interruptions | P0 | Todo |
| Voice AI | Arabic STT | Built (whisper + cloud) | Measure Saudi dialect accuracy (WER) on real recordings | P0 | Todo |
| Voice AI | Arabic voice over 8 kHz phone line | Built | Listening test over the real GSM line; pick best voice | P0 | Todo |
| Voice AI | Arabic normalizer (numbers, dates, names, ريال) | Built: voice-worker `engine/arabic_speech.py` before every TTS call (agent behaviour speech_normalizer, default on) | Hear it over the real line during the 8 kHz listening test | P1 | Done (code-verified 2026-12-27): numbers, ريال/هللة, times, %, phone digit-by-digit, Arabic-Indic digits; dates (2026-12-27, 27/12/2026, 15/9/1448هـ, هجري/ميلادي, Hijri month names, "يوم 5/1"); titles (د./م/أ. with feminine form); common names in English letters (Mohammed → محمد); 165 voice-worker tests. Real-line listening still under the 8 kHz row |
| Voice AI | Noise / echo (WebRTC APM) | Partial | Enable and tune on the real line | P1 | Todo |
| Voice AI | Human transfer | Built | Test live transfer end to end | P1 | Todo |
| Calls | Campaigns, queue, retries | Built (`services/api/app/calls/dialer.py`) | Restart the API/jobs mid-campaign; confirm no lost or double calls | P0 | Todo |
| Safety | One-ring calls (ring once and hang up) | Removed 2026-12-28: no setting, no screen text, no code path in the voice-worker | Keep it out; the web test `p0-safety.test.ts` fails if it comes back | P0 | Done (code-verified 2026-12-28) |
| Safety | Campaign pause for review + blocked SIM detection | Replaces the old "SIM rest" (no moving calls to other SIMs). `calls/reputation.py`: a running campaign is paused for review when its answer rate is under 25 % over its last 30 calls (at least 15 needed) or after 5 failed calls in a row on our side; the owner is told once with the reason. A SIM the carrier bars or refuses (Q.850 8/52/53, "registration denied", PUK) is marked unavailable and the admin is alerted; only "Check again" brings it back | Confirm the barred-SIM messages on a real EC25 | P0 | Done (code-verified 2026-12-28) |
| Safety | Recording only after the recording notice | Voice-worker: when the notice is on, nothing is recorded until the greeting with the notice has fully played; if the customer talks over it, the call is not recorded | Listen to one real call to confirm the recording starts after the notice | P0 | Done (code-verified 2026-12-28) |
| Safety | Polite hang-up (smart hang-up) | Off by default; when a company turns it on, the customer always hears a short goodbye before the hang-up | None | P0 | Done (code-verified 2026-12-28) |
| Safety | Add-on passwords / keys | Kept only in the encrypted database row; files exist only during one call and are wiped; old plain files are moved in and deleted | None | P0 | Done (code-verified 2026-12-28) |
| Calls | Ring time | 45 s by default (phone line setting); a company may shorten it but never under 25 s (the old 12 s cut people off) | Check on the real line | P0 | Done (code-verified 2026-12-28) |
| Calls | No duplicate dialing | The same number is never rung on two lines at once (campaigns, callbacks, test calls); it is tried again 2 minutes later | Covered again by the restart test in the Campaigns row | P0 | Done (code-verified 2026-12-28) |
| Integrations | Google status does not leak setup details | `/google/status` gives the app code and return link to the platform owner only | None | P0 | Done (code-verified 2026-12-28) |
| Calls | Voicemail / answer detection | Built | Measure accuracy on 100 calls | P0 | Todo |
| Calls | Saudi calling hours | Built: org rules (09:00–22:00 Asia/Riyadh, allowed days, prayer + Jumuah pause, Ramadan) in `compliance/engine.py` `check_time`; each campaign narrows with its own window (default 10:00–20:00) + days in `dialer._campaign_open`; tests in `test_compliance_engine.py`, `test_calls_api.py` | Code-verified 2026-12-27. Legal team to confirm the exact allowed hours | P0 | Done (code-verified) |
| Calls | Recordings, transcripts, summaries | Built (retention settings exist) | Confirm retention job deletes on schedule | P0 | Todo |
| Calls | Multi-modem | Partial | 1 modem ≈ 500 attempts × 1–2 min = 8–17 h, so use 2+ EC25 for 500/day; test line balancing | P1 | Todo |
| CRM | Leads, import, dedup, E.164 | Built | Real-data import test | P1 | Todo |
| CRM | Scoring, pipeline, timeline | Built | Real-data test | P1 | Todo |
| CRM | Callbacks + calendar (Google OAuth) | Built | Test with a real Google account | P1 | Todo |
| CRM | Quotes / invoices (Moyasar / Tap) | Built | Sandbox payment test | P1 | Todo |
| CRM | WhatsApp / email follow-up | Built | Real-data test | P1 | Todo |
| CRM | Reports / coaching | Built | Real-data test | P1 | Todo |
| Compliance | Consent, DNC, PDPL | Built | CST / legal review | P0 | Todo |
| Ops | Backups | Scripts exist | Schedule encrypted daily backups + restore test | P0 | Done in code: BACKUP_PASSPHRASE gpg AES-256 + rotation (scripts/lib-backup.sh, self-test scripts/test-backup-lib.sh), cron + Windows Task Scheduler + decrypt/restore in DEPLOY.md §7; owner still schedules it and runs one restore |
| Ops | Metrics (Prometheus / Grafana) | API `/metrics` (`services/api/app/metrics.py`, `METRICS_ENABLED=true`): `nida_calls_started_total`, `nida_calls_failed_total`, `nida_campaign_queue_size`. Compose profile `monitoring` (Prometheus 3.1 + Grafana OSS 11.4, local ports 9090 / 3001), dashboard "Nida overview" + 3 alert rules in `deploy/monitoring/`; tests `test_metrics.py`, `test_monitoring_config.py` | Owner: `docker compose --profile monitoring up -d` once on the PC; per-process counters if the API ever runs more than one worker | P1 | Done in code 2026-12-27: verified with the real Prometheus 3.1 and Grafana 11.4 binaries (scrape up=1, every dashboard query returns, rules load, dashboard + datasource provisioned and healthy); not yet run through Docker on the owner PC |
| Ops | Error tracking (GlitchTip / Sentry) | `sentry-sdk` (MIT) in API, jobs and voice-worker (`error_tracking.py` in each), on only with `SENTRY_DSN`; PDPL-safe (phones/emails masked, no bodies, cookies, IPs or locals); tests `test_error_tracking.py` in all three | Owner: create a free GlitchTip or Sentry project and paste its DSN in `.env` (and Render) | P1 | Done in code 2026-12-27: a real event sent to a local DSN arrived with the service name and the phone/email masked; goes live with the owner's DSN |
| UI | Design check: every screen pure Arabic / pure English, ريال, locale digits, no overflow (ar/en, 1440/390) | Main sections checked 2026-12-25; inner pages 2026-12-27 (Playwright, 48 screens, 0 overflow, 0 console errors) | Owner to decide how Voice Studio shows provider and voice names | P1 | Done (code-verified 2026-12-27) except the Voice Studio provider-name question |
| CRM | Customer-care settings on screen (appointments, follow-ups, quotes, Saudi speech) | Settings > Advanced > Customer care (2026-12-27), changed keys only, admins edit | Calendar keys / sync / voice list stay API-only by design | P1 | Done (code-verified 2026-12-27: Playwright save round-trip ar/en, 1440/390) |
| Release | 100 consecutive controlled calls + 24–48 h endurance | Not run | Run with consenting numbers only; log results | P0 | Todo |

## Production acceptance checklist (all must be ticked before launch)
- [ ] 1. EC25 modem registers, SIM/signal/operator checks pass on real hardware
- [ ] 2. Two-way USB audio clear, no echo, no dropouts over 30 minutes
- [ ] 3. Outbound and inbound calls work through Asterisk + chan_quectel
- [ ] 4. Turn latency under 800 ms on the real line (median)
- [ ] 5. Barge-in works on real calls
- [ ] 6. Saudi Arabic STT accuracy measured and accepted
- [ ] 7. Arabic voice sounds natural over the 8 kHz line
- [ ] 8. Voicemail / answer detection accuracy measured on 100 calls
- [ ] 9. Calling hours, prayer pause, DNC and consent enforced (legal sign-off)
- [ ] 10. Campaign survives API/jobs restart with no lost or duplicate calls
- [ ] 11. Human transfer works end to end
- [ ] 12. Recordings, transcripts and summaries saved and deleted per retention
- [ ] 13. Encrypted daily backups run and a restore was tested
- [ ] 14. Monitoring and error tracking live with alerts (code ready 2026-12-27; needs the owner PC run + DSN)
- [ ] 15. 100 consecutive controlled calls + 24–48 h endurance passed
