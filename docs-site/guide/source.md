# 源码安装与本地开发

面向需要二次开发、无法使用 Docker 或希望在宿主机直接运行的开发者。

## 环境依赖

| 组件 | 要求 |
| --- | --- |
| 操作系统 | Linux（推荐 Ubuntu 20.04+ / Debian 12+）或 Windows 10/11 |
| Python | 3.10+（CI 使用 Python 3.11） |
| Node.js | 20+ / 22+（用于构建 Web 前端） |
| Rust | 1.70+（默认 Rust `voice-service`，不再依赖闭源 TS3 C++ SDK） |
| 系统构建工具 | `cmake`、`pkg-config`、`libopus-dev`、`ffmpeg`（Windows 另需 MinGW-w64） |

## Linux 快速构建与运行

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env

# 安装系统依赖（Debian / Ubuntu 示例）
sudo apt-get update && sudo apt-get install -y cmake pkg-config libopus-dev ffmpeg build-essential

# 一键安装后端 / 前端 / 语音依赖并构建
make all
```

### 生产后台启动（`nohup`）

```bash
chmod +x ./scripts/local/*.sh
./scripts/local/nohup-start.sh    # 后台启动 voice / backend / web（也可执行 make start）
./scripts/local/nohup-status.sh   # 查看端口与日志路径（make status）
./scripts/local/nohup-stop.sh     # 优雅停止并按端口清理（make stop）
```

### 本地热重载开发（3 个终端）

::: code-group

```bash [终端 1：Rust 语音服务]
./scripts/local/run-voicemake.sh
```

```bash [终端 2：FastAPI 后端]
backend/.venv/bin/uvicorn backend.main:app --reload --reload-exclude "backend/_generated/*" --host 127.0.0.1 --port 8009
```

```bash [终端 3：Vite 前端]
npm --prefix web run dev
```

:::

开发模式默认访问 `http://127.0.0.1:5173`，Vite 会将 `/api/*` 自动反向代理到 `http://127.0.0.1:8009`。

## Windows（PowerShell）运行

```powershell
Copy-Item tsbot.env.example tsbot.env
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm.cmd --prefix web install
```

分窗口启动：

```powershell
# 窗口 1：后端
.\scripts\local\run-backend.ps1

# 窗口 2：前端（默认 8080）
.\scripts\local\run-web.ps1

# 窗口 3：Rust 语音服务（需要 Rust、CMake、MinGW-w64 与 FFmpeg）
.\scripts\local\run-voicemake.ps1
```

## 运行回归测试

```bash
# 后端单元测试
DATABASE_URL='sqlite:///:memory:' TSBOT_COOKIE_KEY='ci-test-key-not-for-deployment' \
  python -m unittest discover -s tests -p 'test_*.py'

# 前端类型检查、单测与构建
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build

# Rust 语音服务检查与单测
cargo check --manifest-path voice-service/Cargo.toml
cargo test --manifest-path voice-service/Cargo.toml
```
