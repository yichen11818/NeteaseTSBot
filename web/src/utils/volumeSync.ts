export interface VolumePollGuardState {
  hasPendingValue: boolean
  hasScheduledCommit: boolean
  requestInFlight: boolean
  authoritativeUntil: number
}

export function shouldAcceptPolledVolume(
  state: VolumePollGuardState,
  now = Date.now(),
): boolean {
  return (
    !state.hasPendingValue &&
    !state.hasScheduledCommit &&
    !state.requestInFlight &&
    now >= state.authoritativeUntil
  )
}
