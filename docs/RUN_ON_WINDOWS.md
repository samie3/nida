# Run Nida on your Windows PC (plain steps)

You only do steps 1–3 once. After that, starting Nida is one command (step 4).

## 1. Install Docker Desktop
1. Go to https://www.docker.com/products/docker-desktop/ and click **Download for Windows**.
2. Run the installer. Keep the default options (it uses **WSL 2**; if Windows asks to install or update WSL, say yes).
3. Restart the PC if asked, then open **Docker Desktop** from the Start menu.
4. Wait until the whale icon at the bottom-left of Docker Desktop says **Engine running** (green).

> Docker Desktop must be open (running) whenever you use Nida.

## 2. Download the project
**Easiest (no Git needed):**
1. Open https://github.com/samie3/nida
2. Click the green **Code** button → **Download ZIP**.
3. Right-click the ZIP → **Extract All…** → choose a simple folder, e.g. `C:\nida`.

**Or with Git** (if installed): open PowerShell and run
```powershell
git clone https://github.com/samie3/nida.git C:\nida
```

## 3. Create your settings file (`.env`)
1. Open the folder `C:\nida` in File Explorer.
2. Find the file **`.env.example`**. Copy it and paste it in the same folder.
3. Rename the copy to exactly **`.env`** (no `.example`, no `.txt`).
   - If you can't see file extensions: File Explorer → **View** → **Show** → **File name extensions**.
4. (Recommended) Open `.env` with Notepad and change these two lines to long random text:
   - `SECRET_KEY=` → any 40+ random characters (letters and numbers).
   - `ENCRYPTION_KEY=` → any 40+ random characters (different from the one above).
   Keep a private copy of `ENCRYPTION_KEY`: if it changes later, saved provider keys must be entered again.
5. To use **"Talk to it"** (talk to your AI agent with your microphone), also set:
   - `INTERNAL_API_TOKEN=` → another 40+ random characters (different from both above).
   Leave `VOICE_WORKER_PUBLIC_URL=ws://localhost:8100` as it is when you use Nida on this PC.

## 4. Start Nida (one command)
1. Open **PowerShell** (Start menu → type `PowerShell`).
2. Go to the folder and start everything:
```powershell
cd C:\nida
docker compose up --build -d
```
The first time takes about 5–10 minutes (it downloads and builds everything). Later starts take seconds.

## 5. Open it
Open **http://localhost:3000** in Chrome or Edge.

## 6. Create the first login (once)
The login page shows **"No account exists yet. Create the first account."**
Click it, then fill in your company name, your name, email and a password (10+ characters).
This first account is the **platform owner**: it can create other companies later (Settings → Platform).

_Alternative (advanced):_ create it from PowerShell instead:
```powershell
docker compose exec api python -m app.cli create-platform-owner --email you@example.com --org "My Company"
```
It asks for a password.

## Everyday commands
| What | Command (run inside `C:\nida`) |
|---|---|
| Start | `docker compose up -d` |
| Stop | `docker compose down` |
| Update to the newest version | download the new ZIP (or `git pull`), then `docker compose up --build -d` |
| See if everything is healthy | open http://localhost:3000/ar/health |
| See error messages | `docker compose logs --tail 100 api web` |

Your data (leads, settings, uploaded files) is kept in Docker volumes and survives restarts and updates.
`docker compose down -v` **deletes all data** — don't use `-v` unless you really want a fresh start.

## If something goes wrong
- **"env file .env not found"** → step 3 was missed, or the file is named `.env.txt`.
- **Page doesn't open** → make sure Docker Desktop shows *Engine running*, wait one minute, refresh.
- **Port 3000 is already in use** → another program uses it; close it or restart the PC.
- **The health page shows something red** → run `docker compose logs --tail 100` and send the output to your engineer/AI.
