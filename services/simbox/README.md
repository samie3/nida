# SIM Box service (GPL, separate)

Asterisk 20 + chan_quectel (EC25 modems) + `health_reporter.py`. Runs on the small Linux PC that holds
the modems. **Not part of the Nida product code:** Asterisk and chan_quectel are GPL, so they live in
their own container and Nida only talks to them over the network (ARI on port 8088, AudioSocket to
the voice-worker on port 9092). Nothing here is imported by api/web/voice-worker/jobs.

- Setup for the owner: [`docs/SIMBOX_SETUP.md`](../../docs/SIMBOX_SETUP.md)
- Start (same machine as Nida): `docker compose --profile simbox up -d --build`
- Config templates: `config/` (filled from `.env` by `entrypoint.sh`)
- Health reporter tests: `pip install -r requirements-dev.txt && pytest`

## Watchdog (USB drop / Asterisk not answering)
Every heartbeat `health_reporter.py` also checks the box as a whole. When Asterisk's CLI stops answering,
`chan_quectel` is not loaded, or a modem it saw before disappears from `quectel show devices` (USB unplugged
or the hub reset) for `WATCHDOG_CYCLES` heartbeats in a row (default 3), it runs
`module reload chan_quectel.so` (`module load ...` when the module is missing), then waits 2, 4, 8 ... up to
20 heartbeats before trying again. A vanished modem is also handed to the per-modem self-heal as offline
(restart → re-init → modem reset). Each action is logged (`watchdog: ...`) and shown in the box's diagnostics.
