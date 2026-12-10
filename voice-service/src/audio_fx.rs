pub const FX_PRESET_NONE: &str = "none";
pub const LOUDNORM_FILTER: &str = "loudnorm=I=-16:TP=-1.5:LRA=11";

pub const VALID_FX_PRESETS: &[&str] = &[
    "none",
    "bass_boost",
    "nightcore",
    "slowed_reverb",
    "8d",
    "karaoke",
    "vaporwave",
];

pub fn default_fx_preset() -> String {
    FX_PRESET_NONE.to_string()
}

pub fn normalize_fx_preset(raw: &str) -> &'static str {
    match raw.trim().to_ascii_lowercase().as_str() {
        "bass_boost" => "bass_boost",
        "nightcore" => "nightcore",
        "slowed_reverb" => "slowed_reverb",
        "8d" => "8d",
        "karaoke" => "karaoke",
        "vaporwave" => "vaporwave",
        _ => FX_PRESET_NONE,
    }
}

pub fn preset_ffmpeg_filter(preset: &str) -> Option<&'static str> {
    match normalize_fx_preset(preset) {
        "bass_boost" => {
            Some("equalizer=f=60:t=h:width=80:g=7,equalizer=f=120:t=h:width=100:g=4")
        }
        "nightcore" => Some("aresample=48000,asetrate=48000*1.25,aresample=48000"),
        "slowed_reverb" => Some(
            "aresample=48000,asetrate=48000*0.85,aresample=48000,aecho=0.8:0.88:60|90:0.35|0.25",
        ),
        "8d" => Some("apulsator=hz=0.125:amount=0.85"),
        "karaoke" => Some("stereotools=mlev=0.05:sbal=0:mode=lr>lr"),
        "vaporwave" => Some(
            "aresample=48000,asetrate=48000*0.82,aresample=48000,lowpass=f=4200,aecho=0.8:0.85:70:0.3",
        ),
        _ => None,
    }
}

pub fn preset_speed_factor(preset: &str) -> f64 {
    match normalize_fx_preset(preset) {
        "nightcore" => 1.25,
        "slowed_reverb" => 0.85,
        "vaporwave" => 0.82,
        _ => 1.0,
    }
}

pub fn build_ffmpeg_audio_filter(preset: &str, loudnorm_enabled: bool) -> Option<String> {
    let mut filters: Vec<&'static str> = Vec::new();
    if let Some(pf) = preset_ffmpeg_filter(preset) {
        filters.push(pf);
    }
    if loudnorm_enabled {
        filters.push(LOUDNORM_FILTER);
    }
    if filters.is_empty() {
        None
    } else {
        Some(filters.join(","))
    }
}

pub fn build_ffmpeg_args(
    source_url: &str,
    start_time_s: f64,
    preset: &str,
    loudnorm_enabled: bool,
) -> Vec<String> {
    let start_time_s = if start_time_s.is_finite() {
        start_time_s.max(0.0)
    } else {
        0.0
    };
    let is_network_input = source_url
        .get(..7)
        .is_some_and(|p| p.eq_ignore_ascii_case("http://"))
        || source_url
            .get(..8)
            .is_some_and(|p| p.eq_ignore_ascii_case("https://"));

    let mut args = vec![
        "-nostdin".to_string(),
        "-loglevel".to_string(),
        "error".to_string(),
    ];

    if is_network_input {
        args.extend([
            "-reconnect".to_string(),
            "1".to_string(),
            "-reconnect_streamed".to_string(),
            "1".to_string(),
            "-reconnect_delay_max".to_string(),
            "5".to_string(),
            "-rw_timeout".to_string(),
            "15000000".to_string(),
        ]);
    }

    if start_time_s >= 0.001 {
        args.push("-ss".to_string());
        args.push(format!("{start_time_s:.3}"));
    }

    args.push("-i".to_string());
    args.push(source_url.to_string());

    if let Some(af) = build_ffmpeg_audio_filter(preset, loudnorm_enabled) {
        args.push("-af".to_string());
        args.push(af);
    }

    args.extend([
        "-f".to_string(),
        "s16le".to_string(),
        "-ar".to_string(),
        "48000".to_string(),
        "-ac".to_string(),
        "2".to_string(),
        "pipe:1".to_string(),
    ]);

    args
}

