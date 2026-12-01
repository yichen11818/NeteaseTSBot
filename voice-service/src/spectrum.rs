//! Real-time spectrum analysis for the web visualiser.
//!
//! FFT runs on the server because the browser never receives audio: playback
//! happens in this process. Emitting 16 normalised bands at 10 Hz costs about
//! 1 % of one core and roughly 1 KB/s per connected page.

use std::sync::Arc;

use rustfft::{num_complex::Complex, FftPlanner};

pub const FFT_SIZE: usize = 1024;
pub const DEFAULT_BANDS: usize = 16;
pub const MIN_BANDS: usize = 8;
pub const MAX_BANDS: usize = 64;

/// How often a frame is produced: every 100 ms (10 Hz).
const FRAMES_PER_SECOND: usize = 10;

pub struct SpectrumAnalyzer {
    planner: Arc<dyn rustfft::Fft<f32>>,
    window: Vec<f32>,
    buffer: Vec<f32>,
    filled: usize,
    bands: usize,
    band_edges: Vec<(usize, usize)>,
    smoothed: Vec<f32>,
    samples_per_frame: usize,
    since_frame: usize,
}

impl SpectrumAnalyzer {
    pub fn new(bands: usize, sample_rate: f32) -> Self {
        let bands = bands.clamp(MIN_BANDS, MAX_BANDS);
        let mut planner = FftPlanner::<f32>::new();
        let window: Vec<f32> = (0..FFT_SIZE)
            .map(|i| {
                let x = std::f32::consts::PI * i as f32 / (FFT_SIZE as f32 - 1.0);
                // Hann window keeps leakage low enough for a bar display.
                x.sin().powi(2)
            })
            .collect();

        let mut analyzer = Self {
            planner: planner.plan_fft_forward(FFT_SIZE),
            window,
            buffer: vec![0.0; FFT_SIZE],
            filled: 0,
            bands,
            band_edges: Vec::new(),
            smoothed: vec![0.0; bands],
            samples_per_frame: (sample_rate as usize / FRAMES_PER_SECOND).max(FFT_SIZE),
            since_frame: 0,
        };
        let edges = analyzer.build_edges(sample_rate);
        analyzer.band_edges = edges;
        analyzer
    }

    /// Logarithmic band edges between 40 Hz and 16 kHz, low frequency first.
    fn build_edges(&self, sample_rate: f32) -> Vec<(usize, usize)> {
        let bin_hz = sample_rate / FFT_SIZE as f32;
        let low = 40.0_f32;
        let high = (sample_rate / 2.0).min(16_000.0);
        let mut edges = Vec::with_capacity(self.bands);
        for band in 0..self.bands {
            let t0 = band as f32 / self.bands as f32;
            let t1 = (band + 1) as f32 / self.bands as f32;
            let f0 = low * (high / low).powf(t0);
            let f1 = low * (high / low).powf(t1);
            let start = ((f0 / bin_hz).floor() as usize).clamp(1, FFT_SIZE / 2 - 1);
            let end = ((f1 / bin_hz).ceil() as usize).clamp(start + 1, FFT_SIZE / 2);
            edges.push((start, end));
        }
        edges
    }

    /// Feed mono samples; returns a frame once enough audio has accumulated.
    pub fn push(&mut self, samples: &[f32]) -> Option<Vec<f32>> {
        for &sample in samples {
            if self.filled < FFT_SIZE {
                self.buffer[self.filled] = sample;
                self.filled += 1;
            } else {
                self.buffer.copy_within(1.., 0);
                self.buffer[FFT_SIZE - 1] = sample;
            }
            self.since_frame += 1;
            if self.since_frame >= self.samples_per_frame && self.filled == FFT_SIZE {
                self.since_frame = 0;
                return Some(self.analyze());
            }
        }
        None
    }

    fn analyze(&mut self) -> Vec<f32> {
        let mut spectrum: Vec<Complex<f32>> = self
            .buffer
            .iter()
            .zip(self.window.iter())
            .map(|(sample, window)| Complex::new(sample * window, 0.0))
            .collect();
        self.planner.process(&mut spectrum);

        for (band, (start, end)) in self.band_edges.iter().enumerate() {
            let mut peak = 0.0_f32;
            for bin in spectrum.iter().take(*end).skip(*start) {
                let magnitude = bin.norm();
                if magnitude > peak {
                    peak = magnitude;
                }
            }
            // Map to 0..1 the way a bar display expects: log scale, with a
            // floor so silence settles at zero instead of flickering.
            let db = 20.0 * (peak / FFT_SIZE as f32).max(1e-6).log10();
            let normalised = ((db + 70.0) / 70.0).clamp(0.0, 1.0);
            let previous = self.smoothed[band];
            let attacked = if normalised > previous {
                previous + (normalised - previous) * 0.55
            } else {
                previous + (normalised - previous) * 0.18
            };
            self.smoothed[band] = attacked;
        }
        self.smoothed.clone()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn silence_stays_flat() {
        let mut analyzer = SpectrumAnalyzer::new(DEFAULT_BANDS, 48_000.0);
        let silence = vec![0.0_f32; analyzer.samples_per_frame * 2];
        let frame = analyzer.push(&silence).expect("frame emitted");
        assert_eq!(frame.len(), DEFAULT_BANDS);
        assert!(frame.iter().all(|value| *value < 0.05), "{frame:?}");
    }

    #[test]
    fn tone_activates_a_band() {
        let mut analyzer = SpectrumAnalyzer::new(DEFAULT_BANDS, 48_000.0);
        let frame_size = analyzer.samples_per_frame;
        let tone: Vec<f32> = (0..frame_size * 4)
            .map(|i| (2.0 * std::f32::consts::PI * 1_000.0 * i as f32 / 48_000.0).sin() * 0.8)
            .collect();
        // The attack smoothing starts from zero, so take a later frame.
        let mut frame = Vec::new();
        for chunk in tone.chunks(frame_size) {
            if let Some(next) = analyzer.push(chunk) {
                frame = next;
            }
        }
        assert!(!frame.is_empty(), "no frame emitted");
        let peak = frame.iter().copied().fold(0.0_f32, f32::max);
        assert!(peak > 0.5, "expected a loud band, got {frame:?}");
    }

    #[test]
    fn band_count_is_clamped() {
        assert_eq!(SpectrumAnalyzer::new(1, 48_000.0).smoothed.len(), MIN_BANDS);
        assert_eq!(SpectrumAnalyzer::new(999, 48_000.0).smoothed.len(), MAX_BANDS);
    }
}
