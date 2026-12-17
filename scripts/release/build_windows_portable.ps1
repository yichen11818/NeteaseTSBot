#Requires -Version 5.1
<#
.SYNOPSIS
    Assemble Windows x64 portable one-click bundles (Standard + Full with NetEase API).
.DESCRIPTION
    Run in GitHub Actions (windows-latest) after building `web/dist` and `voice-service.exe`.
    Produces:
      - dist/tsbot-<Version>-windows-x64-portable.zip  (Standard: Python + voice-service + ffmpeg + web)
      - dist/tsbot-<Version>-windows-x64-full.zip      (Full: Standard + portable Node.js 22 + NetEase API)
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Version,

    [string]$PythonVersion = "3.11.9",
    [string]$NodeVersion = "22.14.0",
    [string]$OutDir = "dist"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$OutPath = Join-Path $RepoRoot $OutDir
$WorkRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("tsbot-win-build-" + [System.Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $OutPath, $WorkRoot | Out-Null

function Invoke-DownloadWithRetry {
    param([string]$Uri, [string]$OutFile, [int]$Retries = 3)
    for ($i = 1; $i -le $Retries; $i++) {
        try {
            Write-Host "Downloading ($i/$Retries): $Uri"
            Invoke-WebRequest -Uri $Uri -OutFile $OutFile -UseBasicParsing -TimeoutSec 180
            return
        } catch {
            if ($i -eq $Retries) { throw }
            Start-Sleep -Seconds (3 * $i)
        }
    }
}

$VoiceExe = Join-Path $RepoRoot "voice-service\target\release\voice-service.exe"
$WebDist = Join-Path $RepoRoot "web\dist"
if (-not (Test-Path $VoiceExe)) { throw "Missing voice-service.exe at $VoiceExe" }
if (-not (Test-Path (Join-Path $WebDist "index.html"))) { throw "Missing web/dist/index.html at $WebDist" }

$StdName = "tsbot-$Version-windows-x64-portable"
$FullName = "tsbot-$Version-windows-x64-full"
$StdDir = Join-Path $WorkRoot $StdName

Write-Host "==> Staging base application files into $StdDir"
New-Item -ItemType Directory -Force -Path (Join-Path $StdDir "bin"), (Join-Path $StdDir "runtime\python"), (Join-Path $StdDir "web\dist"), (Join-Path $StdDir "data"), (Join-Path $StdDir "logs"), (Join-Path $StdDir "music") | Out-Null

Copy-Item -Path (Join-Path $RepoRoot "backend") -Destination (Join-Path $StdDir "backend") -Recurse -Force
Copy-Item -Path (Join-Path $RepoRoot "discord_voice") -Destination (Join-Path $StdDir "discord_voice") -Recurse -Force
Copy-Item -Path (Join-Path $RepoRoot "proto") -Destination (Join-Path $StdDir "proto") -Recurse -Force
New-Item -ItemType Directory -Force -Path (Join-Path $StdDir "scripts") | Out-Null
Copy-Item -Path (Join-Path $RepoRoot "scripts\portable_launcher.py") -Destination (Join-Path $StdDir "scripts\portable_launcher.py") -Force
Copy-Item -Path (Join-Path $RepoRoot "tsbot.env.example") -Destination (Join-Path $StdDir "tsbot.env.example") -Force
Copy-Item -Path (Join-Path $RepoRoot "LICENSE") -Destination (Join-Path $StdDir "LICENSE") -Force
Copy-Item -Path (Join-Path $WebDist "*") -Destination (Join-Path $StdDir "web\dist") -Recurse -Force
Copy-Item -Path $VoiceExe -Destination (Join-Path $StdDir "bin\voice-service.exe") -Force

# Strip any __pycache__ or stray .pyc files copied from workspace
Get-ChildItem -Path $StdDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force

Write-Host "==> Downloading Python $PythonVersion Windows Embeddable Package"
$PyZip = Join-Path $WorkRoot "python-embed.zip"
$PyDir = Join-Path $StdDir "runtime\python"
Invoke-DownloadWithRetry -Uri "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $PyZip
Expand-Archive -Path $PyZip -DestinationPath $PyDir -Force

# Enable site-packages & bundle root in python311._pth
$PthFile = Get-ChildItem -Path $PyDir -Filter "python*._pth" | Select-Object -First 1
if (-not $PthFile) { throw "Could not find python*._pth in $PyDir" }
$PthContent = Get-Content -Path $PthFile.FullName -Raw
$PthContent = $PthContent -replace '#\s*import site', 'import site'
if ($PthContent -notmatch 'Lib\\site-packages') {
    $PthContent = $PthContent.TrimEnd() + "`r`nLib\site-packages`r`n..\..`r`n"
}
[System.IO.File]::WriteAllText($PthFile.FullName, $PthContent, [System.Text.UTF8Encoding]::new($false))

Write-Host "==> Bootstrapping pip and installing backend + discord_voice dependencies into embedded Python"
$PyExe = Join-Path $PyDir "python.exe"
$GetPip = Join-Path $WorkRoot "get-pip.py"
Invoke-DownloadWithRetry -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $GetPip
& $PyExe $GetPip --no-warn-script-location --no-cache-dir
if ($LASTEXITCODE -ne 0) { throw "get-pip failed with exit code $LASTEXITCODE" }

& $PyExe -m pip install --no-cache-dir --no-warn-script-location -r (Join-Path $RepoRoot "backend\requirements.txt") -r (Join-Path $RepoRoot "discord_voice\requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed with exit code $LASTEXITCODE" }

# Trim pip/wheel build tooling to keep portable zip slim
& $PyExe -m pip uninstall -y pip setuptools wheel 2>$null | Out-Null
Get-ChildItem -Path $PyDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force

Write-Host "==> Verifying embedded Python imports"
$env:DATABASE_URL = "sqlite:///:memory:"
$env:TSBOT_COOKIE_KEY = "ci-portable-smoke-test-key"
& $PyExe -c "import backend.standalone_app, backend.bot_manager, discord_voice, yt_dlp, davey; print('Embedded Python smoke check OK')"
if ($LASTEXITCODE -ne 0) { throw "Embedded Python import smoke check failed" }

Write-Host "==> Downloading FFmpeg static Windows binary (essentials)"
$FfmpegZip = Join-Path $WorkRoot "ffmpeg.zip"
$FfmpegExtract = Join-Path $WorkRoot "ffmpeg-extract"
$FfmpegUrls = @()
try {
    $ghHeaders = @{ "User-Agent" = "NeteaseTSBot-ReleaseBuilder" }
    if ($env:GITHUB_TOKEN) {
        $ghHeaders["Authorization"] = "Bearer $($env:GITHUB_TOKEN)"
    }
    $gyanRelease = Invoke-RestMethod -Uri "https://api.github.com/repos/GyanD/codexffmpeg/releases/latest" -Headers $ghHeaders -TimeoutSec 30
    $gyanAsset = $gyanRelease.assets | Where-Object { $_.name -like '*essentials_build.zip' } | Select-Object -First 1
    if ($gyanAsset -and $gyanAsset.browser_download_url) {
        $FfmpegUrls += [string]$gyanAsset.browser_download_url
    }
} catch {
    Write-Warning "Could not query GyanD/codexffmpeg GitHub release metadata: $_"
}
$FfmpegUrls += "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
$FfmpegUrls += "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"

$ffmpegDownloaded = $false
$lastFfmpegErr = $null
foreach ($candidateUri in $FfmpegUrls) {
    try {
        Invoke-DownloadWithRetry -Uri $candidateUri -OutFile $FfmpegZip -Retries 2
        $ffmpegDownloaded = $true
        break
    } catch {
        $lastFfmpegErr = $_
        Write-Warning "FFmpeg mirror failed ($candidateUri): $_"
        if (Test-Path $FfmpegZip) { Remove-Item $FfmpegZip -Force -ErrorAction SilentlyContinue }
    }
}
if (-not $ffmpegDownloaded) {
    throw "All FFmpeg download mirrors failed. Last error: $lastFfmpegErr"
}
Expand-Archive -Path $FfmpegZip -DestinationPath $FfmpegExtract -Force
$FfmpegBin = Get-ChildItem -Path $FfmpegExtract -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
if (-not $FfmpegBin) { throw "ffmpeg.exe not found inside archive" }
Copy-Item -Path $FfmpegBin.FullName -Destination (Join-Path $StdDir "bin\ffmpeg.exe") -Force
$FfprobeBin = Get-ChildItem -Path $FfmpegExtract -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
if ($FfprobeBin) {
    Copy-Item -Path $FfprobeBin.FullName -Destination (Join-Path $StdDir "bin\ffprobe.exe") -Force
}

function Write-WindowsLauncherFiles {
    param([string]$TargetDir, [bool]$IsFull)

    $StartBat = @'
@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title TSBot (NeteaseTSBot)

if not exist "runtime\python\python.exe" (
  echo [ERROR] runtime\python\python.exe missing. Please re-extract the full zip archive.
  pause
  exit /b 1
)

"runtime\python\python.exe" "scripts\portable_launcher.py" %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
  echo.
  echo [TSBot] Exited with code %EXIT_CODE%. Check logs\backend.log for details.
  pause
)
exit /b %EXIT_CODE%
'@

    $StopBat = @'
@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if exist "runtime\python\python.exe" (
  "runtime\python\python.exe" "scripts\portable_launcher.py" --stop
)
pause
'@

    $EditionNote = if ($IsFull) {
        "本包为【全功能版】：已内置便携 Node.js 与网易云音乐 API (@mf-creations/neteasecloudmusicapi)，启动后会自动在 127.0.0.1:3000 就绪并自动对接。"
    } else {
        "本包为【标准轻量版】：QQ 音乐、酷狗直连、B 站、YouTube (yt-dlp)、Spotify 桥接、Jellyfin、直链电台与本地曲库均已内置开箱即用；如需使用网易云音乐，可下载【全功能版】或在 Web 控制台填入远程网易云 API 地址。"
    }

    $ReadmeTxt = @"
============================================================
  TSBot (NeteaseTSBot) $Version — Windows 绿色免安装一键包
============================================================

$EditionNote

【快速使用（无需 Docker / Python / Node / FFmpeg）】
1. 解压本压缩包到任意不含特殊符号的目录（建议英文或纯中文路径）。
2. 双击运行「启动TSBot.bat」，程序会自动启动语音引擎与 Web 控制台，并打开浏览器：
     http://127.0.0.1:8080（若 8080/3000/50051 等端口被占用，启动器会自动避让并打印实际访问地址）
3. 首次登录管理员账号为 admin，随机初始密码会显示在黑色命令行窗口中，
   同时也保存在 logs\initial-admin-password.txt（首次改密后自动删除）。
4. 按网页 3 步新手向导填写 TeamSpeak（或切换为 Discord）连接信息并保存应用即可开播。
5. 将本地 MP3/FLAC 音频放入 music\ 文件夹即可在网页「本地音频」中直接播放。
6. 关闭运行窗口或双击「停止TSBot.bat」即可安全停止全部后台进程。

【安全升级与跨设备迁移】
- 方式一（推荐）：在旧版 Web 控制台「设置 → 备份迁移与更新」一键导出迁移压缩包，在新版直接导入恢复即可保留全部配置、账号、队列与多机器人。
- 方式二：下载新版压缩包解压到新目录，把旧目录的 data\ 和 logs\ 文件夹复制过去即可保留全部配置、账号与队列。

【完整文档与排错】
- 在线文档站: https://yichen11818.github.io/NeteaseTSBot/
- Windows 绿色包指南: https://yichen11818.github.io/NeteaseTSBot/guide/windows-portable
- 交互演示 Demo: https://yichen11818.github.io/NeteaseTSBot/demo/
"@

    $StartBatCrlf = ($StartBat -replace "`r?`n", "`r`n")
    $StopBatCrlf = ($StopBat -replace "`r?`n", "`r`n")
    $ReadmeCrlf = ($ReadmeTxt -replace "`r?`n", "`r`n")
    [System.IO.File]::WriteAllText((Join-Path $TargetDir "启动TSBot.bat"), $StartBatCrlf, [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText((Join-Path $TargetDir "停止TSBot.bat"), $StopBatCrlf, [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText((Join-Path $TargetDir "使用说明.txt"), $ReadmeCrlf, [System.Text.UTF8Encoding]::new($true))
}

function Invoke-Utf8Zip {
    param([string]$SourceDir, [string]$ZipPath)
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    $ZipScript = @'
import os, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
base_parent = os.path.dirname(os.path.abspath(src))
with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for root, dirs, files in os.walk(src):
        dirs.sort()
        files.sort()
        if not dirs and not files:
            rel = os.path.relpath(root, base_parent).replace("\\", "/") + "/"
            zf.writestr(rel, b"")
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, base_parent).replace("\\", "/")
            zf.write(full, rel)
'@
    $ZipScript | & $PyExe - $SourceDir $ZipPath
    if ($LASTEXITCODE -ne 0) { throw "Failed creating UTF-8 zip $ZipPath" }
}

Write-WindowsLauncherFiles -TargetDir $StdDir -IsFull $false

$StdZipPath = Join-Path $OutPath "$StdName.zip"
Write-Host "==> Packing Standard bundle: $StdZipPath"
Invoke-Utf8Zip -SourceDir $StdDir -ZipPath $StdZipPath

# Now build Full edition on top of Standard by adding portable Node.js 22 + @mf-creations/neteasecloudmusicapi
Write-Host "==> Staging Full edition (adding portable Node.js $NodeVersion + NetEase API)"
$FullDir = Join-Path $WorkRoot $FullName
Copy-Item -Path $StdDir -Destination $FullDir -Recurse -Force

$NodeZip = Join-Path $WorkRoot "node.zip"
$NodeExtract = Join-Path $WorkRoot "node-extract"
Invoke-DownloadWithRetry -Uri "https://nodejs.org/dist/v$NodeVersion/node-v$NodeVersion-win-x64.zip" -OutFile $NodeZip
Expand-Archive -Path $NodeZip -DestinationPath $NodeExtract -Force
$NodeBin = Get-ChildItem -Path $NodeExtract -Recurse -Filter "node.exe" | Select-Object -First 1
if (-not $NodeBin) { throw "node.exe not found in Node archive" }

$FullNodeDir = Join-Path $FullDir "runtime\node"
$FullNcmDir = Join-Path $FullDir "runtime\ncm-api"
New-Item -ItemType Directory -Force -Path $FullNodeDir, $FullNcmDir | Out-Null
Copy-Item -Path $NodeBin.FullName -Destination (Join-Path $FullNodeDir "node.exe") -Force

Write-Host "==> Installing @mf-creations/neteasecloudmusicapi into $FullNcmDir"
npm install --prefix $FullNcmDir --omit=dev --no-audit --no-fund @mf-creations/neteasecloudmusicapi
if ($LASTEXITCODE -ne 0) { throw "npm install @mf-creations/neteasecloudmusicapi failed" }

$NcmEntry = Join-Path $FullNcmDir "node_modules\@mf-creations\neteasecloudmusicapi\app.js"
if (-not (Test-Path $NcmEntry)) { throw "NetEase API entrypoint missing at $NcmEntry" }

Write-WindowsLauncherFiles -TargetDir $FullDir -IsFull $true

$FullZipPath = Join-Path $OutPath "$FullName.zip"
Write-Host "==> Packing Full bundle: $FullZipPath"
Invoke-Utf8Zip -SourceDir $FullDir -ZipPath $FullZipPath

Write-Host "==> Windows portable bundles built successfully:"
Get-Item $StdZipPath, $FullZipPath | Format-Table Name, @{Label="SizeMB";Expression={[math]::Round($_.Length/1MB, 2)}} -AutoSize

Remove-Item -Path $WorkRoot -Recurse -Force -ErrorAction SilentlyContinue
