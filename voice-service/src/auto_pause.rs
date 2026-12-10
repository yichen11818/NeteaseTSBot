use crate::playback_status::{STATE_PAUSED, STATE_PLAYING};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OccupancyAction {
    Pause,
    Resume,
    None,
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
}
