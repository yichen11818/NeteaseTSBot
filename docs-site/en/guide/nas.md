# NAS & Panel App Stores

Ready-to-use multi-arch (`amd64` + `arm64`) templates live under [`deploy/appstores/`](https://github.com/yichen11818/NeteaseTSBot/tree/main/deploy/appstores):

- **1Panel**: Copy `deploy/appstores/1panel/tsbot` to your local 1Panel apps folder (e.g. `/opt/1panel/resource/apps/local/tsbot`) and refresh the store. Includes automatic key generation and TeamSpeak/Discord driver selection.
- **CasaOS / ZimaOS**: Open App Store → Custom Install → Import [`deploy/appstores/casaos/tsbot/docker-compose.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/casaos/tsbot/docker-compose.yml). Leave `TSBOT_COOKIE_KEY` empty to auto-generate and persist `/DATA/AppData/tsbot/data/.cookie_key` (`0600`).
- **Synology / UGREEN / fnOS / Portainer**: Paste [`deploy/appstores/nas/docker-compose.nas.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/nas/docker-compose.nas.yml) directly without cloning the repo.
- **Unraid**: Import [`deploy/appstores/unraid/docker-compose.unraid.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/unraid/docker-compose.unraid.yml) via Docker Compose Manager.

All templates keep `voice-service` strictly internal and mount `/app/music` read-only for your NAS local audio library.
