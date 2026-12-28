use std::collections::{HashMap, HashSet, VecDeque};
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::pin::Pin;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use anyhow::{anyhow, Result};
use audiopus::coder::Encoder;
use futures::{FutureExt, StreamExt};
use serde::{Deserialize, Serialize};
use tokio::io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader};
use tokio::net::TcpStream;
use tokio::sync::{broadcast, mpsc, watch, Mutex};
use tokio_stream::wrappers::{BroadcastStream, TcpListenerStream};
use tokio_util::sync::CancellationToken;
use tonic::{Request, Response, Status};
use tracing::{error, info, warn};

mod logger;
mod playback;
#[cfg(test)]
mod pcm_playback_tests;

use playback::PlaybackRequest;
use voice_service::audio_fx::{build_ffmpeg_args, default_fx_preset, normalize_fx_preset};
use voice_service::auto_pause::{
    count_other_normal_listeners, decide_occupancy_action, OccupancyAction, OccupancyDebouncer,
};
use voice_service::ducking::{VoiceDuckingConfig, VoiceDuckingState};
use voice_service::playback_status::SharedStatus;

use voice_service::pcm_buffer::{max_frames_from_config, PcmBuffer, PcmFrame};

use tsclientlib::{Connection, DisconnectOptions, Identity, OwnClientNotice, Reason, StreamItem, Version};
use tsproto_packets::packets::{AudioData, CodecType, Direction, Flags, OutAudio, OutCommand, OutPacket, PacketType};
use tsclientlib::{events, ClientId, Invoker, MessageTarget};
use tsclientlib::ChannelId;

pub mod tsbot {
    pub mod voice {
        pub mod v1 {
            tonic::include_proto!("tsbot.voice.v1");
        }
    }
}

use tsbot::voice::v1 as voicev1;
use voicev1::voice_service_server::{VoiceService, VoiceServiceServer};

static DIRECT_DESCRIPTION_UPDATE_WARNED: AtomicBool = AtomicBool::new(false);
static CONFIG_RESTART_REQUESTED: AtomicBool = AtomicBool::new(false);
static TEAMSPEAK_CONNECTED: AtomicBool = AtomicBool::new(false);
static LAST_CONNECTION_ERROR: std::sync::OnceLock<std::sync::Mutex<String>> =
    std::sync::OnceLock::new();
static LAST_BAN_DETAIL: std::sync::OnceLock<std::sync::Mutex<String>> =
    std::sync::OnceLock::new();

fn last_connection_error_lock() -> &'static std::sync::Mutex<String> {
    LAST_CONNECTION_ERROR.get_or_init(|| std::sync::Mutex::new(String::new()))
}

fn last_ban_detail_lock() -> &'static std::sync::Mutex<String> {
    LAST_BAN_DETAIL.get_or_init(|| std::sync::Mutex::new(String::new()))
}

fn collapse_ws(raw: &str) -> String {
    raw.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn format_connection_error(msg: &str) -> String {
    let cleaned = collapse_ws(msg);
    truncate_utf8_with_ellipsis(&cleaned, 300)
}

fn enrich_connection_error(msg: &str, ban_detail: &str) -> String {
    let cleaned = collapse_ws(msg);
    let ban_cleaned = collapse_ws(ban_detail);
    if !ban_cleaned.is_empty()
        && cleaned.to_ascii_lowercase().contains("connectfailedbanned")
        && !cleaned.contains("by=")
        && !cleaned.contains(&ban_cleaned)
    {
        return format_connection_error(&format!("{cleaned} ({ban_cleaned})"));
    }
    format_connection_error(&cleaned)
}

fn set_last_ban_detail(detail: impl AsRef<str>) {
    let cleaned = collapse_ws(detail.as_ref());
    let formatted = truncate_utf8_with_ellipsis(&cleaned, 200);
    if let Ok(mut guard) = last_ban_detail_lock().lock() {
        *guard = formatted;
    }
}

fn clear_last_ban_detail() {
    if let Ok(mut guard) = last_ban_detail_lock().lock() {
        guard.clear();
    }
}

fn get_last_ban_detail() -> String {
    last_ban_detail_lock()
        .lock()
        .map(|g| g.clone())
        .unwrap_or_default()
}

fn set_last_connection_error(msg: impl AsRef<str>) {
    let ban_detail = get_last_ban_detail();
    let formatted = enrich_connection_error(msg.as_ref(), &ban_detail);
    if let Ok(mut guard) = last_connection_error_lock().lock() {
        *guard = formatted;
    }
}

fn clear_last_connection_error() {
    if let Ok(mut guard) = last_connection_error_lock().lock() {
        guard.clear();
    }
    clear_last_ban_detail();
}

fn get_last_connection_error() -> String {
    last_connection_error_lock()
        .lock()
        .map(|g| g.clone())
        .unwrap_or_default()
}

fn format_ban_duration(secs: i64) -> String {
    if secs <= 0 {
        return "permanent".to_string();
    }
    let days = secs / 86_400;
    let rem_days = secs % 86_400;
    let hours = rem_days / 3_600;
    let rem_hours = rem_days % 3_600;
    let mins = rem_hours / 60;
    let rem_secs = rem_hours % 60;
    if days > 0 {
        if hours > 0 {
            format!("{days}d{hours}h")
        } else {
            format!("{days}d")
        }
    } else if hours > 0 {
        if mins > 0 {
            format!("{hours}h{mins}m")
        } else {
            format!("{hours}h")
        }
    } else if mins > 0 {
        if rem_secs > 0 {
            format!("{mins}m{rem_secs}s")
        } else {
            format!("{mins}m")
        }
    } else {
        format!("{secs}s")
    }
}

fn format_own_client_notice_detail(notice: &OwnClientNotice) -> String {
    let mut parts: Vec<String> = Vec::new();
    let invoker_name = notice
        .invoker_name
        .as_deref()
        .map(collapse_ws)
        .filter(|s| !s.is_empty());
    let invoker_uid = notice
        .invoker_uid
        .as_ref()
        .map(|uid| collapse_ws(&uid.as_ref().to_string()))
        .filter(|s| !s.is_empty());

    if let Some(name) = invoker_name {
        parts.push(format!("by={}", truncate_utf8_with_ellipsis(&name, 48)));
        if invoker_uid.is_none() {
            if let Some(id) = notice.invoker_id {
                parts.push(format!("invoker_id={}", id.0));
            }
        }
    } else if let Some(id) = notice.invoker_id {
        parts.push(format!("by=client#{}", id.0));
    }

    if let Some(uid) = invoker_uid {
        parts.push(format!("uid={}", truncate_utf8_with_ellipsis(&uid, 48)));
    }

    if let Some(secs) = notice.ban_time_secs {
        parts.push(format!("bantime={}", format_ban_duration(secs)));
    } else if notice.reason == Some(Reason::KickServerBan) {
        parts.push("bantime=permanent".to_string());
    }

    if !notice.left_server {
        match (notice.source_channel_id, notice.target_channel_id) {
            (Some(src), dst) if src.0 != dst.0 => {
                parts.push(format!("channel={}->{}", src.0, dst.0));
            }
            (_, dst) => {
                parts.push(format!("channel={}", dst.0));
            }
        }
    }

    if let Some(reason_msg) = notice
        .reason_message
        .as_deref()
        .map(collapse_ws)
        .filter(|s| !s.is_empty())
    {
        parts.push(format!(
            "reason={}",
            truncate_utf8_with_ellipsis(&reason_msg, 120)
        ));
    }

    parts.join(" ")
}

fn format_own_client_notice_summary(notice: &OwnClientNotice) -> (String, bool) {
    let detail = format_own_client_notice_detail(notice);
    let (prefix, is_ban) = match notice.reason {
        Some(Reason::KickServerBan) => ("ts3 banned from server (KickServerBan)".to_string(), true),
        Some(Reason::KickServer) => ("ts3 kicked from server (KickServer)".to_string(), false),
        Some(Reason::KickChannel) => ("ts3 kicked from channel (KickChannel)".to_string(), false),
        Some(Reason::Moved) => ("ts3 moved by client (Moved)".to_string(), false),
        Some(Reason::Serverstop) => ("ts3 server shutdown (Serverstop)".to_string(), false),
        Some(Reason::ClientdisconnectServerShutdown) => (
            "ts3 server shutdown (ClientdisconnectServerShutdown)".to_string(),
            false,
        ),
        Some(other) if notice.left_server => (format!("ts3 left server ({other:?})"), false),
        Some(other) => (format!("ts3 client event ({other:?})"), false),
        None if notice.left_server => ("ts3 left server".to_string(), false),
        None => ("ts3 client event".to_string(), false),
    };
    let summary = if detail.is_empty() {
        prefix
    } else {
        format!("{prefix}: {detail}")
    };
    (summary, is_ban)
}

const AVATAR_UPLOAD_TIMEOUT: Duration = Duration::from_secs(30);
const AVATAR_MIN_UPLOAD_INTERVAL: Duration = Duration::from_secs(2);
const FFMPEG_EXIT_WAIT_TIMEOUT: Duration = Duration::from_secs(3);

struct ConnectedResetGuard<'a>(&'a AtomicBool);

impl Drop for ConnectedResetGuard<'_> {
    fn drop(&mut self) {
        self.0.store(false, Ordering::SeqCst);
    }
}

fn truncate_utf8(s: &str, max_bytes: usize) -> &str {
    if s.len() <= max_bytes {
        return s;
    }
    let mut end = max_bytes;
    while end > 0 && !s.is_char_boundary(end) {
        end -= 1;
    }
    &s[..end]
}

fn truncate_utf8_with_ellipsis(s: &str, max_bytes: usize) -> String {
    if s.len() <= max_bytes {
        return s.to_string();
    }
    let mut out = truncate_utf8(s, max_bytes).to_string();
    out.push_str("...");
    out
}

