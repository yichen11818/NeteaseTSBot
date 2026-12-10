use super::*;
use crate::{apply_channel_occupancy, voicev1, SharedStatus};
use std::sync::Arc;
use tokio::sync::{broadcast, mpsc, Mutex};

fn service() -> VoiceServiceImpl {
    VoiceServiceImpl {
        status: Arc::new(Mutex::new(SharedStatus::idle())),
        playback: Arc::new(Mutex::new(None)),
        ducking: Arc::new(std::sync::Mutex::new(
            voice_service::ducking::VoiceDuckingState::new(Default::default()),
        )),
        ts3_audio_tx: mpsc::channel(1).0,
        ts3_notice_tx: mpsc::channel(1).0,
        ts3_cmd_tx: mpsc::channel(1).0,
        events_tx: broadcast::channel(8).0,
        persist_tx: mpsc::channel(1).0,
    }
}

fn request() -> PlaybackRequest {
    PlaybackRequest {
        title: "song".into(),
        source_url: "same-url".into(),
        notice: String::new(),
        start_time_s: 0.0,
        paused: false,
        auto_paused: false,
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
