// Screenshot harness for task 6.10 (part 2): serves app/dist, answers Tauri invokes by running the
// real engine against the fixture library, and captures every screen with headless Chrome.
// Exceptions: `prune --list` asks YouTube about each playlist (the fixture's are made up), so it is
// answered from the fixture's orphaned tracks; the Sync screen gets job events like a real sync's.
import { spawn } from 'node:child_process'
import { readFile, mkdir } from 'node:fs/promises'
import http from 'node:http'
import path from 'node:path'
import puppeteer from 'puppeteer-core'

const repo = path.join(process.env.HOME, 'wax-drop-app')
const dist = path.join(repo, 'app/dist')
const here = path.dirname(new URL(import.meta.url).pathname)
const out = path.join(here, 'shots2')
const env = {
  ...process.env,
  AUTO_DJ_HOME: path.join(here, 'home'),
  AUTO_DJ_TOOLS_DIR: path.join(process.env.HOME, '.hermes/cache/scratch/e2e/tools'),
}
const autodj = path.join(repo, '.venv/bin/auto-dj')
const music = path.join(here, 'home/Music')

const run = (args) =>
  new Promise((resolve) => {
    const p = spawn(autodj, args, { env })
    let stdout = '', stderr = ''
    p.stdout.on('data', (d) => (stdout += d))
    p.stderr.on('data', (d) => (stderr += d))
    p.on('close', (code) => resolve({ code, stdout, stderr }))
  })

async function orphans() {
  const tracks = JSON.parse((await run(['tracks', '--json'])).stdout)
  const config = JSON.parse((await run(['config', 'show', '--json'])).stdout)
  const label = Object.fromEntries(config.playlists.map((p) => [p.url, p.label]))
  const list = tracks
    .filter((t) => t.status === 'orphaned')
    .map((t) => ({
      video_id: t.video_id,
      playlist_url: t.playlist_url,
      playlist_label: label[t.playlist_url],
      path: path.join(music, label[t.playlist_url], `${t.video_id}_${t.title}.mp3`),
    }))
  return { code: 0, stdout: JSON.stringify({ orphans: list, errors: [] }), stderr: '' }
}

async function answer(cmd, args) {
  switch (cmd) {
    case 'engine_run':
      if (args.args[0] === 'prune') return orphans()
      return run(args.args)
    case 'engine_doctor': return (await run(['doctor', '--json'])).stdout
    case 'settings_get': return { daily_sync: true, sync_hour: 3, launch_at_login: true, last_scheduled_run: null, setup_done: true }
    case 'app_info': return { os: 'macos', default_music_folder: music }
    case 'tools_status': return { state: 'ready', tools: [] }
    case 'update_status': return { state: 'none' }
    case 'schedule_status': return { installed: false, active: false, hour: null }
    default: return null
  }
}

const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.svg': 'image/svg+xml' }
const server = http.createServer(async (req, res) => {
  if (req.method === 'POST' && req.url === '/invoke') {
    let body = ''
    for await (const c of req) body += c
    const { cmd, args } = JSON.parse(body)
    try {
      res.end(JSON.stringify({ result: (await answer(cmd, args)) ?? null }))
    } catch (e) {
      res.end(JSON.stringify({ error: String(e) }))
    }
    return
  }
  const file = path.join(dist, req.url === '/' ? 'index.html' : decodeURIComponent(req.url.split('?')[0]))
  try {
    res.setHeader('content-type', types[path.extname(file)] ?? 'application/octet-stream')
    res.end(await readFile(file))
  } catch {
    res.statusCode = 404
    res.end()
  }
})
await new Promise((r) => server.listen(5199, r))
await mkdir(out, { recursive: true })

// Tauri's IPC, stubbed: commands go to the server above; event listeners are kept so the
// harness can send `job` events.
const stub = () => {
  let id = 1
  const callbacks = {}
  window.__listeners = {}
  window.__emit = (event, payload) => (window.__listeners[event] ?? []).forEach((h) => callbacks[h]?.({ event, id: 0, payload }))
  window.__TAURI_INTERNALS__ = {
    transformCallback: (cb) => {
      const i = id++
      callbacks[i] = cb
      return i
    },
    invoke: (cmd, args) => {
      if (cmd === 'plugin:event|listen') {
        ;(window.__listeners[args.event] ??= []).push(args.handler)
        return Promise.resolve(id++)
      }
      if (cmd.startsWith('plugin:')) return Promise.resolve(id++)
      return fetch('/invoke', { method: 'POST', body: JSON.stringify({ cmd, args }) })
        .then((r) => r.json())
        .then((x) => (x.error ? Promise.reject(x.error) : x.result))
    },
  }
  window.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener: () => {} }
}

// A sync of the fixture's playlists, part way through: 36 tracks done or failed, 4 downloading.
function syncEvents() {
  const line = (e) => ({ kind: 'line', stream: 'stdout', line: JSON.stringify(e) })
  const ev = [line({ type: 'run_started', playlists: 44 })]
  const lists = ['Melodic House and Techno', 'Bass House 2026', 'Tech House', 'Bass House']
  let n = 0
  lists.forEach((label, i) => {
    ev.push(line({ type: 'playlist_started', label, url: `u${i}` }))
    ev.push(line({ type: 'playlist_enumerated', label, url: `u${i}`, found: 300, pending: 12 }))
    for (let k = 0; k < 10; k++, n++) {
      const t = { video_id: `vid${String(n).padStart(8, '0')}`, title: `${label} track ${k + 1} (Extended Mix)`, label, url: `u${i}` }
      ev.push(line({ type: 'track_started', ...t }))
      if (i === 3 && k >= 6) continue // still downloading
      ev.push(
        k % 7 === 3
          ? line({ type: 'track_failed', ...t, message: `ERROR: [youtube] ${t.video_id}: Video unavailable` })
          : line({ type: 'track_done', ...t, path: `/m/${t.video_id}.mp3`, seconds: 8 + k }),
      )
    }
  })
  for (let k = 0; k < 40; k++) ev.push({ kind: 'line', stream: 'stderr', line: `[download] track ${k + 1}: Destination: ${k}.mp3` })
  return ev
}
const finishEvents = () => [
  { kind: 'line', stream: 'stdout', line: JSON.stringify({ type: 'run_finished', downloaded: 32, failed: 4, enumeration_errors: 0, cancelled: false }) },
  { kind: 'finished', code: 0, cancelled: false, killed: false },
]

