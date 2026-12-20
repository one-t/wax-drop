<script lang="ts">
  import { cancelJob, job, startSync } from './job.svelte'
  import { pruneResult, resultText } from './prune'
  import { redownloadResult, remaining, trackCounts } from './sync'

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
  const pillKind = { downloading: 'run', done: 'done', failed: 'fail', stopped: 'rem' }
  const counts = $derived(trackCounts(job))
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
  // Newest activity first: running tracks on top, then the finished ones, latest first.
  let rows = $derived([...job.tracks].reverse().sort((a, b) => Number(b.status === 'downloading') - Number(a.status === 'downloading')))
  // A re-download started from the Track list (task 6.5) also shows its result here.
  const redownload = $derived(redownloadResult(job))
  // So does a prune started from the Prune screen (task 6.7).
  const prune = $derived(pruneResult(job))
</script>

<main class="page fill">
  <div class="top">
    <div>
      <h1>Sync</h1>
      <div class="sub">Download new videos from your playlists now. Wax Drop also does this every day on its own.</div>
    </div>
    {#if job.running}
      <button class="btn" data-cancel-sync onclick={cancel} disabled={job.cancelling}>Cancel</button>
    {:else}
      <button class="btn primary" data-start-sync onclick={start}>Sync now</button>
    {/if}
  </div>

  {#if job.command === 'sync' && (job.running || job.summary) && (job.pending || job.tracks.length)}
    <div class="stats" data-sync-stats>
      <div class="stat good"><div class="n">{counts.done.toLocaleString()}</div><div class="l">downloaded</div></div>
      <div class={['stat', counts.failed && 'bad']}><div class="n">{counts.failed.toLocaleString()}</div><div class="l">failed</div></div>
      <div class="stat"><div class="n">{remaining(job).toLocaleString()}</div><div class="l">left</div></div>
      <div class="stat">
        <div class="n">{job.playlistsStarted} / {job.playlists || job.playlistsStarted}</div>
        <div class="l">playlists</div>
      </div>
    </div>
  {/if}

  <section class="card state" data-sync-state={job.running ? 'running' : job.end ? 'finished' : 'idle'}>
    {#if job.running}
      <div data-sync-progress>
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
      {#if job.command === 'sync' && job.pending}
        <div class="bar progress"><i style:width="{counts.percent}%"></i></div>
      {/if}
    {:else if job.end}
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
      <p class="muted">Nothing has run since Wax Drop started. Click <b>Sync now</b> to start.</p>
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
    <h2 class="section-title">Tracks <span class="muted count">{rows.length.toLocaleString()}</span></h2>
    <div class="scroll tracks" data-track-rows>
      {#each rows as t (t.video_id)}
        <div class="item" data-track-row={t.status}>
          <div class="grow">
            <div class="ellipsis title" title={t.title}>{t.title}</div>
            {#if t.message}<div class="bad small">{t.message}</div>{:else if t.label}<div class="muted small ellipsis">{t.label}</div>{/if}
          </div>
          <span class="pill {pillKind[t.status]}">{statusText[t.status]}</span>
        </div>
      {/each}
    </div>
  {/if}

  {#if job.log.length}
    <details class="card details">
      <summary class="muted">Details</summary>
      <pre data-sync-log>{job.log.join('\n')}</pre>
    </details>
  {/if}
</main>

<style>
  .state p:last-child {
    margin-bottom: 0;
  }
  .state p {
    margin: 0 0 8px;
  }
  .progress {
    margin-top: 12px;
  }
  .count {
    font-family: var(--font-ui);
    font-size: 12px;
    font-weight: 400;
  }
  /* The track list fills the rest of the window and scrolls inside it. */
  .tracks {
    min-height: 200px;
  }
  .title {
    font-weight: 600;
  }
  .pill {
    flex: none;
  }
  ul {
    list-style: none;
    padding: 0;
    margin: 0;
  }
  li {
    padding: 6px 0;
    border-top: 1px solid var(--line);
  }
  li:first-child {
    border-top: 0;
  }
  .details {
    margin: 14px 0 0;
    flex: none;
  }
  pre {
    font-family: ui-monospace, Menlo, Consolas, monospace;
    white-space: pre-wrap;
    word-break: break-all;
    font-size: 12px;
    max-height: 300px;
    overflow: auto;
  }
</style>
