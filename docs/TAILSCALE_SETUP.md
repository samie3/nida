# Split Nida deployment over Tailscale

Use this when the **EC25 SIM Box and voice-worker run on a Windows PC**, while the **Nida API and web app run on another host**. Tailscale provides private reachability between the two hosts; it does not make a managed public host (for example, Render) a tailnet member automatically.

The API host needs TCP **8101** (voice-worker HTTP) and **8089** (SIM Box SMS/modem-control gateway) on the PC. The PC needs TCP **8000** (direct FastAPI calls, including `/internal/*`) on the API host. Browser voice uses Tailscale Serve on TCP **8443**. AudioSocket **9092** and ARI **8088** stay on the PC's Docker-only network and are not published to the host.

## 1. Join the PC, API host, and browser devices to the same tailnet

1. Install Tailscale on the Windows PC from [tailscale.com/download/windows](https://tailscale.com/download/windows). Sign in, verify **Connected**, and enable **Run unattended** and **Launch at startup** in Preferences.
2. Install and sign in to Tailscale on the API host as well. It must be able to route to the PC's `100.x.x.x` Tailscale address, and the PC must be able to route to the API host. A hosted platform that cannot join or route into this tailnet cannot run the API side of this split unchanged.
3. Install Tailscale on each phone/laptop that will use browser voice. Those devices must be authorized in the same tailnet.
4. Record the PC and API host Tailscale IPv4 addresses (`100.x.x.x`) and the PC MagicDNS name, e.g. `nida-pc.example-tailnet.ts.net`. In the Tailscale admin console, enable MagicDNS and HTTPS certificates.

### Windows boot and startup order

Tailscale's **Run unattended** mode starts the Windows Tailscale service without an interactive sign-in; it does not start Docker Desktop or this Compose project. Enable Docker Desktop's **Start Docker Desktop when you sign in** option (or arrange an equivalent managed Docker Engine startup) if containers should resume after sign-in. Compose has no dependency on a host Tailscale address: `depends_on` only orders Compose services, and a published port bound to `TAILSCALE_PC_IP` can fail if that address is not assigned yet. On each boot, confirm Docker Desktop says **Engine running**, then confirm `tailscale status` and `tailscale ip -4` show the expected connected PC address before starting/restarting the PC Compose command below. A restart policy is not a boot-time readiness check or an automatic `docker compose up` task. Automatic startup ordering has not been tested on the target Windows PC.

## 2. Set the remote API host's configuration

Use the API host's **Tailscale IPv4** for `REMOTE_API_URL`, not the public web URL. The direct FastAPI listener is needed because the public web `/api` proxy intentionally blocks `/internal/*`. Example `.env` values on the API host:

```dotenv
TAILSCALE_API_IP=100.99.88.77
TAILSCALE_PC_IP=100.101.102.103
REMOTE_API_URL=http://100.99.88.77:8000
VOICE_WORKER_URL=http://100.101.102.103:8101
VOICE_WORKER_PUBLIC_URL=wss://nida-pc.example-tailnet.ts.net:8443
SIMBOX_SMS_URL=http://100.101.102.103:8089
```

Keep the API host's `INTERNAL_API_TOKEN` secret; the PC voice-worker and SIM Box must use the **same exact token**. Keep the existing API `SECRET_KEY` unchanged so the worker can validate short-lived voice tickets. The PC's `CORS_ORIGINS` must include the exact public web-app origin, e.g. `https://app.example.com`.

If the API/web host uses this repository's production Compose stack, layer the split overrides last (Docker Compose v2.24.4 or newer):

```powershell
# Run on the API/web host, from the repository directory, after setting its .env.
docker compose -f docker-compose.yml -f docker-compose.prod.yml -f deploy/tailscale/compose.yml -f deploy/tailscale/remote.yml up -d --build
```

`remote.yml` binds API port 8000 **only to `TAILSCALE_API_IP`** and prevents production Caddy from auto-starting a same-host worker. Public web/API traffic still uses the normal HTTPS domain; the PC uses the direct private API listener. If API/web are deployed outside Compose, bind the direct API listener to the API host's Tailscale IP on 8000 and set `VOICE_WORKER_URL`, `VOICE_WORKER_PUBLIC_URL`, and `SIMBOX_SMS_URL` on the API/jobs services. Ensure the API runtime really has tailnet routing. A public-only Render service with no tailnet route cannot call the PC; do not solve this by exposing 8000, 8101, or 8089 on a public interface.

Compose v2 merges ordinary port lists instead of replacing them, so the production and PC overlays use `!reset`/`!override` intentionally; do not remove those tags or assume a later `ports:` list clears the base mappings. The split worker overlay also forces `TICKET_STORE=redis` and uses the base `REDIS_URL`, so used-ticket claims are shared by worker copies on this PC even if its `.env` contains `TICKET_STORE=memory`. Redis loss still falls back to per-process memory in the worker; it is not a cross-process guarantee during that outage.

## 3. Prepare the Windows PC's `.env` and pair the box

Use the project's Windows steps to install Docker Desktop and create `.env`. On this PC's `.env`, set:

```dotenv
TAILSCALE_PC_IP=100.101.102.103
REMOTE_API_URL=http://100.99.88.77:8000
VOICE_WORKER_PUBLIC_URL=wss://nida-pc.example-tailnet.ts.net:8443
CORS_ORIGINS=https://app.example.com
INTERNAL_API_TOKEN=<exactly the same secret as on the API host>
SIMBOX_ARI_PASSWORD=<a strong unique password>
```

Generate a pairing code in the remote app under **Phones → Connect SIM Box**. Do **not** run the generated `install-simbox` command for this topology: that helper starts the regular same-host stack. Instead, pair once from PowerShell in the project directory using the API host's Tailscale address, replacing the sample IP/code:

```powershell
$api = "http://100.99.88.77:8000"
$body = @{ code = "ABCD-2345"; hostname = $env:COMPUTERNAME; os = "windows" } | ConvertTo-Json
$pair = Invoke-RestMethod -Method Post -Uri "$api/simbox/pair" -ContentType "application/json" -Body $body
$pair  # copy token privately; the code is one-use
```

Put the returned `token` in `SIMBOX_TOKEN`, returned `box` in `SIMBOX_BOX_NAME`, and set `SIMBOX_API_URL=http://100.99.88.77:8000` in the PC `.env`. Do not share or commit `.env`. Confirm the PC's token value matches the API host before starting services.

## 4. Start the PC-only services and enable secure browser voice

From the repository directory on the Windows PC, start only the SIM Box, worker, and the worker's local Redis dependency:

```powershell
docker compose -f docker-compose.yml -f deploy/tailscale/compose.yml --profile tailscale-pc --profile simbox up -d --build simbox voice-worker
```

On the PC, run PowerShell as Administrator and let Tailscale Serve provide HTTPS for the loopback-only worker port:

```powershell
tailscale serve --bg --https=8443 8100
tailscale serve status
```

Confirm the HTTPS address matches `VOICE_WORKER_PUBLIC_URL` (use `wss://` in the API setting). The app/browser voice test will then connect directly to the worker over Tailscale. Open the remote app normally; for **Talk to it**, the browser device also has to be connected to the tailnet.

Docker Desktop on Windows runs the Linux Engine in a VM and forwards published ports through its Windows backend. This Compose setup relies on Docker Desktop honoring explicit `host_ip` binds for the Windows host's Tailscale IPv4; Compose config validation cannot prove the address is assigned, that the backend can bind it on this particular machine/version, or that Windows Defender Firewall permits the backend. Test ports 8101 and 8089 from a separate authorized tailnet device after startup. Do not switch these binds to `0.0.0.0` just to make them work; any fallback must first be protected by Windows Firewall rules restricted to the intended tailnet sources and verified not reachable from LAN/public interfaces. This Windows bind behavior is not live-tested here.

Check the PC services with `docker compose ps simbox voice-worker` and `docker compose logs --tail 100 simbox voice-worker`. From the PC, verify TCP 8000 reaches the API host; from the API host, verify TCP 8101 and 8089 reach the PC. In Windows PowerShell, use `Test-NetConnection 100.99.88.77 -Port 8000`, `Test-NetConnection 100.101.102.103 -Port 8101`, and repeat the last test with `-Port 8089` on the API host. Then use **Phones** in Nida to check the box reports online and perform the hardware call tests in `docs/SIMBOX_SETUP.md`.

## Network and secret boundaries

- Restrict tailnet ACLs to the required directions: PC to API host TCP **8000**; API host to PC TCP **8101** and **8089**; authorized voice-test devices to PC TCP **8443**. Do not permit these ports from public interfaces.
- The production override binds API port 8000 only to the API host's Tailscale IP. On the PC, worker HTTP is loopback-only on 8100 for Tailscale Serve and binds to the PC's Tailscale IP on 8101 for API/jobs. The token-protected SMS gateway binds to the PC's Tailscale IP on 8089. ARI 8088 and AudioSocket 9092 are not host-published. This is the intended Compose model; verify actual Windows host listeners and tailnet reachability because config-only validation does not test Docker Desktop forwarding or firewall rules.
- Never use Tailscale Funnel, router port-forwarding, or public-interface binds for 8000/8088/8089/9092. Keep `INTERNAL_API_TOKEN`, `SIMBOX_ARI_PASSWORD`, the pairing token, and `.env` private; use separate Nida logins.
- Remove lost devices from the tailnet promptly. To disable browser voice sharing, run `tailscale serve --https=8443 off` and remove/clear `VOICE_WORKER_PUBLIC_URL` on the API host; the phone service is separate.

## Troubleshooting

| Symptom | Check |
|---|---|
| API cannot call the worker | API host must be a tailnet member; check `VOICE_WORKER_URL`, then test PC port 8101 from the API host. |
| Worker cannot call the API | Check `REMOTE_API_URL` is the API host's direct Tailscale address on port 8000 (not the public `/api` proxy), and test it from the PC. |
| Box reports offline | Check `SIMBOX_API_URL`, the shared `INTERNAL_API_TOKEN`, `SIMBOX_TOKEN`, and PC port 8089 reachability; inspect `docker compose logs simbox`. |
| Browser voice fails or microphone is blocked | Confirm client Tailscale is on, Tailscale Serve is active on 8443, `VOICE_WORKER_PUBLIC_URL` is the matching `wss://...:8443`, and worker `CORS_ORIGINS` exactly includes the app's HTTPS origin. |
| Service fails to bind the PC's Tailscale IP | Confirm Docker Desktop's engine is running, `tailscale status` is connected, `tailscale ip -4` matches `TAILSCALE_PC_IP`, then stop and re-run the PC Compose command. If the current Docker Desktop cannot bind that Windows interface, do not expose all interfaces without a tailnet-only Windows Firewall rule and independent reachability checks. |

This split path is ready-made but still needs verification on the owner's Windows/Docker Desktop PC and real EC25 hardware; Compose merge/config was checked in this sandbox, but Docker daemon startup, Windows Tailscale-interface port binding/firewall behavior, boot ordering, Tailscale Serve reachability, direct API calls over a real tailnet, and EC25 behavior have not been live-tested here.
