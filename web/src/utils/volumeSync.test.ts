import { describe, expect, it } from 'vitest'
import { shouldAcceptPolledVolume } from './volumeSync'

describe('volume polling guard', () => {
  it('ignores stale polled volume while local changes are being committed', () => {
    const idle = {
      hasPendingValue: false,
      hasScheduledCommit: false,
      requestInFlight: false,
      authoritativeUntil: 0,
    }

    expect(shouldAcceptPolledVolume(idle, 100)).toBe(true)
    expect(shouldAcceptPolledVolume({ ...idle, hasPendingValue: true }, 100)).toBe(false)
    expect(shouldAcceptPolledVolume({ ...idle, hasScheduledCommit: true }, 100)).toBe(false)
    expect(shouldAcceptPolledVolume({ ...idle, requestInFlight: true }, 100)).toBe(false)
    expect(shouldAcceptPolledVolume({ ...idle, authoritativeUntil: 101 }, 100)).toBe(false)
  })
})
