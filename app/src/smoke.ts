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

// Playlists screen (task 6.2), after setup. New user (TF2 added in setup): an invalid link and the
// already-added playlist are refused, then TF2 is renamed and limited to 5 videos. Existing
// library ("Existing TF2"): the playlist is removed after the confirmation. Sets __waxSmokeDone,
// which the Rust side waits for before its final report.
let pl = 'nav'
const add = '[data-add-section] '

function playlistsScreen() {
  const error = find(add + '[data-playlist-error]')
  const rowError = find('[data-row-error]')
  if (rowError) once(`row-error:${pl}`, `playlists: ${pl} failed: ${text(rowError)}`)
  switch (pl) {
    case 'nav':
      if (click('[data-nav="playlists"]')) pl = 'list'
      break
    case 'list': {
      const list = find('[data-playlist-list]')
      if (!list || !find('[data-playlist-row]')) break
      note(`playlists: list: ${text(list)}`)
      pl = find('[data-playlist-row="Existing TF2"]') ? 'remove' : 'bad-type'
      break
    }
    case 'bad-type':
      if (type(add + '[data-playlist-url]', BAD_URL)) pl = 'bad-check'
      break
    case 'bad-check':
      if (click(add + '[data-probe]')) pl = 'bad-wait'
      break
    case 'bad-wait':
      if (error) {
        note(`playlists: invalid link refused: ${text(error)}`)
        type(add + '[data-playlist-url]', PLAYLIST)
        pl = 'dup-check'
      }
      break
    case 'dup-check':
      if (click(add + '[data-probe]')) pl = 'dup-wait'
      break
    case 'dup-wait':
      if (error) {
        note(`playlists: duplicate refused: ${text(error)}`)
        pl = 'edit'
      } else if (find(add + '[data-probe-ok]')) {
        once('dup-accepted', `playlists: duplicate was NOT refused: ${text(find(add + '[data-probe-ok]')!)}`)
      }
      break
    case 'edit':
      if (click('[data-playlist-row] [data-edit]')) pl = 'edit-form'
      break
    case 'edit-form':
      if (type('[data-edit-label]', 'TF2 Smoke') && type('[data-edit-limit]', '5') && click('[data-save-edit]'))
        pl = 'edit-wait'
      break
    case 'edit-wait': {
      const row = find('[data-playlist-row="TF2 Smoke"]')
      if (row) {
        note(`playlists: edited: ${text(row)}`)
        pl = 'done'
      }
      break
    }
    case 'remove':
      if (click('[data-playlist-row="Existing TF2"] [data-remove]')) pl = 'confirm'
      break
    case 'confirm': {
      const ask = find('[data-remove-confirm]')
      if (ask) {
        note(`playlists: remove asks: ${text(ask)}`)
        if (click('[data-confirm-remove]')) pl = 'remove-wait'
      }
      break
    }
    case 'remove-wait': {
      const empty = find('[data-no-playlists]')
      if (empty) {
        note(`playlists: removed: ${text(empty)}`)
        pl = 'done'
      }
      break
    }
    case 'done':
      if (click('[data-nav="home"]')) {
        pl = 'finished'
        ;(window as unknown as { __waxSmokeDone: boolean }).__waxSmokeDone = true
      }
      break
  }
}

;(window as unknown as { __waxSmoke: (music: string) => void }).__waxSmoke = (music: string) => {
  const offer = find('[data-sync-offer]')
  if (offer) once('offer', `main window (${offer.getAttribute('data-sync-offer')}): ${text(offer)}`)
  if (seen.has('offer') && find('[data-nav]')) return playlistsScreen()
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
