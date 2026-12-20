<script lang="ts">
  // Logs (task 6.6; desktop-app spec: "Log viewer"). The sync log and the error log, newest last,
  // with the running sync's lines added live, and an errors-only filter.
  import { engineJson } from './engine'
  import { job } from './job.svelte'
  import { entryTime, entryTrack, errorEntries, LOG_LINES, syncLines, type Logs } from './logs'

  let { shown: visible = true }: { shown?: boolean } = $props()

  let logs = $state<Logs>({ sync: [], errors: [] })
  let loaded = $state(false)
  let loadError = $state('')
  let errorsOnly = $state(false)
  let syncBox = $state<HTMLElement | null>(null)
  // Whether the last read of the logs happened while a sync ran (its lines are then in the file).
  let readDuringSync = $state(false)

  const lines = $derived(syncLines(logs, job, readDuringSync))
  const errors = $derived(errorEntries(logs, job))

  async function load() {
    try {
      const during = job.running && job.command === 'sync'
      logs = await engineJson<Logs>(['logs', '--json', '-n', String(LOG_LINES)])
      readDuringSync = during
      loadError = ''
    } catch (e) {
      loadError = String(e instanceof Error ? e.message : e)
    } finally {
      loaded = true
    }
  }

  // Read again each time the screen is opened and after every job (its lines are in the file then).
  $effect(() => {
    void job.end
    if (visible) load()
  })

  // Newest entries last: keep the sync log scrolled to the end as lines arrive.
  $effect(() => {
    void lines.length
    if (syncBox) syncBox.scrollTop = syncBox.scrollHeight
  })
</script>

<main>
  <h1>Logs</h1>

  <section class="card" data-logs>
    {#if loadError}
      <p class="bad">The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="muted">Loading…</p>
    {:else}
      <label class="filter">
        <input type="checkbox" bind:checked={errorsOnly} data-errors-only />
        Errors only
      </label>
      {#if job.running && job.command === 'sync'}
        <span class="muted small" data-logs-live>A sync is running; new lines appear as they come.</span>
      {/if}

      {#if !errorsOnly}
        <h2>Sync log</h2>
        {#if lines.length}
          <pre bind:this={syncBox} data-sync-log-lines>{lines.join('\n')}</pre>
        {:else}
          <p class="muted" data-sync-log-empty>Nothing yet. Each sync adds its progress here.</p>
        {/if}
      {/if}

      <h2>Errors</h2>
      {#if errors.length}
        <table data-error-log>
          <thead>
            <tr><th>Time</th><th>Track</th><th>Error</th></tr>
          </thead>
          <tbody>
            {#each errors as e, i (i)}
              <tr data-error-entry>
                <td class="muted nowrap">{e.time ? entryTime(e.time) : e.track ? 'Now' : ''}</td>
                <td>{entryTrack(e)}</td>
                <td class="bad">{e.message}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {:else}
        <p class="muted" data-error-log-empty>No errors.</p>
      {/if}
    {/if}
  </section>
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
  h2 {
    font-size: 16px;
    margin: 16px 0 8px;
  }
  .filter {
    margin-right: 12px;
    cursor: pointer;
  }
  pre {
    font-family: monospace;
    white-space: pre-wrap;
    word-break: break-all;
    font-size: 12px;
    max-height: 360px;
    overflow: auto;
    margin: 0;
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  th,
  td {
    text-align: left;
    padding: 6px 8px;
    border-bottom: 1px solid var(--line);
    vertical-align: top;
  }
  th {
    color: var(--muted);
    font-weight: normal;
  }
  tr:last-child td {
    border-bottom: none;
  }
  .nowrap {
    white-space: nowrap;
  }
  .small {
    font-size: 12px;
  }
  .muted {
    color: var(--muted);
  }
  .bad {
    color: var(--bad);
  }
</style>
