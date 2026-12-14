<#
.SYNOPSIS
    NeteaseTSBot one-click Docker installer for Windows (PowerShell 5.1+ / PowerShell 7+).

.EXAMPLE
    irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex

.EXAMPLE
    .\scripts\install.ps1 -InstallDir .\neteasetsbot -Driver teamspeak -WithNetease -Registry dockerhub -NonInteractive
#>
[CmdletBinding()]
param(
    [string]$InstallDir = "",
    [ValidateSet("", "teamspeak", "discord")]
    [string]$Driver = "",
    [Nullable[bool]]$WithNetease = $null,
    [string]$Registry = "",
    [string]$Tag = "latest",
    [switch]$NonInteractive,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"

$RepoOwner = "yichen11818"
$RepoName = "NeteaseTSBot"
$RawBase = if ($env:TSBOT_GITHUB_RAW_BASE) { $env:TSBOT_GITHUB_RAW_BASE.TrimEnd("/") } else { "https://raw.githubusercontent.com/$RepoOwner/$RepoName/main" }

function Write-Info([string]$Msg) { Write-Host "[INFO] $Msg" -ForegroundColor Cyan }
function Write-Ok([string]$Msg)   { Write-Host "[OK]   $Msg" -ForegroundColor Green }
function Write-Warn([string]$Msg) { Write-Host "[WARN] $Msg" -ForegroundColor Yellow }
function Write-Err([string]$Msg)  { Write-Host "[ERR]  $Msg" -ForegroundColor Red }

function Read-Default([string]$Prompt, [string]$Default) {
    if ($NonInteractive) { return $Default }
    $val = Read-Host $Prompt
    if ([string]::IsNullOrWhiteSpace($val)) { return $Default }
    return $val.Trim()
}

function New-RandomHexKey {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    return ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLowerInvariant()
}

function Write-Utf8NoBom([string]$Path, [string]$Content) {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

function Test-PortInUse([int]$Port) {
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        $listener.Stop()
        return $false
    } catch {
        return $true
    }
}

function Get-RemoteFile([string]$RelPath, [string]$DestPath) {
    $url = "$RawBase/$RelPath"
    Invoke-WebRequest -Uri $url -OutFile $DestPath -UseBasicParsing
}

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  NeteaseTSBot Windows 一键部署向导 (Docker Compose)" -ForegroundColor White
Write-Host "  Docs: https://yichen11818.github.io/NeteaseTSBot/" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Pre-flight Docker check
if (-not $NoStart) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Err "未检测到 Docker。请先安装 Docker Desktop for Windows：https://docs.docker.com/desktop/install/windows-install/"
        exit 1
    }
    $null = & docker compose version 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Err "未检测到 Docker Compose v2。请升级 Docker Desktop 后重试。"
        exit 1
    }
    $null = & docker info 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Err "Docker 守护进程未运行。请先启动 Docker Desktop 并等待左下角显示 Engine running。"
        exit 1
    }
    Write-Ok "Docker Desktop 与 Docker Compose v2 环境正常"

    foreach ($p in @(8080, 8009)) {
        if (Test-PortInUse $p) {
            Write-Warn "检测到本机端口 $p 已被占用。若为旧版 TSBot 运行中请忽略，否则请先释放端口。"
        }
    }
}

# 2. Target directory
if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    $defaultDir = if (Test-Path ".\docker-compose.prebuilt.yml") { "." } else { ".\neteasetsbot" }
    $InstallDir = Read-Default "安装目录 [默认 $defaultDir]" $defaultDir
}

# 3. Voice driver
if ([string]::IsNullOrWhiteSpace($Driver)) {
    if ($NonInteractive) {
        $Driver = "teamspeak"
    } else {
        Write-Host ""
        Write-Host "选择语音平台驱动："
        Write-Host "  1) TeamSpeak 3 / 6（默认，推荐）"
        Write-Host "  2) Discord（含 DAVE 端到端语音加密、斜杠指令与 Embed 播控卡片）"
        $choice = Read-Default "请输入选项 [1]" "1"
        $Driver = if ($choice -in @("2", "discord", "Discord")) { "discord" } else { "teamspeak" }
    }
}

