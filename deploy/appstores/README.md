# NAS & Server Panel App Store Packages

This directory provides ready-to-use deployment packages and submission manifests for popular NAS systems and Docker server panels. All images support native **`linux/amd64`** and **`linux/arm64`**.

| Platform | Path | Highlights |
| :--- | :--- | :--- |
| **1Panel** | [1panel/tsbot/](1panel/tsbot/) | Official `data.yml` + `latest/data.yml` + `1panel-network` Compose with auto-generated random `TSBOT_COOKIE_KEY`, voice driver picker (TeamSpeak / Discord), and local music bind mount |
| **CasaOS / ZimaOS / BigBearCasaOS** | [casaos/tsbot/docker-compose.yml](casaos/tsbot/docker-compose.yml) | Complete bilingual (`en_us` / `zh_cn`) `x-casaos` manifest with `/DATA/Media/Music:/app/music:ro` |
| **Unraid (Compose Manager)** | [unraid/README.md](unraid/README.md) | Ready-to-import stack using `/mnt/user/appdata/tsbot` and `/mnt/user/media/music` |
| **飞牛 fnOS / 绿联 / 群晖 / 威联通 / Portainer** | [nas/docker-compose.nas.yml](nas/docker-compose.nas.yml) | Zero `git clone` paste-and-run Compose with log rotation & optional `ncm-api` block |

## Local Usage Before Upstream Approval

### 1Panel (Local App Store)
Copy `deploy/appstores/1panel/tsbot` into your 1Panel host's local app store directory (typically `/opt/1panel/resource/apps/local/tsbot`), then click **App Store → Update App List** in 1Panel.

### CasaOS / ZimaOS (Custom Install → Import)
Open **App Store → Custom Install → Import**, upload or paste [casaos/tsbot/docker-compose.yml](casaos/tsbot/docker-compose.yml), and install directly — leave `TSBOT_COOKIE_KEY` empty to auto-generate and persist a random secret in `/app/data/.cookie_key` on first launch (or set your own secret).

### 飞牛 fnOS / 绿联 UGOS Pro / 群晖 Container Manager / Portainer
Create a new Compose project / stack, paste [nas/docker-compose.nas.yml](nas/docker-compose.nas.yml), replace `TSBOT_COOKIE_KEY`, and deploy. Retrieve the one-time `admin` password from `./logs/initial-admin-password.txt`.

## Upstream Store Submission Checklists

- **1Panel Official App Store (`1Panel-dev/appstore`)**: Copy `1panel/tsbot/` under `apps/tsbot/` (rename `latest/` to a tagged release such as `1.3.0` and pin image tags to `:v1.3.0` per store policy) and open a PR.
- **CasaOS / BigBearCasaOS (`IceWhaleTech/CasaOS-AppStore` / `bigbeartechworld/big-bear-casaos`)**: Copy `casaos/tsbot/` under `Apps/tsbot/`, pin release tag images, and open a PR with live screenshots.
- **飞牛 fnOS 社区应用 / Docker 商店**: Package around `nas/docker-compose.nas.yml` following fnOS community submission notes.

> **Security Reminder**: All packages keep `voice-service:50051` internal (no host port exposed) and require a unique `TSBOT_COOKIE_KEY`. Keep `TSBOT_COOKIE_KEY` unchanged across upgrades so encrypted SQLite credentials remain readable.
