# Chat Commands & Discord Experience

## Visual Chat Command Customization

Under **System Settings → Chat Commands**, administrators can configure:
- Custom prefixes (empty compatibility mode or comma-separated prefixes like `!,.,/`)
- Strict prefix enforcement (`chat_command_require_prefix`)
- Per-command enable/disable toggles and custom aliases
- Bot response locale (`zh-CN`, `zh-TW`, `en-US`, `ja-JP`, `ko-KR`, `de-DE`, `ru-RU`)

## Common Commands

- Playback & Search: `!play <query/url>`, `!qq`, `!bili`, `!yt`, `!kg`, `!jf`, `!url`
- Controls: `!pause`, `!resume`, `!skip`, `!stop`, `!vol <0-100>`, `!loop`, `!shuffle`
- Queue & Saved Lists: `!queue`, `!np`, `!clear`, `!save <name>`, `!load <name>`, `!queues`
- FX & Timer: `!fx <preset|off>`, `!sleep <minutes>`, `!help`

## Discord Native Features

When deployed with `docker-compose.discord.yml`:
- Mandatory **DAVE E2EE** voice encryption (`discord.py >= 2.7` + `davey`)
- Native **Slash Commands** (`/play`, `/skip`, `/queue`, `/fx`, `/volume`, `/join`, `/leave`)
- Interactive in-place **Embed Player Card** with playback buttons (no channel spam)
- Auto-join caller's voice channel, live voice channel status sync, and configurable idle auto-leave timeout
