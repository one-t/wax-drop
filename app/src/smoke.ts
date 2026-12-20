// Dev builds only (imported from main.ts): with WAX_DROP_SMOKE=1 the Rust side calls
// window.__waxSmoke(musicFolder) every second. It walks through first-run setup like a user would
// (task 6.1) and reports each screen through smoke_note, so CI can check both setup flows.
import { invoke } from '@tauri-apps/api/core'

const BAD_URL = 'https://www.youtube.com/watch?v=RlJy2Kt8Be0'
const PLAYLIST = 'https://www.youtube.com/playlist?list=PLBB231211A4F62143'

const seen = new Set<string>()
let phase = 'start'

const text = (el: Element) => (el as HTMLElement).innerText.replace(/\s+/g, ' ').trim().slice(0, 1500)
const note = (line: string) => invoke('smoke_note', { line: `setup: ${line}` })
const once = (key: string, line: string) => {
  if (!seen.has(key)) {
    seen.add(key)
    note(line)
  }
}
const find = (sel: string) => document.querySelector(sel)

function type(sel: string, value: string) {
  const el = document.querySelector<HTMLInputElement>(sel)
  if (!el) return false
  el.value = value
  el.dispatchEvent(new Event('input', { bubbles: true }))
  return true
}

function click(sel: string) {
  const el = document.querySelector<HTMLButtonElement>(sel)
  if (!el || el.disabled) return false
  el.click()
  return true
}

function playlistStep() {
  const error = find('[data-playlist-error]')
  switch (phase) {
    case 'start':
      if (type('[data-playlist-url]', BAD_URL)) phase = 'bad-typed'
      break
    case 'bad-typed':
      if (click('[data-probe]')) phase = 'bad-probing'
      break
    case 'bad-probing':
      if (error) {
        note(`invalid link refused: ${text(error)}`)
        type('[data-playlist-url]', PLAYLIST)
        phase = 'good-typed'
      }
      break
    case 'good-typed':
      if (click('[data-probe]')) phase = 'good-probing'
      break
    case 'good-probing': {
      const ok = find('[data-probe-ok]')
      if (ok) {
        note(`playlist found: ${text(ok)}`)
        if (click('[data-add-playlist]')) phase = 'adding'
      } else if (error) {
        once('probe-failed', `playlist check failed: ${text(error)}`)
      }
      break
    }
    case 'adding': {
      const added = find('[data-added]')
      if (added) {
        once('added', `playlist saved: ${text(added)}`)
        click('[data-next]')
      } else if (error) {
        once('add-failed', `adding failed: ${text(error)}`)
      }
      break
    }
  }
}

;(window as unknown as { __waxSmoke: (music: string) => void }).__waxSmoke = (music: string) => {
  const offer = find('[data-sync-offer]')
  if (offer) once('offer', `main window (${offer.getAttribute('data-sync-offer')}): ${text(offer)}`)
  const card = document.querySelector<HTMLElement>('[data-setup-step]')
  if (!card) return
  const step = card.dataset.setupStep ?? ''
  once(`step:${step}`, `step ${step}: ${text(card)}`)
  switch (step) {
    case 'folder':
      if (!seen.has('folder-typed')) {
        seen.add('folder-typed')
        type('[data-music-folder]', music)
        return
      }
      if (find('[data-folder-error]')) once('folder-error', `folder refused: ${text(find('[data-folder-error]')!)}`)
      click('[data-next]')
      break
    case 'playlist':
      playlistStep()
      break
    case 'finish':
      if (find('[data-finish-error]')) once('finish-error', `finish failed: ${text(find('[data-finish-error]')!)}`)
      click('[data-finish]')
      break
    default:
      click('[data-next]')
  }
}
