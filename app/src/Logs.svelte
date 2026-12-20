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

<main class="page fill">
  <div class="top">
    <div>
      <h1>Logs</h1>
      <div class="sub">What each sync did, newest last, and every track that failed.</div>
    </div>
  </div>

  <section class="logs" data-logs>
    {#if loadError}
      <p class="card bad">The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="card muted">Loading…</p>
    {:else}
      <div class="toolbar">
        <label class="toggle">
          <input type="checkbox" bind:checked={errorsOnly} data-errors-only />
          Errors only
        </label>
        {#if job.running && job.command === 'sync'}
          <span class="pill run" data-logs-live>A sync is running; new lines appear as they come.</span>
        {/if}
      </div>

      {#if !errorsOnly}
        <div class="part sync">
          <h2 class="section-title">Sync log</h2>
          {#if lines.length}
            <pre class="scroll" bind:this={syncBox} data-sync-log-lines>{lines.join('\n')}</pre>
          {:else}
            <p class="card muted" data-sync-log-empty>Nothing yet. Each sync adds its progress here.</p>
          {/if}
        </div>
      {/if}

      <div class="part">
        <h2 class="section-title">Errors</h2>
        {#if errors.length}
          <div class="scroll">
            <table class="data text" data-error-log>
              <colgroup><col class="c-time" /><col class="c-track" /><col /></colgroup>
              <thead>
                <tr><th>Time</th><th>Track</th><th>Error</th></tr>
              </thead>
              <tbody>
                {#each errors as e, i (i)}
                  <tr data-error-entry>
                    <td class="muted nowrap">{e.time ? entryTime(e.time) : e.track ? 'Now' : ''}</td>
                    <td class="wrap">{entryTrack(e)}</td>
                    <td class="bad wrap">{e.message}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {:else}
          <p class="card muted" data-error-log-empty>No errors.</p>
        {/if}
      </div>
    {/if}
  </section>
</main>

<style>
  /* Both logs share the window's height and scroll inside it. */
  .logs {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .part {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
  }
  .part.sync {
    flex: 1.3;
  }
  .part .scroll {
    min-height: 140px;
  }
  pre {
    font-family: ui-monospace, Menlo, Consolas, monospace;
    white-space: pre-wrap;
    word-break: break-all;
    font-size: 12px;
    line-height: 1.5;
    margin: 0;
    padding: 12px 16px;
  }
  table {
    table-layout: fixed;
  }
  .c-time {
    width: 150px;
  }
  .c-track {
    width: 34%;
  }
  .nowrap {
    white-space: nowrap;
  }
  .wrap {
    overflow-wrap: anywhere;
  }
</style>
