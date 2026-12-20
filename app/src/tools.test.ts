// Bug #34: what the app says while it downloads its own tools, and when that fails.
import { describe, expect, it } from 'vitest'
import { toolsText } from './tools'

describe('toolsText', () => {
  it('shows which tool is downloading, how far, and that this is a one-time step', () => {
    expect(toolsText({ state: 'downloading', name: 'ffmpeg', step: 3, steps: 4, received: 450, total: 1000 })).toBe(
      "Getting Wax Drop's download tools, first start only: ffmpeg (3 of 4), 45%",
    )
    expect(toolsText({ state: 'downloading', name: 'yt-dlp', step: 1, steps: 1, received: 0, total: 0 })).toBe(
      "Getting Wax Drop's download tools, first start only: yt-dlp, 0%",
    )
  })

  it('shows the failure in plain words, never a terminal install command', () => {
    const text = toolsText({
      state: 'failed',
      message: "Wax Drop couldn't get its download tools (deno: the download failed: the server answered 503).",
    })
    expect(text).toContain("Wax Drop couldn't get its download tools")
    expect(text).not.toMatch(/brew|winget/)
  })

  it('shows nothing once the tools are there', () => {
    expect(toolsText({ state: 'ready' })).toBe('')
    expect(toolsText({ state: 'checking' })).toBe('')
  })
})
