// Task 8.3: what the app says about an update, from the offer to a refused install.
import { describe, expect, it } from 'vitest'
import { updateText } from './updates'

describe('updateText', () => {
  it('offers the new version and names the installed one', () => {
    expect(updateText({ state: 'available', version: '0.2.0', current: '0.1.0', notes: '' })).toBe(
      'Wax Drop 0.2.0 is available (you have 0.1.0).',
    )
  })

  it('says an accepted update waits for the running job', () => {
    expect(updateText({ state: 'waiting', version: '0.2.0' })).toBe(
      'Wax Drop 0.2.0 will install as soon as the current job has finished.',
    )
  })

  it('shows install progress and that the app restarts', () => {
    expect(updateText({ state: 'downloading', version: '0.2.0', received: 250, total: 1000 })).toBe(
      'Installing Wax Drop 0.2.0: 25%. Wax Drop restarts when it is done.',
    )
    expect(updateText({ state: 'downloading', version: '0.2.0', received: 10, total: 0 })).toContain(': 0%')
  })

  it('shows why an install was refused', () => {
    const message = "The update was not installed: its signature does not match Wax Drop's update key"
    expect(updateText({ state: 'failed', version: '0.2.0', message })).toBe(message)
  })

  it('shows nothing when there is no update', () => {
    expect(updateText({ state: 'none' })).toBe('')
  })
})
