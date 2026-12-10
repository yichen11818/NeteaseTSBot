use std::sync::Arc;
use std::time::Instant;

use crate::audio_fx::default_fx_preset;

pub const STATE_IDLE: i32 = 1;
pub const STATE_PLAYING: i32 = 2;
pub const STATE_PAUSED: i32 = 3;

pub struct PlaybackId(Arc<()>);

pub struct SharedStatus {
    pub state: i32,
    pub auto_paused: bool,
    pub now_playing_title: String,
    pub now_playing_source_url: String,
    pub now_playing_duration_s: f64,
    pub now_playing_source: String,
    pub volume_percent: i32,
    pub fx_pan: f32,
    pub fx_width: f32,
    pub fx_swap_lr: bool,
    pub fx_bass_db: f32,
    pub fx_reverb_mix: f32,
    pub fx_preset: String,
    position_offset_s: f64,
    position_speed: f64,
    position_resumed_at: Option<Instant>,
    active: Option<Arc<()>>,
}

impl Default for SharedStatus {
    fn default() -> Self {
        Self {
            state: 0,
            auto_paused: false,
            now_playing_title: String::new(),
            now_playing_source_url: String::new(),
            now_playing_duration_s: 0.0,
            now_playing_source: String::new(),
            volume_percent: 0,
            fx_pan: 0.0,
            fx_width: 0.0,
            fx_swap_lr: false,
            fx_bass_db: 0.0,
            fx_reverb_mix: 0.0,
            fx_preset: default_fx_preset(),
            position_offset_s: 0.0,
            position_speed: 1.0,
            position_resumed_at: None,
            active: None,
        }
    }
}

impl SharedStatus {
    pub fn idle() -> Self {
        Self {
            state: STATE_IDLE,
            volume_percent: 100,
            fx_width: 1.0,
            fx_preset: default_fx_preset(),
            ..Self::default()
        }
    }

    pub fn begin(&mut self, track: (String, String), paused: bool) -> PlaybackId {
        self.begin_with_auto_paused(track, paused, false)
    }

    pub fn begin_with_auto_paused(
        &mut self,
        track: (String, String),
        paused: bool,
        auto_paused: bool,
    ) -> PlaybackId {
        self.begin_playback_at(track, 0.0, 0.0, String::new(), 1.0, paused, auto_paused)
    }