# 4. NetEase Cloud Music API toggle
if ($null -eq $WithNetease) {
    if ($NonInteractive) {
        $WithNetease = $true
    } else {
        Write-Host ""
        Write-Host "是否同时一键启动网易云音乐 API 容器（moefurina/neteasecloudmusicapi:latest）？"
        Write-Host "  注：QQ 音乐、B 站、酷狗直连、YouTube、Jellyfin 均无需此容器；开启后将自动对接 http://ncm-api:3000/。"
        $ans = Read-Default "同时启动网易云 API？[Y/n]" "Y"
        $WithNetease = -not ($ans -in @("n", "N", "no", "NO", "false"))
    }
}

# 5. Image registry
if ([string]::IsNullOrWhiteSpace($Registry)) {
    if ($NonInteractive) {
        $Registry = "dockerhub"
    } else {
        Write-Host ""
        Write-Host "选择镜像源："
        Write-Host "  1) Docker Hub（docker.io/yumi118/neteasetsbot-*，默认）"
        Write-Host "  2) GitHub Container Registry（ghcr.io/yichen11818/neteasetsbot-*）"
        Write-Host "  3) 自定义 Docker Hub 加速镜像域名（如 docker.1ms.run）"
        $regChoice = Read-Default "请输入选项 [1]" "1"
        if ($regChoice -in @("2", "ghcr")) {
            $Registry = "ghcr"
        } elseif ($regChoice -eq "3") {
            $Registry = Read-Default "请输入镜像加速域名（不含 https://，如 docker.1ms.run）" "docker.io"
        } else {
            $Registry = "dockerhub"
        }
    }
}

