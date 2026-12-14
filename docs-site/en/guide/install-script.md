# One-Click Install & Upgrade Scripts

## Linux / macOS (`scripts/install.sh`)

```bash
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

### Non-Interactive Mode

```bash
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash -s -- \
  --yes --dir /opt/neteasetsbot --driver teamspeak --with-netease --registry dockerhub
```

Flags: `--dir`, `--driver <teamspeak|discord>`, `--with-netease` / `--without-netease`, `--registry <dockerhub|ghcr|mirror-host>`, `--tag <tag>`, `--yes`, `--no-start`.

## Windows PowerShell (`scripts/install.ps1`)

Requires [Docker Desktop for Windows](https://docs.docker.com/desktop/install/windows-install/):

```powershell
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

Non-interactive example:

```powershell
.\scripts\install.ps1 -InstallDir .\neteasetsbot -Driver teamspeak -WithNetease $true -Registry ghcr -NonInteractive
```

## Safe One-Click Upgrade (`scripts/update.sh`)

Run `./update.sh` inside your installation directory:

```bash
cd /opt/neteasetsbot
./update.sh
```

It automatically reads `.tsbot-install.conf` (preserving your driver and `--profile netease` selection), creates a timestamped SQLite backup under `data/backups/`, preserves `tsbot.env` and `data/`, pulls fresh images, restarts containers, and verifies `/health`.
