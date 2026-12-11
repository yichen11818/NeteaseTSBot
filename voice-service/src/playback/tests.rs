use super::*;
use crate::{apply_channel_occupancy, voicev1, SharedStatus};
use std::sync::Arc;
use tokio::sync::{broadcast, mpsc, Mutex};
use tonic::Request;
use voice_service::playback_status::STATE_PLAYING;
use voicev1::voice_service_server::VoiceService;

fn service() -> VoiceServiceImpl {
    VoiceServiceImpl {
        status: Arc::new(Mutex::new(SharedStatus::idle())),
        playback: Arc::new(Mutex::new(None)),
        ducking: Arc::new(std::sync::Mutex::new(
            voice_service::ducking::VoiceDuckingState::new(Default::default()),
        )),
        loudnorm_enabled: false,
        ts3_audio_tx: mpsc::channel(1).0,
        ts3_notice_tx: mpsc::channel(1).0,
        ts3_cmd_tx: mpsc::channel(1).0,
        ts3_avatar_tx: watch::channel(crate::AvatarUpdate::Initial).0,
        events_tx: broadcast::channel(16).0,
        persist_tx: mpsc::channel(4).0,
    }
}

fn request() -> PlaybackRequest {
    PlaybackRequest {
        title: "song".into(),
        source_url: "same-url".into(),
        notice: String::new(),
        duration_s: 0.0,
        source: String::new(),
        start_time_s: 0.0,
        paused: false,
        auto_paused: false,
        emit_start: true,
    }
}

async fn install_dummy_playback(
    service: &VoiceServiceImpl,
    paused: bool,
    auto_paused: bool,
) -> (PlaybackId, watch::Receiver<bool>) {
    let id = service.status.lock().await.begin_with_auto_paused(
        ("song".into(), "same-url".into()),
        paused,
        auto_paused,
    );
    let (paused_tx, paused_rx) = watch::channel(paused);
    let cancel = CancellationToken::new();
    let task_cancel = cancel.clone();
    let handle = tokio::spawn(async move {
        task_cancel.cancelled().await;
    });
    *service.playback.lock().await = Some(PlaybackControl {
        cancel,
        paused_tx,
        handle,
    });
    (id, paused_rx)
}

#[tokio::test]
async fn idle_is_observable_when_finished_or_error_event_arrives() {
    for result in [Ok(()), Err(anyhow::anyhow!("decoder failed"))] {
        let service = service();
        let mut events = service.events_tx.subscribe();
        let request = request();
        let id = service
            .status
            .lock()
            .await
            .begin((request.title.clone(), request.source_url.clone()), false);
        let expected_event = if result.is_ok() { 2 } else { 3 };
        service.complete_playback(id, request, result).await;
        let event = events.try_recv().unwrap();
        let Some(voicev1::event::Payload::Playback(event)) = event.payload else {
            panic!("expected playback event");
        };
        assert_eq!(event.r#type, expected_event);
        let status = service.status.lock().await;
        assert_eq!(status.state, 1);
        assert!(status.now_playing_source_url.is_empty());
        assert_eq!(event.source_url, "same-url");
    }
}

#[tokio::test]
async fn stale_task_cannot_clear_replay_or_publish_completion() {
    let service = service();
    let mut events = service.events_tx.subscribe();
    let previous = service
        .status
        .lock()
        .await
        .begin(("song".into(), "same-url".into()), false);
    service
        .status
        .lock()
        .await
        .begin(("song".into(), "same-url".into()), false);
    service.complete_playback(previous, request(), Ok(())).await;
    assert!(events.try_recv().is_err());
    assert_eq!(service.status.lock().await.state, 2);
    service.stop_internal().await;
    assert_eq!(service.status.lock().await.state, 1);
}

#[tokio::test]
async fn apply_channel_occupancy_auto_pauses_and_resumes_atomically() {
    let service = service();
    let (_id, paused_rx) = install_dummy_playback(&service, false, false).await;

    apply_channel_occupancy(
        0,
        &service.status,
        &service.playback,
        true,
        &service.events_tx,
    )
    .await;
    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert!(st.auto_paused);
    }
    assert!(*paused_rx.borrow());

    apply_channel_occupancy(
        1,
        &service.status,
        &service.playback,
        true,
        &service.events_tx,
    )
    .await;
    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PLAYING);
        assert!(!st.auto_paused);
    }
    assert!(!*paused_rx.borrow());

    service.stop_internal().await;
}

