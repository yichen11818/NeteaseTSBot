use std::time::{Duration, Instant};

use crate::playback_status::{STATE_PAUSED, STATE_PLAYING};

pub const EMPTY_CHANNEL_DEBOUNCE: Duration = Duration::from_millis(1500);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OccupancyAction {
    Pause,
    Resume,
    None,
}

/// Filter raw channel occupancy with empty-channel debouncing so transient empty snapshots
/// (e.g. initial join before `ClientEnterView` arrives or channel moves) never trigger
/// spurious pause/resume stutters.
#[derive(Debug, Clone)]
pub struct OccupancyDebouncer {
    empty_debounce: Duration,
    empty_since: Option<Instant>,
}

impl Default for OccupancyDebouncer {
    fn default() -> Self {
        Self::new(EMPTY_CHANNEL_DEBOUNCE)
    }
}

impl OccupancyDebouncer {
    pub fn new(empty_debounce: Duration) -> Self {
        Self {
            empty_debounce,
            empty_since: None,
        }
    }

    pub fn reset(&mut self) {
        self.empty_since = None;
    }

    /// Observe the latest occupancy snapshot (`Some(other_users)` or `None` when unsynced).
    ///
    /// - `None` resets the empty timer and yields `None`.
    /// - `Some(n)` with `n > 0` resets the empty timer and yields `Some(n)` immediately.
    /// - `Some(0)` yields `Some(0)` only after remaining continuously empty for at least
    ///   `empty_debounce`.
    pub fn observe(&mut self, other_users: Option<usize>, now: Instant) -> Option<usize> {
        match other_users {
            None => {
                self.empty_since = None;
                None
            }
            Some(n) if n > 0 => {
                self.empty_since = None;
                Some(n)
            }
            Some(_) => {
                let since = *self.empty_since.get_or_insert(now);
                if now.saturating_duration_since(since) >= self.empty_debounce {
                    Some(0)
                } else {
                    None
                }
            }
        }
    }
}

/// Convert the number of clients observed in the bot's channel into the number
/// of *other* listeners, or `None` when channel state has not synced yet.
///
/// A connected bot must appear in its own channel (`own_in_channel == true` and
/// `clients_in_channel >= 1`). Returning `None` when indeterminate prevents false
/// auto-pauses during transient reconnects or incomplete book snapshots.
pub fn occupancy_from_channel_count(clients_in_channel: usize, own_in_channel: bool) -> Option<usize> {
    if !own_in_channel || clients_in_channel == 0 {
        return None;
    }
    Some(clients_in_channel - 1)
}

/// Count other *normal* (non-ServerQuery) listeners in the bot's own channel.
///
/// Each item is `(is_own_client, in_own_channel, is_normal_client)`.
/// Returns `None` if the bot itself has not been observed in its own channel yet.
pub fn count_other_normal_listeners<I>(clients: I) -> Option<usize>
where
    I: IntoIterator<Item = (bool, bool, bool)>,
{
    let mut clients_in_channel = 0usize;
    let mut own_in_channel = false;
    for (is_own, in_own_channel, is_normal) in clients {
        if !in_own_channel {
            continue;
        }
        if is_own {
            clients_in_channel += 1;
            own_in_channel = true;
        } else if is_normal {
            clients_in_channel += 1;
        }
    }
    occupancy_from_channel_count(clients_in_channel, own_in_channel)
}

