import { expect, it } from 'vitest'
import { replaceVisibleOrder } from './queueOrder'

it('moves only visible entries and preserves the original snapshot', () => {
  const tracks = [1, 2, 3, 4, 5].map(id => ({ id }))
  const result = replaceVisibleOrder(tracks, [tracks[4], tracks[0], tracks[2]])
  expect(result.map(track => track.id)).toEqual([5, 2, 1, 4, 3])
  expect(tracks.map(track => track.id)).toEqual([1, 2, 3, 4, 5])
})
