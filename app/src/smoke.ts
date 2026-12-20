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

// Library screen (task 6.4), first after setup. Counts are reported; the existing library has three
// failed tracks, of which two are ticked and retried (CI then checks only those two are pending).
let lib = 'nav'

function libraryScreen() {
  const error = find('[data-retry-error]')
  if (error) {
    // Move on so the walk (and CI) doesn't hang; the CI greps then fail on the missing notes.
    once('retry-error', `library: retry failed: ${text(error)}`)
    lib = 'done'
    return
  }
  switch (lib) {
    case 'nav':
      if (click('[data-nav="library"]')) lib = 'counts'
      break
    case 'counts': {
      const counts = find('[data-library-counts]')
      const failed = find('[data-failed-list]')
      if (!counts || !failed || !find('[data-library-row]')) break
      note(`library: counts: ${text(counts)}`)
      note(`library: failed: ${text(failed)}`)
      lib = find('[data-failed-track]') ? 'select' : 'done'
      break
    }
    case 'select':
      if (click('[data-failed-track="ccccccccccc"] input') && click('[data-failed-track="ddddddddddd"] input'))
        lib = 'retry'
      break
    case 'retry':
      if (click('[data-retry-selected]')) lib = 'wait'
      break
    case 'wait': {
      const result = find('[data-retry-result]')
      if (result) {
        note(`library: retried: ${text(result)}`)
        note(`library: still failed: ${text(find('[data-failed-list]')!)}`)
        lib = 'done'
      }
      break
    }
  }
}

// Track list (task 6.5), after the Library screen. Counts and a search are reported; in the existing
// library (a downloaded track with a fake video ID and a file) the file is shown in Finder/Explorer
// and downloaded again, which fails, so CI checks the old file was kept.
let tr = 'nav'

function tracksScreen() {
  const error = find('[data-track-error]')
  if (error) once(`tracks-error:${tr}`, `tracks: ${tr} failed: ${text(error)}`)
  switch (tr) {
    case 'nav':
      if (click('[data-nav="tracks"]')) tr = 'list'
      break
    case 'list': {
      const list = find('[data-track-list]')
      if (!list || !find('[data-track-count], [data-tracks-empty]')) break
      note(`tracks: list: ${text(list)}`)
      tr = find('[data-track="bbbbbbbbbbb"]') ? 'search' : 'done'
      break
    }
    case 'search':
      if (type('[data-track-search]', 'TITLE CCC')) tr = 'searched'
      break
    case 'searched':
      note(`tracks: search "TITLE CCC": ${text(find('[data-track-list]')!)}`)
      type('[data-track-search]', 'bbbb')
      tr = 'reveal'
      break
    case 'reveal':
      if (click('[data-track="bbbbbbbbbbb"] [data-reveal]')) tr = 'reveal-wait'
      break
    case 'reveal-wait': {
      const shown = find('[data-revealed]')
      if (shown || error) {
        if (shown) note(`tracks: revealed: ${text(shown)}`)
        tr = 'redownload'
      }
      break
    }
    case 'redownload':
      // Disabled while another job (the smoke's dry-run sync) runs; tried again every tick.
      if (click('[data-track="bbbbbbbbbbb"] [data-redownload]')) tr = 'redownload-wait'
      break
    case 'redownload-wait': {
      const result = find('[data-redownload-result]')
      if (result) {
        note(`tracks: redownload: ${text(result)}`)
        tr = 'done'
      } else if (error) {
        tr = 'done' // could not start; noted above, CI's grep then fails
      }
      break
    }
  }
}

// Logs screen (task 6.6), after the Track list. Both logs are reported, then the errors-only filter.
// The existing library has an errors.log entry for ccccccccccc (CI writes it), shown with its title.
let lg = 'nav'

function logsScreen() {
  switch (lg) {
    case 'nav':
      if (click('[data-nav="logs"]')) lg = 'list'
      break
    case 'list': {
      const logs = find('[data-logs]')
      if (!logs || !find('[data-errors-only]')) break
      note(`logs: shown: ${text(logs)}`)
      if (click('[data-errors-only]')) lg = 'errors'
      break
    }
    case 'errors':
      note(`logs: errors only: ${text(find('[data-logs]')!)}`)
      click('[data-errors-only]')
      lg = 'done'
      break
  }
}