pub fn is_non_seekable_stream(source_url: &str, source: &str) -> bool {
    let src = source.trim().to_ascii_lowercase();
    if matches!(src.as_str(), "radio" | "live" | "live_stream" | "livestream") {
        return true;
    }

    let lower = source_url.trim().to_ascii_lowercase();
    if [
        "rtmp://",
        "rtmps://",
        "rtsp://",
        "rtsps://",
        "udp://",
        "rtp://",
        "srt://",
        "mms://",
        "mmsh://",
        "mmst://",
        "icecast://",
    ]
    .iter()
    .any(|scheme| lower.starts_with(scheme))
    {
        return true;
    }

    let path_part = lower.split(['?', '#']).next().unwrap_or("");
    [".m3u8", ".m3u", ".pls", ".mpd"]
        .iter()
        .any(|ext| path_part.ends_with(ext))
}

pub fn preset_restart_position_s(
    source_url: &str,
    source: &str,
    current_pos_s: f64,
    duration_s: f64,
) -> f64 {
    if is_non_seekable_stream(source_url, source) {
        return 0.0;
    }
    if !current_pos_s.is_finite() || current_pos_s <= 0.0 {
        return 0.0;
    }
    if duration_s.is_finite() && duration_s > 0.0 {
        current_pos_s.min((duration_s - 0.25).max(0.0))
    } else {
        current_pos_s
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalize_fx_preset_handles_all_valid_case_insensitive_and_unknown_values() {
        for &preset in VALID_FX_PRESETS {
            assert_eq!(normalize_fx_preset(preset), preset);
            assert_eq!(normalize_fx_preset(&preset.to_ascii_uppercase()), preset);
            assert_eq!(normalize_fx_preset(&format!("  {preset}  ")), preset);
        }
        assert_eq!(normalize_fx_preset("Slowed_Reverb"), "slowed_reverb");
        assert_eq!(normalize_fx_preset("8D"), "8d");
        assert_eq!(normalize_fx_preset(""), "none");
        assert_eq!(normalize_fx_preset("   "), "none");
        assert_eq!(normalize_fx_preset("unknown"), "none");
        assert_eq!(normalize_fx_preset("bass-boost"), "none");
    }

    #[test]
    fn build_ffmpeg_audio_filter_covers_all_presets_and_loudnorm_combinations() {
        let expected_presets: &[(&str, Option<&str>)] = &[
            ("none", None),
            (
                "bass_boost",
                Some("equalizer=f=60:t=h:width=80:g=7,equalizer=f=120:t=h:width=100:g=4"),
            ),
            (
                "nightcore",
                Some("aresample=48000,asetrate=48000*1.25,aresample=48000"),
            ),
            (
                "slowed_reverb",
                Some("aresample=48000,asetrate=48000*0.85,aresample=48000,aecho=0.8:0.88:60|90:0.35|0.25"),
            ),
            ("8d", Some("apulsator=hz=0.125:amount=0.85")),
            ("karaoke", Some("stereotools=mlev=0.05:sbal=0:mode=lr>lr")),
            (
                "vaporwave",
                Some("aresample=48000,asetrate=48000*0.82,aresample=48000,lowpass=f=4200,aecho=0.8:0.85:70:0.3"),
            ),
        ];

        for &(preset, expected_filter) in expected_presets {
            assert_eq!(
                build_ffmpeg_audio_filter(preset, false),
                expected_filter.map(str::to_string),
                "preset={preset} loudnorm=false"
            );

            let expected_with_loudnorm = match expected_filter {
                Some(f) => format!("{f},{LOUDNORM_FILTER}"),
                None => LOUDNORM_FILTER.to_string(),
            };
            assert_eq!(
                build_ffmpeg_audio_filter(preset, true),
                Some(expected_with_loudnorm),
                "preset={preset} loudnorm=true"
            );
        }

        // Unknown preset falls back to none.
        assert_eq!(build_ffmpeg_audio_filter("bogus", false), None);
        assert_eq!(
            build_ffmpeg_audio_filter("bogus", true),
            Some(LOUDNORM_FILTER.to_string())
        );
    }

    #[test]
    fn build_ffmpeg_args_omits_af_when_empty_and_places_af_before_output_flags() {
        let plain = build_ffmpeg_args("/tmp/song.mp3", 0.0, "none", false);
        assert!(!plain.iter().any(|a| a == "-af"));
        assert!(!plain.iter().any(|a| a == "-ss"));
        assert!(!plain.iter().any(|a| a == "-reconnect"));
        assert_eq!(
            plain,
            vec![
                "-nostdin",
                "-loglevel",
                "error",
                "-i",
                "/tmp/song.mp3",
                "-f",
                "s16le",
                "-ar",
                "48000",
                "-ac",
                "2",
                "pipe:1",
            ]
        );

        let loudnorm_only = build_ffmpeg_args("https://example.com/a.mp3", 12.5, "none", true);
        let af_idx = loudnorm_only
            .iter()
            .position(|a| a == "-af")
            .expect("-af must be present when loudnorm is enabled");
        assert_eq!(loudnorm_only[af_idx + 1], LOUDNORM_FILTER);
        assert_eq!(
            &loudnorm_only[af_idx + 2..],
            &["-f", "s16le", "-ar", "48000", "-ac", "2", "pipe:1"]
        );
        let ss_idx = loudnorm_only
            .iter()
            .position(|a| a == "-ss")
            .expect("-ss must be present");
        assert_eq!(loudnorm_only[ss_idx + 1], "12.500");
        assert!(loudnorm_only.iter().any(|a| a == "-reconnect"));

        let combined = build_ffmpeg_args("/tmp/song.flac", 0.0, "NIGHTCORE", true);
        let af_idx = combined
            .iter()
            .position(|a| a == "-af")
            .expect("-af must be present");
        assert_eq!(
            combined[af_idx + 1],
            format!(
                "aresample=48000,asetrate=48000*1.25,aresample=48000,{LOUDNORM_FILTER}"
            )
        );
        assert_eq!(
            &combined[af_idx + 2..],
            &["-f", "s16le", "-ar", "48000", "-ac", "2", "pipe:1"]
        );

        // Non-finite / negative start times do not emit -ss.
        for bad_start in [-5.0, f64::NAN, f64::INFINITY, 0.0] {
            let args = build_ffmpeg_args("/tmp/song.mp3", bad_start, "8d", false);
            assert!(!args.iter().any(|a| a == "-ss"));
            let idx = args.iter().position(|a| a == "-af").unwrap();
            assert_eq!(args[idx + 1], "apulsator=hz=0.125:amount=0.85");
        }
    }

    #[test]
    fn non_seekable_streams_and_restart_positions_are_handled_safely() {
        assert!(is_non_seekable_stream("https://cdn.example.com/live/stream.m3u8?token=abc", "url"));
        assert!(is_non_seekable_stream("rtsp://example.com/audio", ""));
        assert!(is_non_seekable_stream("https://radio.example.com/stream", "radio"));
        assert!(is_non_seekable_stream("https://example.com/live", "live"));
        assert!(!is_non_seekable_stream("https://cdn.example.com/track.mp3", "netease"));
        assert!(!is_non_seekable_stream("/music/song.flac", "local"));

        assert_eq!(
            preset_restart_position_s("https://cdn.example.com/live.m3u8", "url", 45.0, 0.0),
            0.0
        );
        assert_eq!(
            preset_restart_position_s("https://cdn.example.com/song.mp3", "netease", 0.0, 200.0),
            0.0
        );
        assert_eq!(
            preset_restart_position_s("https://cdn.example.com/song.mp3", "netease", f64::NAN, 200.0),
            0.0
        );
        assert_eq!(
            preset_restart_position_s("https://cdn.example.com/song.mp3", "netease", 42.5, 200.0),
            42.5
        );
        assert_eq!(
            preset_restart_position_s("https://cdn.example.com/song.mp3", "netease", 205.0, 200.0),
            199.75
        );
        assert_eq!(
            preset_restart_position_s("https://cdn.example.com/song.mp3", "netease", 42.5, 0.0),
            42.5
        );
    }
}
