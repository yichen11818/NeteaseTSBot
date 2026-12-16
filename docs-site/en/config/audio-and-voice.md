# Audio FX & Voice Behavior

All voice and playback enhancements are individually toggleable in Web **System Settings**:

- **Real-time Audio FX & Presets**: Bass Boost, Nightcore, Vaporwave/Reverb, Vocal Boost, 8D Surround, pitch/tempo/EQ tuning, plus optional admin-only lock (`audio_fx_admin_only`).
- **Auto Loudness Normalization (Loudnorm)**: FFmpeg EBU R128 (`I=-16 LUFS`) leveling across heterogeneous sources for both TeamSpeak and Discord.
- **Voice Ducking**: Smoothly lowers background music when channel members speak (configurable target %, attack, hold, and release times).
- **Empty-Channel Auto-Pause**: Automatically pauses when nobody else is in the voice channel and resumes when listeners return without overriding manual pauses.
- **Startup Queue Resume & Sleep Timer**: Optionally resume non-empty queues on restart, and set timed playback stops from the player UI.
- **Endless Radio Mode (`backend.radio_enabled`, default OFF)**: Automatically picks the next track when the queue runs empty via NetEase Similar Songs, Personal FM, or a fallback playlist, with anti-repeat windowing and a one-click test trigger in Settings.
- **TeamSpeak Avatar & Description Sync**: Upload static bot avatars, optionally sync current album cover art as dynamic avatar, and keep client description updated with now-playing info.
- **TS6 Online Levels System**: Optional WebQuery-backed online duration tracking and automatic server-group assignment (see [`docs/levels.md`](https://github.com/yichen11818/NeteaseTSBot/blob/main/docs/levels.md)).
