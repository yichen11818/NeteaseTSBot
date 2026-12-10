use super::{emit_playback, playback_loop, PlaybackControl, VoiceServiceImpl};
use std::time::Duration;
use tokio::sync::watch;
use tokio_util::sync::CancellationToken;
use tonic::Status;
use tracing::error;
use voice_service::audio_fx::{normalize_fx_preset, preset_restart_position_s, preset_speed_factor};
use voice_service::playback_status::{PlaybackId, STATE_IDLE, STATE_PAUSED};

const STOP_TIMEOUT: Duration = Duration::from_secs(2);

pub(super) struct PlaybackRequest {
    pub title: String,
    pub source_url: String,
    pub notice: String,
    pub duration_s: f64,
    pub source: String,
    pub start_time_s: f64,
    pub paused: bool,
    pub auto_paused: bool,
    pub emit_start: bool,
}

impl VoiceServiceImpl {
    pub(super) async fn start_playback_internal(
        &self,
        request: PlaybackRequest,
    ) -> Result<(), Status> {
        // Serialize replacement through handle registration, including concurrent Play RPCs.
        let mut playback = self.playback.lock().await;
        self.start_playback_with_lock(&mut playback, request).await
    }

    pub(super) async fn seek_internal(&self, target_time_s: f64) -> Result<bool, Status> {
        let mut playback = self.playback.lock().await;
        self.restart_active_playback_with_lock(&mut playback, Some(target_time_s), true)
            .await
    }

    pub(super) async fn restart_active_playback_with_lock(
        &self,
        playback: &mut Option<PlaybackControl>,
        explicit_time_s: Option<f64>,
        emit_start: bool,
    ) -> Result<bool, Status> {
        let Some(control) = playback.as_ref() else {
            return Ok(false);
        };
        let paused_from_watch = *control.paused_tx.borrow();
        let (title, source_url, duration_s, source, start_time_s, paused, auto_paused) = {
            let st = self.status.lock().await;
            if st.now_playing_source_url.is_empty() || st.state == STATE_IDLE {
                return Ok(false);
            }
            let paused = st.state == STATE_PAUSED || paused_from_watch;
            let auto_paused = paused && st.auto_paused;
            let start_time_s = match explicit_time_s {
                Some(t) => {
                    if t.is_finite() {
                        t.max(0.0)
                    } else {
                        0.0
                    }
                }
                None => preset_restart_position_s(
                    &st.now_playing_source_url,
                    &st.now_playing_source,
                    st.current_position_s(),
                    st.now_playing_duration_s,
                ),
            };
            (
                st.now_playing_title.clone(),
                st.now_playing_source_url.clone(),
                st.now_playing_duration_s,
                st.now_playing_source.clone(),
                start_time_s,
                paused,
                auto_paused,
            )
        };
        self.start_playback_with_lock(
            playback,
            PlaybackRequest {
                title,
                source_url,
                notice: String::new(),
                duration_s,
                source,
                start_time_s,
                paused,
                auto_paused,
                emit_start,
            },
        )
        .await?;
        Ok(true)
    }

    async fn start_playback_with_lock(
        &self,
        playback: &mut Option<PlaybackControl>,
        request: PlaybackRequest,
    ) -> Result<(), Status> {
        // Claim the new active PlaybackId BEFORE cancelling the previous task so an
        // intentional replacement/restart can never race with an in-flight completion
        // and emit spurious TYPE_FINISHED / TYPE_ERROR events or clear active state.
        let (id, fx_preset) = {
            let mut st = self.status.lock().await;
            let fx_preset = normalize_fx_preset(&st.fx_preset).to_string();
            let speed = preset_speed_factor(&fx_preset);
            let id = st.begin_playback_at(
                (request.title.clone(), request.source_url.clone()),
                request.start_time_s,
                request.duration_s,
                request.source.clone(),
                speed,
                request.paused,
                request.auto_paused,
            );
            (id, fx_preset)
        };

        cancel_playback(playback.take()).await;
        self.status
            .lock()
            .await
            .reset_playback_clock_if_playing(&id);

        if !request.notice.is_empty() {
            let _ = self.ts3_notice_tx.try_send((2, request.notice.clone()));
        }
        if request.emit_start {
            emit_playback(
                &self.events_tx,
                1,
                request.title.clone(),
                request.source_url.clone(),
                "",
            );
        }
        let (paused_tx, paused_rx) = watch::channel(request.paused);
        let cancel = CancellationToken::new();
        let task_cancel = cancel.clone();
        let service = self.clone();
        let loudnorm_enabled = self.loudnorm_enabled;
        let handle = tokio::spawn(async move {
            let result = playback_loop(
                request.source_url.clone(),
                request.start_time_s,
                fx_preset,
                loudnorm_enabled,
                service.ts3_audio_tx.clone(),
                paused_rx,
                task_cancel.clone(),
                service.status.clone(),
                service.ducking.clone(),
            )
            .await;
            if !task_cancel.is_cancelled() {
                service.complete_playback(id, request, result).await;
            }
        });
        *playback = Some(PlaybackControl {
            cancel,
            paused_tx,
            handle,
        });
        Ok(())
    }

    pub(super) async fn pause_internal(&self) {
        let playback = self.playback.lock().await;
        let mut st = self.status.lock().await;
        st.manual_pause();
        if let Some(pb) = playback.as_ref() {
            let _ = pb.paused_tx.send(true);
        }
    }

    pub(super) async fn resume_internal(&self) {
        let playback = self.playback.lock().await;
        let mut st = self.status.lock().await;
        st.resume();
        if let Some(pb) = playback.as_ref() {
            let _ = pb.paused_tx.send(false);
        }
    }

    async fn complete_playback(
        &self,
        id: PlaybackId,
        request: PlaybackRequest,
        result: anyhow::Result<()>,
    ) {
        let mut status = self.status.lock().await;
        if !status.finish(&id) {
            return;
        }
        // Publish after cleanup while still holding the status lock, before another start.
        match result {
            Ok(()) => emit_playback(&self.events_tx, 2, request.title, request.source_url, ""),
            Err(error) => {
                error!(%error, "playback loop failed");
                emit_playback(
                    &self.events_tx,
                    3,
                    request.title,
                    request.source_url,
                    error.to_string(),
                );
            }
        }
    }

    pub(super) async fn stop_internal(&self) {
        let mut playback = self.playback.lock().await;
        self.status.lock().await.stop();
        cancel_playback(playback.take()).await;
    }
}

async fn cancel_playback(control: Option<PlaybackControl>) {
    let Some(control) = control else { return };
    control.cancel.cancel();
    let abort_handle = control.handle.abort_handle();
    if tokio::time::timeout(STOP_TIMEOUT, control.handle)
        .await
        .is_err()
    {
        abort_handle.abort();
    }
}

#[cfg(test)]
mod tests;