#[tokio::test]
async fn manual_pause_clears_auto_paused_so_listener_join_does_not_resume() {
    let service = service();
    let (_id, paused_rx) = install_dummy_playback(&service, true, true).await;

    service.pause_internal().await;
    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert!(!st.auto_paused);
    }
    assert!(*paused_rx.borrow());

    apply_channel_occupancy(
        2,
        &service.status,
        &service.playback,
        true,
        &service.events_tx,
    )
    .await;
    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert!(!st.auto_paused);
    }
    assert!(*paused_rx.borrow());

    service.resume_internal().await;
    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PLAYING);
        assert!(!st.auto_paused);
    }
    assert!(!*paused_rx.borrow());

    service.stop_internal().await;
}

#[tokio::test]
async fn complete_playback_clears_auto_paused() {
    let service = service();
    let id = service.status.lock().await.begin_with_auto_paused(
        ("song".into(), "same-url".into()),
        true,
        true,
    );
    service.complete_playback(id, request(), Ok(())).await;
    let st = service.status.lock().await;
    assert_eq!(st.state, STATE_IDLE);
    assert!(!st.auto_paused);
}

#[tokio::test]
async fn seek_returns_false_when_idle_and_preserves_auto_paused_when_active() {
    let service = service();
    assert!(!service.seek_internal(12.0).await.unwrap());

    let (_id, _paused_rx) = install_dummy_playback(&service, true, true).await;
    assert!(service.seek_internal(15.0).await.unwrap());
    {
        let pb = service.playback.lock().await;
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert!(st.auto_paused);
        assert!(*pb.as_ref().unwrap().paused_tx.borrow());
    }

    service.stop_internal().await;
    assert!(!service.seek_internal(5.0).await.unwrap());
    let st = service.status.lock().await;
    assert_eq!(st.state, STATE_IDLE);
    assert!(!st.auto_paused);
}

#[tokio::test]
async fn live_preset_switch_restarts_preserving_paused_position_without_playback_events() {
    let service = service();
    let mut events = service.events_tx.subscribe();

    // Install a dummy paused playback at 25.5s (with auto_paused = true).
    let old_cancel = {
        let mut st = service.status.lock().await;
        let _id = st.begin_playback_at(
            ("song".into(), "same-url".into()),
            25.5,
            180.0,
            "netease".into(),
            1.0,
            true,
            true,
        );
        drop(st);

        let (paused_tx, _paused_rx) = watch::channel(true);
        let cancel = CancellationToken::new();
        let task_cancel = cancel.clone();
        let handle = tokio::spawn(async move {
            task_cancel.cancelled().await;
        });
        *service.playback.lock().await = Some(PlaybackControl {
            cancel: cancel.clone(),
            paused_tx,
            handle,
        });
        cancel
    };

    // Re-sending the same preset ("none") must NOT restart playback.
    service
        .set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
            pan: None,
            width: None,
            swap_lr: None,
            bass_db: None,
            reverb_mix: None,
            preset: Some("NONE".to_string()),
        }))
        .await
        .unwrap();
    assert!(!old_cancel.is_cancelled());

    // Switching to "nightcore" cancels the previous task, preserves paused + auto_paused + position,
    // and emits NO PlaybackEvent (no TYPE_STARTED / TYPE_FINISHED / TYPE_ERROR).
    service
        .set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
            pan: None,
            width: None,
            swap_lr: None,
            bass_db: None,
            reverb_mix: None,
            preset: Some("nightcore".to_string()),
        }))
        .await
        .unwrap();
    assert!(old_cancel.is_cancelled());

    {
        let pb = service.playback.lock().await;
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert!(st.auto_paused);
        assert_eq!(st.fx_preset, "nightcore");
        assert_eq!(st.now_playing_title, "song");
        assert_eq!(st.now_playing_source_url, "same-url");
        assert!((st.current_position_s() - 25.5).abs() < 1e-6);
        assert!(*pb.as_ref().unwrap().paused_tx.borrow());
    }

    // Drain any events and confirm zero PlaybackEvents were emitted.
    while let Ok(ev) = events.try_recv() {
        assert!(
            !matches!(ev.payload, Some(voicev1::event::Payload::Playback(_))),
            "live preset switch must not emit PlaybackEvent: {ev:?}"
        );
    }

    service.stop_internal().await;
}