// Prune screen (task 6.7), after Logs. New user: nothing to prune. Existing library: four orphaned
// MP3s (CI writes two extra ones, yyyyyyyyyyy and zzzzzzzzzzz); those two are ticked and deleted
// after the confirmation, and CI checks only their files are gone.
let pr = 'nav'
let pruneTicks = 0

function pruneScreen() {
  const error = find('[data-prune-error], [data-prune-load-error]')
  if (error) {
    // Move on so the walk (and CI) doesn't hang; the CI greps then fail on the missing notes.
    once(`prune-error:${pr}`, `prune: ${pr} failed: ${text(error)}`)
    pr = 'done'
    return
  }
  switch (pr) {
    case 'nav':
      if (click('[data-nav="prune"]')) pr = 'list'
      break
    case 'list': {
      if (!find('[data-orphan], [data-no-orphans], [data-prune-empty]')) break
      note(`prune: list: ${text(find('[data-prune]')!)}`)
      pr = find('[data-orphan="yyyyyyyyyyy"]') ? 'select' : 'done'
      break
    }
    case 'select':
      if (click('[data-orphan="yyyyyyyyyyy"] input') && click('[data-orphan="zzzzzzzzzzz"] input')) pr = 'delete'
      break
    case 'delete':
      // Disabled while another job runs; tried again every tick.
      if (click('[data-prune-delete]')) pr = 'confirm'
      break
    case 'confirm': {
      const ask = find('[data-prune-confirm]')
      if (ask) {
        note(`prune: asks: ${text(ask)}`)
        if (click('[data-confirm-prune]')) pr = 'wait'
      }
      break
    }
    case 'wait': {
      const result = find('[data-prune-result]')
      if (result) {
        note(`prune: result: ${text(result)}`)
        pr = 'after'
        pruneTicks = 0
      }
      break
    }
    case 'after':
      // The list is read again after the job; the deleted files must be gone from it.
      if (!find('[data-orphan="yyyyyyyyyyy"]') || ++pruneTicks >= 30) {
        note(`prune: after: ${text(find('[data-prune]')!)}`)
        pr = 'done'
      }
      break
  }
}

// Fix cover art (task 6.8, Library screen), after Prune, in the existing library only: CI writes a
// real MP3 without art for a real video in the playlist (art added) next to the fake "echo mp3"
// files (fail). The new-user walk skips it, so its Sync screen still shows the dry-run sync.
let fa = 'nav'

function fixArtScreen() {
  const error = find('[data-art-error]')
  if (error) {
    // Move on so the walk (and CI) doesn't hang; the CI greps then fail on the missing notes.
    once('art-error', `fix-art: start failed: ${text(error)}`)
    fa = 'done'
    return
  }
  switch (fa) {
    case 'nav':
      if (click('[data-nav="library"]')) fa = 'card'
      break
    case 'card':
      if (!find('[data-library-row]')) break
      note(`fix-art: card: ${text(find('[data-fix-art-card]')!)}`)
      fa = find('[data-library-row="Existing TF2"]') ? 'start' : 'done'
      break
    case 'start':
      // Disabled while another job runs; tried again every tick.
      if (click('[data-fix-art]')) fa = 'wait'
      break
    case 'wait': {
      const progress = find('[data-art-progress]')
      if (progress) once('art-progress', `fix-art: progress: ${text(progress)}`)
      const result = find('[data-art-result]')
      if (result) {
        note(`fix-art: result: ${text(result)}`)
        fa = 'done'
      }
      break
    }
  }
}

// Settings (task 6.9), after Fix cover art. Both walks report the values the screen loaded and the
// app and tool versions. In the existing library the music folder then moves to "<folder>-moved"
// (after the move-or-leave question with the DJay Pro reminder), and workers, delay, daily sync,
// hour and launch at login are changed and saved; CI checks config.toml, app.json and the disk.
let st = 'nav'

