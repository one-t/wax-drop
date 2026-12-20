<script lang="ts">
  import { invoke } from '@tauri-apps/api/core'
  import { listen } from '@tauri-apps/api/event'
  import { engineJson, type ConfigShow, type PlaylistStatus } from './engine'

  // Right after first-run setup the main window offers to sync now (task 6.1).
  let { justSetUp = false, refresh = 0 }: { justSetUp?: boolean; refresh?: number } = $props()

  let playlists = $state<PlaylistStatus[]>([])
  let syncError = $state('')
  // Reloaded whenever the Playlists screen changes the config (`refresh` goes up).
  $effect(() => {
    void refresh
    engineJson<ConfigShow>(['config', 'show', '--json'])
      .then((c) => (c.exists ? engineJson<{ playlists: PlaylistStatus[] }>(['status', '--json']) : { playlists: [] }))
      .then((s) => (playlists = s.playlists))
      .catch(() => {})
  })

  function syncNow() {
    syncError = ''
    invoke('job_start', { args: ['sync', '--events'] }).catch((e) => (syncError = String(e)))
  }

  type Tool = { required: boolean; found: boolean; path: string | null; version: string | null }
  type Doctor = {
    ok: boolean
    tools: Record<string, Tool>
    tools_dir: string | null
    paths: Record<string, string>
  }

  type JobEvent =
    | { kind: 'line'; stream: 'stdout' | 'stderr'; line: string }
    | { kind: 'finished'; code: number | null; cancelled: boolean; killed: boolean }

  let raw = $state('')
  let doctor = $state<Doctor | null>(null)
  let error = $state('')

  // Engine job output, streamed by the Rust job runner (task 4.2). The screens in group 6 build
  // on this; for now the last job's lines are shown as they arrive.
  let jobLines = $state<JobEvent[]>([])
  let jobEnd = $state<Extract<JobEvent, { kind: 'finished' }> | null>(null)

  listen<JobEvent>('job', ({ payload }) => {
    if (payload.kind === 'finished') {
      jobEnd = payload
    } else {
      if (jobEnd) {
        jobEnd = null
        jobLines = []
      }
      jobLines.push(payload)
    }
  })

  invoke<string>('engine_doctor')
    .then((out) => {
      raw = out
      doctor = JSON.parse(out)
    })
    .catch((e) => {
      error = String(e)
    })
</script>

<main>
  <h1>Wax Drop</h1>

  {#if playlists.length}
    <section class="card" data-sync-offer={justSetUp ? 'after-setup' : 'ready'}>
      <h2>{justSetUp ? "You're all set" : 'Playlists'}</h2>
      {#if justSetUp}<p>Wax Drop will sync every day. Start the first sync now?</p>{/if}
      <ul>
        {#each playlists as p}
          <li>
            <b>{p.label}</b>
            <span class="muted">{p.synced ? `${p.downloaded} of ${p.total} downloaded` : 'not synced yet'}</span>
          </li>
        {/each}
      </ul>
      <button class="primary" onclick={syncNow}>Sync now</button>
      {#if syncError}<p class="bad">{syncError}</p>{/if}
    </section>
  {/if}

  {#if error}
    <section class="card" data-doctor="error">
      <h2>The sync engine did not answer</h2>
      <pre class="bad">{error}</pre>
    </section>
  {:else if doctor}
    <section class="card" data-doctor={doctor.ok ? 'ok' : 'missing-tools'}>
      <h2>Engine check</h2>
      <p class="muted">Settings folder: <code>{doctor.paths.home}</code></p>
      <ul>
        {#each Object.entries(doctor.tools) as [name, tool]}
          <li>
            <span class={tool.found ? 'good' : tool.required ? 'bad' : 'muted'}>
              {tool.found ? 'found' : 'missing'}
            </span>
            {name}
            {#if tool.version}<span class="muted">{tool.version}</span>{/if}
          </li>
        {/each}
      </ul>
      <details open>
        <summary class="muted">doctor --json</summary>
        <pre>{raw}</pre>
      </details>
    </section>
  {:else}
    <p class="muted">Checking the sync engine…</p>
  {/if}

  {#if jobLines.length || jobEnd}
    <section class="card">
      <h2>Engine job</h2>
      <div class="log">
        {#each jobLines as l}
          {#if l.kind === 'line'}<div class={l.stream === 'stderr' ? 'muted' : ''}>{l.line}</div>{/if}
        {/each}
      </div>
      {#if jobEnd}
        <p data-job-finished>
          Job finished: exit code {jobEnd.code ?? 'none'}{jobEnd.cancelled ? ', cancelled' : ''}{jobEnd.killed
            ? ', stopped by force'
            : ''}
        </p>
      {/if}
    </section>
  {/if}
</main>

<style>
  main {
    padding: 24px 32px;
  }
  .card {
    margin-bottom: 16px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 16px 20px;
  }
  ul {
    list-style: none;
    padding: 0;
  }
  li {
    padding: 4px 0;
  }
  li span:first-child {
    display: inline-block;
    width: 5em;
  }
  pre,
  .log {
    font-family: monospace;
    white-space: pre-wrap;
    word-break: break-all;
    font-size: 12px;
  }
  .muted {
    color: var(--muted);
  }
  .good {
    color: var(--good);
  }
  .bad {
    color: var(--bad);
  }
  button.primary {
    background: var(--accent);
    color: var(--on-accent);
    border: 1px solid var(--accent);
    border-radius: 8px;
    padding: 6px 14px;
    font: inherit;
    cursor: pointer;
  }
</style>
