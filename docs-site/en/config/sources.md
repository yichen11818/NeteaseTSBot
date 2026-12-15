# Music Sources & Quality

NeteaseTSBot supports **aggregated multi-source search** and **share-link resolution** across 10+ sources:

| Source | External Container | Key Capabilities |
| --- | --- | --- |
| **QQ Music** | Built-in | QR login with **24-hour managed auto-renew**, playlists, M4A / MP3 128 / 320 |
| **Kugou Music** | Built-in direct | Search, playback, KRC synchronized lyrics decoding, QR login |
| **Bilibili** | Built-in | BV/AV, multi-part, collections, favorites, `b23.tv` short links, configurable cache limits |
| **YouTube & 1000+ sites (`yt-dlp`)** | Built-in | Search, playlists, optional proxy & encrypted `cookies.txt`, **SponsorBlock** ad/non-music skipping |
| **Spotify Link Bridge** | Built-in | Paste Spotify track/album/playlist or `spotify.link` URLs — zero API key required |
| **Jellyfin** | Your Jellyfin server | API Key or username/password auth, search, playlists, synced lyrics, Instant Mix, progress scrobbling |
| **Direct URL / Radio** | Built-in | MP3/FLAC/OGG/HLS/Icecast streams with SSRF private-IP protection by default |
| **Local Audio Library** | Built-in | Read-only `./music:/app/music:ro` mount with sidecar `.lrc` lyrics |
| **Drag-and-Drop Temp Upload** | Built-in (toggleable) | Upload local audio/video files from browser; auto-extracts audio and cleans up after playback |
| **NetEase Cloud Music** | Optional `ncm-api` | Bundled via `--profile netease` with auto-wiring, QR login, lossless/Hi-Res/**Vivid Surround (`vivid`)**, **YRC word-by-word lyrics + romaji**, **`randomCNIP`**, **auto-unblock (`/song/url/match`)**, and **Charts / Daily Picks / Personal FM** |

Manage all platform QR logins under **System Settings → Music Membership Login**. Playback recovery retries and cooldown policies are configurable under **System Settings → Playback Recovery**.
