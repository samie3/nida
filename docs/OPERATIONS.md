# Operations — keeping Nida running (plain language)

Everything here is done in **PowerShell** (Windows) or a terminal, inside the Nida folder (the one with
`docker-compose.yml`). Nida runs as a set of small containers:

| Container | What it does |
|---|---|
| `web` | The website you open (port 3000) |
| `api` | The brain: logins, customers, calls, billing |
| `jobs` | Background timer: dialer every 10 s, after-call AI every 30 s, daily tasks |
| `voice-worker` | The AI voice (browser test + phone calls) |
| `db` | PostgreSQL database (all your data) |
| `redis` | Short-term memory: queues, login limits, one-time voice tickets |
| `simbox` | Only with `--profile simbox`: Asterisk + the EC25 modem |

## Daily: is everything OK?
```
docker compose ps
```
Every line should say `running (healthy)`. A quick full check (Git Bash or WSL):
```
bash scripts/smoke.sh
```
Each line should start with `OK`. Health pages you can open in a browser on the PC:
- http://localhost:3000/ar/health — website + API
- http://localhost:8000/health/ready — API, database and Redis
- http://localhost:8200/health — background jobs

## Logs (what happened, error messages)
```
docker compose logs --tail 200 api          # last 200 lines of one service
docker compose logs -f api jobs voice-worker # follow live (Ctrl+C to stop)
docker compose logs --since 1h               # everything from the last hour
```
When asking the AI or a developer for help, copy the last 50–100 lines of the service that misbehaves
(check them first and remove anything private, such as customer phone numbers).

## Backups
Your data lives in Docker **volumes**: `pgdata` (database), `recordings` (call audio), `uploads` (knowledge
files). Back up the database every day and the folders every week.

### Back up (copy-paste, PowerShell)
```
mkdir backups -Force
$d = Get-Date -Format yyyy-MM-dd
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/nida.dump'
docker compose cp db:/tmp/nida.dump backups/nida-$d.dump
docker compose run --rm -v ${PWD}/backups:/backup --entrypoint tar api czf /backup/files-$d.tgz /data/recordings /data/uploads
```
(The dump is written inside the container and then copied out, because PowerShell's `>` can damage binary
files. On macOS/Linux use `d=$(date +%F)` instead of the `$d = ...` line. The `sh -c` form reads the
database user/name from the container's own environment, so it also works if you changed them in `.env`.
This manual one-off naming (`nida-DATE.dump`) is separate from `scripts/backup.sh`, which writes
`db_TIMESTAMP.dump` / `files_TIMESTAMP.tgz` — both restore the same way below.)

Also keep a copy of your **`.env`** file in a safe place: without `ENCRYPTION_KEY` the saved API keys cannot be
read. Copy the `backups` folder to a USB disk or a cloud drive.

### Restore (on the same or a new PC)
1. Install Nida as in `docs/RUN_ON_WINDOWS.md` and put your saved `.env` in the folder.
2. Start only the database: `docker compose up -d db`
3. Load the backup (replace the date):
   ```
   docker compose cp backups/nida-2026-12-12.dump db:/tmp/restore.dump
   docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner /tmp/restore.dump'
   ```
4. Put the files back:
   ```
   docker compose run --rm -v ${PWD}/backups:/backup --entrypoint tar api xzf /backup/files-2026-12-12.tgz -C /
   ```
5. Start everything: `docker compose up -d` and log in.

**Test your backup once a month**: restore it on a spare PC and check that you can log in and see your customers.

## Monitoring and error alerts (optional, free)
**Dashboard (Prometheus + Grafana, run on this PC):**
1. In `.env` set `METRICS_ENABLED=true` (and `GRAFANA_ADMIN_PASSWORD=` a password of your choice).
2. `docker compose up -d api` (picks up the setting), then `docker compose --profile monitoring up -d`.
3. Open http://127.0.0.1:3001, sign in as `admin`, open **Nida > Nida overview**: API up, calls started and failed
   (last 24 hours and per hour), failure rate, leads waiting in campaigns, and alerts.
