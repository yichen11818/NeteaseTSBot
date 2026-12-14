# External REST API

Interactive OpenAPI docs are served directly by your running backend at `http://<backend>:8009/docs` and `http://<backend>:8009/openapi.json` (see [`docs/API.md`](https://github.com/yichen11818/NeteaseTSBot/blob/main/docs/API.md) for detailed schemas).

## Authentication

Configure one or more tokens under **System Settings → External Access → External API Tokens** (`TSBOT_API_TOKENS`), then pass either:

```http
Authorization: Bearer <your-token>
```

or `x-api-token: <your-token>`.

## Key Endpoints

- `GET /external/status` — Current track, progress, volume, repeat mode, audio FX, sleep timer, and queue preview
- `GET /external/queue` — Full upcoming queue
- `POST /external/play` — Queue/play tracks by keyword, ID, or share URL
- `POST /external/control` — Playback & queue control (`pause`, `resume`, `skip`, `stop`, `seek`, `volume`, `mode`, `shuffle`, `deduplicate`, `clear`)
- `POST /external/fx` — Query or apply audio FX presets
- `GET /external/lyrics` & `GET /external/history`
