# Source Build & Local Development

## Prerequisites

- Python 3.10+ (CI uses 3.11)
- Node.js 20+ / 22+
- Rust 1.70+, `cmake`, `pkg-config`, `libopus-dev`, `ffmpeg` (plus MinGW-w64 on Windows)

## Linux Build & Run

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
make all

# Production background helpers (or make start / make status / make stop)
./scripts/local/nohup-start.sh
./scripts/local/nohup-status.sh
./scripts/local/nohup-stop.sh
```

### Local Dev (3 Terminals)

```bash
./scripts/local/run-voicemake.sh
backend/.venv/bin/uvicorn backend.main:app --reload --reload-exclude "backend/_generated/*" --host 127.0.0.1 --port 8009
npm --prefix web run dev
```

## Windows PowerShell

```powershell
Copy-Item tsbot.env.example tsbot.env
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm.cmd --prefix web install

.\scripts\local\run-backend.ps1
.\scripts\local\run-web.ps1
.\scripts\local\run-voicemake.ps1
```