const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const all = 'home,library,tracks,tracks-search,playlists,logs,logs-errors,prune,settings,sync-idle,sync-running,sync-finished'
const steps = (process.argv[2] ?? all).split(',')
const report = []
const pause = (ms) => new Promise((r) => setTimeout(r, ms))
for (const [w, h] of [[1280, 800], [900, 700]]) {
  const page = await browser.newPage()
  await page.setViewport({ width: w, height: h })
  await page.evaluateOnNewDocument(stub)
  page.on('pageerror', (e) => report.push(`pageerror: ${e.message}`))
  await page.goto('http://localhost:5199/', { waitUntil: 'networkidle0' })
  await page.waitForSelector('[data-home-row]', { timeout: 30000 })
  for (const step of steps) {
    const [screen, variant] = step.split(/-(.*)/)
    await page.click(`[data-nav="${screen}"]`)
    if (screen === 'library') await page.waitForSelector('[data-library-row]', { timeout: 30000 })
    if (screen === 'tracks') {
      await page.waitForSelector('[data-track]', { timeout: 30000 })
      await page.select('[data-track-playlist]', 'https://www.youtube.com/playlist?list=PLFIX040')
      await page.evaluate((q) => {
        const s = document.querySelector('[data-track-search]')
        s.value = q
        s.dispatchEvent(new Event('input', { bubbles: true }))
      }, variant === 'search' ? 'track 12' : '')
    }
    if (screen === 'playlists') await page.waitForSelector('[data-playlist-row]', { timeout: 30000 })
    if (screen === 'logs') {
      await page.waitForSelector('[data-error-entry]', { timeout: 30000 })
      const on = await page.$eval('[data-errors-only]', (el) => el.checked)
      if (on !== (variant === 'errors')) await page.click('[data-errors-only]')
    }
    if (screen === 'prune') await page.waitForSelector('[data-orphan]', { timeout: 60000 })
    if (screen === 'settings') await page.waitForSelector('[data-tool-version]', { timeout: 30000 })
    if (step === 'sync-running') await page.evaluate((evs) => evs.forEach((e) => window.__emit('job', e)), syncEvents())
    if (step === 'sync-finished') await page.evaluate((evs) => evs.forEach((e) => window.__emit('job', e)), finishEvents())
    await pause(600)
    const m = await page.evaluate(() => {
      const shown = [...document.querySelectorAll('.screen')].find((s) => !s.hidden)
      const doc = document.scrollingElement
      const over = [...shown.querySelectorAll('*')]
        .filter((el) => el.scrollWidth > el.clientWidth + 1 && !['visible', 'hidden'].includes(getComputedStyle(el).overflowX))
        .map((el) => el.className || el.tagName)
      const r = (el) => el && el.getBoundingClientRect()
      const scrolls = [...shown.querySelectorAll('.scroll')].map((s) => `${Math.round(r(s).top)}-${Math.round(r(s).bottom)}`)
      const outside = [...shown.querySelectorAll('.page *')].filter((el) => r(el).width && r(el).right > r(shown).right + 1).length
      // Controls that stick out of their list or card, and row parts that overlap each other.
      const clipped = [...shown.querySelectorAll('button, .pill, input, select, td, th')].filter((el) => {
        const box = el.closest('.scroll, .card, .toolbar, .top')
        return box && r(el).width && (r(el).right > r(box).right + 1 || r(el).left < r(box).left - 1)
      }).length
      let overlaps = 0
      for (const row of shown.querySelectorAll('.item, tr')) {
        const kids = [...row.children].filter((k) => r(k).width)
        for (let i = 1; i < kids.length; i++) if (r(kids[i]).left < r(kids[i - 1]).right - 1 && r(kids[i]).top < r(kids[i - 1]).bottom) overlaps++
      }
      return {
        clipped,
        overlaps,
        docHScroll: doc.scrollWidth > doc.clientWidth,
        screenHScroll: shown.scrollWidth > shown.clientWidth,
        screenVScroll: shown.scrollHeight > shown.clientHeight,
        innerHScroll: over,
        outside,
        scrolls,
        rows: shown.querySelectorAll('[data-track], [data-playlist-row], [data-error-entry], [data-orphan], [data-track-row], [data-home-row], [data-library-row]').length,
        count: shown.querySelector('[data-track-count]')?.innerText ?? null,
        sync: shown.querySelector('[data-sync-state]')?.getAttribute('data-sync-state') ?? null,
        stats: shown.querySelector('[data-sync-stats], [data-home-stats]')?.innerText.replace(/\s+/g, ' ') ?? null,
      }
    })
    const file = `${step}-${w}x${h}.png`
    await page.screenshot({ path: path.join(out, file) })
    report.push(`${file} ${JSON.stringify(m)}`)
  }
  await page.close()
}
await browser.close()
server.close()
console.log(report.join('\n'))