function setField(sel: string, value: string | boolean) {
  const el = document.querySelector<HTMLInputElement>(sel)
  if (!el) return false
  if (typeof value === 'boolean') el.checked = value
  else el.value = value
  el.dispatchEvent(new Event(typeof value === 'boolean' || el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
  return true
}

function settingsScreen() {
  const error = find('[data-settings] [data-folder-error], [data-settings-error], [data-settings-load-error]')
  if (error) {
    // Move on so the walk (and CI) doesn't hang; the CI greps then fail on the missing notes.
    once(`settings-error:${st}`, `settings: ${st} failed: ${text(error)}`)
    st = 'done'
    return
  }
  const value = (sel: string) => document.querySelector<HTMLInputElement>(sel)?.value
  const checked = (sel: string) => document.querySelector<HTMLInputElement>(sel)?.checked
  switch (st) {
    case 'nav':
      if (click('[data-nav="settings"]')) st = 'shown'
      break
    case 'shown': {
      const folder = value('[data-settings-folder]')
      if (!folder || !find('[data-tool-version="yt-dlp"]') || !find('[data-app-version]')?.textContent) break
      note(`settings: shown: ${text(find('[data-settings-about]')!)}`)
      note(
        `settings: loaded: daily=${checked('[data-settings-daily]')} hour=${value('[data-settings-hour]')} ` +
          `login=${checked('[data-settings-login]')} workers=${value('[data-settings-workers]')}`,
      )
      if (!find('[data-library-row="Existing TF2"]')) {
        st = 'done'
        break
      }
      type('[data-settings-folder]', folder + '-moved')
      st = 'change'
      break
    }
    case 'change':
      // Disabled while another job runs; tried again every tick.
      if (click('[data-change-folder]')) st = 'ask'
      break
    case 'ask': {
      const ask = find('[data-move-prompt]')
      if (ask) {
        note(`settings: asks: ${text(ask)}`)
        if (click('[data-move="move"]')) st = 'moving'
      }
      break
    }
    case 'moving': {
      const result = find('[data-folder-result]')
      if (result) {
        note(`settings: folder: ${text(result)}`)
        st = 'values'
      }
      break
    }
    case 'values':
      setField('[data-settings-workers]', '2')
      setField('[data-settings-delay]', '1.5')
      setField('[data-settings-daily]', false)
      setField('[data-settings-hour]', '22')
      setField('[data-settings-login]', false)
      if (click('[data-save-settings]')) st = 'saving'
      break
    case 'saving': {
      const saved = find('[data-settings-saved]')
      if (saved) {
        note(`settings: saved: ${text(saved)}`)
        st = 'reading'
        // What app.json holds now, read from disk by the Rust side.
        invoke('settings_get')
          .then((s) => note(`settings: app.json: ${JSON.stringify(s)}`))
          .catch((e) => note(`settings: app.json read failed: ${e}`))
          .finally(() => (st = 'done'))
      }
      break
    }
  }
}

// Playlists screen (task 6.2), after setup. New user (TF2 added in setup): an invalid link and the
// already-added playlist are refused, then TF2 is renamed and limited to 5 videos. Existing
// library ("Existing TF2"): the playlist is removed after the confirmation. Then the Sync screen
// (below) sets __waxSmokeDone, which the Rust side waits for before its final report.
let pl = 'nav'
const add = '[data-add-section] '

function playlistsScreen() {
  if (lib !== 'done') return libraryScreen()
  if (tr !== 'done') return tracksScreen()
  if (lg !== 'done') return logsScreen()
  if (pr !== 'done') return pruneScreen()
  if (fa !== 'done') return fixArtScreen()
  if (st !== 'done') return settingsScreen()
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
        seen.add('edited')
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
      pl = 'sync'
      break
    case 'sync':
      syncScreen()
      break
  }
}

// Sync screen (task 6.3). The dry-run sync the Rust side starts shows up here with its output.
// New user: then a real sync is started from the screen and cancelled while it runs.
let sy = 'nav'
let syncTicks = 0
let updateTicks = 0

function syncScreen() {
  switch (sy) {
    case 'nav':
      if (click('[data-nav="sync"]')) sy = 'first'
      break
    case 'first': {
      const done = find('[data-sync-state="finished"] [data-job-finished]')
      if (!done) break
      note(`sync: first job: ${text(done)}`)
      // textContent: the details are folded away, and innerText of hidden text is empty.
      const log = find('[data-sync-log]')
      if (log) note(`sync: details: ${(log.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 300)}`)
      sy = seen.has('edited') ? 'start' : 'finish'
      break
    }
    case 'start':
      if (click('[data-start-sync]')) {
        sy = 'running'
        syncTicks = 0
      }
      break
    case 'running': {
      const state = find('[data-sync-state]')?.getAttribute('data-sync-state')
      const error = find('[data-sync-error]')
      if (error) {
        note(`sync: start failed: ${text(error)}`)
        sy = 'finish'
      } else if (state === 'finished') {
        note(`sync: finished before the cancel: ${text(find('[data-job-finished]')!)}`)
        sy = 'finish'
      } else if (state === 'running' && (find('[data-track-row]') || ++syncTicks >= 10)) {
        note(`sync: running: ${text(find('[data-sync-progress]')!)}`)
        // Updates (task 8.3): accepting the offered update now must wait for this sync.
        if (click('[data-update-install]')) note('updates: install clicked during the sync')
        // Logs (task 6.6): the running sync's lines show up live on the Logs screen.
        if (click('[data-nav="logs"]')) sy = 'peek'
      }
      break
    }
    case 'peek': {
      const waiting = find('[data-update="waiting"]')
      if (waiting) once('update-waiting', `updates: during sync: ${text(waiting)}`)
      const live = find('[data-logs-live]')
      if (live || ++syncTicks >= 20) {
        note(`logs: during sync: ${text(find('[data-logs]')!)}`)
        if (click('[data-nav="sync"]')) sy = 'cancel'
      }
      break
    }
    case 'cancel': {
      const state = find('[data-sync-state]')?.getAttribute('data-sync-state')
      if (state === 'finished') {
        note(`sync: finished before the cancel: ${text(find('[data-job-finished]')!)}`)
        sy = 'logs-after'
      } else if (click('[data-cancel-sync]')) sy = 'cancelling'
      break
    }
    case 'cancelling': {
      const done = find('[data-sync-state="finished"] [data-job-finished]')
      if (done) {
        note(`sync: cancelled: ${text(done)}`)
        const rows = find('[data-track-rows]')
        if (rows) note(`sync: rows: ${text(rows)}`)
        sy = 'logs-after'
        syncTicks = 0
      }
      break
    }
    case 'logs-after':
      if (click('[data-nav="logs"]')) sy = 'logs-after-wait'
      break
    case 'logs-after-wait': {
      // After the sync the screen reads sync.log again, which now has this sync under its header.
      const logs = find('[data-logs]')
      if ((logs && text(logs).includes('Sync started')) || ++syncTicks >= 15) {
        if (logs) note(`logs: after sync: ${text(logs)}`)
        sy = 'finish'
      }
      break
    }
    case 'finish': {
      // Updates (task 8.3): once the sync is over the accepted update installs, and CI's update
      // is tampered with, so it must be refused (up to a minute to get there).
      const failed = find('[data-update="failed"]')
      if (seen.has('update-offer') && !failed && ++updateTicks < 60) break
      if (failed) once('update-failed', `updates: after sync: ${text(failed)}`)
      if (click('[data-nav="home"]')) {
        sy = 'finished'
        ;(window as unknown as { __waxSmokeDone: boolean }).__waxSmokeDone = true
      }
      break
    }
  }
}

;(window as unknown as { __waxSmoke: (music: string) => void }).__waxSmoke = (music: string) => {
  const update = find('[data-update="available"]')
  if (update) once('update-offer', `updates: offered: ${text(update)}`)
  const offer = find('[data-sync-offer]')
  if (offer) once('offer', `main window (${offer.getAttribute('data-sync-offer')}): ${text(offer)}`)
  if (seen.has('offer') && find('[data-nav]')) return playlistsScreen()
  const card = document.querySelector<HTMLElement>('[data-setup-step]')
  if (!card) return
  const step = card.dataset.setupStep ?? ''
  once(`step:${step}`, `step ${step}: ${text(card)}`)
  const guide = find('[data-open-guide]')
  if (guide) once('guide', `guide link shown: ${text(guide)}`)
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