fn sanitize_finite_clamp(val: f32, default: f32, lo: f32, hi: f32) -> f32 {
    if val.is_finite() {
        val.clamp(lo, hi)
    } else {
        default.clamp(lo, hi)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
struct PersistedVoiceState {
    volume_percent: i32,
    fx_pan: f32,
    fx_width: f32,
    fx_swap_lr: bool,
    fx_bass_db: f32,
    fx_reverb_mix: f32,
    #[serde(default = "default_fx_preset", alias = "preset")]
    fx_preset: String,
}

impl Default for PersistedVoiceState {
    fn default() -> Self {
        Self {
            volume_percent: 100,
            fx_pan: 0.0,
            fx_width: 1.0,
            fx_swap_lr: false,
            fx_bass_db: 0.0,
            fx_reverb_mix: 0.0,
            fx_preset: default_fx_preset(),
        }
    }
}

impl PersistedVoiceState {
    fn from_status(st: &SharedStatus) -> Self {
        Self {
            volume_percent: st.volume_percent,
            fx_pan: st.fx_pan,
            fx_width: st.fx_width,
            fx_swap_lr: st.fx_swap_lr,
            fx_bass_db: st.fx_bass_db,
            fx_reverb_mix: st.fx_reverb_mix,
            fx_preset: normalize_fx_preset(&st.fx_preset).to_string(),
        }
    }
}

struct ReverbChannel {
    comb_bufs: [Vec<f32>; 2],
    comb_idx: [usize; 2],
    allpass_buf: Vec<f32>,
    allpass_idx: usize,
}

impl ReverbChannel {
    fn new(comb_lens: [usize; 2], allpass_len: usize) -> Self {
        Self {
            comb_bufs: [vec![0.0; comb_lens[0]], vec![0.0; comb_lens[1]]],
            comb_idx: [0, 0],
            allpass_buf: vec![0.0; allpass_len],
            allpass_idx: 0,
        }
    }

    fn process(&mut self, x: f32) -> f32 {
        let comb_feedback = 0.78f32;
        let mut s = 0.0f32;
        for i in 0..2 {
            let idx = self.comb_idx[i];
            let y = self.comb_bufs[i][idx];
            self.comb_bufs[i][idx] = x + y * comb_feedback;
            self.comb_idx[i] = (idx + 1) % self.comb_bufs[i].len();
            s += y;
        }
        s *= 0.5;

        let ap_feedback = 0.5f32;
        let idx = self.allpass_idx;
        let buf = self.allpass_buf[idx];
        let y = -s + buf;
        self.allpass_buf[idx] = s + buf * ap_feedback;
        self.allpass_idx = (idx + 1) % self.allpass_buf.len();
        y
    }
}

struct SimpleReverb {
    l: ReverbChannel,
    r: ReverbChannel,
}

impl SimpleReverb {
    fn new() -> Self {
        Self {
            l: ReverbChannel::new([1487, 1601], 556),
            r: ReverbChannel::new([1559, 1699], 579),
        }
    }

    fn process_stereo(&mut self, l: f32, r: f32, mix: f32) -> (f32, f32) {
        if mix <= 0.0001 {
            return (l, r);
        }
        let mix = mix.clamp(0.0, 1.0);
        let wet_gain = 0.28f32;
        let in_l = l;
        let in_r = r;
        let wet_l = self.l.process(in_l);
        let wet_r = self.r.process(in_r);
        (
            in_l * (1.0 - mix) + wet_l * (mix * wet_gain),
            in_r * (1.0 - mix) + wet_r * (mix * wet_gain),
        )
    }
}

struct PlaybackControl {
    cancel: CancellationToken,
    paused_tx: watch::Sender<bool>,
    handle: tokio::task::JoinHandle<()>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) enum AvatarUpdate {
    Initial,
    RestoreStatic,
    Custom(PathBuf),
}

struct AvatarUploadState {
    handle: tsclientlib::FiletransferHandle,
    bytes: Vec<u8>,
    md5_hex: String,
    epoch: u64,
    started_at: Instant,
}

struct AvatarRuntimeState {
    static_avatar_path: Option<PathBuf>,
    active_avatar_path: Option<PathBuf>,
    avatar_set_done: bool,
    last_uploaded_md5: Option<String>,
    last_avatar_upload_at: Option<Instant>,
    avatar_upload: Option<AvatarUploadState>,
    avatar_upload_task: Option<tokio::task::AbortHandle>,
    avatar_epoch: u64,
}

impl AvatarRuntimeState {
    fn new(static_avatar_path: Option<PathBuf>) -> Self {
        let active_avatar_path = static_avatar_path.clone();
        let avatar_set_done = active_avatar_path.is_none();
        Self {
            static_avatar_path,
            active_avatar_path,
            avatar_set_done,
            last_uploaded_md5: None,
            last_avatar_upload_at: None,
            avatar_upload: None,
            avatar_upload_task: None,
            avatar_epoch: 0,
        }
    }

    fn has_in_flight_upload(&self) -> bool {
        self.avatar_upload.is_some() || self.avatar_upload_task.is_some()
    }

    fn cancel_in_flight(&mut self) -> bool {
        let had_in_flight = self.has_in_flight_upload();
        self.avatar_upload = None;
        if let Some(handle) = self.avatar_upload_task.take() {
            handle.abort();
        }
        self.avatar_epoch = self.avatar_epoch.wrapping_add(1);
        had_in_flight
    }

    fn apply_update(&mut self, incoming: Option<PathBuf>, now: Instant) {
        let desired = incoming.or_else(|| self.static_avatar_path.clone());
        match desired {
            Some(path) => {
                let next_md5 = resolve_avatar_file(&path)
                    .as_deref()
                    .and_then(|p| md5_hex_of_file(p).ok());
                let unchanged = self.avatar_set_done
                    && next_md5.is_some()
                    && self.last_uploaded_md5.as_deref() == next_md5.as_deref();
                if unchanged {
                    self.active_avatar_path = Some(path);
                    return;
                }
                let had_in_flight = self.cancel_in_flight();
                if had_in_flight && self.last_avatar_upload_at.is_none() {
                    self.last_avatar_upload_at = Some(now);
                }
                self.active_avatar_path = Some(path);
                self.avatar_set_done = false;
            }
            None => {
                self.cancel_in_flight();
                self.active_avatar_path = None;
                self.avatar_set_done = true;
            }
        }
    }

    fn is_ready_to_upload(&self, logged_connected: bool, now: Instant) -> bool {
        avatar_upload_ready(
            logged_connected,
            self.avatar_set_done,
            self.active_avatar_path.is_some(),
            self.has_in_flight_upload(),
            self.last_avatar_upload_at,
            now,
            AVATAR_MIN_UPLOAD_INTERVAL,
        )
    }
}

impl Drop for AvatarRuntimeState {
    fn drop(&mut self) {
        if let Some(handle) = self.avatar_upload_task.take() {
            handle.abort();
        }
    }
}

fn avatar_upload_ready(
    logged_connected: bool,
    avatar_set_done: bool,
    has_active_path: bool,
    upload_in_flight: bool,
    last_avatar_upload_at: Option<Instant>,
    now: Instant,
    min_interval: Duration,
) -> bool {
    if !logged_connected || avatar_set_done || !has_active_path || upload_in_flight {
        return false;
    }
    match last_avatar_upload_at {
        None => true,
        Some(last) => now.saturating_duration_since(last) >= min_interval,
    }
}

fn should_apply_avatar_upload_result(
    result_epoch: u64,
    current_epoch: u64,
    avatar_set_done: bool,
) -> bool {
    !avatar_set_done && result_epoch == current_epoch
}

fn pick_avatar_file(dir: &Path) -> Option<PathBuf> {
    let mut files: Vec<PathBuf> = Vec::new();
    let rd = fs::read_dir(dir).ok()?;
    for e in rd.flatten() {
        let p = e.path();
        if !p.is_file() {
            continue;
        }
        let ext = p
            .extension()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        if ext == "png" || ext == "jpg" || ext == "jpeg" || ext == "gif" {
            files.push(p);
        }
    }
    files.sort();
    files.into_iter().next()
}

fn resolve_avatar_file(path: &Path) -> Option<PathBuf> {
    if path.is_file() {
        Some(path.to_path_buf())
    } else if path.is_dir() {
        pick_avatar_file(path)
    } else {
        None
    }
}

fn resolve_avatar_path_from_env() -> Option<PathBuf> {
    if !env_flag_default("TSBOT_TS3_AVATAR_ENABLED", true) {
        return None;
    }

    let avatar_file = get_env("TSBOT_TS3_AVATAR_FILE", "");
    let avatar_file = avatar_file.trim();
    if !avatar_file.is_empty() {
        return Some(resolve_repo_relative(avatar_file));
    }

    let avatar_dir = get_env("TSBOT_TS3_AVATAR_DIR", "");
    let avatar_dir = avatar_dir.trim();
    if avatar_dir.is_empty() {
        return None;
    }
    Some(resolve_repo_relative(avatar_dir))
}

fn allowed_dynamic_avatar_dirs() -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    let mut push_canon_dir = |dir: &Path| {
        if let Ok(canon) = fs::canonicalize(dir) {
            if canon.is_dir() && !dirs.contains(&canon) {
                dirs.push(canon);
            }
        }
    };

    if let Some(parent) = voice_config_path().parent() {
        push_canon_dir(parent);
    }

    let avatar_file = get_env("TSBOT_TS3_AVATAR_FILE", "");
    if !avatar_file.is_empty() {
        if let Some(parent) = resolve_repo_relative(&avatar_file).parent() {
            push_canon_dir(parent);
        }
    }

    let avatar_dir = get_env("TSBOT_TS3_AVATAR_DIR", "");
    if !avatar_dir.is_empty() {
        let dir = resolve_repo_relative(&avatar_dir);
        push_canon_dir(&dir);
    }

    dirs
}

fn validate_dynamic_avatar_path_in_dirs(
    raw_path: &str,
    allowed_dirs: &[PathBuf],
) -> std::result::Result<PathBuf, String> {
    let trimmed = raw_path.trim();
    if trimmed.is_empty() {
        return Err("avatar path is empty".to_string());
    }

    let resolved = resolve_repo_relative(trimmed);
    let canonical = fs::canonicalize(&resolved)
        .map_err(|e| format!("avatar path not accessible: {e}"))?;
    if !canonical.is_file() {
        return Err("avatar path is not a regular file".to_string());
    }

    let in_allowed = allowed_dirs.iter().any(|dir| canonical.starts_with(dir));
    if !in_allowed {
        return Err("avatar path outside allowed directories".to_string());
    }

    Ok(canonical)
}

fn validate_dynamic_avatar_path(raw_path: &str) -> std::result::Result<PathBuf, String> {
    let allowed_dirs = allowed_dynamic_avatar_dirs();
    validate_dynamic_avatar_path_in_dirs(raw_path, &allowed_dirs)
}

fn read_avatar_file_with_md5(path: &Path) -> Result<(Vec<u8>, String)> {
    let bs = fs::read(path).map_err(|e| anyhow!("read avatar file failed: {e}"))?;
    let digest = md5::compute(&bs);
    Ok((bs, format!("{:x}", digest)))
}

fn md5_hex_of_file(path: &Path) -> Result<String> {
    read_avatar_file_with_md5(path).map(|(_, md5_hex)| md5_hex)
}

struct ChildKillOnDrop {
    child: Option<tokio::process::Child>,
}

impl ChildKillOnDrop {
    fn new(child: tokio::process::Child) -> Self {
        Self { child: Some(child) }
    }

    fn child_mut(&mut self) -> &mut tokio::process::Child {
        self.child.as_mut().expect("child missing")
    }
}

impl Drop for ChildKillOnDrop {
    fn drop(&mut self) {
        if let Some(child) = self.child.as_mut() {
            let _ = child.start_kill();
        }
    }
}

#[derive(Clone)]
struct VoiceServiceImpl {
    status: Arc<Mutex<SharedStatus>>,
    playback: Arc<Mutex<Option<PlaybackControl>>>,
    ducking: Arc<std::sync::Mutex<VoiceDuckingState>>,
    loudnorm_enabled: bool,
    ts3_audio_tx: mpsc::Sender<OutPacket>,
    ts3_notice_tx: mpsc::Sender<(i32, String)>,
    ts3_cmd_tx: mpsc::Sender<OutCommand>,
    ts3_avatar_tx: watch::Sender<AvatarUpdate>,
    events_tx: broadcast::Sender<voicev1::Event>,
    persist_tx: mpsc::Sender<PersistedVoiceState>,
}

fn apply_dsp_fx_fields(st: &mut SharedStatus, r: &voicev1::SetAudioFxRequest) {
    if let Some(p) = r.pan {
        st.fx_pan = sanitize_finite_clamp(p, 0.0, -1.0, 1.0);
    }
    if let Some(w) = r.width {
        st.fx_width = sanitize_finite_clamp(w, 1.0, 0.0, 3.0);
    }
    if let Some(s) = r.swap_lr {
        st.fx_swap_lr = s;
    }
    if let Some(b) = r.bass_db {
        st.fx_bass_db = sanitize_finite_clamp(b, 0.0, 0.0, 18.0);
    }
    if let Some(m) = r.reverb_mix {
        st.fx_reverb_mix = sanitize_finite_clamp(m, 0.0, 0.0, 1.0);
    }
}

fn load_persisted_voice_state(path: &Path) -> Option<PersistedVoiceState> {
    let raw = fs::read_to_string(path).ok()?;
    let raw = raw.trim();
    if raw.is_empty() {
        return None;
    }
    serde_json::from_str::<PersistedVoiceState>(raw).ok()
}

fn now_unix_ms() -> i64 {
    use std::time::{SystemTime, UNIX_EPOCH};
    match SystemTime::now().duration_since(UNIX_EPOCH) {
        Ok(d) => d.as_millis() as i64,
        Err(_) => 0,
    }
}

fn emit_log(events_tx: &broadcast::Sender<voicev1::Event>, level: i32, msg: impl Into<String>) {
    let _ = events_tx.send(voicev1::Event {
        unix_ms: now_unix_ms(),
        payload: Some(voicev1::event::Payload::Log(voicev1::LogEvent {
            level,
            message: msg.into(),
        })),
    });
}

fn emit_playback(
    events_tx: &broadcast::Sender<voicev1::Event>,
    ty: i32,
    title: impl Into<String>,
    source_url: impl Into<String>,
    detail: impl Into<String>,
) {
    let _ = events_tx.send(voicev1::Event {
        unix_ms: now_unix_ms(),
        payload: Some(voicev1::event::Payload::Playback(voicev1::PlaybackEvent {
            r#type: ty,
            title: title.into(),
            source_url: source_url.into(),
            detail: detail.into(),
        })),
    });
}

#[tonic::async_trait]
impl VoiceService for VoiceServiceImpl {
    async fn ping(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::PingResponse>, Status> {
        Ok(Response::new(voicev1::PingResponse {
            version: "0.1.0".to_string(),
        }))
    }

    async fn play(
        &self,
        req: Request<voicev1::PlayRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        let r = req.into_inner();
        self.start_playback_internal(PlaybackRequest {
            title: r.title,
            source_url: r.source_url,
            notice: r.notice,
            duration_s: r.duration_s,
            source: r.source,
            start_time_s: 0.0,
            paused: false,
            auto_paused: false,
            emit_start: true,
        })
        .await?;

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "accepted".to_string(),
        }))
    }

    async fn pause(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        self.pause_internal().await;

        // LogEvent.Level: INFO=2
        emit_log(&self.events_tx, 2, "paused");

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn set_client_description(
        &self,
        req: Request<voicev1::SetClientDescriptionRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        let r = req.into_inner();
        let desc = r.description;
        let msg = format!("set client_description requested (len={})", desc.len());
        emit_log(&self.events_tx, 2, msg.clone());
        info!("{msg}");
        if desc.len() > 700 {
            return Ok(Response::new(voicev1::CommandResponse {
                ok: false,
                message: "description too long".to_string(),
            }));
        }

        let cleaned = desc.replace(['\r', '\n', '\t'], " ");
        let compact = cleaned
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" ");

        let encoded = ts3_escape_value(&compact);

        if encoded.len() != desc.len() {
            info!(
                "client_description encoded: orig_len={} encoded_len={}",
                desc.len(),
                encoded.len()
            );
        }

        if let Some(cfg) = ServerQueryConfig::from_env() {
            let nickname = get_env("TSBOT_TS3_NICKNAME", "tsbot");
            match serverquery_set_client_description(&cfg, &nickname, &encoded).await {
                Ok(()) => {
                    return Ok(Response::new(voicev1::CommandResponse {
                        ok: true,
                        message: "ok".to_string(),
                    }));
                }
                Err(e) => {
                    let msg = format!("serverquery set description failed: {e}");
                    emit_log(&self.events_tx, 3, msg.clone());
                    warn!("{msg}");
                    return Ok(Response::new(voicev1::CommandResponse {
                        ok: false,
                        message: msg,
                    }));
                }
            }
        }

        if !env_flag("TSBOT_TS3_ALLOW_DIRECT_CLIENTUPDATE_DESCRIPTION") {
            if !DIRECT_DESCRIPTION_UPDATE_WARNED.swap(true, Ordering::Relaxed) {
                let msg = "client_description sync skipped: configure ServerQuery or set TSBOT_TS3_ALLOW_DIRECT_CLIENTUPDATE_DESCRIPTION=1";
                emit_log(&self.events_tx, 3, msg);
                warn!("{msg}");
            }

            return Ok(Response::new(voicev1::CommandResponse {
                ok: true,
                message: "skipped".to_string(),
            }));
        }

        let mut cmd = OutCommand::new(Direction::C2S, Flags::empty(), PacketType::Command, "clientupdate");
        cmd.write_arg("client_description", &encoded);

        self.ts3_cmd_tx
            .send(cmd)
            .await
            .map_err(|e| Status::internal(format!("send failed: {e}")))?;

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn set_avatar(
        &self,
        req: Request<voicev1::SetAvatarRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        if !env_flag_default("TSBOT_TS3_AVATAR_ENABLED", true)
            || !env_flag("TSBOT_TS3_DYNAMIC_COVER_AVATAR")
        {
            return Ok(Response::new(voicev1::CommandResponse {
                ok: true,
                message: "dynamic avatar disabled".to_string(),
            }));
        }

        let file_path = req.into_inner().file_path;
        let trimmed = file_path.trim();
        if trimmed.is_empty() {
            self.ts3_avatar_tx.send_replace(AvatarUpdate::RestoreStatic);
            emit_log(&self.events_tx, 2, "avatar restore requested");
            return Ok(Response::new(voicev1::CommandResponse {
                ok: true,
                message: "ok".to_string(),
            }));
        }

        match validate_dynamic_avatar_path(trimmed) {
            Ok(canonical_path) => {
                self.ts3_avatar_tx
                    .send_replace(AvatarUpdate::Custom(canonical_path.clone()));
                emit_log(
                    &self.events_tx,
                    2,
                    format!("dynamic avatar requested: {}", canonical_path.display()),
                );
                Ok(Response::new(voicev1::CommandResponse {
                    ok: true,
                    message: "ok".to_string(),
                }))
            }
            Err(err_msg) => {
                warn!("set_avatar rejected: {err_msg}");
                emit_log(&self.events_tx, 3, format!("set_avatar rejected: {err_msg}"));
                Ok(Response::new(voicev1::CommandResponse {
                    ok: false,
                    message: err_msg,
                }))
            }
        }
    }

    async fn resume(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        self.resume_internal().await;

        // LogEvent.Level: INFO=2
        emit_log(&self.events_tx, 2, "resumed");

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn seek(
        &self,
        req: Request<voicev1::SeekRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        let r = req.into_inner();
        let target_time_s = if r.time.is_finite() {
            r.time.max(0.0)
        } else {
            0.0
        };

        if !self.seek_internal(target_time_s).await? {
            return Ok(Response::new(voicev1::CommandResponse {
                ok: false,
                message: "no active playback".to_string(),
            }));
        }

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: format!("seeked to {target_time_s:.3}s"),
        }))
    }

    async fn stop(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        self.stop_internal().await;

        // LogEvent.Level: INFO=2
        emit_log(&self.events_tx, 2, "stopped");

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn skip(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        self.stop(_req).await
    }

    async fn send_notice(
        &self,
        req: Request<voicev1::NoticeRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        let r = req.into_inner();
        if !r.message.is_empty() {
            let mode = if r.target_mode == 3 { 3 } else { 2 };
            let _ = self.ts3_notice_tx.try_send((mode, r.message));
        }
        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn set_volume(
        &self,
        req: Request<voicev1::SetVolumeRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        let v = req.into_inner().volume_percent.clamp(0, 200);
        let snapshot = {
            let mut st = self.status.lock().await;
            st.volume_percent = v;
            PersistedVoiceState::from_status(&st)
        };
        let _ = self.persist_tx.try_send(snapshot);

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn get_status(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::StatusResponse>, Status> {
        let st = self.status.lock().await;
        let connected = TEAMSPEAK_CONNECTED.load(Ordering::SeqCst);
        Ok(Response::new(voicev1::StatusResponse {
            state: st.state,
            now_playing_title: st.now_playing_title.clone(),
            now_playing_source_url: st.now_playing_source_url.clone(),
            volume_percent: st.volume_percent,
            config_revision: get_env("TSBOT_VOICE_CONFIG_REVISION", ""),
            teamspeak_connected: Some(connected),
            connection_error: if connected {
                String::new()
            } else {
                get_last_connection_error()
            },
        }))
    }

    async fn set_audio_fx(
        &self,
        req: Request<voicev1::SetAudioFxRequest>,
    ) -> std::result::Result<Response<voicev1::CommandResponse>, Status> {
        let r = req.into_inner();
        let snapshot = if let Some(preset_raw) = r.preset.as_deref() {
            // Lock order is strictly playback -> status across the entire service.
            let mut playback = self.playback.lock().await;
            let (snapshot, preset_changed) = {
                let mut st = self.status.lock().await;
                apply_dsp_fx_fields(&mut st, &r);

                let normalized = normalize_fx_preset(preset_raw);
                let previous = normalize_fx_preset(&st.fx_preset);
                let preset_changed = previous != normalized;
                st.fx_preset = normalized.to_string();

                (PersistedVoiceState::from_status(&st), preset_changed)
            };

            if preset_changed {
                let restarted = self
                    .restart_active_playback_with_lock(&mut playback, None, false)
                    .await?;
                if restarted {
                    emit_log(
                        &self.events_tx,
                        2,
                        format!("audio fx preset switched live: {}", snapshot.fx_preset),
                    );
                }
            }

            snapshot
        } else {
            let mut st = self.status.lock().await;
            apply_dsp_fx_fields(&mut st, &r);
            PersistedVoiceState::from_status(&st)
        };
        let _ = self.persist_tx.try_send(snapshot);

        Ok(Response::new(voicev1::CommandResponse {
            ok: true,
            message: "ok".to_string(),
        }))
    }

    async fn get_audio_fx(
        &self,
        _req: Request<voicev1::Empty>,
    ) -> std::result::Result<Response<voicev1::AudioFxResponse>, Status> {
        let st = self.status.lock().await;
        Ok(Response::new(voicev1::AudioFxResponse {
            pan: st.fx_pan,
            width: st.fx_width,
            swap_lr: st.fx_swap_lr,
            bass_db: st.fx_bass_db,
            reverb_mix: st.fx_reverb_mix,
            preset: normalize_fx_preset(&st.fx_preset).to_string(),
        }))
    }

    async fn subscribe_events(
        &self,
        req: Request<voicev1::SubscribeRequest>,
    ) -> std::result::Result<Response<Self::SubscribeEventsStream>, Status> {
        let cfg = req.into_inner();
        let rx = self.events_tx.subscribe();
        let stream = BroadcastStream::new(rx).filter_map(move |r| {
            let include_chat = cfg.include_chat;
            let include_playback = cfg.include_playback;
            let include_log = cfg.include_log;
            async move {
                match r {
                    Ok(ev) => {
                        let ok = match ev.payload {
                            Some(voicev1::event::Payload::Chat(_)) => include_chat,
                            Some(voicev1::event::Payload::Playback(_)) => include_playback,
                            Some(voicev1::event::Payload::Log(_)) => include_log,
                            None => false,
                        };
                        if ok { Some(Ok(ev)) } else { None }
                    }
                    Err(_) => None,
                }
            }
        });
        Ok(Response::new(Box::pin(stream) as Self::SubscribeEventsStream))
    }

    type SubscribeEventsStream = std::pin::Pin<Box<dyn tokio_stream::Stream<Item = std::result::Result<voicev1::Event, Status>> + Send>>;

}


fn get_env(key: &str, def: &str) -> String {
    match env::var(key) {
        Ok(v) => {
            let v = v.trim();
            if !v.is_empty() {
                v.to_string()
            } else {
                def.to_string()
            }
        }
        Err(_) => def.to_string(),
    }
}

fn voice_config_path() -> PathBuf {
    let configured = env::var("TSBOT_VOICE_CONFIG_FILE")
        .unwrap_or_else(|_| "./logs/voice-service.json".to_string());
    resolve_repo_relative(&configured)
}

fn load_voice_config() -> Vec<u8> {
    let path = voice_config_path();
    let bytes = match fs::read(&path) {
        Ok(bytes) => bytes,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Vec::new(),
        Err(e) => {
            eprintln!("failed to read voice config {}: {e}", path.display());
            return Vec::new();
        }
    };
    match serde_json::from_slice::<HashMap<String, String>>(&bytes) {
        Ok(values) => {
            for (key, value) in values {
                env::set_var(key, value);
            }
        }
        Err(e) => eprintln!("failed to parse voice config {}: {e}", path.display()),
    }
    bytes
}

fn parse_env_flag_default(val: Option<&str>, default: bool) -> bool {
    match val.map(|v| v.trim().to_ascii_lowercase()).as_deref() {
        Some("1" | "true" | "yes" | "on") => true,
        Some("0" | "false" | "no" | "off") => false,
        _ => default,
    }
}

fn env_flag_default(key: &str, default: bool) -> bool {
    let val = env::var(key).ok();
    parse_env_flag_default(val.as_deref(), default)
}

fn env_flag(key: &str) -> bool {
    env_flag_default(key, false)
}

#[derive(Clone, Debug)]
struct ServerQueryConfig {
    host: String,
    port: String,
    user: String,
    password: String,
    sid: String,
    use_port: String,
}

impl ServerQueryConfig {
    fn from_env() -> Option<Self> {
        let user = get_env("TSBOT_TS3_SERVERQUERY_USER", "");
        let password = get_env("TSBOT_TS3_SERVERQUERY_PASSWORD", "");
        if user.is_empty() || password.is_empty() {
            return None;
        }

        let def_host = get_env("TSBOT_TS3_HOST", "127.0.0.1");
        let host = get_env("TSBOT_TS3_SERVERQUERY_HOST", &def_host);

        let port = get_env("TSBOT_TS3_SERVERQUERY_PORT", "10011");
        let port = port.trim_start_matches(':').to_string();

        let sid = get_env("TSBOT_TS3_SERVERQUERY_SID", "");
        let use_port = get_env("TSBOT_TS3_SERVERQUERY_USE_PORT", "");
        let use_port = if use_port.is_empty() {
            get_env("TSBOT_TS3_PORT", "9987")
        } else {
            use_port
        };
        let use_port = use_port.trim_start_matches(':').to_string();

        Some(Self {
            host,
            port,
            user,
            password,
            sid,
            use_port,
        })
    }
}

fn ts3_escape_value(s: &str) -> String {
    let mut encoded = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '\\' => encoded.push_str("\\\\"),
            ' ' => encoded.push_str("\\s"),
            '|' => encoded.push_str("\\p"),
            '/' => encoded.push_str("\\/"),
            '\n' => encoded.push_str("\\n"),
            '\r' => encoded.push_str("\\r"),
            '\t' => encoded.push_str("\\t"),
            _ => encoded.push(ch),
        }
    }
    encoded
}

async fn serverquery_set_client_description(
    cfg: &ServerQueryConfig,
    nickname: &str,
    encoded_desc: &str,
) -> std::result::Result<(), String> {
    let addr = format!("{}:{}", cfg.host, cfg.port);
    let stream = tokio::time::timeout(Duration::from_secs(5), TcpStream::connect(addr))
        .await
        .map_err(|_| "connect timeout".to_string())?
        .map_err(|e| e.to_string())?;

    let (read_half, mut write_half) = stream.into_split();
    let mut reader = BufReader::new(read_half);

    for _ in 0..3 {
        let mut line = String::new();
        let _ = tokio::time::timeout(Duration::from_secs(2), reader.read_line(&mut line)).await;
    }

    let login = format!(
        "login client_login_name={} client_login_password={}",
        ts3_escape_value(&cfg.user),
        ts3_escape_value(&cfg.password)
    );
    serverquery_exec(&mut reader, &mut write_half, &login)
        .await
        .map(|_| ())?;

    let use_cmd = if !cfg.sid.is_empty() {
        format!("use sid={}", ts3_escape_value(&cfg.sid))
    } else {
        format!("use port={}", ts3_escape_value(&cfg.use_port))
    };
    serverquery_exec(&mut reader, &mut write_half, &use_cmd)
        .await
        .map(|_| ())?;

    let find_cmd = format!("clientfind pattern={}", ts3_escape_value(nickname));
    let lines = serverquery_exec(&mut reader, &mut write_half, &find_cmd).await?;
    let clid = parse_clientfind_first_clid(&lines).ok_or_else(|| "clientfind returned no clid".to_string())?;

    let edit_cmd = format!("clientedit clid={} client_description={}", clid, encoded_desc);
    serverquery_exec(&mut reader, &mut write_half, &edit_cmd)
        .await
        .map(|_| ())?;

    let _ = serverquery_exec(&mut reader, &mut write_half, "quit").await;
    Ok(())
}

async fn serverquery_exec(
    reader: &mut BufReader<tokio::net::tcp::OwnedReadHalf>,
    write_half: &mut tokio::net::tcp::OwnedWriteHalf,
    cmd: &str,
) -> std::result::Result<Vec<String>, String> {
    write_half
        .write_all(cmd.as_bytes())
        .await
        .map_err(|e| e.to_string())?;
    write_half
        .write_all(b"\n")
        .await
        .map_err(|e| e.to_string())?;
    write_half.flush().await.map_err(|e| e.to_string())?;

    let mut out = Vec::new();
    loop {
        let mut line = String::new();
        let n = tokio::time::timeout(Duration::from_secs(5), reader.read_line(&mut line))
            .await
            .map_err(|_| "read timeout".to_string())?
            .map_err(|e| e.to_string())?;
        if n == 0 {
            return Err("server closed connection".to_string());
        }
        let line = line.trim_end_matches(['\r', '\n']).to_string();
        if line.is_empty() {
            continue;
        }
        if line.starts_with("error") {
            let (id, msg) = parse_error_line(&line);
            if id == 0 {
                return Ok(out);
            }
            return Err(format!("error id={id} msg={msg}"));
        }
        out.push(line);
    }
}

fn parse_error_line(line: &str) -> (i64, String) {
    let mut id = -1i64;
    let mut msg = String::new();
    for token in line.split_whitespace() {
        if let Some((k, v)) = token.split_once('=') {
            match k {
                "id" => {
                    if let Ok(n) = v.parse::<i64>() {
                        id = n;
                    }
                }
                "msg" => {
                    msg = v.to_string();
                }
                _ => {}
            }
        }
    }
    (id, msg)
}

fn parse_clientfind_first_clid(lines: &[String]) -> Option<u64> {
    for line in lines {
        for part in line.split('|') {
            for token in part.split_whitespace() {
                if let Some((k, v)) = token.split_once('=') {
                    if k == "clid" {
                        if let Ok(n) = v.parse::<u64>() {
                            return Some(n);
                        }
                    }
                }
            }
        }
    }
    None
}

fn resolve_repo_relative(path: &str) -> PathBuf {
    let p = Path::new(path);
    if p.is_absolute() {
        return p.to_path_buf();
    }

    let rel = PathBuf::from(path);
    let mut cwd = env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    let fallback = cwd.clone();

    loop {
        let looks_like_repo_root = cwd.join(".git").exists()
            || (cwd.join("proto").join("voice.proto").exists()
                && cwd.join("backend").join("main.py").exists()
                && cwd.join("web").join("package.json").exists()
                && cwd.join("voice-service").join("Cargo.toml").exists());
        if looks_like_repo_root {
            return cwd.join(&rel);
        }

        if !cwd.pop() {
            break;
        }
    }

    fallback.join(rel)
}

fn env_u64(key: &str, default: u64) -> u64 {
    env::var(key)
        .ok()
        .and_then(|v| v.trim().parse::<u64>().ok())
        .unwrap_or(default)
}

fn ducking_config_from_env() -> VoiceDuckingConfig {
    VoiceDuckingConfig {
        enabled: env_flag("TSBOT_VOICE_DUCKING_ENABLED"),
        volume_percent: env_u64("TSBOT_VOICE_DUCKING_VOLUME_PERCENT", 30).min(100) as u8,
        attack_ms: env_u64("TSBOT_VOICE_DUCKING_ATTACK_MS", 50),
        hold_ms: env_u64("TSBOT_VOICE_DUCKING_HOLD_MS", 700),
        release_ms: env_u64("TSBOT_VOICE_DUCKING_RELEASE_MS", 500),
    }
    .normalized()
}

fn snapshot_channel_occupancy(con: &Connection) -> Option<usize> {
    let st = con.get_state().ok()?;
    let own = st.clients.get(&st.own_client)?;
    let own_id = own.id;
    let own_channel = own.channel;
    count_other_normal_listeners(st.clients.values().map(|c| {
        (
            c.id == own_id,
            c.channel == own_channel,
            c.client_type == tsclientlib::ClientType::Normal,
        )
    }))
}

async fn apply_channel_occupancy(
    other_users: usize,
    status: &Arc<Mutex<SharedStatus>>,
    playback: &Arc<Mutex<Option<PlaybackControl>>>,
    auto_pause_enabled: bool,
    events_tx: &broadcast::Sender<voicev1::Event>,
) {
    if !auto_pause_enabled {
        return;
    }
    let log_msg = {
        let playback_guard = playback.lock().await;
        let mut st = status.lock().await;
        match decide_occupancy_action(st.state, st.auto_paused, auto_pause_enabled, other_users) {
            OccupancyAction::Pause => {
                st.auto_pause();
                if let Some(pb) = playback_guard.as_ref() {
                    let _ = pb.paused_tx.send(true);
                }
                Some("auto_paused: channel empty")
            }
            OccupancyAction::Resume => {
                st.resume();
                if let Some(pb) = playback_guard.as_ref() {
                    let _ = pb.paused_tx.send(false);
                }
                Some("auto_resumed: listener joined")
            }
            OccupancyAction::None => None,
        }
    };
    if let Some(msg) = log_msg {
        emit_log(events_tx, 2, msg);
    }
}

struct Ts3EventLoopContext<'a> {
    logged_connected: &'a mut bool,
    avatar_state: &'a mut AvatarRuntimeState,
    avatar_done_tx: &'a mpsc::Sender<(u64, std::result::Result<String, String>)>,
    out_buf: &'a mut VecDeque<OutPacket>,
    audio_rx: &'a mut mpsc::Receiver<OutPacket>,
    occupancy_debouncer: &'a mut OccupancyDebouncer,
    occupancy_next: &'a mut Instant,
    status: &'a Arc<Mutex<SharedStatus>>,
    playback: &'a Arc<Mutex<Option<PlaybackControl>>>,
    ducking: &'a Arc<std::sync::Mutex<VoiceDuckingState>>,
    auto_pause_enabled: bool,
    events_tx: &'a broadcast::Sender<voicev1::Event>,
    last_own_leave_reason: &'a mut Option<String>,
}

