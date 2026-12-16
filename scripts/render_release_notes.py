#!/usr/bin/env python3
"""Render standardized GitHub Release notes combining download matrix, mirrors, and changelog."""
from __future__ import annotations

import argparse
from pathlib import Path


REPO_SLUG = "yichen11818/NeteaseTSBot"
DOCS_URL = "https://yichen11818.github.io/NeteaseTSBot/"
DEMO_URL = "https://yichen11818.github.io/NeteaseTSBot/demo/"
DOCKERHUB_NS = "yumi118"
DOCKER_REPO = "neteasetsbot"


def render_release_notes(
    tag: str,
    *,
    notes_markdown: str = "",
    repo_slug: str = REPO_SLUG,
    dockerhub_namespace: str = DOCKERHUB_NS,
    available_assets: set[str] | None = None,
) -> str:
    """Build a complete, consistent GitHub Release body for `tag`."""
    tag = tag.strip()
    dl_base = f"https://github.com/{repo_slug}/releases/download/{tag}"
    ghcr_owner = repo_slug.split("/", 1)[0].lower()
    dh_prefix = f"{dockerhub_namespace.lower()}/{DOCKER_REPO}"
    ghcr_prefix = f"ghcr.io/{ghcr_owner}/{DOCKER_REPO}"

    win_full = f"tsbot-{tag}-windows-x64-full.zip"
    win_std = f"tsbot-{tag}-windows-x64-portable.zip"
    linux_amd64 = f"tsbot-{tag}-linux-amd64.tar.gz"
    linux_arm64 = f"tsbot-{tag}-linux-arm64.tar.gz"
    deploy_zip = f"tsbot-{tag}-deploy-bundle.zip"
    checksums = "SHA256SUMS.txt"

    def asset_cell(filename: str) -> str:
        if available_assets is not None and filename not in available_assets:
            return f"`{filename}` *(未包含)*"
        return f"[`{filename}`]({dl_base}/{filename})"

    quick_links = (
        f"> **📖 [在线文档站]({DOCS_URL})** · **🎧 [免安装交互 Demo]({DEMO_URL})** · "
        f"**🎵 [网易云 API 一键启动]({DOCS_URL}config/netease-api)** · "
        f"**💻 [Windows 绿色包指南]({DOCS_URL}guide/windows-portable)** · "
        f"**[完整更新日志](https://github.com/{repo_slug}/blob/main/CHANGELOG.md)**"
    )

    install_section = f"""## 📦 安装包与下载选型

| 适用平台 / 场景 | 发行包下载 | 包含内容与特点 |
| --- | --- | --- |
| **Windows 64 位（全功能一键包 · 推荐）** | {asset_cell(win_full)} | **免 Docker / Python / Node / FFmpeg**：内置 `voice-service.exe` + `ffmpeg.exe` + 嵌入式 Python + 便携 Node.js 与网易云 API，解压双击 **`启动TSBot.bat`** 即开即用 |
| **Windows 64 位（标准轻量一键包）** | {asset_cell(win_std)} | **免 Docker / Python / FFmpeg**：体积更小，不含内置网易云 API；QQ / 酷狗 / B 站 / YouTube / Spotify / Jellyfin / 本地库开箱即用，也可外接远程网易云 API |
| **Linux x86_64 预编译包** | {asset_cell(linux_amd64)} | 含原生 `bin/voice-service` + 预构建 `web/dist` + 单端口 `./start.sh` 启动脚本（无需 Rust / Node / Nginx） |
| **Linux ARM64 预编译包** | {asset_cell(linux_arm64)} | 适用于树莓派、飞牛 fnOS、群晖、甲骨文 ARM 等 `aarch64` 设备 |
| **Docker / NAS 轻量部署包** | {asset_cell(deploy_zip)} | 免 `git clone`，仅含 Compose、一键安装/升级脚本、1Panel / CasaOS / NAS 模板与 `deploy/ncm-api` |
| **完整性校验** | {asset_cell(checksums)} | 全部发行包 SHA-256 校验值 |

## 🚀 快速安装与容器镜像

### 一行脚本安装（Linux / macOS / Windows Docker）

```bash
# Linux / macOS（支持 TS/Discord 选择、一键对接网易云 API、镜像加速与 ./update.sh 升级）
curl -fsSL https://raw.githubusercontent.com/{repo_slug}/main/scripts/install.sh | bash
```

```powershell
# Windows PowerShell（需已安装 Docker Desktop；无 Docker 用户请直接下载上方 Windows 绿色一键包）
irm https://raw.githubusercontent.com/{repo_slug}/main/scripts/install.ps1 | iex
```

### 单容器 All-in-One（`linux/amd64` + `linux/arm64`）

```bash
docker run -d --name tsbot --restart unless-stopped \\
  -p 8080:8080 \\
  -v ./data:/app/data -v ./logs:/app/logs -v ./music:/app/music:ro \\
  -e TSBOT_ENABLE_NCM_API=true \\
  {dh_prefix}-aio:{tag}
```

### 官方多架构镜像地址（Docker Hub / GHCR）

| 服务 | Docker Hub（默认） | GitHub Container Registry (GHCR) |
| --- | --- | --- |
| **All-in-One 单容器** | `{dh_prefix}-aio:{tag}` | `{ghcr_prefix}-aio:{tag}` |
| **Backend 后端** | `{dh_prefix}-backend:{tag}` | `{ghcr_prefix}-backend:{tag}` |
| **Web 控制台** | `{dh_prefix}-web:{tag}` | `{ghcr_prefix}-web:{tag}` |
| **Voice Service (TS3/TS6)** | `{dh_prefix}-voice-service:{tag}` | `{ghcr_prefix}-voice-service:{tag}` |
| **Discord Voice (DAVE)** | `{dh_prefix}-discord-voice:{tag}` | `{ghcr_prefix}-discord-voice:{tag}` |
| **网易云 API（可选上游）** | `moefurina/neteasecloudmusicapi:latest` | [MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi) |

<details>
<summary>🔄 Docker Compose 升级到 {tag} 命令</summary>

```bash
TSBOT_IMAGE_TAG={tag} docker compose -f docker-compose.prebuilt.yml pull
TSBOT_IMAGE_TAG={tag} docker compose -f docker-compose.prebuilt.yml up -d
# 若同时启用了内置 profile 网易云 API，追加 --profile netease；若使用 Discord 驱动，追加 -f docker-compose.discord.yml
```

</details>
"""

    body = notes_markdown.strip()
    if not body:
        body = (
            f"## Release {tag}\n\n"
            f"查看完整提交历史：[Compare changes](https://github.com/{repo_slug}/releases)"
        )
    return f"{quick_links}\n\n{body}\n\n---\n\n{install_section}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render standardized GitHub Release notes")
    parser.add_argument("--tag", required=True, help="Release tag, e.g. v1.4.2")
    parser.add_argument("--notes-file", type=Path, default=None, help="Optional release notes markdown path")
    parser.add_argument("--assets-dir", type=Path, default=None, help="Optional dist dir to detect built assets")
    parser.add_argument("--output", type=Path, required=True, help="Output markdown file path")
    parser.add_argument("--repo", default=REPO_SLUG)
    parser.add_argument("--dockerhub-namespace", default=DOCKERHUB_NS)
    args = parser.parse_args(argv)

    notes_text = ""
    if args.notes_file and args.notes_file.is_file():
        notes_text = args.notes_file.read_text(encoding="utf-8")

    assets: set[str] | None = None
    if args.assets_dir and args.assets_dir.is_dir():
        assets = {p.name for p in args.assets_dir.iterdir() if p.is_file()}

    rendered = render_release_notes(
        args.tag,
        notes_markdown=notes_text,
        repo_slug=args.repo,
        dockerhub_namespace=args.dockerhub_namespace,
        available_assets=assets,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
