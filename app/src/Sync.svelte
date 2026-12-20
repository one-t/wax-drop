<script lang="ts">
  import { cancelJob, job, startSync } from './job.svelte'
  import { pruneResult, resultText } from './prune'
  import { redownloadResult, remaining } from './sync'

  // Sync screen (task 6.3): start a sync, follow each track live, cancel, see the summary.
  // The job keeps running when the window is closed; reopening shows where it is.
  let error = $state('')

  function start() {
    error = ''
    startSync()
  }

  function cancel() {
    cancelJob().catch((e) => (error = String(e)))
  }

  const statusText = { downloading: 'Downloading…', done: 'Done', failed: 'Failed', stopped: 'Stopped, still to do' }
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
  // Newest activity first: running tracks on top, then the finished ones, latest first.
  let rows = $derived([...job.tracks].reverse().sort((a, b) => Number(b.status === 'downloading') - Number(a.status === 'downloading')))
  // A re-download started from the Track list (task 6.5) also shows its result here.
  const redownload = $derived(redownloadResult(job))
  // So does a prune started from the Prune screen (task 6.7).
  const prune = $derived(pruneResult(job))
</script>

<main>
  <h1>Sync</h1>

  <section class="card" data-sync-state={job.running ? 'running' : job.end ? 'finished' : 'idle'}>
    {#if job.running}
      <div class="row">
        <div class="grow" data-sync-progress>
          {#if job.cancelling}
            <b>Stopping…</b> <span class="muted">Downloads that are running are being stopped.</span>
          {:else if job.command === 'redownload'}
            <b>Downloading one track again…</b> <span class="muted">The old file stays until the new one is complete.</span>
          {:else if job.command === 'prune'}
            <b>Deleting the files you picked on the Prune screen…</b>
          {:else if job.playlist}
            <b>Syncing {job.playlist}</b>
            {#if job.playlists > 1}<span class="muted">· playlist {job.playlistsStarted} of {job.playlists}</span>{/if}
            <div class="muted" data-remaining>
              {job.pending ? `${plural(remaining(job), 'track')} left` : 'Checking the playlist with YouTube…'}
            </div>
          {:else}
            <b>Starting the sync…</b>
          {/if}
        </div>
        <button data-cancel-sync onclick={cancel} disabled={job.cancelling}>Cancel</button>
      </div>
    {:else}
      {#if job.end}
        <div data-job-finished>
          {#if redownload}
            {#if redownload.ok}
              <p data-sync-summary><b>Downloaded again:</b> {redownload.path}</p>
            {:else}
              <p class="bad" data-sync-summary>Re-download failed, the old file was kept. {redownload.message ?? ''}</p>
            {/if}
          {:else if prune}
            <p class={{ bad: !!prune.error || prune.failed.length > 0 }} data-sync-summary><b>Prune:</b> {resultText(prune)}</p>
          {:else if job.summary}
            <p data-sync-summary>
              <b>{job.summary.cancelled ? 'Sync cancelled' : 'Sync finished'}:</b>
              {plural(job.summary.downloaded, 'track')} downloaded, {job.summary.failed} failed{job.summary.enumeration_errors
                ? `, ${plural(job.summary.enumeration_errors, 'playlist')} could not be checked`
                : ''}.
              {#if job.summary.cancelled}<span class="muted">Tracks that were not finished download on the next sync.</span>{/if}
            </p>
          {:else if job.end.code === 0}
            <p data-sync-summary><b>Finished.</b></p>
          {:else}
            <p class="bad" data-sync-summary>
              The sync stopped with an error.{#if job.log.length}&nbsp;{job.log[job.log.length - 1].replace(/^Error:\s*/, '')}{/if}
            </p>
          {/if}
          <p class="muted small">
            Job finished: exit code {job.end.code ?? 'none'}{job.end.cancelled ? ', cancelled' : ''}{job.end.killed
              ? ', stopped by force'
              : ''}
          </p>
        </div>
      {:else}
        <p>Download new videos from your playlists now. Wax Drop also does this every day on its own.</p>
      {/if}
      <button class="primary" data-start-sync onclick={start}>Sync now</button>
    {/if}
    {#if job.startError}<p class="bad" data-sync-error>{job.startError}</p>{/if}
    {#if error}<p class="bad" data-sync-error>{error}</p>{/if}
  </section>

  {#if job.playlistErrors.length}
    <section class="card" data-playlist-errors>
      <h2>Playlists that could not be checked</h2>
      <ul>
        {#each job.playlistErrors as e}
          <li><b>{e.label}</b> <span class="bad">{e.message}</span></li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if rows.length}
    <section class="card">
      <h2>Tracks</h2>
      <ul data-track-rows>
        {#each rows as t (t.video_id)}
          <li data-track-row={t.status}>
            <div class="row">
              <span class="grow title">{t.title}</span>
              <span class="status {t.status}">{statusText[t.status]}</span>
            </div>
            {#if t.message}<div class="bad small">{t.message}</div>{/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if job.log.length}
    <details class="card">
      <summary class="muted">Details</summary>
      <pre data-sync-log>{job.log.join('\n')}</pre>
    </details>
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
    margin: 0;
  }
  li {
    padding: 6px 0;
    border-bottom: 1px solid var(--line);
  }
  li:last-child {
    border-bottom: none;
  }
  .row {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  .title {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .status {
    flex: none;
    font-size: 13px;
  }
  .status.downloading {
    color: var(--accent);
  }
  .status.done {
    color: var(--good);
  }
  .status.failed {
    color: var(--bad);
  }
  .status.stopped {
    color: var(--muted);
  }
  .small {
    font-size: 12px;
  }
  pre {
    font-family: monospace;
    white-space: pre-wrap;
    word-break: break-all;
    font-size: 12px;
    max-height: 300px;
    overflow: auto;
  }
  button {
    background: var(--track);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 6px 14px;
    font: inherit;
    cursor: pointer;
  }
  button.primary {
    background: var(--accent);
    color: var(--on-accent);
    border-color: var(--accent);
    box-shadow:
      inset 0 1px 0 rgba(255, 255, 255, 0.12),
      0 1px 2px rgba(0, 0, 0, 0.3);
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .muted {
    color: var(--muted);
  }
  .bad {
    color: var(--bad);
  }
</style>