fn maybe_start_avatar_upload(
    con: &mut Connection,
    logged_connected: bool,
    avatar_state: &mut AvatarRuntimeState,
    events_tx: &broadcast::Sender<voicev1::Event>,
) {
    let now = Instant::now();
    if let Some(st) = avatar_state.avatar_upload.as_ref() {
        if now.saturating_duration_since(st.started_at) >= AVATAR_UPLOAD_TIMEOUT {
            emit_log(
                events_tx,
                3,
                format!(
                    "avatar upload init timed out after {}s",
                    AVATAR_UPLOAD_TIMEOUT.as_secs()
                ),
            );
            avatar_state.cancel_in_flight();
            avatar_state.avatar_set_done = true;
            avatar_state.last_avatar_upload_at = Some(now);
        }
        return;
    }

    if !avatar_state.is_ready_to_upload(logged_connected, now) {
        return;
    }

    let Some(path) = avatar_state.active_avatar_path.clone() else {
        avatar_state.avatar_set_done = true;
        return;
    };

    let Some(p) = resolve_avatar_file(&path) else {
        if path.is_dir() {
            emit_log(
                events_tx,
                3,
                format!("avatar dir has no supported images: {}", path.display()),
            );
        } else {
            emit_log(
                events_tx,
                3,
                format!("avatar path not found: {}", path.display()),
            );
        }
        avatar_state.avatar_set_done = true;
        return;
    };

    let (bytes, md5_hex) = match read_avatar_file_with_md5(&p) {
        Ok(v) => v,
        Err(e) => {
            emit_log(events_tx, 3, format!("avatar md5 failed: {e}"));
            avatar_state.avatar_set_done = true;
            return;
        }
    };

    if avatar_state.last_uploaded_md5.as_deref() == Some(md5_hex.as_str()) {
        avatar_state.avatar_set_done = true;
        return;
    }

    let size = bytes.len() as u64;
    let remote_path = format!("/avatar_{}", md5_hex);
    match con.upload_file(ChannelId(0), &remote_path, None, size, true, false) {
        Ok(h) => {
            avatar_state.avatar_epoch = avatar_state.avatar_epoch.wrapping_add(1);
            let epoch = avatar_state.avatar_epoch;
            avatar_state.avatar_upload = Some(AvatarUploadState {
                handle: h,
                bytes,
                md5_hex,
                epoch,
                started_at: now,
            });
            emit_log(
                events_tx,
                2,
                format!("avatar upload started: {} -> {}", p.display(), remote_path),
            );
        }
        Err(e) => {
            emit_log(events_tx, 3, format!("avatar upload start failed: {e}"));
            avatar_state.avatar_set_done = true;
            avatar_state.last_avatar_upload_at = Some(now);
        }
    }
}

fn teamspeak_chat_event(
    own_client: Option<ClientId>,
    target: MessageTarget,
    invoker: Invoker,
    message: String,
) -> Option<voicev1::ChatEvent> {
    // TeamSpeak can echo our own channel messages back to this connection.
    // Without a connection state the sender cannot be told apart from ourselves,
    // so the message is forwarded instead of being dropped: a lost command is
    // worse than a possible echo.
    if Some(invoker.id) == own_client {
        return None;
    }

    let target_mode = match target {
        MessageTarget::Client(_) | MessageTarget::Poke(_) => 1,
        MessageTarget::Channel => 2,
        MessageTarget::Server => 3,
    };
    Some(voicev1::ChatEvent {
        target_mode,
        invoker_unique_id: invoker
            .uid
            .as_ref()
            .map(|uid| uid.as_ref().to_string())
            .unwrap_or_default(),
        invoker_name: invoker.name,
        message,
        ..Default::default()
    })
}