/// Decide whether channel occupancy should auto-pause or auto-resume playback.
///
/// `auto_paused` separates an automatic empty-channel pause from an explicit
/// user pause so returning listeners never resume tracks paused by the user.
pub fn decide_occupancy_action(
    player_state: i32,
    auto_paused: bool,
    enabled: bool,
    other_users: usize,
) -> OccupancyAction {
    if other_users == 0 {
        if enabled && player_state == STATE_PLAYING {
            return OccupancyAction::Pause;
        }
        return OccupancyAction::None;
    }
    if auto_paused && player_state == STATE_PAUSED {
        return OccupancyAction::Resume;
    }
    OccupancyAction::None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unknown_occupancy_returns_none() {
        assert_eq!(occupancy_from_channel_count(0, false), None);
        assert_eq!(occupancy_from_channel_count(0, true), None);
        assert_eq!(occupancy_from_channel_count(2, false), None);
        assert_eq!(occupancy_from_channel_count(1, true), Some(0));
        assert_eq!(occupancy_from_channel_count(3, true), Some(2));
    }

    #[test]
    fn pauses_only_when_enabled_and_playing_in_empty_channel() {
        assert_eq!(
            decide_occupancy_action(STATE_PLAYING, false, true, 0),
            OccupancyAction::Pause
        );
        assert_eq!(
            decide_occupancy_action(STATE_PLAYING, false, false, 0),
            OccupancyAction::None
        );
        assert_eq!(
            decide_occupancy_action(STATE_PAUSED, false, true, 0),
            OccupancyAction::None
        );
    }

    #[test]
    fn resumes_only_when_auto_paused_not_user_paused() {
        assert_eq!(
            decide_occupancy_action(STATE_PAUSED, true, true, 1),
            OccupancyAction::Resume
        );
        assert_eq!(
            decide_occupancy_action(STATE_PAUSED, true, false, 1),
            OccupancyAction::Resume
        );
        assert_eq!(
            decide_occupancy_action(STATE_PAUSED, false, true, 1),
            OccupancyAction::None
        );
    }

    #[test]
    fn query_clients_are_ignored_in_occupancy_count() {
        // Own client + 2 ServerQuery clients in own channel + 1 normal client in another channel => 0 listeners.
        let snapshot = [
            (true, true, true),
            (false, true, false),
            (false, true, false),
            (false, false, true),
        ];
        assert_eq!(count_other_normal_listeners(snapshot), Some(0));

        // Adding 2 normal listeners in own channel counts only those 2.
        let occupied = [
            (true, true, true),
            (false, true, false),
            (false, true, true),
            (false, true, true),
            (false, false, true),
        ];
        assert_eq!(count_other_normal_listeners(occupied), Some(2));

        // Missing own client returns None (unsynced).
        assert_eq!(count_other_normal_listeners([(false, true, true)]), None);
    }

    #[test]
    fn debouncer_waits_for_continuous_empty_window_and_resumes_immediately() {
        let mut debouncer = OccupancyDebouncer::default();
        let t0 = Instant::now();

        assert_eq!(debouncer.observe(Some(0), t0), None);
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(1499)),
            None
        );
        assert_eq!(
            debouncer.observe(Some(0), t0 + EMPTY_CHANNEL_DEBOUNCE),
            Some(0)
        );
        assert_eq!(
            decide_occupancy_action(STATE_PLAYING, false, true, 0),
            OccupancyAction::Pause
        );

        // Occupied fires immediately with zero debounce delay.
        assert_eq!(
            debouncer.observe(Some(1), t0 + Duration::from_millis(1510)),
            Some(1)
        );
        assert_eq!(
            decide_occupancy_action(STATE_PAUSED, true, true, 1),
            OccupancyAction::Resume
        );
    }

    #[test]
    fn debouncer_resets_timer_on_occupied_or_unknown_glitch() {
        let mut debouncer = OccupancyDebouncer::default();
        let t0 = Instant::now();

        assert_eq!(debouncer.observe(Some(0), t0), None);
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(1000)),
            None
        );
        // Listener enters before 1.5s elapses -> timer resets.
        assert_eq!(
            debouncer.observe(Some(1), t0 + Duration::from_millis(1100)),
            Some(1)
        );
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(1200)),
            None
        );
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(2600)),
            None
        );
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(2700)),
            Some(0)
        );

        // Unknown occupancy and explicit reset clear the empty window.
        assert_eq!(
            debouncer.observe(None, t0 + Duration::from_millis(2800)),
            None
        );
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(2900)),
            None
        );
        debouncer.reset();
        assert_eq!(
            debouncer.observe(Some(0), t0 + Duration::from_millis(4500)),
            None
        );
    }
}
