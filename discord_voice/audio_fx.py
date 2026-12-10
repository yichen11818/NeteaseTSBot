from __future__ import annotations

from dataclasses import dataclass
import math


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

    def update(
        self,
        *,
        pan: float | None = None,
        width: float | None = None,
        swap_lr: bool | None = None,
        bass_db: float | None = None,
        reverb_mix: float | None = None,
    ) -> bool:
        before = (self.pan, self.width, self.swap_lr, self.bass_db, self.reverb_mix)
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
        return (self.pan, self.width, self.swap_lr, self.bass_db, self.reverb_mix) != before


def build_ffmpeg_filtergraph(fx: AudioFxState) -> str:
    """Build an FFmpeg -af chain approximating the Rust voice-service DSP."""
    filters: list[str] = []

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

    return ",".join(filters)


def is_remote_url(source: str) -> bool:
    low = (source or "").strip().lower()
    return low.startswith(("http://", "https://"))


def build_ffmpeg_options(
    source: str,
    *,
    start_time_s: float = 0.0,
    fx: AudioFxState | None = None,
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
        af = build_ffmpeg_filtergraph(fx)
        if af:
            out_parts.extend(["-af", af])

    return " ".join(before_parts), " ".join(out_parts)
