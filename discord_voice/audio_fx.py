from __future__ import annotations

from dataclasses import dataclass
import math


VALID_FX_PRESETS: tuple[str, ...] = (
    "none",
    "bass_boost",
    "nightcore",
    "slowed_reverb",
    "8d",
    "karaoke",
    "vaporwave",
)

_VALID_FX_PRESET_SET = frozenset(VALID_FX_PRESETS)

FX_PRESET_FILTERS: dict[str, str] = {
    "bass_boost": "equalizer=f=60:t=h:width=80:g=7,equalizer=f=120:t=h:width=100:g=4",
    "nightcore": "aresample=48000,asetrate=48000*1.25,aresample=48000",
    "slowed_reverb": "aresample=48000,asetrate=48000*0.85,aresample=48000,aecho=0.8:0.88:60|90:0.35|0.25",
    "8d": "apulsator=hz=0.125:amount=0.85",
    "karaoke": "stereotools=mlev=0.05:sbal=0:mode=lr>lr",
    "vaporwave": "aresample=48000,asetrate=48000*0.82,aresample=48000,lowpass=f=4200,aecho=0.8:0.85:70:0.3",
}

LOUDNORM_FILTER = "loudnorm=I=-16:TP=-1.5:LRA=11"


def normalize_preset(raw: str | None) -> str:
    text = ("" if raw is None else str(raw)).strip().lower()
    if text in _VALID_FX_PRESET_SET:
        return text
    return "none"


def _clamp(value: float, low: float, high: float) -> float:
    if not math.isfinite(value):
        return low
    return max(low, min(high, value))


@dataclass
class AudioFxState:
    """Stereo DSP parameters matching voice-service (Rust) bounds."""

    pan: float = 0.0        # -1.0 (left) .. 0.0 (center) .. +1.0 (right)
    width: float = 1.0      # 0.0 (mono) .. 1.0 (normal) .. 3.0 (wide)
    swap_lr: bool = False
    bass_db: float = 0.0    # 0.0 .. 18.0 dB
    reverb_mix: float = 0.0 # 0.0 .. 1.0
    preset: str = "none"

    def __post_init__(self) -> None:
        self.preset = normalize_preset(self.preset)

    def update(
        self,
        *,
        pan: float | None = None,
        width: float | None = None,
        swap_lr: bool | None = None,
        bass_db: float | None = None,
        reverb_mix: float | None = None,
        preset: str | None = None,
    ) -> bool:
        before = (self.pan, self.width, self.swap_lr, self.bass_db, self.reverb_mix, self.preset)
        if pan is not None:
            self.pan = _clamp(float(pan), -1.0, 1.0)
        if width is not None:
            self.width = _clamp(float(width), 0.0, 3.0)
        if swap_lr is not None:
            self.swap_lr = bool(swap_lr)
        if bass_db is not None:
            self.bass_db = _clamp(float(bass_db), 0.0, 18.0)
        if reverb_mix is not None:
            self.reverb_mix = _clamp(float(reverb_mix), 0.0, 1.0)
        if preset is not None:
            self.preset = normalize_preset(preset)
        return (self.pan, self.width, self.swap_lr, self.bass_db, self.reverb_mix, self.preset) != before


def build_ffmpeg_filtergraph(fx: AudioFxState, *, loudnorm: bool = False) -> str:
    """Build an FFmpeg -af chain approximating the Rust voice-service DSP."""
    filters: list[str] = []

    preset = normalize_preset(fx.preset)
    if preset != "none":
        preset_chain = FX_PRESET_FILTERS.get(preset)
        if preset_chain:
            filters.append(preset_chain)

    if fx.swap_lr:
        filters.append("pan=stereo|c0=c1|c1=c0")

    if fx.bass_db > 0.05:
        gain = _clamp(fx.bass_db, 0.0, 18.0)
        filters.append(f"bass=g={gain:.2f}:f=95:w=0.6")

    if abs(fx.width - 1.0) > 0.01:
        w = _clamp(fx.width, 0.0, 3.0)
        if w <= 0.01:
            filters.append("pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1")
        else:
            filters.append(f"extrastereo=m={w:.2f}:c=true")

    if abs(fx.pan) > 0.01:
        p = _clamp(fx.pan, -1.0, 1.0)
        left_gain = min(1.0, 1.0 - p)
        right_gain = min(1.0, 1.0 + p)
        filters.append(f"pan=stereo|c0={left_gain:.3f}*c0|c1={right_gain:.3f}*c1")

    if fx.reverb_mix > 0.01:
        mix = _clamp(fx.reverb_mix, 0.0, 1.0)
        decay1 = max(0.05, min(0.85, mix * 0.45))
        decay2 = max(0.04, min(0.75, mix * 0.28))
        out_gain = max(0.55, 1.0 - mix * 0.25)
        filters.append(f"aecho=0.8:{out_gain:.2f}:45|90:{decay1:.2f}|{decay2:.2f}")

    if loudnorm:
        filters.append(LOUDNORM_FILTER)

    return ",".join(filters)


def is_remote_url(source: str) -> bool:
    low = (source or "").strip().lower()
    return low.startswith(("http://", "https://"))


def build_ffmpeg_options(
    source: str,
    *,
    start_time_s: float = 0.0,
    fx: AudioFxState | None = None,
    loudnorm: bool = False,
) -> tuple[str, str]:
    """Return (before_options, options) strings for discord.FFmpegPCMAudio."""
    before_parts: list[str] = ["-nostdin"]
    if is_remote_url(source):
        before_parts.extend([
            "-reconnect", "1",
            "-reconnect_streamed", "1",
            "-reconnect_delay_max", "5",
            "-rw_timeout", "15000000",
        ])
    if start_time_s and math.isfinite(start_time_s) and start_time_s > 0.05:
        before_parts.extend(["-ss", f"{start_time_s:.3f}"])

    out_parts: list[str] = ["-vn"]
    if fx is not None:
        af = build_ffmpeg_filtergraph(fx, loudnorm=loudnorm)
    elif loudnorm:
        af = LOUDNORM_FILTER
    else:
        af = ""
    if af:
        out_parts.extend(["-af", af])

    return " ".join(before_parts), " ".join(out_parts)
