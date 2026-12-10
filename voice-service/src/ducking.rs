use std::collections::{HashMap, HashSet};
use std::time::{Duration, Instant};

/// Minimum hold duration (one 20ms Opus audio frame) so `hold_ms == 0` still ducks
/// the active frame even when playback ticks slightly after voice packet arrival.
const MIN_HOLD_MS: u64 = 20;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VoiceSource {
    Channel,
    Whisper,
}

#[derive(Debug, Clone, Copy)]
struct ActiveSpeaker {
    deadline: Instant,
    source: VoiceSource,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct VoiceDuckingConfig {
    pub enabled: bool,
    pub volume_percent: u8,
    pub attack_ms: u64,
    pub hold_ms: u64,
    pub release_ms: u64,
}

impl Default for VoiceDuckingConfig {
    fn default() -> Self {
        Self {
            enabled: false,
            volume_percent: 30,
            attack_ms: 50,
            hold_ms: 700,
            release_ms: 500,
        }
    }
}

impl VoiceDuckingConfig {
    pub fn normalized(self) -> Self {
        Self {
            enabled: self.enabled,
            volume_percent: self.volume_percent.min(100),
            attack_ms: self.attack_ms.min(5_000),
            hold_ms: self.hold_ms.min(10_000),
            release_ms: self.release_ms.min(5_000),
        }
    }

    pub fn ducked_gain(self) -> f32 {
        (self.volume_percent.min(100) as f32) / 100.0
    }
}

#[derive(Debug)]
pub struct VoiceDuckingState {
    config: VoiceDuckingConfig,
    active_speakers: HashMap<u16, ActiveSpeaker>,
    current_gain: f32,
}

impl VoiceDuckingState {
    pub fn new(config: VoiceDuckingConfig) -> Self {
        Self {
            config: config.normalized(),
            active_speakers: HashMap::new(),
            current_gain: 1.0,
        }
    }

    pub fn config(&self) -> VoiceDuckingConfig {
        self.config
    }

    pub fn handle_voice_activity(&mut self, client_id: u16, now: Instant) {
        self.handle_voice_activity_with_source(client_id, VoiceSource::Channel, now);
    }

    pub fn handle_whisper_activity(&mut self, client_id: u16, now: Instant) {
        self.handle_voice_activity_with_source(client_id, VoiceSource::Whisper, now);
    }

    pub fn handle_voice_activity_with_source(
        &mut self,
        client_id: u16,
        source: VoiceSource,
        now: Instant,
    ) {
        if !self.config.enabled || client_id == 0 {
            return;
        }
        let hold = Duration::from_millis(self.config.hold_ms.max(MIN_HOLD_MS));
        let deadline = now + hold;
        self.active_speakers
            .insert(client_id, ActiveSpeaker { deadline, source });
    }

    pub fn remove_speaker(&mut self, client_id: u16) {
        self.active_speakers.remove(&client_id);
    }

    pub fn remove_channel_speaker(&mut self, client_id: u16) {
        if matches!(
            self.active_speakers.get(&client_id),
            Some(ActiveSpeaker {
                source: VoiceSource::Channel,
                ..
            })
        ) {
            self.active_speakers.remove(&client_id);
        }
    }

    pub fn retain_speakers(&mut self, valid_channel_speakers: &HashSet<u16>) {
        self.active_speakers.retain(|id, speaker| {
            speaker.source == VoiceSource::Whisper || valid_channel_speakers.contains(id)
        });
    }

    pub fn reset(&mut self) {
        self.active_speakers.clear();
        self.current_gain = 1.0;
    }

    pub fn active_speaker_count(&mut self, now: Instant) -> usize {
        self.sweep_expired(now);
        self.active_speakers.len()
    }

    pub fn current_gain(&self) -> f32 {
        self.current_gain
    }

    pub fn target_gain(&mut self, now: Instant) -> f32 {
        if !self.config.enabled {
            self.active_speakers.clear();
            return 1.0;
        }
        self.sweep_expired(now);
        if self.active_speakers.is_empty() {
            1.0
        } else {
            self.config.ducked_gain()
        }
    }

    /// Apply smooth sample-accurate Attack/Release gain ramp to an interleaved stereo buffer.
    pub fn apply_to_stereo_frame(&mut self, float_buf: &mut [f32], sample_rate_hz: f32, now: Instant) {
        let target = self.target_gain(now);
        if (self.current_gain - target).abs() < 1e-5 && (target - 1.0).abs() < 1e-5 {
            self.current_gain = 1.0;
            return;
        }

        let sample_frames = float_buf.len() / 2;
        if sample_frames == 0 {
            return;
        }

        let ducked = self.config.ducked_gain();
        let span = (1.0 - ducked).abs().max(0.01);
        let going_down = target < self.current_gain;
        let ramp_ms = if going_down {
            self.config.attack_ms
        } else {
            self.config.release_ms
        };

        if ramp_ms == 0 || sample_rate_hz <= 0.0 {
            self.current_gain = target;
            for sample in float_buf.iter_mut() {
                *sample *= target;
            }
            return;
        }

        let ramp_samples = ((ramp_ms as f32) * sample_rate_hz / 1000.0).max(1.0);
        let step = span / ramp_samples;

        let mut gain = self.current_gain;
        for i in 0..sample_frames {
            if going_down {
                gain = (gain - step).max(target);
            } else {
                gain = (gain + step).min(target);
            }
            let idx = i * 2;
            float_buf[idx] *= gain;
            float_buf[idx + 1] *= gain;
        }
        self.current_gain = gain;
    }