#[tokio::test]
async fn live_preset_switch_restarts_non_seekable_stream_from_zero() {
    let service = service();

    {
        let mut st = service.status.lock().await;
        let _id = st.begin_playback_at(
            ("Live Radio".into(), "https://radio.example.com/live.m3u8".into()),
            48.0,
            0.0,
            "radio".into(),
            1.0,
            true,
            false,
        );
        drop(st);

        let (paused_tx, _paused_rx) = watch::channel(true);
        let cancel = CancellationToken::new();
        let task_cancel = cancel.clone();
        let handle = tokio::spawn(async move {
            task_cancel.cancelled().await;
        });
        *service.playback.lock().await = Some(PlaybackControl {
            cancel,
            paused_tx,
            handle,
        });
    }

    service
        .set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
            pan: None,
            width: None,
            swap_lr: None,
            bass_db: None,
            reverb_mix: None,
            preset: Some("8d".to_string()),
        }))
        .await
        .unwrap();

    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert_eq!(st.fx_preset, "8d");
        assert_eq!(st.current_position_s(), 0.0);
    }

    service.stop_internal().await;
}

#[tokio::test]
async fn superseded_task_cannot_emit_finished_or_error_during_live_preset_switch() {
    let service = service();
    let mut events = service.events_tx.subscribe();

    // Simulate an in-flight task that attempts to run complete_playback right as
    // it observes cancellation (modeling the worst-case EOF/error race).
    let old_id = service.status.lock().await.begin_playback_at(
        ("song".into(), "same-url".into()),
        12.0,
        180.0,
        "netease".into(),
        1.0,
        true,
        false,
    );
    let (paused_tx, _paused_rx) = watch::channel(true);
    let cancel = CancellationToken::new();
    let task_cancel = cancel.clone();
    let svc_for_old = service.clone();
    let handle = tokio::spawn(async move {
        task_cancel.cancelled().await;
        svc_for_old
            .complete_playback(old_id, request(), Err(anyhow::anyhow!("late ffmpeg error")))
            .await;
    });
    *service.playback.lock().await = Some(PlaybackControl {
        cancel,
        paused_tx,
        handle,
    });

    service
        .set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
            pan: None,
            width: None,
            swap_lr: None,
            bass_db: None,
            reverb_mix: None,
            preset: Some("bass_boost".to_string()),
        }))
        .await
        .unwrap();

    // Active playback state must remain intact and zero PlaybackEvents may be emitted.
    {
        let st = service.status.lock().await;
        assert_eq!(st.state, STATE_PAUSED);
        assert_eq!(st.fx_preset, "bass_boost");
        assert_eq!(st.now_playing_source_url, "same-url");
    }
    while let Ok(ev) = events.try_recv() {
        assert!(
            !matches!(ev.payload, Some(voicev1::event::Payload::Playback(_))),
            "superseded task must never emit PlaybackEvent during preset switch: {ev:?}"
        );
    }

    service.stop_internal().await;
}
