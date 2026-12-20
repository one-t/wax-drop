<script lang="ts">
  import { invoke } from '@tauri-apps/api/core'
  import { engineJson, type ConfigShow, type PlaylistStatus } from './engine'
  import { job } from './job.svelte'

  // Right after first-run setup the main window offers to sync now (task 6.1). Sync now opens the
  // Sync screen, which starts the sync and shows it (task 6.3).
  let {
    justSetUp = false,
    refresh = 0,
    onSync,
  }: { justSetUp?: boolean; refresh?: number; onSync: () => void } = $props()

  let playlists = $state<PlaylistStatus[]>([])
  // Reloaded whenever the Playlists screen changes the config (`refresh` goes up) and after a job.
  $effect(() => {
    void refresh
    void job.end
    engineJson<ConfigShow>(['config', 'show', '--json'])
      .then((c) => (c.exists ? engineJson<{ playlists: PlaylistStatus[] }>(['status', '--json']) : { playlists: [] }))
      .then((s) => (playlists = s.playlists))
      .catch(() => {})
  })

  type Tool = { required: boolean; found: boolean; path: string | null; version: string | null }
  type Doctor = {
    ok: boolean
    tools: Record<string, Tool>
    tools_dir: string | null
    paths: Record<string, string>
  }

  let raw = $state('')
  let doctor = $state<Doctor | null>(null)
  let error = $state('')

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
      <button class="primary" data-home-sync onclick={onSync}>Sync now</button>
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
  pre {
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
