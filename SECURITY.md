# Security Policy / 安全策略

## Supported Versions / 支持版本

Security fixes are provided on the latest `main` branch and the most recent minor release series:

| Version | Supported |
| --- | --- |
| `v1.4.x` / `main` | Yes |
| `< v1.4.0` | No — please upgrade to the latest release |

## Reporting a Vulnerability / 报告安全漏洞

Please **do not** disclose unpatched security vulnerabilities, exposed credentials, or exploit payloads in public GitHub Issues, Pull Requests, or Discussions.

Instead, report vulnerabilities privately using **GitHub Private Vulnerability Reporting** under the repository's **Security → Advisories → Report a vulnerability** page:

- https://github.com/yichen11818/NeteaseTSBot/security/advisories/new

If private advisory reporting is unavailable, open a minimal issue asking the maintainer for a private contact channel **without** posting sensitive details.

When reporting, please include:

- Affected component (`backend/`, `voice-service/`, `web/`, or deployment/Compose config)
- Version or commit SHA
- Reproduction steps and impact summary
- Suggested fix or mitigation (if known)

## Deployment Security Checklist / 部署安全建议

- **Always set a strong random `TSBOT_COOKIE_KEY`** (`openssl rand -hex 32`) in `tsbot.env` before deploying; admin platform cookies are encrypted at rest in SQLite using this key. Never commit `tsbot.env`, `data/`, or `logs/` to version control.
- **Change the initial `admin` password immediately** after reading `logs/initial-admin-password.txt` (the file is deleted automatically after the first password change).
- **Keep `voice-service` gRPC port `50051` internal**: it has no application-layer authentication. Default Compose files do not expose `50051` to the host; if local debugging is required, bind only to `127.0.0.1` via `docker-compose.voice-debug.yml`.
- **Protect external exposure with HTTPS**: when serving the Web console over the public internet, place it behind a reverse proxy (Nginx / Caddy / OpenResty) with TLS and keep backend port `8009` restricted to localhost or internal networks where possible.
- **Scope `/external/*` API tokens carefully**: rotate `TSBOT_API_TOKEN` / `TSBOT_API_TOKENS` immediately if leaked.
- **Lock audio effects in public servers**: enable `audio_fx_admin_only` under Web system settings if non-admin listeners should not alter live channel output effects.