if ($Registry -in @("dockerhub", "docker.io")) {
    $ImageRegistry = "docker.io"
    $ImageNamespace = "yumi118"
} elseif ($Registry -in @("ghcr", "ghcr.io")) {
    $ImageRegistry = "ghcr.io"
    $ImageNamespace = "yichen11818"
} else {
    $ImageRegistry = ($Registry -replace "^https?://", "").TrimEnd("/")
    $ImageNamespace = "yumi118"
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$ResolvedDir = (Resolve-Path $InstallDir).Path
Push-Location $ResolvedDir
try {
    New-Item -ItemType Directory -Force -Path "data", "logs", "music" | Out-Null

    Write-Info "安装目录: $ResolvedDir"
    Write-Info "语音驱动: $Driver | 网易云 API: $WithNetease | 镜像源: $ImageRegistry/$ImageNamespace"

    if (-not (Test-Path ".\docker-compose.prebuilt.yml")) {
        Write-Info "下载 docker-compose.prebuilt.yml ..."
        Get-RemoteFile "docker-compose.prebuilt.yml" (Join-Path $ResolvedDir "docker-compose.prebuilt.yml")
    }
    if ($Driver -eq "discord" -and -not (Test-Path ".\docker-compose.discord.yml")) {
        Write-Info "下载 docker-compose.discord.yml ..."
        Get-RemoteFile "docker-compose.discord.yml" (Join-Path $ResolvedDir "docker-compose.discord.yml")
    }

    $envPath = Join-Path $ResolvedDir "tsbot.env"
    if (Test-Path $envPath) {
        Write-Ok "保留已有 tsbot.env（不覆盖现有配置与加密密钥）"
    } else {
        $cookieKey = New-RandomHexKey
        $lines = @(
            "# Generated by NeteaseTSBot install.ps1"
            "# Runtime settings (TeamSpeak / Discord / Music Sources / Commands) are managed in the Web UI."
            ""
            "TSBOT_COOKIE_KEY=$cookieKey"
            "TSBOT_IMAGE_REGISTRY=$ImageRegistry"
            "TSBOT_IMAGE_NAMESPACE=$ImageNamespace"
            "TSBOT_IMAGE_REPO=neteasetsbot"
            "TSBOT_IMAGE_TAG=$Tag"
        )
        if ($Driver -eq "discord") {
            $lines += "TSBOT_VOICE_DRIVER=discord"
        }
        if ($WithNetease) {
            $lines += "TSBOT_NETEASE_API_BASE=http://ncm-api:3000/"
            $lines += "TSBOT_NCM_API_IMAGE=moefurina/neteasecloudmusicapi:latest"
        }
        Write-Utf8NoBom $envPath (($lines -join "`n") + "`n")
        Write-Ok "已生成 tsbot.env（包含随机 256-bit 加密密钥）"
    }

    $confLines = @(
        "TSBOT_INSTALL_DRIVER=$Driver"
        "TSBOT_INSTALL_WITH_NETEASE=$($WithNetease.ToString().ToLowerInvariant())"
        "TSBOT_IMAGE_REGISTRY=$ImageRegistry"
        "TSBOT_IMAGE_NAMESPACE=$ImageNamespace"
        "TSBOT_IMAGE_TAG=$Tag"
    )
    Write-Utf8NoBom (Join-Path $ResolvedDir ".tsbot-install.conf") (($confLines -join "`n") + "`n")

    $composeArgs = @("-f", "docker-compose.prebuilt.yml")
    if ($Driver -eq "discord") {
        $composeArgs += @("-f", "docker-compose.discord.yml")
    }
    if ($WithNetease) {
        $composeArgs += @("--profile", "netease")
    }

    if ($NoStart) {
        Write-Ok "配置文件已就绪（-NoStart 模式跳过启动）。手动启动命令："
        Write-Host "  cd `"$ResolvedDir`"; docker compose $($composeArgs -join ' ') up -d"
        return
    }

    $env:TSBOT_IMAGE_REGISTRY = $ImageRegistry
    $env:TSBOT_IMAGE_NAMESPACE = $ImageNamespace
    $env:TSBOT_IMAGE_REPO = "neteasetsbot"
    $env:TSBOT_IMAGE_TAG = $Tag

    Write-Info "正在拉取镜像并启动容器..."
    & docker compose @composeArgs pull
    if ($LASTEXITCODE -ne 0) { throw "docker compose pull failed with exit code $LASTEXITCODE" }
    & docker compose @composeArgs up -d
    if ($LASTEXITCODE -ne 0) { throw "docker compose up -d failed with exit code $LASTEXITCODE" }

    Write-Info "等待后端就绪（最多 45 秒）..."
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8009/health" -TimeoutSec 2 -UseBasicParsing
            if ($resp.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 1500
        }
    }

    $pwFile = Join-Path $ResolvedDir "logs\initial-admin-password.txt"
    $initPw = if (Test-Path $pwFile) { (Get-Content -Raw $pwFile).Trim() } else { "" }

    Write-Host ""
    Write-Host "=====================================================" -ForegroundColor Green
    if ($ready) {
        Write-Host "  NeteaseTSBot 启动成功！" -ForegroundColor Green
    } else {
        Write-Host "  容器已启动（后端仍在初始化中，请稍候几秒刷新）" -ForegroundColor Yellow
    }
    Write-Host "=====================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Web 控制台:     http://127.0.0.1:8080"
    Write-Host "  管理员用户名:   admin"
    if ($initPw) {
        Write-Host "  初始一次性密码: $initPw" -ForegroundColor Yellow
        Write-Host "  （首次登录后将强制修改密码，改密后该密码文件自动删除）"
    } else {
        Write-Host "  查看初始密码:   Get-Content `"$pwFile`""
        Write-Host "  （若为已有部署升级，请继续使用原管理员密码）"
    }
    Write-Host ""
    Write-Host "常用运维命令（在 $ResolvedDir 目录执行）："
    Write-Host "  拉取升级:  docker compose $($composeArgs -join ' ') pull; docker compose $($composeArgs -join ' ') up -d"
    Write-Host "  查看日志:  docker compose $($composeArgs -join ' ') logs -f"
    Write-Host "  停止服务:  docker compose $($composeArgs -join ' ') down"
    Write-Host ""
} finally {
    Pop-Location
}
