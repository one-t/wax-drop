// Screenshot harness for task 6.10: serves app/dist, answers Tauri invokes by running the real
// engine against the fixture library, and captures screens with headless Chrome.
import { spawn } from 'node:child_process'
import { readFile, mkdir } from 'node:fs/promises'
import http from 'node:http'
import path from 'node:path'
import puppeteer from 'puppeteer-core'

const repo = path.join(process.env.HOME, 'wax-drop-app')
const dist = path.join(repo, 'app/dist')
const here = path.dirname(new URL(import.meta.url).pathname)
const out = path.join(here, 'shots')
const env = {
  ...process.env,
  AUTO_DJ_HOME: path.join(here, 'home'),
  AUTO_DJ_TOOLS_DIR: path.join(process.env.HOME, '.hermes/cache/scratch/e2e/tools'),
}
const autodj = path.join(repo, '.venv/bin/auto-dj')

const run = (args) =>
  new Promise((resolve) => {
    const p = spawn(autodj, args, { env })
    let stdout = '', stderr = ''
    p.stdout.on('data', (d) => (stdout += d))
    p.stderr.on('data', (d) => (stderr += d))
    p.on('close', (code) => resolve({ code, stdout, stderr }))
  })

async function answer(cmd, args) {
  switch (cmd) {
    case 'engine_run': return run(args.args)
    case 'engine_doctor': return (await run(['doctor', '--json'])).stdout
    case 'settings_get': return { daily_sync: true, sync_hour: 3, launch_at_login: true, last_scheduled_run: null, setup_done: true }
    case 'app_info': return { os: 'macos', default_music_folder: env.AUTO_DJ_HOME + '/Music' }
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

const stub = () => {
  let id = 1
  window.__TAURI_INTERNALS__ = {
    transformCallback: () => id++,
    invoke: (cmd, args) =>
      cmd.startsWith('plugin:')
        ? Promise.resolve(id++)
        : fetch('/invoke', { method: 'POST', body: JSON.stringify({ cmd, args }) })
            .then((r) => r.json())
            .then((x) => (x.error ? Promise.reject(x.error) : x.result)),
  }
  window.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener: () => {} }
}

const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] })
const steps = (process.argv[2] ?? 'home,home-attention,home-largest,library,library-name').split(',')
const report = []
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
    if (screen === 'home') await page.click(`[data-home-filter="${variant === 'attention' ? 'attention' : 'all'}"]`)
    if (screen === 'home') await page.click(`[data-home-order="${variant === 'largest' ? 'size' : 'yours'}"]`)
    if (screen === 'library') {
      await page.waitForSelector('[data-library-row]', { timeout: 30000 })
      await page.click(`[data-sort="${variant === 'name' ? 'label' : 'failed'}"]`)
    }
    await new Promise((r) => setTimeout(r, 400))
    const m = await page.evaluate(() => {
      const shown = [...document.querySelectorAll('.screen')].find((s) => !s.hidden)
      const doc = document.scrollingElement
      const over = [...shown.querySelectorAll('*')].filter((el) => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && getComputedStyle(el).overflowX !== 'hidden').map((el) => el.className)
      return {
        docHScroll: doc.scrollWidth > doc.clientWidth,
        docVScroll: doc.scrollHeight > doc.clientHeight,
        screenHScroll: shown.scrollWidth > shown.clientWidth,
        screenVScroll: shown.scrollHeight > shown.clientHeight,
        innerHScroll: over,
        badge: document.querySelector('[data-failed-badge]')?.textContent ?? null,
        doctor: document.querySelector('[data-doctor]')?.getAttribute('data-doctor') ?? null,
        engineText: /Engine check[\s\S]*"ok": true/.test(document.querySelector('[data-doctor]')?.innerText ?? ''),
        rows: shown.querySelectorAll('[data-home-row], [data-library-row]').length,
        first: shown.querySelector('[data-home-row], [data-library-row]')?.getAttribute('data-home-row') ?? shown.querySelector('[data-library-row]')?.getAttribute('data-library-row'),
        totals: shown.querySelector('[data-library-totals]')?.innerText.replace(/\s+/g, ' ') ?? null,
        stats: shown.querySelector('[data-home-stats]')?.innerText.replace(/\s+/g, ' ') ?? null,
        geom: (() => {
          const r = (el) => el && el.getBoundingClientRect()
          const list = r(shown.querySelector('.scroll'))
          const row = shown.querySelector('.row')
          const cols = row ? [...row.children].map((c) => Math.round(r(c).width)) : null
          const pillClip = [...shown.querySelectorAll('.pill')].some((p) => r(p).right > r(p.closest('.scroll')).right)
          const tops = [...shown.querySelectorAll('.top, .stats, .tools')].map((e) => Math.round(r(e).height))
          return { listTop: list && Math.round(list.top), listBottom: list && Math.round(list.bottom), cols, pillClip, tops }
        })(),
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