4. Alerts (http://127.0.0.1:9090/alerts): API not answering for 2 minutes; more than 30% of calls failing over
   15 minutes (at least 5 attempts); leads waiting with no call for 45 minutes (normal outside calling hours).
Files: `deploy/monitoring/` (prometheus.yml, alerts.yml, Grafana provisioning and dashboard). Both ports are local only.
Counters live in the API process and reset on restart; keep one API worker (the default).

**Error tracking (GlitchTip or Sentry free plan):** create a project in GlitchTip (self-hosted, free) or Sentry's free
plan, copy its DSN into `.env` as `SENTRY_DSN=`, restart api, jobs and voice-worker. Crashes and logged errors then show
there with the service name. No personal data leaves the PC: phone numbers and emails are masked, and no request
bodies, cookies, IPs or local variables are sent. `SENTRY_TRACES_SAMPLE_RATE` stays 0 (errors only) to keep the free quota.
On Render, add `SENTRY_DSN` under the service's Environment to turn it on there too.

## Upgrading to a new version
1. Back up first (the commands above).
2. Get the new code: `git pull` (or GitHub Desktop → **Pull origin**).
3. Rebuild and restart: `docker compose up -d --build`
4. Check: `docker compose ps` (all healthy) and read `HANDOVER.md` for any new `.env` settings.

The API applies database changes (migrations) by itself when it starts. If something goes wrong: go back to
the previous version (`git checkout <previous commit>`), `docker compose up -d --build`, then restore the backup
you made in step 1.

## Restarting and stopping
```
docker compose restart voice-worker   # restart one service
docker compose down                   # stop everything (data is kept)
docker compose up -d                  # start again
```
Never run `docker compose down -v` unless you want to **delete all data** (`-v` removes the volumes).

## Memory and disk (how big a PC do I need?)
Measured by the CI `stack` job (GitHub Actions, Ubuntu, all containers idle right after start, fake phone line):

MEMORY_TABLE_PLACEHOLDER

- During calls the voice-worker grows by roughly 50–150 MB per live call (audio buffers, voice activity model).
- Recommended: **8 GB RAM** PC for the whole stack with a few simultaneous calls; 4 GB works for testing.
- Disk: Docker images ~3–4 GB; recordings use about **1 MB per minute** of call (stereo 8 kHz WAV). Set
  recording retention in Settings → Call rules (or sensitive mode for clinics) to keep the disk small.
- Turn off what you don't use: the SIM Box only runs with `--profile simbox`; features can be switched off per
  company in Settings → Features.

## Scaling (more than one copy)
Login limits, sign-up limits and one-time "Talk to it" tickets are shared through Redis, so you can run several
`api` or `voice-worker` copies behind a load balancer (`docker compose up -d --scale voice-worker=2` needs the
port lines removed and a proxy in front). Without Redis they fall back to one-process memory.

## Remote access
Use Tailscale (private, no open router ports): `docs/TAILSCALE_SETUP.md`.

## Security checklist
- Long random values for `SECRET_KEY`, `ENCRYPTION_KEY`, `INTERNAL_API_TOKEN` (`docs/RUN_ON_WINDOWS.md`, step 3).
- `COOKIE_SECURE=true` when Nida is served over `https://`.
- Ports 8000, 8100, 8200 and 8088 are bound to `127.0.0.1` (this PC only) on purpose. Keep them that way.
- Keep Windows, Docker Desktop and Nida (`git pull`) up to date.

### Rotating secrets (read this before changing any key)
The stored provider keys (AI, email, social, payment) are encrypted with `ENCRYPTION_KEY`. On the
online (Render) copy, `deploy/render/start.sh` derives that key from `SECRET_KEY` when
`ENCRYPTION_KEY` is not set — so **rotating `SECRET_KEY` alone silently changes the encryption key
and every saved provider key becomes unreadable** ("Could not decrypt secret"). `render.yaml` now
declares `ENCRYPTION_KEY` explicitly (`sync: false`) so the online copy should carry its own value.

| Secret | Safe to rotate? | What breaks if done carelessly |
|---|---|---|
| `INTERNAL_API_TOKEN` | Yes, any time | Workers/bridge stop until the same new value is set on the API, voice-worker, jobs and SIM Box reporter. Internal endpoints answer 503 while it is empty. |
| `SECRET_KEY` | Only together with the step below | Logins/sessions are signed with it (everyone is logged out). On Render it also feeds the derived `ENCRYPTION_KEY` — see below. |
| `ENCRYPTION_KEY` | Only with re-entry of saved keys | Every encrypted key in the database (provider keys, add-on secrets, OAuth tokens) becomes undecryptable. There is no recovery without the old value. |

Safe order on Render:
1. Note the current `SECRET_KEY`, then run `python deploy/render/derive_key.py` with it set — that
   prints the Fernet key the copy is actually using today.
2. Set `ENCRYPTION_KEY` in the Render dashboard to exactly that printed value, and deploy. Confirm
   the Integrations screen still shows the saved keys working.
3. Only now may you rotate `SECRET_KEY` (regenerate it in the dashboard). The explicit
   `ENCRYPTION_KEY` keeps decrypting the stored keys; users just log in again.
4. On your own PC (`.env`), `ENCRYPTION_KEY` is a real Fernet key from `scripts/gen-env.sh`. Rotating
   it there needs the same care: keep the old value until every saved key has been re-entered, or
   decrypt-and-re-encrypt with a small script while both values are known.
Never commit a filled `.env`, and keep a password-manager copy of `SECRET_KEY` + `ENCRYPTION_KEY`
together with the database backup — the backup alone cannot recover the saved keys without them.