async fn drain_ts3_events(con: &mut Connection, ctx: &mut Ts3EventLoopContext<'_>) -> Option<String> {
    let mut saw_book_events = false;
    let mut conn_err: Option<String> = None;

    loop {
        let next_item = {
            let mut evs = con.events();
            evs.next().now_or_never()
        };

        match next_item {
            Some(Some(Ok(StreamItem::BookEvents(evts)))) => {
                saw_book_events = true;
                if !*ctx.logged_connected {
                    *ctx.logged_connected = true;
                    TEAMSPEAK_CONNECTED.store(true, Ordering::SeqCst);
                    clear_last_connection_error();
                    ctx.out_buf.clear();
                    while ctx.audio_rx.try_recv().is_ok() {}
                    info!("ts3 connected");
                    emit_log(ctx.events_tx, 2, "ts3 connected");
                }

                for e in evts {
                    match e {
                        events::Event::Message {
                            target,
                            invoker,
                            message,
                        } => {
                            let state = con.get_state().ok();
                            let Some(mut chat) = teamspeak_chat_event(
                                state.as_ref().map(|st| st.own_client),
                                target,
                                invoker,
                                message,
                            ) else {
                                continue;
                            };

                            if !chat.invoker_unique_id.is_empty() {
                                if let Some(state) = state.as_ref() {
                                    for client in state.clients.values() {
                                        if let Some(uid) = client.uid.as_ref() {
                                            if uid.to_string() == chat.invoker_unique_id {
                                                chat.invoker_avatar_hash = client.avatar_hash.clone();
                                                chat.invoker_description = client.description.clone();
                                                break;
                                            }
                                        }
                                    }
                                }
                            }

                            let _ = ctx.events_tx.send(voicev1::Event {
                                unix_ms: now_unix_ms(),
                                payload: Some(voicev1::event::Payload::Chat(chat)),
                            });
                        }
                        events::Event::PropertyRemoved {
                            id: events::PropertyId::Client(cid),
                            ..
                        } => {
                            if let Ok(mut d) = ctx.ducking.lock() {
                                d.remove_speaker(cid.0);
                            }
                        }
                        events::Event::PropertyChanged {
                            id: events::PropertyId::ClientChannel(cid),
                            ..
                        } => {
                            if let Ok(st) = con.get_state() {
                                if let Some(own) = st.clients.get(&st.own_client) {
                                    let own_id = own.id;
                                    let own_channel = own.channel;
                                    if cid == own_id {
                                        let channel_other_ids: HashSet<u16> = st
                                            .clients
                                            .values()
                                            .filter(|c| c.channel == own_channel && c.id != own_id)
                                            .map(|c| c.id.0)
                                            .collect();
                                        if let Ok(mut d) = ctx.ducking.lock() {
                                            d.retain_speakers(&channel_other_ids);
                                        }
                                    } else {
                                        let in_own_channel = st
                                            .clients
                                            .get(&cid)
                                            .is_some_and(|c| c.channel == own_channel);
                                        if !in_own_channel {
                                            if let Ok(mut d) = ctx.ducking.lock() {
                                                d.remove_channel_speaker(cid.0);
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        _ => {}
                    }
                }
            }

            Some(Some(Ok(StreamItem::OwnClientNotice(notice)))) => {
                let detail = format_own_client_notice_detail(&notice);
                let (summary, is_ban) = format_own_client_notice_summary(&notice);
                if notice.left_server || matches!(notice.reason, Some(Reason::KickChannel)) {
                    warn!("{summary}");
                    emit_log(ctx.events_tx, 4, summary.clone());
                } else {
                    info!("{summary}");
                    emit_log(ctx.events_tx, 2, summary.clone());
                }
                if is_ban {
                    set_last_ban_detail(if detail.is_empty() {
                        "KickServerBan".to_string()
                    } else {
                        detail
                    });
                }
                if notice.left_server {
                    *ctx.last_own_leave_reason = Some(summary.clone());
                    set_last_connection_error(&summary);
                }
            }

            Some(Some(Ok(StreamItem::Audio(audio)))) => match audio.data().data() {
                AudioData::S2C { from, data, .. } => {
                    if !data.is_empty() {
                        if let Ok(mut d) = ctx.ducking.lock() {
                            d.handle_voice_activity(*from, Instant::now());
                        }
                    }
                }
                AudioData::S2CWhisper { from, data, .. } => {
                    if !data.is_empty() {
                        if let Ok(mut d) = ctx.ducking.lock() {
                            d.handle_whisper_activity(*from, Instant::now());
                        }
                    }
                }
                _ => {}
            },

            Some(Some(Ok(StreamItem::DisconnectedTemporarily(reason)))) => {
                TEAMSPEAK_CONNECTED.store(false, Ordering::SeqCst);
                *ctx.logged_connected = false;
                ctx.avatar_state.cancel_in_flight();
                ctx.occupancy_debouncer.reset();
                ctx.out_buf.clear();
                while ctx.audio_rx.try_recv().is_ok() {}
                if let Ok(mut d) = ctx.ducking.lock() {
                    d.reset();
                }
                let msg = format!("ts3 disconnected temporarily: {reason:?}");
                set_last_connection_error(&msg);
                emit_log(ctx.events_tx, 3, msg.clone());
                warn!("{msg}");
            }

            Some(Some(Ok(StreamItem::FileUpload(h, r)))) => {
                if ctx
                    .avatar_state
                    .avatar_upload
                    .as_ref()
                    .is_some_and(|st| st.handle.0 == h.0)
                {
                    if let Some(st) = ctx.avatar_state.avatar_upload.take() {
                        let bytes = st.bytes;
                        let md5_hex = st.md5_hex;
                        let epoch = st.epoch;
                        let mut stream = r.stream;
                        let avatar_done_tx_clone = ctx.avatar_done_tx.clone();
                        let jh = tokio::spawn(async move {
                            let upload_res = tokio::time::timeout(AVATAR_UPLOAD_TIMEOUT, async {
                                stream
                                    .write_all(&bytes)
                                    .await
                                    .map_err(|e| format!("upload avatar failed: {e}"))?;
                                let _ = stream.shutdown().await;
                                Ok::<(), String>(())
                            })
                            .await;

                            let outcome = match upload_res {
                                Ok(Ok(())) => Ok(md5_hex),
                                Ok(Err(err_msg)) => Err(err_msg),
                                Err(_) => Err(format!(
                                    "upload avatar timed out after {}s",
                                    AVATAR_UPLOAD_TIMEOUT.as_secs()
                                )),
                            };
                            let _ = avatar_done_tx_clone.send((epoch, outcome)).await;
                        });
                        ctx.avatar_state.avatar_upload_task = Some(jh.abort_handle());
                    }
                }
            }

            Some(Some(Ok(StreamItem::FiletransferFailed(h, e)))) => {
                if ctx
                    .avatar_state
                    .avatar_upload
                    .as_ref()
                    .is_some_and(|st| st.handle.0 == h.0)
                {
                    emit_log(ctx.events_tx, 3, format!("avatar filetransfer failed: {e}"));
                    ctx.avatar_state.avatar_upload = None;
                    ctx.avatar_state.avatar_set_done = true;
                    ctx.avatar_state.last_avatar_upload_at = Some(Instant::now());
                }
            }

            Some(Some(Ok(item))) => {
                let s = format!("{item:?}");
                let lower = s.to_ascii_lowercase();
                if lower.contains("commanderror")
                    || lower.contains(" error")
                    || lower.contains("=error")
                    || lower.starts_with("error")
                {
                    let truncated = truncate_utf8_with_ellipsis(&s, 600);
                    let msg = format!("ts3 stream item: {truncated}");
                    emit_log(ctx.events_tx, 3, msg.clone());
                    warn!("{msg}");
                }
            }

            Some(Some(Err(e))) => {
                warn!("ts3 error: {e}");
                emit_log(ctx.events_tx, 4, format!("ts3 error: {e}"));
                conn_err = Some(format!("ts3 event error: {e}"));
                break;
            }
            Some(None) => {
                if let Some(reason) = ctx.last_own_leave_reason.take() {
                    warn!("ts3 disconnected: {reason}");
                    emit_log(ctx.events_tx, 4, format!("ts3 disconnected: {reason}"));
                    conn_err = Some(reason);
                } else {
                    warn!("ts3 disconnected");
                    emit_log(ctx.events_tx, 4, "ts3 disconnected");
                    conn_err = Some("ts3 disconnected".to_string());
                }
                break;
            }
            None => break,
        }
    }

    if conn_err.is_some() {
        return conn_err;
    }

    // Evaluate occupancy at most once per tick after draining all pending connection events.
    if ctx.auto_pause_enabled {
        let now = Instant::now();
        if *ctx.logged_connected && (saw_book_events || now >= *ctx.occupancy_next) {
            *ctx.occupancy_next = now + Duration::from_millis(500);
            let occ_snapshot = snapshot_channel_occupancy(con);
            if let Some(other_users) = ctx.occupancy_debouncer.observe(occ_snapshot, now) {
                apply_channel_occupancy(
                    other_users,
                    ctx.status,
                    ctx.playback,
                    ctx.auto_pause_enabled,
                    ctx.events_tx,
                )
                .await;
            }
        }
    }

    None
}

async fn ts3_actor(
    mut audio_rx: mpsc::Receiver<OutPacket>,
    mut notice_rx: mpsc::Receiver<(i32, String)>,
    mut cmd_rx: mpsc::Receiver<OutCommand>,
    mut avatar_rx: watch::Receiver<AvatarUpdate>,
    status: Arc<Mutex<SharedStatus>>,
    playback: Arc<Mutex<Option<PlaybackControl>>>,
    ducking: Arc<std::sync::Mutex<VoiceDuckingState>>,
    events_tx: broadcast::Sender<voicev1::Event>,
    shutdown_token: CancellationToken,
) -> Result<()> {
    let _connected_guard = ConnectedResetGuard(&TEAMSPEAK_CONNECTED);
    let auto_pause_enabled = env_flag("TSBOT_VOICE_AUTO_PAUSE_EMPTY_CHANNEL");
    let host = get_env("TSBOT_TS3_HOST", "127.0.0.1");
    let port = get_env("TSBOT_TS3_PORT", "9987");
    let port = port.trim_start_matches(':').to_string();
    let nickname = get_env("TSBOT_TS3_NICKNAME", "tsbot");
    let server_password = get_env("TSBOT_TS3_SERVER_PASSWORD", "");
    let channel_password = get_env("TSBOT_TS3_CHANNEL_PASSWORD", "");
    let channel_path = get_env("TSBOT_TS3_CHANNEL_PATH", "");
    let channel_id = get_env("TSBOT_TS3_CHANNEL_ID", "");
    let identity_str = get_env("TSBOT_TS3_IDENTITY", "");
    let identity_file = resolve_repo_relative(&get_env("TSBOT_TS3_IDENTITY_FILE", "./logs/identity.json"));
    let static_avatar_path = resolve_avatar_path_from_env();

    let address = format!("{}:{}", host, port);

    let client_version = Version::Custom {
        platform: "Windows".to_string(),
        version: "3.6.2 [Build: 1695203293]".to_string(),
        signature: vec![224, 23, 90, 102, 151, 96, 81, 35, 2, 184, 139, 60, 169, 201, 104, 36, 243, 113, 54, 82, 120, 163, 180, 10, 159, 19, 2, 68, 238, 180, 153, 35, 147, 180, 150, 114, 42, 51, 171, 24, 176, 38, 120, 1, 45, 44, 130, 99, 114, 57, 157, 74, 156, 156, 49, 180, 14, 33, 95, 118, 43, 107, 215, 3],
    };

    let mut opts = Connection::build(address)
        .name(nickname)
        .version(client_version)
        .input_muted(false)
        .output_muted(false)
        .input_hardware_enabled(true)
        .output_hardware_enabled(true)
        .log_commands(false);

    if !server_password.is_empty() {
        opts = opts.password(server_password);
    }

    if !channel_password.is_empty() {
        opts = opts.channel_password(channel_password);
    }

    if !channel_id.is_empty() {
        if let Ok(id) = channel_id.parse::<u64>() {
            opts = opts.channel_id(tsclientlib::ChannelId(id));
        }
    } else if !channel_path.is_empty() {
        opts = opts.channel(channel_path);
    }

    if !identity_str.is_empty() {
        if let Ok(id) = Identity::new_from_str(&identity_str) {
            opts = opts.identity(id);
        }
    } else {
        let mut ident: Option<Identity> = None;

        if let Ok(s) = fs::read_to_string(&identity_file) {
            let s = s.trim();
            if !s.is_empty() {
                // Prefer JSON-serialized identity for stability.
                if let Ok(id) = serde_json::from_str::<Identity>(s) {
                    ident = Some(id);
                } else if let Ok(id) = Identity::new_from_str(s) {
                    ident = Some(id);
                }
            }
        }

        if ident.is_none() {
            if let Some(parent) = identity_file.parent() {
                let _ = fs::create_dir_all(parent);
            }
            let id = Identity::create();
            let _ = fs::write(&identity_file, serde_json::to_string(&id).unwrap_or_default());
            ident = Some(id);
        }

        if let Some(id) = ident {
            opts = opts.identity(id);
        }
    }

    let mut out_buf: VecDeque<OutPacket> = VecDeque::with_capacity(400);
    let mut avatar_state = AvatarRuntimeState::new(static_avatar_path);
    let mut backoff = Duration::from_secs(1);
    let max_backoff = Duration::from_secs(60);

    'outer: loop {
        TEAMSPEAK_CONNECTED.store(false, Ordering::SeqCst);
        if let Ok(mut d) = ducking.lock() {
            d.reset();
        }

        if shutdown_token.is_cancelled() {
            break;
        }

        let mut connect_handle = tokio::task::spawn_blocking({
            let o = opts.clone();
            move || -> anyhow::Result<Connection> { Ok(o.connect()?) }
        });

        let mut con = match tokio::select! {
            res = &mut connect_handle => {
                match res {
                    Ok(r) => r,
                    Err(e) => Err(anyhow!("ts3 connect join failed: {e}")),
                }
            }
            _ = shutdown_token.cancelled() => {
                connect_handle.abort();
                break 'outer;
            }
        } {
            Ok(c) => {
                out_buf.clear();
                while audio_rx.try_recv().is_ok() {}
                c
            }
            Err(e) => {
                let msg = format!("{e}");
                set_last_connection_error(format!("ts3 connect failed: {msg}"));
                emit_log(&events_tx, 3, format!("ts3 connect failed: {msg}"));
                let wait = if msg.contains("ClientTooManyClonesConnected")
                    || msg.contains("ConnectFailedBanned")
                {
                    std::cmp::max(backoff, Duration::from_secs(30))
                } else {
                    backoff
                };
                tokio::select! {
                    _ = tokio::time::sleep(wait) => {}
                    _ = shutdown_token.cancelled() => { break 'outer; }
                }
                backoff = std::cmp::min(backoff.saturating_mul(2), max_backoff);
                continue;
            }
        };

        let mut logged_connected = false;
        let mut last_own_leave_reason: Option<String> = None;
        let mut last_muted_warn = Instant::now() - Duration::from_secs(60);
        avatar_state.cancel_in_flight();
        if avatar_rx.has_changed().unwrap_or(false) {
            let update = avatar_rx.borrow_and_update().clone();
            match update {
                AvatarUpdate::Initial => {}
                AvatarUpdate::RestoreStatic => avatar_state.apply_update(None, Instant::now()),
                AvatarUpdate::Custom(path) => avatar_state.apply_update(Some(path), Instant::now()),
            }
        }
        let (avatar_done_tx, mut avatar_done_rx) =
            mpsc::channel::<(u64, std::result::Result<String, String>)>(4);
        let mut occupancy_debouncer = OccupancyDebouncer::default();

        let mut send_last_tick = Instant::now();
        let mut send_jitter_max_ms: u128 = 0;
        let mut out_buf_max: usize = 0;
        let mut out_buf_drops: u64 = 0;
        let mut send_audio_errs: u64 = 0;
        let mut diag_next = Instant::now() + Duration::from_secs(5);

        let mut event_tick = tokio::time::interval(std::time::Duration::from_millis(10));
        event_tick.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
        let mut send_tick = tokio::time::interval(std::time::Duration::from_millis(20));
        send_tick.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
        let mut occupancy_next = Instant::now() + Duration::from_millis(500);

        let conn_err: Option<String> = 'inner: loop {
            tokio::select! {
                _ = shutdown_token.cancelled() => {
                    if logged_connected {
                        if let Err(e) = con.disconnect(DisconnectOptions::new()) {
                            emit_log(&events_tx, 3, format!("ts3 disconnect failed: {e}"));
                        } else {
                            let drain = async {
                                con.events()
                                    .for_each(|_| futures::future::ready(()))
                                    .await;
                            };
                            let _ = tokio::time::timeout(Duration::from_secs(2), drain).await;
                        }
                    }
                    break 'inner None;
                }

                _ = event_tick.tick() => {
                    let mut ctx = Ts3EventLoopContext {
                        logged_connected: &mut logged_connected,
                        avatar_state: &mut avatar_state,
                        avatar_done_tx: &avatar_done_tx,
                        out_buf: &mut out_buf,
                        audio_rx: &mut audio_rx,
                        occupancy_debouncer: &mut occupancy_debouncer,
                        occupancy_next: &mut occupancy_next,
                        status: &status,
                        playback: &playback,
                        ducking: &ducking,
                        auto_pause_enabled,
                        events_tx: &events_tx,
                        last_own_leave_reason: &mut last_own_leave_reason,
                    };
                    if let Some(err) = drain_ts3_events(&mut con, &mut ctx).await {
                        break 'inner Some(err);
                    }
                    maybe_start_avatar_upload(
                        &mut con,
                        logged_connected,
                        &mut avatar_state,
                        &events_tx,
                    );
                }

                Some((epoch, outcome)) = avatar_done_rx.recv() => {
                    if epoch == avatar_state.avatar_epoch {
                        avatar_state.avatar_upload_task = None;
                    }
                    if should_apply_avatar_upload_result(
                        epoch,
                        avatar_state.avatar_epoch,
                        avatar_state.avatar_set_done,
                    ) {
                        match outcome {
                            Ok(md5_hex) => {
                                let mut cmd = OutCommand::new(
                                    Direction::C2S,
                                    Flags::empty(),
                                    PacketType::Command,
                                    "clientupdate",
                                );
                                cmd.write_arg("client_flag_avatar", &md5_hex);
                                if let Ok(client) = con.get_tsproto_client_mut() {
                                    if let Err(e) = client.send_packet(cmd.into_packet()) {
                                        emit_log(&events_tx, 3, format!("set avatar flag failed: {e}"));
                                        avatar_state.avatar_set_done = true;
                                        avatar_state.last_avatar_upload_at = Some(Instant::now());
                                    } else {
                                        emit_log(&events_tx, 2, format!("avatar updated: {}", md5_hex));
                                        avatar_state.avatar_set_done = true;
                                        avatar_state.last_uploaded_md5 = Some(md5_hex);
                                        avatar_state.last_avatar_upload_at = Some(Instant::now());
                                    }
                                } else {
                                    emit_log(&events_tx, 3, "set avatar flag skipped: ts3 not connected");
                                    avatar_state.last_avatar_upload_at = Some(Instant::now());
                                }
                            }
                            Err(err_msg) => {
                                emit_log(&events_tx, 3, err_msg);
                                avatar_state.avatar_set_done = true;
                                avatar_state.last_avatar_upload_at = Some(Instant::now());
                            }
                        }
                    }
                }

                res = avatar_rx.changed() => {
                    if res.is_ok() {
                        let update = avatar_rx.borrow_and_update().clone();
                        match update {
                            AvatarUpdate::Initial => {}
                            AvatarUpdate::RestoreStatic => {
                                avatar_state.apply_update(None, Instant::now());
                            }
                            AvatarUpdate::Custom(path) => {
                                avatar_state.apply_update(Some(path), Instant::now());
                            }
                        }
                        maybe_start_avatar_upload(
                            &mut con,
                            logged_connected,
                            &mut avatar_state,
                            &events_tx,
                        );
                    } else {
                        break 'outer;
                    }
                }

                _ = send_tick.tick() => {
                    let now = Instant::now();
                    let dt = now.duration_since(send_last_tick);
                    send_last_tick = now;
                    let dt_ms = dt.as_millis();
                    if dt_ms > send_jitter_max_ms {
                        send_jitter_max_ms = dt_ms;
                    }
                    if out_buf.len() > out_buf_max {
                        out_buf_max = out_buf.len();
                    }

                    if let Some(pkt) = out_buf.pop_front() {
                        if !con.can_send_audio() {
                            if last_muted_warn.elapsed() >= Duration::from_secs(3) {
                                last_muted_warn = Instant::now();
                                emit_log(
                                    &events_tx,
                                    3,
                                    "cannot send audio (muted / insufficient talk power / away / input muted)".to_string(),
                                );
                            }
                        } else if let Err(e) = con.send_audio(pkt) {
                            send_audio_errs += 1;
                            emit_log(
                                &events_tx,
                                3,
                                format!("send_audio failed (errs={}): {e}", send_audio_errs),
                            );
                            break 'inner Some(format!("send_audio failed: {e}"));
                        } else {
                            // Flush queued outgoing Opus UDP packet immediately without waiting for event_tick.
                            let mut ctx = Ts3EventLoopContext {
                                logged_connected: &mut logged_connected,
                                avatar_state: &mut avatar_state,
                                avatar_done_tx: &avatar_done_tx,
                                out_buf: &mut out_buf,
                                audio_rx: &mut audio_rx,
                                occupancy_debouncer: &mut occupancy_debouncer,
                                occupancy_next: &mut occupancy_next,
                                status: &status,
                                playback: &playback,
                                ducking: &ducking,
                                auto_pause_enabled,
                                events_tx: &events_tx,
                                last_own_leave_reason: &mut last_own_leave_reason,
                            };
                            if let Some(err) = drain_ts3_events(&mut con, &mut ctx).await {
                                break 'inner Some(err);
                            }
                        }
                    }

                    if now >= diag_next {
                        diag_next = now + Duration::from_secs(5);
                        let msg = format!(
                            "audio_send_diag: out_buf_max={} drops={} send_jitter_max_ms={} send_audio_errs={}",
                            out_buf_max, out_buf_drops, send_jitter_max_ms, send_audio_errs
                        );
                        emit_log(&events_tx, 2, msg.clone());
                        info!("{msg}");
                        out_buf_max = out_buf.len();
                        send_jitter_max_ms = 0;
                        send_audio_errs = 0;
                    }
                }

                msg = notice_rx.recv() => {
                    if let Some((mode, text)) = msg {
                        let target_mode = if mode == 3 { 3 } else { 2 };
                        let mut cmd = OutCommand::new(Direction::C2S, Flags::empty(), PacketType::Command, "sendtextmessage");
                        cmd.write_arg("targetmode", &target_mode);
                        cmd.write_arg("msg", &text);
                        if let Ok(client) = con.get_tsproto_client_mut() {
                            if let Err(e) = client.send_packet(cmd.into_packet()) {
                                break 'inner Some(format!("sendtextmessage failed: {e}"));
                            }
                        }
                    } else {
                        break 'outer;
                    }
                }

                cmd = cmd_rx.recv() => {
                    if let Some(c) = cmd {
                        if let Ok(client) = con.get_tsproto_client_mut() {
                            if let Err(e) = client.send_packet(c.into_packet()) {
                                break 'inner Some(format!("send_packet failed: {e}"));
                            }
                        }
                    } else {
                        break 'outer;
                    }
                }

                pkt = audio_rx.recv() => {
                    if let Some(p) = pkt {
                        if out_buf.len() >= 800 {
                            out_buf.pop_front();
                            out_buf_drops += 1;
                        }
                        out_buf.push_back(p);
                    } else {
                        break 'outer;
                    }
                }
            }
        };

        avatar_state.cancel_in_flight();

        if send_audio_errs > 0 {
            emit_log(
                &events_tx,
                3,
                format!("audio_send_errs_total: {}", send_audio_errs),
            );
        }

        TEAMSPEAK_CONNECTED.store(false, Ordering::SeqCst);
        if logged_connected {
            if let Err(e) = con.disconnect(DisconnectOptions::new()) {
                emit_log(&events_tx, 3, format!("ts3 disconnect failed: {e}"));
            } else {
                let drain = async {
                    con.events().for_each(|_| futures::future::ready(())).await;
                };
                let _ = tokio::time::timeout(Duration::from_millis(500), drain).await;
            }
        }

        if let Ok(mut d) = ducking.lock() {
            d.reset();
        }

        if shutdown_token.is_cancelled() {
            break;
        }

        if logged_connected {
            backoff = Duration::from_secs(1);
        }

        let mut wait = backoff;
        if let Some(msg) = conn_err {
            set_last_connection_error(&msg);
            if msg.contains("ClientTooManyClonesConnected")
                || msg.contains("ConnectFailedBanned")
                || msg.contains("KickServerBan")
                || msg.contains("banned from server")
            {
                wait = std::cmp::max(wait, Duration::from_secs(30));
            }
            warn!("ts3 connection lost: {msg}; retry in {:?}", wait);
            emit_log(&events_tx, 3, format!("ts3 connection lost: {msg}; retry in {:?}", wait));
        } else {
            set_last_connection_error("ts3 disconnected");
            warn!("ts3 disconnected; retry in {:?}", wait);
            emit_log(&events_tx, 3, format!("ts3 disconnected; retry in {:?}", wait));
        }

        tokio::select! {
            _ = tokio::time::sleep(wait) => {}
            _ = shutdown_token.cancelled() => { break; }
        }

        backoff = std::cmp::min(backoff.saturating_mul(2), max_backoff);
    }

    Ok(())
}

async fn send_packet_cancellable(
    tx: &mpsc::Sender<OutPacket>,
    packet: OutPacket,
    cancel: &CancellationToken,
) -> bool {
    tokio::select! {
        biased;
        _ = cancel.cancelled() => false,
        res = tx.send(packet) => res.is_ok(),
    }
}

async fn check_ffmpeg_exit_status(
    child: &mut ChildKillOnDrop,
    cancel: &CancellationToken,
    timeout: Duration,
) -> Result<()> {
    let Some(mut c) = child.child.take() else {
        return Ok(());
    };
    let exit_status = tokio::select! {
        biased;
        _ = cancel.cancelled() => {
            let _ = c.start_kill();
            let _ = c.wait().await;
            return Ok(());
        }
        res = tokio::time::timeout(timeout, c.wait()) => {
            match res {
                Ok(Ok(status)) => status,
                Ok(Err(e)) => {
                    return Err(anyhow!("failed waiting for ffmpeg exit status: {e}"));
                }
                Err(_) => {
                    let _ = c.start_kill();
                    let _ = c.wait().await;
                    return Err(anyhow!("ffmpeg did not exit cleanly after pcm stream ended"));
                }
            }
        }
    };
    if !exit_status.success() {
        return Err(anyhow!("ffmpeg exited with non-zero status: {exit_status}"));
    }
    Ok(())
}

async fn playback_loop(
    source_url: String,
    start_time_s: f64,
    fx_preset: String,
    loudnorm_enabled: bool,
    ts3_audio_tx: mpsc::Sender<OutPacket>,
    mut paused_rx: watch::Receiver<bool>,
    cancel: CancellationToken,
    status: Arc<Mutex<SharedStatus>>,
    ducking: Arc<std::sync::Mutex<VoiceDuckingState>>,
) -> Result<()> {
    let playback_started = Instant::now();
    let start_time_s = if start_time_s.is_finite() {
        start_time_s.max(0.0)
    } else {
        0.0
    };
    let normalized_preset = normalize_fx_preset(&fx_preset);
    info!(
        source_url = %source_url,
        start_time_s = %format!("{start_time_s:.3}"),
        fx_preset = %normalized_preset,
        loudnorm_enabled = loudnorm_enabled,
        "playback starting"
    );

    let ffmpeg_args = build_ffmpeg_args(&source_url, start_time_s, normalized_preset, loudnorm_enabled);
    let mut ffmpeg = tokio::process::Command::new("ffmpeg");
    let child = ffmpeg
        .args(&ffmpeg_args)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| anyhow!("failed to start ffmpeg: {e}"))?;

    let mut child = ChildKillOnDrop::new(child);

    if let Some(stderr) = child.child_mut().stderr.take() {
        let src = source_url.clone();
        tokio::spawn(async move {
            let mut lines = BufReader::new(stderr).lines();
            while let Ok(Some(line)) = lines.next_line().await {
                info!(source_url = %src, "ffmpeg: {line}");
            }
        });
    }

    let mut stdout = child
        .child_mut()
        .stdout
        .take()
        .ok_or_else(|| anyhow!("ffmpeg stdout missing"))?;

    // Encode/send loop must keep a stable 20ms cadence to prevent TS3 jitter buffer underruns.
    // We decouple ffmpeg reads from the send cadence via a small PCM frame queue.
    let max_frames = max_frames_from_config(
        env::var("TSBOT_VOICE_PCM_BUFFER_SECONDS").ok().as_deref(),
    );
    let (pcm_tx, mut pcm_buffer) = PcmBuffer::channel(max_frames);

    let encoder = Encoder::new(
        audiopus::SampleRate::Hz48000,
        audiopus::Channels::Stereo,
        audiopus::Application::Audio,
    )
    .map_err(|e| anyhow!("opus encoder init failed: {e}"))?;

    let frame_samples_per_channel = 48000 / 50;
    let channels = 2usize;
    let bytes_per_sample = 2usize;
    let frame_bytes = frame_samples_per_channel * channels * bytes_per_sample;
    let frame_duration = Duration::from_millis(20);

    let mut pcm = vec![0u8; frame_bytes];
    let mut float_buf = vec![0f32; frame_samples_per_channel * channels];
    let mut opus_out = [0u8; 1275];

    let mut reverb = SimpleReverb::new();
    let bass_cutoff_hz: f32 = 150.0;
    let fs: f32 = 48000.0;
    let bass_alpha: f32 = (2.0 * std::f32::consts::PI * bass_cutoff_hz)
        / (fs + 2.0 * std::f32::consts::PI * bass_cutoff_hz);
    let mut bass_lp_l: f32 = 0.0;
    let mut bass_lp_r: f32 = 0.0;

    // Reader task: continuously read PCM frames from ffmpeg.
    // On EOF or error, it will stop sending and close the channel.
    let reader_cancel = cancel.clone();
    let reader_src = source_url.clone();
    tokio::spawn(async move {
        let mut buf = vec![0u8; frame_bytes];
        loop {
            if reader_cancel.is_cancelled() {
                break;
            }
            let t0 = Instant::now();
            if stdout.read_exact(&mut buf).await.is_err() {
                break;
            }
            let dt = t0.elapsed();
            if dt >= Duration::from_millis(200) {
                warn!(source_url = %reader_src, read_ms = %dt.as_millis(), "ffmpeg pcm read stalled");
            }
            if pcm_tx.send(buf.clone()).await.is_err() {
                break;
            }
        }
    });

    let mut ticker = tokio::time::interval(frame_duration);
    ticker.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
    let mut underruns_total: u64 = 0;
    let mut underruns_window: u64 = 0;
    let mut underruns_consecutive: u64 = 0;
    let mut logged_first_pcm = false;

    let mut last_tick = Instant::now();
    let mut reset_tick_after_pause = false;
    let mut tick_jitter_max_ms: u128 = 0;
    let mut clipped_samples: u64 = 0;
    let mut max_abs_sample: f32 = 0.0;
    let mut diag_next = Instant::now() + Duration::from_secs(5);

    let fade_total_samples_per_channel: usize = 48000 / 1000 * 80;
    let mut fade_pos_samples_per_channel: usize = 0;
    let mut pcm_finished = false;

    'main: loop {
        if cancel.is_cancelled() {
            break;
        }

        while *paused_rx.borrow() {
            reset_tick_after_pause = true;
            tokio::select! {
                _ = cancel.cancelled() => { break 'main; }
                r = paused_rx.changed() => {
                    if r.is_err() {
                        break 'main;
                    }
                }
            }
        }

        if reset_tick_after_pause {
            ticker.reset();
            last_tick = Instant::now();
            reset_tick_after_pause = false;
        }

        tokio::select! {
            _ = cancel.cancelled() => { break; }
            _ = ticker.tick() => {}
        }

        if !logged_first_pcm {
            if pcm_buffer.has_audio() {
                logged_first_pcm = true;
                info!(source_url = %source_url, first_pcm_ms = %playback_started.elapsed().as_millis(), "first pcm frame received");
            } else if playback_started.elapsed() >= Duration::from_secs(5) {
                return Err(anyhow!("no pcm received from ffmpeg"));
            }
        }

        let now = Instant::now();
        let dt = now.duration_since(last_tick);
        last_tick = now;
        let dt_ms = dt.as_millis();
        if dt_ms > tick_jitter_max_ms {
            tick_jitter_max_ms = dt_ms;
        }

        // Prefer real PCM frame; fall back to silence to keep cadence stable.
        // Allow a tiny wait to reduce false underruns when the PCM frame arrives slightly after the tick.
        let got_real_frame = match pcm_buffer.next_frame().await {
            PcmFrame::Audio(frame) => {
                logged_first_pcm = true;
                pcm.copy_from_slice(&frame);
                true
            }
            PcmFrame::Pending => false,
            PcmFrame::Finished => {
                if !logged_first_pcm {
                    return Err(anyhow!("no pcm received from ffmpeg"));
                }
                pcm_finished = true;
                break;
            }
        };

        if got_real_frame {
            underruns_consecutive = 0;
        } else {
            pcm.fill(0);
            underruns_total += 1;
            underruns_window += 1;
            underruns_consecutive += 1;
        }

        // If we keep sending silence for too long, treat it as a playback failure.
        // The backend will auto-skip/delete on Playback ERROR.
        if logged_first_pcm && underruns_consecutive >= 150 {
            return Err(anyhow!(
                "sustained pcm underrun ({} frames, {} ms)",
                underruns_consecutive,
                underruns_consecutive * 20
            ));
        }

        if underruns_total > 0 && underruns_total % 50 == 0 {
            info!(underruns_total = %underruns_total, "playback underrun (sending silence frames to keep cadence)");
        }

        let (vol, fx_pan, fx_width, fx_swap_lr, fx_bass_db, fx_reverb_mix) = {
            let st = status.lock().await;
            let r = (st.volume_percent as f32 / 100.0).clamp(0.0, 2.0);
            let vol = if r <= 1.0 { r.powf(1.6) } else { r };
            (
                vol,
                sanitize_finite_clamp(st.fx_pan, 0.0, -1.0, 1.0),
                sanitize_finite_clamp(st.fx_width, 1.0, 0.0, 3.0),
                st.fx_swap_lr,
                sanitize_finite_clamp(st.fx_bass_db, 0.0, 0.0, 18.0),
                sanitize_finite_clamp(st.fx_reverb_mix, 0.0, 0.0, 1.0),
            )
        };

        for i in 0..(frame_samples_per_channel * channels) {
            let lo = pcm[i * 2];
            let hi = pcm[i * 2 + 1];
            let s = i16::from_le_bytes([lo, hi]) as f32;
            let v = (s / 32768.0) * vol;
            float_buf[i] = v;
        }

        if got_real_frame && fade_pos_samples_per_channel < fade_total_samples_per_channel {
            let denom = fade_total_samples_per_channel as f32;
            for i in 0..frame_samples_per_channel {
                let s = fade_pos_samples_per_channel + i;
                let g = ((s as f32) / denom).clamp(0.0, 1.0);
                let idx = i * 2;
                float_buf[idx] *= g;
                float_buf[idx + 1] *= g;
            }
            fade_pos_samples_per_channel = (fade_pos_samples_per_channel + frame_samples_per_channel)
                .min(fade_total_samples_per_channel);
        }

        let bass_gain = 10.0_f32.powf(fx_bass_db / 20.0);
        if (bass_gain - 1.0).abs() > 0.0001 || fx_reverb_mix > 0.0001 {
            for i in 0..frame_samples_per_channel {
                let idx = i * 2;
                let mut l = float_buf[idx];
                let mut r = float_buf[idx + 1];

                if (bass_gain - 1.0).abs() > 0.0001 {
                    bass_lp_l += bass_alpha * (l - bass_lp_l);
                    bass_lp_r += bass_alpha * (r - bass_lp_r);
                    let low_l = bass_lp_l;
                    let low_r = bass_lp_r;
                    l = (l - low_l) + low_l * bass_gain;
                    r = (r - low_r) + low_r * bass_gain;
                }

                let (l2, r2) = reverb.process_stereo(l, r, fx_reverb_mix);
                float_buf[idx] = l2;
                float_buf[idx + 1] = r2;
            }
        }

        // Apply FX on interleaved stereo: swap, width (mid/side), then pan (balance).
        // Note: pan here is implemented as a simple balance control to keep center gain at 1.0.
        if fx_swap_lr || (fx_width - 1.0).abs() > 0.0001 || fx_pan.abs() > 0.0001 {
            let pan = fx_pan;
            let (lg, rg) = if pan >= 0.0 {
                ((1.0 - pan).clamp(0.0, 1.0), 1.0)
            } else {
                (1.0, (1.0 + pan).clamp(0.0, 1.0))
            };
            for i in 0..frame_samples_per_channel {
                let idx = i * 2;
                let mut l = float_buf[idx];
                let mut r = float_buf[idx + 1];
                if fx_swap_lr {
                    std::mem::swap(&mut l, &mut r);
                }
                if (fx_width - 1.0).abs() > 0.0001 {
                    let m = 0.5 * (l + r);
                    let s = 0.5 * (l - r) * fx_width;
                    l = m + s;
                    r = m - s;
                }
                l *= lg;
                r *= rg;
                float_buf[idx] = l;
                float_buf[idx + 1] = r;

                let a_l = l.abs();
                let a_r = r.abs();
                let a = if a_l > a_r { a_l } else { a_r };
                if a > max_abs_sample {
                    max_abs_sample = a;
                }
                if a_l > 1.0 {
                    clipped_samples += 1;
                }
                if a_r > 1.0 {
                    clipped_samples += 1;
                }
            }
        } else {
            for i in 0..(frame_samples_per_channel * channels) {
                let v = float_buf[i];
                let a = v.abs();
                if a > max_abs_sample {
                    max_abs_sample = a;
                }
                if a > 1.0 {
                    clipped_samples += 1;
                }
            }
        }

        if let Ok(mut d) = ducking.lock() {
            d.apply_to_stereo_frame(&mut float_buf, fs, now);
        }

        let len = encoder
            .encode_float(&float_buf, &mut opus_out)
            .map_err(|e| anyhow!("opus encode failed: {e}"))?;

        let packet = OutAudio::new(&AudioData::C2S {
            id: 0,
            codec: CodecType::OpusMusic,
            data: &opus_out[..len],
        });

        if !send_packet_cancellable(&ts3_audio_tx, packet, &cancel).await {
            if !cancel.is_cancelled() && ts3_audio_tx.is_closed() {
                if let Some(mut c) = child.child.take() {
                    let _ = c.start_kill();
                    let _ = c.wait().await;
                }
                return Err(anyhow!("ts3 audio channel closed"));
            }
            break 'main;
        }

        if now >= diag_next {
            diag_next = now + Duration::from_secs(5);
            if underruns_window > 0 || clipped_samples > 0 || tick_jitter_max_ms > 25 {
                warn!(
                    source_url = %source_url,
                    underruns_total = %underruns_total,
                    underruns_window = %underruns_window,
                    tick_jitter_max_ms = %tick_jitter_max_ms,
                    clipped_samples = %clipped_samples,
                    max_abs_sample = %max_abs_sample,
                    "audio_encode_diag"
                );
            } else {
                info!(
                    source_url = %source_url,
                    underruns_total = %underruns_total,
                    underruns_window = %underruns_window,
                    tick_jitter_max_ms = %tick_jitter_max_ms,
                    clipped_samples = %clipped_samples,
                    max_abs_sample = %max_abs_sample,
                    "audio_encode_diag"
                );
            }
            tick_jitter_max_ms = 0;
            clipped_samples = 0;
            max_abs_sample = 0.0;
            underruns_window = 0;
        }
    }

    // Signal end-of-stream to clients (flush/stop decoder).
    let eos = OutAudio::new(&AudioData::C2S {
        id: 0,
        codec: CodecType::OpusMusic,
        data: &[],
    });
    if cancel.is_cancelled() {
        let _ = ts3_audio_tx.try_send(eos);
    } else {
        let _ = send_packet_cancellable(&ts3_audio_tx, eos, &cancel).await;
    }

    if pcm_finished && !cancel.is_cancelled() {
        check_ffmpeg_exit_status(&mut child, &cancel, FFMPEG_EXIT_WAIT_TIMEOUT).await?;
    } else if let Some(mut c) = child.child.take() {
        let _ = c.start_kill();
        let _ = c.wait().await;
    }
    Ok(())
}

#[tokio::main]
async fn main() -> Result<()> {
    let initial_config = load_voice_config();
    logger::init_logger();

    let addr = env::args().nth(1).unwrap_or_else(|| "127.0.0.1:50051".to_string());

    let (ts3_audio_tx, ts3_audio_rx) = mpsc::channel::<OutPacket>(200);
    let (ts3_notice_tx, ts3_notice_rx) = mpsc::channel::<(i32, String)>(50);
    let (ts3_cmd_tx, ts3_cmd_rx) = mpsc::channel::<OutCommand>(50);
    let (ts3_avatar_tx, ts3_avatar_rx) = watch::channel::<AvatarUpdate>(AvatarUpdate::Initial);

    let (events_tx, _events_rx) = broadcast::channel::<voicev1::Event>(512);

    // Create shutdown signal handler
    let shutdown_token = CancellationToken::new();
    let shutdown_token_clone = shutdown_token.clone();
    
    tokio::spawn(async move {
        tokio::signal::ctrl_c().await.expect("Failed to listen for ctrl+c");
        info!("Received Ctrl+C, shutting down gracefully...");
        shutdown_token_clone.cancel();
    });

    {
        let shutdown_token = shutdown_token.clone();
        let config_path = voice_config_path();
        tokio::spawn(async move {
            let baseline = initial_config;
            loop {
                tokio::time::sleep(Duration::from_millis(1500)).await;
                if shutdown_token.is_cancelled() {
                    return;
                }
                let current = fs::read(&config_path).unwrap_or_default();
                if current != baseline {
                    info!(path = %config_path.display(), "voice configuration changed; restarting service");
                    CONFIG_RESTART_REQUESTED.store(true, Ordering::SeqCst);
                    shutdown_token.cancel();
                    return;
                }
            }
        });
    }

    let persist_file = resolve_repo_relative(&get_env("TSBOT_VOICE_STATE_FILE", "./logs/voice_state.json"));

    let mut init_status = SharedStatus::idle();

    if let Some(ps) = load_persisted_voice_state(&persist_file) {
        init_status.volume_percent = ps.volume_percent.clamp(0, 200);
        init_status.fx_pan = sanitize_finite_clamp(ps.fx_pan, 0.0, -1.0, 1.0);
        init_status.fx_width = sanitize_finite_clamp(ps.fx_width, 1.0, 0.0, 3.0);
        init_status.fx_swap_lr = ps.fx_swap_lr;
        init_status.fx_bass_db = sanitize_finite_clamp(ps.fx_bass_db, 0.0, 0.0, 18.0);
        init_status.fx_reverb_mix = sanitize_finite_clamp(ps.fx_reverb_mix, 0.0, 0.0, 1.0);
        init_status.fx_preset = normalize_fx_preset(&ps.fx_preset).to_string();
    }

    let shared_status = Arc::new(Mutex::new(init_status));
    let shared_playback = Arc::new(Mutex::new(None));
    let ducking_cfg = ducking_config_from_env();
    let loudnorm_enabled = env_flag("TSBOT_VOICE_LOUDNORM_ENABLED");
    let shared_ducking = Arc::new(std::sync::Mutex::new(VoiceDuckingState::new(ducking_cfg)));
    info!(
        ducking_enabled = ducking_cfg.enabled,
        ducking_volume_percent = ducking_cfg.volume_percent,
        auto_pause_empty_channel = env_flag("TSBOT_VOICE_AUTO_PAUSE_EMPTY_CHANNEL"),
        loudnorm_enabled = loudnorm_enabled,
        avatar_enabled = env_flag_default("TSBOT_TS3_AVATAR_ENABLED", true),
        dynamic_cover_avatar = env_flag("TSBOT_TS3_DYNAMIC_COVER_AVATAR"),
        "voice behavior flags loaded"
    );

    let ts3_task = {
        let status_clone = shared_status.clone();
        let playback_clone = shared_playback.clone();
        let ducking_clone = shared_ducking.clone();
        let events_tx_clone = events_tx.clone();
        let shutdown_token_clone = shutdown_token.clone();
        tokio::spawn(async move {
            if let Err(e) = ts3_actor(
                ts3_audio_rx,
                ts3_notice_rx,
                ts3_cmd_rx,
                ts3_avatar_rx,
                status_clone,
                playback_clone,
                ducking_clone,
                events_tx_clone,
                shutdown_token_clone,
            )
            .await
            {
                set_last_connection_error(format!("ts3 actor exited: {e}"));
                error!(%e, "ts3 actor exited");
            }
            TEAMSPEAK_CONNECTED.store(false, Ordering::SeqCst);
        })
    };

    let (persist_tx, mut persist_rx) = mpsc::channel::<PersistedVoiceState>(32);
    {
        let persist_file = persist_file.clone();
        tokio::spawn(async move {
            let mut pending: Option<PersistedVoiceState> = None;
            let mut debounce: Option<Pin<Box<tokio::time::Sleep>>> = None;

            loop {
                tokio::select! {
                    r = persist_rx.recv() => {
                        match r {
                            Some(st) => {
                                pending = Some(st);
                                debounce = Some(Box::pin(tokio::time::sleep(Duration::from_millis(200))));
                            }
                            None => {
                                break;
                            }
                        }
                    }
                    _ = async {
                        if let Some(t) = debounce.as_mut() {
                            t.as_mut().await;
                        } else {
                            futures::future::pending::<()>().await;
                        }
                    } => {
                        if let Some(st) = pending.take() {
                            debounce = None;
                            if let Some(parent) = persist_file.parent() {
                                let _ = tokio::fs::create_dir_all(parent).await;
                            }
                            if let Ok(s) = serde_json::to_string_pretty(&st) {
                                let _ = tokio::fs::write(&persist_file, s).await;
                            }
                        }
                    }
                }
            }

            if let Some(st) = pending.take() {
                if let Some(parent) = persist_file.parent() {
                    let _ = tokio::fs::create_dir_all(parent).await;
                }
                if let Ok(s) = serde_json::to_string_pretty(&st) {
                    let _ = tokio::fs::write(&persist_file, s).await;
                }
            }
        });
    }

    let svc = VoiceServiceImpl {
        status: shared_status,
        playback: shared_playback,
        ducking: shared_ducking,
        loudnorm_enabled,
        ts3_audio_tx,
        ts3_notice_tx,
        ts3_cmd_tx,
        ts3_avatar_tx,
        events_tx,
        persist_tx,
    };

    let addr: std::net::SocketAddr = addr.parse()?;
    let listener = tokio::net::TcpListener::bind(addr)
        .await
        .map_err(|e| anyhow!("grpc listen failed on {addr}: {e}"))?;

    info!("voice-service listening on {}", listener.local_addr()?);

    let server = tonic::transport::Server::builder()
        .add_service(VoiceServiceServer::new(svc.clone()))
        .serve_with_incoming_shutdown(
            TcpListenerStream::new(listener),
            shutdown_token.cancelled()
        );

    tokio::select! {
        result = server => {
            if let Err(e) = result {
                error!("gRPC server failed: {e:?}");
            }
        }
        _ = shutdown_token.cancelled() => {
            info!("Server shutting down...");
        }
    }

    // Always cancel shutdown_token (e.g. if gRPC server exited with an error) so ts3_task cannot hang.
    shutdown_token.cancel();

    // Stop active playback (and cleanly terminate any running ffmpeg child) before waiting or exec hot-reload.
    svc.stop_internal().await;

    // Wait for TS3 task to finish
    if let Err(e) = ts3_task.await {
        error!("Failed to wait for TS3 task: {e}");
    }

    info!("Voice service shutdown complete");
    if CONFIG_RESTART_REQUESTED.load(Ordering::SeqCst) {
        let executable = env::current_exe()?;
        let args: Vec<String> = env::args().skip(1).collect();
        info!("Starting voice-service again with the updated configuration");
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            let error = Command::new(executable).args(args).exec();
            return Err(anyhow!("failed to restart voice-service: {error}"));
        }
        #[cfg(not(unix))]
        {
            Command::new(executable).args(args).spawn()?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod main_tests {
    use super::*;

    #[test]
    fn teamspeak_chat_drops_own_status_echo_without_a_unique_id() {
        let own_client = ClientId(42);
        let invoker = Invoker {
            id: own_client,
            name: "Music Bot".to_string(),
            uid: None,
        };

        for target in [MessageTarget::Channel, MessageTarget::Server] {
            assert!(teamspeak_chat_event(
                Some(own_client),
                target,
                invoker.clone(),
                "当前: Track\n状态: STATE_PLAYING".to_string(),
            )
            .is_none());
        }
    }

    #[test]
    fn teamspeak_chat_forwards_status_from_another_client_with_the_same_name() {
        let event = teamspeak_chat_event(
            Some(ClientId(42)),
            MessageTarget::Channel,
            Invoker {
                id: ClientId(43),
                name: "Music Bot".to_string(),
                uid: None,
            },
            "status".to_string(),
        )
        .expect("another client's command is forwarded");

        assert_eq!(event.invoker_name, "Music Bot");
        assert_eq!(event.target_mode, 2);
        assert_eq!(event.message, "status");
    }

    #[test]
    fn teamspeak_chat_forwards_when_the_connection_state_is_unavailable() {
        // Losing a command because `get_state` failed would be worse than the
        // echo this guard exists to drop, so an unknown sender is forwarded.
        let event = teamspeak_chat_event(
            None,
            MessageTarget::Channel,
            Invoker {
                id: ClientId(42),
                name: "Music Bot".to_string(),
                uid: None,
            },
            "status".to_string(),
        )
        .expect("a message is forwarded when the own client id is unknown");

        assert_eq!(event.target_mode, 2);
        assert_eq!(event.message, "status");
    }

    #[test]
    fn teamspeak_chat_drops_an_own_poke_echo() {
        assert!(teamspeak_chat_event(
            Some(ClientId(42)),
            MessageTarget::Poke(ClientId(43)),
            Invoker {
                id: ClientId(42),
                name: "Music Bot".to_string(),
                uid: None,
            },
            "status".to_string(),
        )
        .is_none());
    }

    #[test]
    fn teamspeak_chat_maps_a_private_message_and_keeps_the_unique_id() {
        let event = teamspeak_chat_event(
            Some(ClientId(42)),
            MessageTarget::Client(ClientId(43)),
            Invoker {
                id: ClientId(43),
                name: "Listener".to_string(),
                uid: Some(tsclientlib::UidBuf(b"unique-id".to_vec())),
            },
            "status".to_string(),
        )
        .expect("a private command is forwarded");

        assert_eq!(event.target_mode, 1);
        assert_eq!(event.invoker_name, "Listener");
        assert!(
            !event.invoker_unique_id.is_empty(),
            "a known unique id must reach the backend for playlist attribution"
        );
    }

    #[test]
    fn truncate_utf8_preserves_multibyte_boundaries() {
        assert_eq!(truncate_utf8("hello", 10), "hello");
        assert_eq!(truncate_utf8("hello", 3), "hel");
        assert_eq!(truncate_utf8("hello", 0), "");

        // 3-byte UTF-8 CJK characters: cutting inside a character must back up to a valid boundary.
        let cjk = "中文测试".repeat(80); // 4 * 3 * 80 = 960 bytes
        for limit in [0usize, 1, 2, 3, 4, 5, 598, 599, 600, 601] {
            let sliced = truncate_utf8(&cjk, limit);
            assert!(sliced.len() <= limit);
            assert!(cjk.starts_with(sliced));
        }
        let with_ellipsis = truncate_utf8_with_ellipsis(&cjk, 601);
        assert!(with_ellipsis.ends_with("..."));
        assert_eq!(with_ellipsis.len(), 600 + 3);

        // 4-byte UTF-8 emojis.
        let emoji = "🎵".repeat(200); // 800 bytes
        assert_eq!(truncate_utf8(&emoji, 1), "");
        assert_eq!(truncate_utf8(&emoji, 3), "");
        assert_eq!(truncate_utf8(&emoji, 4), "🎵");
        assert_eq!(truncate_utf8(&emoji, 601).len(), 600);
        assert_eq!(truncate_utf8_with_ellipsis("短", 600), "短");
    }

    #[test]
    fn connected_reset_guard_resets_on_drop_and_panic_unwind() {
        let connected = AtomicBool::new(true);
        {
            let _guard = ConnectedResetGuard(&connected);
            assert!(connected.load(Ordering::SeqCst));
        }
        assert!(!connected.load(Ordering::SeqCst));

        connected.store(true, Ordering::SeqCst);
        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let _guard = ConnectedResetGuard(&connected);
            panic!("simulated ts3_actor panic");
        }));
        assert!(result.is_err());
        assert!(!connected.load(Ordering::SeqCst));
    }

    #[tokio::test]
    async fn send_packet_cancellable_exits_immediately_when_channel_full() {
        let (tx, _rx) = mpsc::channel::<OutPacket>(1);
        let pkt = OutAudio::new(&AudioData::C2S {
            id: 0,
            codec: CodecType::OpusMusic,
            data: &[1, 2, 3],
        });
        tx.send(pkt).await.unwrap();

        let cancel = CancellationToken::new();
        let cancel_clone = cancel.clone();
        tokio::spawn(async move {
            tokio::time::sleep(Duration::from_millis(20)).await;
            cancel_clone.cancel();
        });

        let pkt2 = OutAudio::new(&AudioData::C2S {
            id: 0,
            codec: CodecType::OpusMusic,
            data: &[4, 5, 6],
        });
        let started = Instant::now();
        let sent = send_packet_cancellable(&tx, pkt2, &cancel).await;
        assert!(!sent);
        assert!(started.elapsed() < Duration::from_secs(1));
    }

    fn spawn_exit_child(code: i32) -> ChildKillOnDrop {
        #[cfg(windows)]
        let mut cmd = {
            let mut c = tokio::process::Command::new("cmd");
            c.arg("/C").arg(format!("exit {code}"));
            c
        };
        #[cfg(not(windows))]
        let mut cmd = {
            let mut c = tokio::process::Command::new("sh");
            c.arg("-c").arg(format!("exit {code}"));
            c
        };
        cmd.stdout(Stdio::null()).stderr(Stdio::null());
        ChildKillOnDrop::new(cmd.spawn().expect("spawn exit helper"))
    }

    #[tokio::test]
    async fn check_ffmpeg_exit_status_distinguishes_zero_and_nonzero_exit() {
        let cancel = CancellationToken::new();

        let mut ok_child = spawn_exit_child(0);
        check_ffmpeg_exit_status(&mut ok_child, &cancel, Duration::from_secs(3))
            .await
            .expect("zero exit should succeed");

        let mut err_child = spawn_exit_child(1);
        let err = check_ffmpeg_exit_status(&mut err_child, &cancel, Duration::from_secs(3))
            .await
            .expect_err("non-zero exit should return error");
        assert!(
            err.to_string().contains("non-zero"),
            "unexpected error: {err}"
        );
    }

    #[test]
    fn sanitize_finite_clamp_rejects_non_finite_and_clamps_finite() {
        assert_eq!(sanitize_finite_clamp(0.25, 0.0, -1.0, 1.0), 0.25);
        assert_eq!(sanitize_finite_clamp(-5.0, 0.0, -1.0, 1.0), -1.0);
        assert_eq!(sanitize_finite_clamp(5.0, 0.0, -1.0, 1.0), 1.0);

        for bad in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert_eq!(sanitize_finite_clamp(bad, 0.0, -1.0, 1.0), 0.0);
            assert_eq!(sanitize_finite_clamp(bad, 1.0, 0.0, 3.0), 1.0);
            assert_eq!(sanitize_finite_clamp(bad, 0.0, 0.0, 18.0), 0.0);
            assert_eq!(sanitize_finite_clamp(bad, 0.0, 0.0, 1.0), 0.0);
        }
    }

    #[tokio::test]
    async fn set_audio_fx_sanitizes_nan_and_inf_to_safe_defaults() {
        let status = Arc::new(Mutex::new(SharedStatus::idle()));
        let playback = Arc::new(Mutex::new(None));
        let ducking = Arc::new(std::sync::Mutex::new(VoiceDuckingState::new(
            VoiceDuckingConfig::default(),
        )));
        let (ts3_audio_tx, _ts3_audio_rx) = mpsc::channel::<OutPacket>(4);
        let (ts3_notice_tx, _ts3_notice_rx) = mpsc::channel::<(i32, String)>(4);
        let (ts3_cmd_tx, _ts3_cmd_rx) = mpsc::channel::<OutCommand>(4);
        let (ts3_avatar_tx, _ts3_avatar_rx) = watch::channel(AvatarUpdate::Initial);
        let (events_tx, _events_rx) = broadcast::channel::<voicev1::Event>(16);
        let (persist_tx, mut persist_rx) = mpsc::channel::<PersistedVoiceState>(4);

        let svc = VoiceServiceImpl {
            status: status.clone(),
            playback,
            ducking,
            loudnorm_enabled: false,
            ts3_audio_tx,
            ts3_notice_tx,
            ts3_cmd_tx,
            ts3_avatar_tx,
            events_tx,
            persist_tx,
        };

        let resp = svc
            .set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
                pan: Some(f32::NAN),
                width: Some(f32::INFINITY),
                swap_lr: Some(true),
                bass_db: Some(f32::NEG_INFINITY),
                reverb_mix: Some(f32::NAN),
                preset: None,
            }))
            .await
            .expect("set_audio_fx should succeed");
        assert!(resp.into_inner().ok);

        let st = status.lock().await;
        assert_eq!(st.fx_pan, 0.0);
        assert_eq!(st.fx_width, 1.0);
        assert!(st.fx_swap_lr);
        assert_eq!(st.fx_bass_db, 0.0);
        assert_eq!(st.fx_reverb_mix, 0.0);
        assert_eq!(st.fx_preset, "none");
        drop(st);

        let persisted = persist_rx
            .try_recv()
            .expect("persisted snapshot should be queued");
        let serialized =
            serde_json::to_string(&persisted).expect("sanitized FX state must serialize to JSON");
        assert!(serialized.contains("\"fx_width\":1.0"));
        assert!(serialized.contains("\"fx_preset\":\"none\""));
    }

    #[test]
    fn persisted_voice_state_deserializes_legacy_json_without_preset() {
        let legacy_json = r#"{
            "volume_percent": 85,
            "fx_pan": -0.25,
            "fx_width": 1.4,
            "fx_swap_lr": true,
            "fx_bass_db": 6.0,
            "fx_reverb_mix": 0.3
        }"#;
        let state: PersistedVoiceState =
            serde_json::from_str(legacy_json).expect("legacy voice_state.json must deserialize");
        assert_eq!(state.volume_percent, 85);
        assert_eq!(state.fx_pan, -0.25);
        assert_eq!(state.fx_width, 1.4);
        assert!(state.fx_swap_lr);
        assert_eq!(state.fx_bass_db, 6.0);
        assert_eq!(state.fx_reverb_mix, 0.3);
        assert_eq!(state.fx_preset, "none");

        // Supports canonical fx_preset field.
        let with_fx_preset = r#"{"volume_percent": 90, "fx_preset": "nightcore"}"#;
        let state2: PersistedVoiceState =
            serde_json::from_str(with_fx_preset).expect("fx_preset JSON must deserialize");
        assert_eq!(state2.fx_preset, "nightcore");

        // Also accepts legacy/alias `preset` field name.
        let with_alias = r#"{"volume_percent": 90, "preset": "Vaporwave"}"#;
        let state3: PersistedVoiceState =
            serde_json::from_str(with_alias).expect("preset alias JSON must deserialize");
        assert_eq!(normalize_fx_preset(&state3.fx_preset), "vaporwave");
    }

    #[tokio::test]
    async fn set_and_get_audio_fx_normalizes_and_persists_preset() {
        let status = Arc::new(Mutex::new(SharedStatus::idle()));
        let playback = Arc::new(Mutex::new(None));
        let ducking = Arc::new(std::sync::Mutex::new(VoiceDuckingState::new(
            VoiceDuckingConfig::default(),
        )));
        let (ts3_audio_tx, _ts3_audio_rx) = mpsc::channel::<OutPacket>(4);
        let (ts3_notice_tx, _ts3_notice_rx) = mpsc::channel::<(i32, String)>(4);
        let (ts3_cmd_tx, _ts3_cmd_rx) = mpsc::channel::<OutCommand>(4);
        let (ts3_avatar_tx, _ts3_avatar_rx) = watch::channel(AvatarUpdate::Initial);
        let (events_tx, _events_rx) = broadcast::channel::<voicev1::Event>(16);
        let (persist_tx, mut persist_rx) = mpsc::channel::<PersistedVoiceState>(4);

        let svc = VoiceServiceImpl {
            status: status.clone(),
            playback,
            ducking,
            loudnorm_enabled: true,
            ts3_audio_tx,
            ts3_notice_tx,
            ts3_cmd_tx,
            ts3_avatar_tx,
            events_tx,
            persist_tx,
        };

        let initial = svc
            .get_audio_fx(Request::new(voicev1::Empty {}))
            .await
            .unwrap()
            .into_inner();
        assert_eq!(initial.preset, "none");

        svc.set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
            pan: None,
            width: None,
            swap_lr: None,
            bass_db: None,
            reverb_mix: None,
            preset: Some("  Slowed_Reverb ".to_string()),
        }))
        .await
        .unwrap();

        let updated = svc
            .get_audio_fx(Request::new(voicev1::Empty {}))
            .await
            .unwrap()
            .into_inner();
        assert_eq!(updated.preset, "slowed_reverb");
        assert_eq!(persist_rx.try_recv().unwrap().fx_preset, "slowed_reverb");

        // Unknown preset normalizes cleanly back to "none".
        svc.set_audio_fx(Request::new(voicev1::SetAudioFxRequest {
            pan: None,
            width: None,
            swap_lr: None,
            bass_db: None,
            reverb_mix: None,
            preset: Some("does_not_exist".to_string()),
        }))
        .await
        .unwrap();

        let fallback = svc
            .get_audio_fx(Request::new(voicev1::Empty {}))
            .await
            .unwrap()
            .into_inner();
        assert_eq!(fallback.preset, "none");
        assert_eq!(persist_rx.try_recv().unwrap().fx_preset, "none");
    }

    #[tokio::test]
    async fn apply_channel_occupancy_fast_returns_without_locking_when_disabled() {
        let status = Arc::new(Mutex::new(SharedStatus::idle()));
        let playback: Arc<Mutex<Option<PlaybackControl>>> = Arc::new(Mutex::new(None));
        let (events_tx, _events_rx) = broadcast::channel::<voicev1::Event>(16);

        // Hold both mutexes to prove disabled auto-pause never awaits playback or status locks.
        let _playback_guard = playback.lock().await;
        let _status_guard = status.lock().await;

        tokio::time::timeout(
            Duration::from_millis(200),
            apply_channel_occupancy(0, &status, &playback, false, &events_tx),
        )
        .await
        .expect("apply_channel_occupancy should fast-return without locking when disabled");
    }

    #[test]
    fn should_apply_avatar_upload_result_rejects_stale_epochs_and_done_state() {
        assert!(should_apply_avatar_upload_result(1, 1, false));
        assert!(!should_apply_avatar_upload_result(1, 2, false));
        assert!(!should_apply_avatar_upload_result(2, 1, false));
        assert!(!should_apply_avatar_upload_result(1, 1, true));
    }

    static AVATAR_ENV_LOCK: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

    struct EnvRestoreGuard {
        saved: Vec<(String, Option<std::ffi::OsString>)>,
    }

    impl EnvRestoreGuard {
        fn new() -> Self {
            Self { saved: Vec::new() }
        }

        fn set(&mut self, key: &str, value: Option<&str>) {
            if !self.saved.iter().any(|(k, _)| k == key) {
                self.saved.push((key.to_string(), env::var_os(key)));
            }
            match value {
                Some(v) => env::set_var(key, v),
                None => env::remove_var(key),
            }
        }
    }

    impl Drop for EnvRestoreGuard {
        fn drop(&mut self) {
            for (k, v) in self.saved.iter().rev() {
                match v {
                    Some(prev) => env::set_var(k, prev),
                    None => env::remove_var(k),
                }
            }
        }
    }

    struct TempDirGuard(PathBuf);

    impl TempDirGuard {
        fn new(label: &str) -> Self {
            use std::sync::atomic::AtomicU64;
            static COUNTER: AtomicU64 = AtomicU64::new(1);
            let n = COUNTER.fetch_add(1, Ordering::Relaxed);
            let dir = env::temp_dir().join(format!(
                "tsbot-voice-avatar-{label}-{}-{n}",
                std::process::id()
            ));
            fs::create_dir_all(&dir).expect("create temp test dir");
            Self(dir)
        }
    }

    impl Drop for TempDirGuard {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn env_flag_default_respects_defaults_and_boolean_strings() {
        let _lock = AVATAR_ENV_LOCK.blocking_lock();
        let mut env_guard = EnvRestoreGuard::new();
        let key = "TSBOT_TEST_AVATAR_FLAG_DEFAULT";

        env_guard.set(key, None);
        assert!(env_flag_default(key, true));
        assert!(!env_flag_default(key, false));

        env_guard.set(key, Some(""));
        assert!(env_flag_default(key, true));
        assert!(!env_flag_default(key, false));

        env_guard.set(key, Some("   "));
        assert!(env_flag_default(key, true));
        assert!(!env_flag_default(key, false));

        for falsy in ["0", "false", "FALSE", "off", "no", "  No "] {
            env_guard.set(key, Some(falsy));
            assert!(!env_flag_default(key, true), "expected false for {falsy:?}");
            assert!(!env_flag_default(key, false), "expected false for {falsy:?}");
        }

        for truthy in ["1", "true", "TRUE", "on", "yes", "  Yes "] {
            env_guard.set(key, Some(truthy));
            assert!(env_flag_default(key, true), "expected true for {truthy:?}");
            assert!(env_flag_default(key, false), "expected true for {truthy:?}");
        }
    }

    #[test]
    fn resolve_avatar_path_from_env_respects_avatar_enabled_flag() {
        let _lock = AVATAR_ENV_LOCK.blocking_lock();
        let mut env_guard = EnvRestoreGuard::new();
        env_guard.set("TSBOT_TS3_AVATAR_FILE", Some("./data/uploads/teamspeak-avatar"));
        env_guard.set("TSBOT_TS3_AVATAR_DIR", Some("./avatars"));

        // Absent or empty defaults to enabled.
        env_guard.set("TSBOT_TS3_AVATAR_ENABLED", None);
        assert!(resolve_avatar_path_from_env().is_some());

        env_guard.set("TSBOT_TS3_AVATAR_ENABLED", Some(""));
        assert!(resolve_avatar_path_from_env().is_some());

        env_guard.set("TSBOT_TS3_AVATAR_ENABLED", Some("true"));
        assert!(resolve_avatar_path_from_env().is_some());

        // Disabled returns None even when file/dir are configured.
        for disabled in ["0", "false", "off", "no"] {
            env_guard.set("TSBOT_TS3_AVATAR_ENABLED", Some(disabled));
            assert!(
                resolve_avatar_path_from_env().is_none(),
                "expected None when TSBOT_TS3_AVATAR_ENABLED={disabled}"
            );
        }
    }

    #[test]
    fn validate_dynamic_avatar_path_allows_shared_dir_and_blocks_traversal_and_missing() {
        let _lock = AVATAR_ENV_LOCK.blocking_lock();
        let mut env_guard = EnvRestoreGuard::new();
        let root = TempDirGuard::new("validate");
        let logs_dir = root.0.join("logs");
        let uploads_dir = root.0.join("uploads");
        let outside_dir = root.0.join("outside");
        fs::create_dir_all(&logs_dir).unwrap();
        fs::create_dir_all(&uploads_dir).unwrap();
        fs::create_dir_all(&outside_dir).unwrap();

        let cfg_file = logs_dir.join("voice-service.json");
        let cover_file = logs_dir.join("ts3-cover-avatar.jpg");
        let static_file = uploads_dir.join("teamspeak-avatar");
        let outside_file = outside_dir.join("secret.jpg");
        fs::write(&cover_file, b"\xff\xd8\xff\xe0test-cover").unwrap();
        fs::write(&static_file, b"\x89PNG\r\n\x1a\ntest-static").unwrap();
        fs::write(&outside_file, b"\xff\xd8\xff\xe0outside").unwrap();

        env_guard.set("TSBOT_VOICE_CONFIG_FILE", Some(cfg_file.to_str().unwrap()));
        env_guard.set("TSBOT_TS3_AVATAR_FILE", Some(static_file.to_str().unwrap()));
        env_guard.set("TSBOT_TS3_AVATAR_DIR", None);

        // Valid image inside allowed logs/ dir is accepted.
        let validated = validate_dynamic_avatar_path(cover_file.to_str().unwrap())
            .expect("valid image inside logs dir must be accepted");
        assert_eq!(validated, fs::canonicalize(&cover_file).unwrap());

        // Valid image inside configured TSBOT_TS3_AVATAR_FILE parent dir is also accepted.
        let validated_static = validate_dynamic_avatar_path(static_file.to_str().unwrap())
            .expect("valid image inside static avatar parent dir must be accepted");
        assert_eq!(validated_static, fs::canonicalize(&static_file).unwrap());

        // Non-existent file is rejected.
        let missing = logs_dir.join("does-not-exist.jpg");
        assert!(validate_dynamic_avatar_path(missing.to_str().unwrap()).is_err());

        // Directory itself is rejected.
        assert!(validate_dynamic_avatar_path(logs_dir.to_str().unwrap()).is_err());

        // Direct path outside allowed dirs is rejected.
        assert!(validate_dynamic_avatar_path(outside_file.to_str().unwrap()).is_err());

        // Path traversal escaping logs/ into outside/ is rejected.
        let traversal = logs_dir.join("..").join("outside").join("secret.jpg");
        assert!(validate_dynamic_avatar_path(traversal.to_str().unwrap()).is_err());
    }

    #[tokio::test]
    async fn set_avatar_rpc_handles_disabled_invalid_valid_and_restore_paths() {
        let _lock = AVATAR_ENV_LOCK.lock().await;
        let mut env_guard = EnvRestoreGuard::new();
        let root = TempDirGuard::new("rpc");
        let logs_dir = root.0.join("logs");
        let outside_dir = root.0.join("outside");
        fs::create_dir_all(&logs_dir).unwrap();
        fs::create_dir_all(&outside_dir).unwrap();

        let cfg_file = logs_dir.join("voice-service.json");
        let cover_file = logs_dir.join("ts3-cover-avatar.jpg");
        let outside_file = outside_dir.join("secret.jpg");
        fs::write(&cover_file, b"\xff\xd8\xff\xe0cover").unwrap();
        fs::write(&outside_file, b"\xff\xd8\xff\xe0outside").unwrap();

        env_guard.set("TSBOT_VOICE_CONFIG_FILE", Some(cfg_file.to_str().unwrap()));
        env_guard.set("TSBOT_TS3_AVATAR_FILE", None);
        env_guard.set("TSBOT_TS3_AVATAR_DIR", None);

        let status = Arc::new(Mutex::new(SharedStatus::idle()));
        let playback = Arc::new(Mutex::new(None));
        let ducking = Arc::new(std::sync::Mutex::new(VoiceDuckingState::new(
            VoiceDuckingConfig::default(),
        )));
        let (ts3_audio_tx, _ts3_audio_rx) = mpsc::channel::<OutPacket>(4);
        let (ts3_notice_tx, _ts3_notice_rx) = mpsc::channel::<(i32, String)>(4);
        let (ts3_cmd_tx, _ts3_cmd_rx) = mpsc::channel::<OutCommand>(4);
        let (ts3_avatar_tx, mut ts3_avatar_rx) = watch::channel(AvatarUpdate::Initial);
        let (events_tx, _events_rx) = broadcast::channel::<voicev1::Event>(16);
        let (persist_tx, _persist_rx) = mpsc::channel::<PersistedVoiceState>(4);

        let svc = VoiceServiceImpl {
            status,
            playback,
            ducking,
            loudnorm_enabled: false,
            ts3_audio_tx,
            ts3_notice_tx,
            ts3_cmd_tx,
            ts3_avatar_tx,
            events_tx,
            persist_tx,
        };

        // 1. Disabled by default (TSBOT_TS3_DYNAMIC_COVER_AVATAR unset) -> ok: true, no signal sent.
        env_guard.set("TSBOT_TS3_AVATAR_ENABLED", None);
        env_guard.set("TSBOT_TS3_DYNAMIC_COVER_AVATAR", None);
        let resp = svc
            .set_avatar(Request::new(voicev1::SetAvatarRequest {
                file_path: outside_file.to_string_lossy().into_owned(),
            }))
            .await
            .unwrap()
            .into_inner();
        assert!(resp.ok);
        assert_eq!(resp.message, "dynamic avatar disabled");
        assert!(!ts3_avatar_rx.has_changed().unwrap());

        // 2. Dynamic enabled, but master TSBOT_TS3_AVATAR_ENABLED=0 -> ok: true, no signal sent.
        env_guard.set("TSBOT_TS3_AVATAR_ENABLED", Some("0"));
        env_guard.set("TSBOT_TS3_DYNAMIC_COVER_AVATAR", Some("1"));
        let resp = svc
            .set_avatar(Request::new(voicev1::SetAvatarRequest {
                file_path: cover_file.to_string_lossy().into_owned(),
            }))
            .await
            .unwrap()
            .into_inner();
        assert!(resp.ok);
        assert_eq!(resp.message, "dynamic avatar disabled");
        assert!(!ts3_avatar_rx.has_changed().unwrap());

        // 3. Enabled (master unset defaults to true, dynamic=true) -> outside path rejected.
        env_guard.set("TSBOT_TS3_AVATAR_ENABLED", None);
        env_guard.set("TSBOT_TS3_DYNAMIC_COVER_AVATAR", Some("true"));
        let resp = svc
            .set_avatar(Request::new(voicev1::SetAvatarRequest {
                file_path: outside_file.to_string_lossy().into_owned(),
            }))
            .await
            .unwrap()
            .into_inner();
        assert!(!resp.ok);
        assert!(!ts3_avatar_rx.has_changed().unwrap());

        // 4. Valid file inside allowed dir is canonicalized and queued.
        let resp = svc
            .set_avatar(Request::new(voicev1::SetAvatarRequest {
                file_path: cover_file.to_string_lossy().into_owned(),
            }))
            .await
            .unwrap()
            .into_inner();
        assert!(resp.ok);
        assert!(ts3_avatar_rx.has_changed().unwrap());
        assert_eq!(
            *ts3_avatar_rx.borrow_and_update(),
            AvatarUpdate::Custom(fs::canonicalize(&cover_file).unwrap())
        );

        // 5. Empty path queues static avatar restoration.
        let resp = svc
            .set_avatar(Request::new(voicev1::SetAvatarRequest {
                file_path: "   ".to_string(),
            }))
            .await
            .unwrap()
            .into_inner();
        assert!(resp.ok);
        assert!(ts3_avatar_rx.has_changed().unwrap());
        assert_eq!(*ts3_avatar_rx.borrow_and_update(), AvatarUpdate::RestoreStatic);
    }

    #[test]
    fn avatar_runtime_state_rate_limits_dedupes_md5_and_restores_static() {
        let root = TempDirGuard::new("runtime");
        let static_file = root.0.join("static.png");
        let cover_file = root.0.join("cover.jpg");
        fs::write(&static_file, b"static-avatar-v1").unwrap();
        fs::write(&cover_file, b"cover-avatar-v1").unwrap();

        let static_md5 = md5_hex_of_file(&static_file).unwrap();
        let cover_v1_md5 = md5_hex_of_file(&cover_file).unwrap();

        let t0 = Instant::now();
        let mut state = AvatarRuntimeState::new(Some(static_file.clone()));

        // Initial startup upload is immediately ready once connected (no rate-limit delay).
        assert!(!state.is_ready_to_upload(false, t0));
        assert!(state.is_ready_to_upload(true, t0));

        // Simulate startup upload completion.
        state.avatar_set_done = true;
        state.last_uploaded_md5 = Some(static_md5.clone());
        state.last_avatar_upload_at = Some(t0);
        assert!(!state.is_ready_to_upload(true, t0));

        // Same MD5 restore does not trigger re-upload.
        let epoch_before = state.avatar_epoch;
        state.apply_update(None, t0 + Duration::from_millis(100));
        assert!(state.avatar_set_done);
        assert_eq!(state.avatar_epoch, epoch_before);

        // Different cover triggers re-upload, rate-limited until >= 2s after last upload.
        state.apply_update(Some(cover_file.clone()), t0 + Duration::from_millis(500));
        assert!(!state.avatar_set_done);
        assert_eq!(state.active_avatar_path.as_ref(), Some(&cover_file));
        assert_eq!(state.avatar_epoch, epoch_before.wrapping_add(1));
        assert!(!state.is_ready_to_upload(true, t0 + Duration::from_millis(1500)));
        assert!(state.is_ready_to_upload(true, t0 + Duration::from_secs(2)));

        // Mark cover v1 uploaded, then overwrite the SAME path with new bytes -> MD5 differs -> re-uploads.
        state.avatar_set_done = true;
        state.last_uploaded_md5 = Some(cover_v1_md5);
        state.last_avatar_upload_at = Some(t0 + Duration::from_secs(2));
        fs::write(&cover_file, b"cover-avatar-v2-different").unwrap();
        state.apply_update(Some(cover_file.clone()), t0 + Duration::from_secs(5));
        assert!(!state.avatar_set_done);
        assert!(state.is_ready_to_upload(true, t0 + Duration::from_secs(5)));

        // Without a static avatar, None clears active_avatar_path and marks done.
        let mut no_static = AvatarRuntimeState::new(None);
        assert!(no_static.avatar_set_done);
        no_static.apply_update(Some(cover_file.clone()), t0);
        assert!(!no_static.avatar_set_done);
        no_static.apply_update(None, t0 + Duration::from_millis(10));
        assert!(no_static.active_avatar_path.is_none());
        assert!(no_static.avatar_set_done);
    }

    #[test]
    fn format_ban_duration_handles_permanent_and_units() {
        assert_eq!(format_ban_duration(0), "permanent");
        assert_eq!(format_ban_duration(-10), "permanent");
        assert_eq!(format_ban_duration(45), "45s");
        assert_eq!(format_ban_duration(600), "10m");
        assert_eq!(format_ban_duration(615), "10m15s");
        assert_eq!(format_ban_duration(3600), "1h");
        assert_eq!(format_ban_duration(3660), "1h1m");
        assert_eq!(format_ban_duration(86400), "1d");
        assert_eq!(format_ban_duration(90000), "1d1h");
    }

    #[test]
    fn own_client_notice_formats_server_ban_with_invoker_uid_duration_and_reason() {
        let notice = OwnClientNotice {
            reason: Some(Reason::KickServerBan),
            invoker_id: Some(ClientId(9)),
            invoker_name: Some("Admin Alice".to_string()),
            invoker_uid: Some(tsclientlib::UidBuf(b"alice-uid".to_vec())),
            reason_message: Some("AFK cleanup\nauto".to_string()),
            ban_time_secs: Some(0),
            source_channel_id: Some(ChannelId(5)),
            target_channel_id: ChannelId(0),
            left_server: true,
        };
        let (summary, is_ban) = format_own_client_notice_summary(&notice);
        assert!(is_ban);
        assert!(summary.starts_with("ts3 banned from server (KickServerBan): "));
        assert!(summary.contains("by=Admin Alice"));
        assert!(summary.contains("uid="));
        assert!(summary.contains("bantime=permanent"));
        assert!(summary.contains("reason=AFK cleanup auto"));
    }

    #[test]
    fn own_client_notice_formats_server_kick_channel_kick_and_truncates_long_reason() {
        let server_kick = OwnClientNotice {
            reason: Some(Reason::KickServer),
            invoker_id: Some(ClientId(12)),
            invoker_name: Some("ModBob".to_string()),
            invoker_uid: None,
            reason_message: Some("x".repeat(200)),
            ban_time_secs: None,
            source_channel_id: Some(ChannelId(2)),
            target_channel_id: ChannelId(0),
            left_server: true,
        };
        let (kick_summary, is_ban) = format_own_client_notice_summary(&server_kick);
        assert!(!is_ban);
        assert!(kick_summary.starts_with("ts3 kicked from server (KickServer): "));
        assert!(kick_summary.contains("by=ModBob"));
        assert!(kick_summary.contains("invoker_id=12"));
        assert!(kick_summary.contains("reason="));
        assert!(kick_summary.ends_with("..."));

        let channel_kick = OwnClientNotice {
            reason: Some(Reason::KickChannel),
            invoker_id: Some(ClientId(3)),
            invoker_name: Some("Host".to_string()),
            invoker_uid: Some(tsclientlib::UidBuf(b"host-uid".to_vec())),
            reason_message: Some("wrong room".to_string()),
            ban_time_secs: None,
            source_channel_id: Some(ChannelId(10)),
            target_channel_id: ChannelId(1),
            left_server: false,
        };
        let (ch_summary, ch_is_ban) = format_own_client_notice_summary(&channel_kick);
        assert!(!ch_is_ban);
        assert!(ch_summary.starts_with("ts3 kicked from channel (KickChannel): "));
        assert!(ch_summary.contains("channel=10->1"));
        assert!(ch_summary.contains("reason=wrong room"));
    }

    #[test]
    fn connection_error_helpers_normalize_enrich_and_clear() {
        clear_last_connection_error();
        set_last_connection_error("  Server refused connection:\n\tConnectFailedBanned  ");
        assert_eq!(
            get_last_connection_error(),
            "Server refused connection: ConnectFailedBanned"
        );

        // Remembered ban attribution enriches subsequent bare ConnectFailedBanned retries,
        // without bleeding into unrelated errors, and resets on clear_last_connection_error.
        set_last_ban_detail("by=AdminAlice uid=abc= bantime=permanent reason=AFK");
        set_last_connection_error("ts3 event error: Server refused connection: ConnectFailedBanned");
        assert_eq!(
            get_last_connection_error(),
            "ts3 event error: Server refused connection: ConnectFailedBanned (by=AdminAlice uid=abc= bantime=permanent reason=AFK)"
        );
        set_last_connection_error("ts3 event error: Server refused connection: ServerInvalidPassword");
        assert_eq!(
            get_last_connection_error(),
            "ts3 event error: Server refused connection: ServerInvalidPassword"
        );

        let long_msg = "a".repeat(400);
        set_last_connection_error(&long_msg);
        assert!(get_last_connection_error().len() <= 303);
        assert!(get_last_connection_error().ends_with("..."));
        clear_last_connection_error();
        assert!(get_last_connection_error().is_empty());
        assert!(get_last_ban_detail().is_empty());
    }
}