    #[allow(clippy::too_many_arguments)]
    pub fn begin_playback_at(
        &mut self,
        track: (String, String),
        start_time_s: f64,
        duration_s: f64,
        source: String,
        speed: f64,
        paused: bool,
        auto_paused: bool,
    ) -> PlaybackId {
        self.begin_playback_at_instant(
            track,
            start_time_s,
            duration_s,
            source,
            speed,
            paused,
            auto_paused,
            Instant::now(),
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub fn begin_playback_at_instant(
        &mut self,
        track: (String, String),
        start_time_s: f64,
        duration_s: f64,
        source: String,
        speed: f64,
        paused: bool,
        auto_paused: bool,
        now: Instant,
    ) -> PlaybackId {
        let id = Arc::new(());
        self.active = Some(id.clone());
        (self.now_playing_title, self.now_playing_source_url) = track;
        self.now_playing_duration_s = if duration_s.is_finite() && duration_s > 0.0 {
            duration_s
        } else {
            0.0
        };
        self.now_playing_source = source;
        self.state = if paused { STATE_PAUSED } else { STATE_PLAYING };
        self.auto_paused = paused && auto_paused;
        self.position_offset_s = if start_time_s.is_finite() {
            start_time_s.max(0.0)
        } else {
            0.0
        };
        self.position_speed = if speed.is_finite() && speed > 0.0 {
            speed
        } else {
            1.0
        };
        self.position_resumed_at = if paused { None } else { Some(now) };
        PlaybackId(id)
    }

    pub fn reset_playback_clock_if_playing(&mut self, id: &PlaybackId) {
        if self
            .active
            .as_ref()
            .is_some_and(|active| Arc::ptr_eq(active, &id.0))
            && self.state == STATE_PLAYING
        {
            self.position_resumed_at = Some(Instant::now());
        }
    }

    fn freeze_position_at(&mut self, now: Instant) {
        if let Some(since) = self.position_resumed_at.take() {
            let elapsed = now.saturating_duration_since(since).as_secs_f64();
            self.position_offset_s += elapsed * self.position_speed;
        }
    }

    pub fn manual_pause(&mut self) {
        self.manual_pause_at(Instant::now());
    }

    pub fn manual_pause_at(&mut self, now: Instant) {
        self.auto_paused = false;
        if self.state == STATE_PLAYING {
            self.freeze_position_at(now);
            self.state = STATE_PAUSED;
        }
    }

    pub fn auto_pause(&mut self) {
        self.auto_pause_at(Instant::now());
    }

    pub fn auto_pause_at(&mut self, now: Instant) {
        self.freeze_position_at(now);
        self.state = STATE_PAUSED;
        self.auto_paused = true;
    }

    pub fn resume(&mut self) {
        self.resume_at(Instant::now());
    }

    pub fn resume_at(&mut self, now: Instant) {
        self.auto_paused = false;
        if self.state == STATE_PAUSED {
            self.state = STATE_PLAYING;
            if self.position_resumed_at.is_none() {
                self.position_resumed_at = Some(now);
            }
        }
    }

    pub fn current_position_s(&self) -> f64 {
        self.current_position_s_at(Instant::now())
    }

    pub fn current_position_s_at(&self, now: Instant) -> f64 {
        if self.state == STATE_IDLE || self.now_playing_source_url.is_empty() {
            return 0.0;
        }
        let running = self.position_resumed_at.map_or(0.0, |since| {
            now.saturating_duration_since(since).as_secs_f64() * self.position_speed
        });
        (self.position_offset_s + running).max(0.0)
    }

    pub fn finish(&mut self, id: &PlaybackId) -> bool {
        if !self
            .active
            .as_ref()
            .is_some_and(|active| Arc::ptr_eq(active, &id.0))
        {
            return false;
        }
        self.stop();
        true
    }

    pub fn stop(&mut self) {
        self.active = None;
        self.state = STATE_IDLE;
        self.auto_paused = false;
        self.now_playing_title.clear();
        self.now_playing_source_url.clear();
        self.now_playing_duration_s = 0.0;
        self.now_playing_source.clear();
        self.position_offset_s = 0.0;
        self.position_speed = 1.0;
        self.position_resumed_at = None;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn track() -> (String, String) {
        ("song".into(), "same-url".into())
    }

    #[test]
    fn completion_clears_track_and_keeps_audio_settings() {
        let mut status = SharedStatus::default();
        status.volume_percent = 70;
        status.fx_width = 0.5;
        let id = status.begin(track(), false);
        assert!(status.finish(&id));
        assert_eq!(status.state, STATE_IDLE);
        assert!(status.now_playing_title.is_empty());
        assert!(status.now_playing_source_url.is_empty());
        assert_eq!(status.volume_percent, 70);
        assert_eq!(status.fx_width, 0.5);
        assert!(!status.finish(&id));
    }

    #[test]
    fn replay_or_seek_cannot_be_cleared_by_previous_task() {
        let mut status = SharedStatus::default();
        let previous = status.begin(track(), false);
        let current = status.begin(track(), true);
        assert!(!status.finish(&previous));
        assert_eq!(status.state, STATE_PAUSED);
        assert_eq!(status.now_playing_source_url, "same-url");
        assert!(status.finish(&current));
    }

    #[test]
    fn explicit_stop_invalidates_completion() {
        let mut status = SharedStatus::idle();
        let id = status.begin(track(), false);
        status.stop();
        assert!(!status.finish(&id));
        assert_eq!(status.state, STATE_IDLE);
        assert!(status.now_playing_source_url.is_empty());
    }

    #[test]
    fn completion_and_stop_clear_auto_paused() {
        let mut status = SharedStatus::idle();
        let id = status.begin_with_auto_paused(track(), true, true);
        assert_eq!(status.state, STATE_PAUSED);
        assert!(status.auto_paused);
        assert!(status.finish(&id));
        assert_eq!(status.state, STATE_IDLE);
        assert!(!status.auto_paused);

        let _id2 = status.begin_with_auto_paused(track(), true, true);
        assert!(status.auto_paused);
        status.stop();
        assert_eq!(status.state, STATE_IDLE);
        assert!(!status.auto_paused);

        // auto_paused cannot be true while actively playing.
        let _id3 = status.begin_with_auto_paused(track(), false, true);
        assert_eq!(status.state, STATE_PLAYING);
        assert!(!status.auto_paused);
    }

    #[test]
    fn completion_and_stop_keep_fx_preset_and_reset_position() {
        let mut status = SharedStatus::idle();
        assert_eq!(status.fx_preset, "none");
        status.fx_preset = "nightcore".to_string();

        let t0 = Instant::now();
        let id = status.begin_playback_at_instant(
            track(),
            10.0,
            240.0,
            "netease".into(),
            1.25,
            false,
            false,
            t0,
        );
        // After 8s of wall clock at 1.25x speed => 10.0 + 10.0 = 20.0s.
        let t1 = t0 + std::time::Duration::from_secs(8);
        assert!((status.current_position_s_at(t1) - 20.0).abs() < 1e-6);

        // Pausing freezes position so subsequent elapsed time does not advance it.
        status.manual_pause_at(t1);
        assert_eq!(status.state, STATE_PAUSED);
        let t2 = t1 + std::time::Duration::from_secs(30);
        assert!((status.current_position_s_at(t2) - 20.0).abs() < 1e-6);

        // Resuming advances again at the active speed factor.
        status.resume_at(t2);
        assert_eq!(status.state, STATE_PLAYING);
        let t3 = t2 + std::time::Duration::from_secs(4);
        assert!((status.current_position_s_at(t3) - 25.0).abs() < 1e-6);

        assert!(status.finish(&id));
        assert_eq!(status.state, STATE_IDLE);
        assert_eq!(status.fx_preset, "nightcore");
        assert_eq!(status.now_playing_duration_s, 0.0);
        assert!(status.now_playing_source.is_empty());
        assert_eq!(status.current_position_s_at(t3), 0.0);
    }
}