    fn sweep_expired(&mut self, now: Instant) {
        self.active_speakers
            .retain(|_, speaker| speaker.deadline > now);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn disabled_ducking_leaves_audio_unchanged() {
        let mut state = VoiceDuckingState::new(VoiceDuckingConfig {
            enabled: false,
            volume_percent: 25,
            ..Default::default()
        });
        let now = Instant::now();
        state.handle_voice_activity(7, now);
        let mut frame = vec![0.5f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame, 48_000.0, now);
        assert!((state.current_gain() - 1.0).abs() < 1e-5);
        assert!((frame[0] - 0.5).abs() < 1e-5);
    }

    #[test]
    fn voice_activity_ducks_smoothly_holds_and_releases() {
        let mut state = VoiceDuckingState::new(VoiceDuckingConfig {
            enabled: true,
            volume_percent: 30,
            attack_ms: 40,
            hold_ms: 500,
            release_ms: 100,
        });
        let t0 = Instant::now();
        state.handle_voice_activity(12, t0);

        // Two 20ms frames reach the 40ms attack target (0.30).
        let mut frame = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame, 48_000.0, t0);
        assert!(state.current_gain() < 1.0 && state.current_gain() > 0.30);

        let mut frame2 = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame2, 48_000.0, t0 + Duration::from_millis(20));
        assert!((state.current_gain() - 0.30).abs() < 1e-4);

        // During hold window, gain remains ducked.
        let mut frame3 = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame3, 48_000.0, t0 + Duration::from_millis(400));
        assert!((state.current_gain() - 0.30).abs() < 1e-4);

        // After hold expires, gain ramps back to 1.0 over release_ms (100ms = 5 frames).
        let mut t = t0 + Duration::from_millis(520);
        for _ in 0..5 {
            let mut f = vec![1.0f32; 960 * 2];
            state.apply_to_stereo_frame(&mut f, 48_000.0, t);
            t += Duration::from_millis(20);
        }
        assert!((state.current_gain() - 1.0).abs() < 1e-4);
    }

    #[test]
    fn removing_last_speaker_starts_release_immediately() {
        let mut state = VoiceDuckingState::new(VoiceDuckingConfig {
            enabled: true,
            volume_percent: 20,
            attack_ms: 0,
            hold_ms: 2000,
            release_ms: 0,
        });
        let t0 = Instant::now();
        state.handle_voice_activity(5, t0);
        let mut f = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut f, 48_000.0, t0);
        assert!((state.current_gain() - 0.20).abs() < 1e-5);

        state.remove_speaker(5);
        let mut f2 = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut f2, 48_000.0, t0 + Duration::from_millis(20));
        assert!((state.current_gain() - 1.0).abs() < 1e-5);
    }

    #[test]
    fn multiple_speakers_keep_ducking_until_all_finish() {
        let mut state = VoiceDuckingState::new(VoiceDuckingConfig {
            enabled: true,
            volume_percent: 40,
            attack_ms: 0,
            hold_ms: 200,
            release_ms: 0,
        });
        let t0 = Instant::now();
        state.handle_voice_activity(1, t0);
        state.handle_voice_activity(2, t0 + Duration::from_millis(150));

        assert!((state.target_gain(t0 + Duration::from_millis(250)) - 0.40).abs() < 1e-5);
        assert_eq!(state.active_speaker_count(t0 + Duration::from_millis(250)), 1);
        assert!((state.target_gain(t0 + Duration::from_millis(400)) - 1.0).abs() < 1e-5);
    }

    #[test]
    fn zero_hold_ducks_current_frame_and_releases_after_one_frame() {
        let mut state = VoiceDuckingState::new(VoiceDuckingConfig {
            enabled: true,
            volume_percent: 25,
            attack_ms: 0,
            hold_ms: 0,
            release_ms: 0,
        });
        let t0 = Instant::now();
        state.handle_voice_activity(9, t0);

        let mut frame0 = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame0, 48_000.0, t0);
        assert!((state.current_gain() - 0.25).abs() < 1e-5);
        assert!((frame0[0] - 0.25).abs() < 1e-5);

        // Still ducked within the 20ms frame window (async tick arrives after packet).
        let mut frame1 = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame1, 48_000.0, t0 + Duration::from_millis(10));
        assert!((state.current_gain() - 0.25).abs() < 1e-5);

        // Releases cleanly once the 20ms frame window has elapsed without new voice packets.
        let mut frame2 = vec![1.0f32; 960 * 2];
        state.apply_to_stereo_frame(&mut frame2, 48_000.0, t0 + Duration::from_millis(20));
        assert!((state.current_gain() - 1.0).abs() < 1e-5);
    }

    #[test]
    fn whisper_speakers_survive_channel_pruning_until_expired_or_removed() {
        let mut state = VoiceDuckingState::new(VoiceDuckingConfig {
            enabled: true,
            volume_percent: 30,
            attack_ms: 0,
            hold_ms: 500,
            release_ms: 0,
        });
        let t0 = Instant::now();
        state.handle_voice_activity(10, t0);
        state.handle_whisper_activity(20, t0);
        assert_eq!(state.active_speaker_count(t0), 2);

        // Pruning to an empty channel removes channel speaker 10, but keeps whisper speaker 20.
        state.retain_speakers(&HashSet::new());
        assert_eq!(state.active_speaker_count(t0 + Duration::from_millis(100)), 1);
        assert!((state.target_gain(t0 + Duration::from_millis(100)) - 0.30).abs() < 1e-5);

        // Channel departure does not evict a whisper speaker.
        state.remove_channel_speaker(20);
        assert_eq!(state.active_speaker_count(t0 + Duration::from_millis(200)), 1);

        // Explicit disconnect removal stops ducking immediately.
        state.remove_speaker(20);
        assert_eq!(state.active_speaker_count(t0 + Duration::from_millis(210)), 0);
        assert!((state.target_gain(t0 + Duration::from_millis(210)) - 1.0).abs() < 1e-5);
    }
}
