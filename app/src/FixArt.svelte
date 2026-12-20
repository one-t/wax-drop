<script lang="ts">
  // Fix cover art (task 6.8; desktop-app spec: "Fix missing cover art"), a card on the Library
  // screen. Runs `fix-art --events` as a job: progress while it runs, then how many files got art
  // and which ones failed.
  import { artProgress, artResult, artText } from './art'
  import { fileName } from './prune'
  import { job, startFixArt } from './job.svelte'

  // Set when this card started the running/last fix-art job, so its result shows here.
  let asked = $state(false)
  let startError = $state('')

  const running = $derived(asked && job.running && job.command === 'fix-art')
  const result = $derived(asked ? artResult(job) : null)

  async function fix() {
    startError = ''
    asked = true
    await startFixArt()
    if (job.startError) {
      startError = job.startError
      asked = false
    }
  }
</script>

<section class="card" data-fix-art-card>
  <h2>Cover art</h2>
  <p class="muted">Adds the YouTube thumbnail as cover art to downloaded tracks that have none.</p>
  {#if running}
    <p class="muted" data-art-progress>{artProgress(job)}</p>
  {:else if result}
    <div data-art-result>
      <p class={{ bad: !!result.error || result.failed.length > 0 }}>{artText(result)}</p>
      {#each result.failed as f (f.path)}
        <p class="bad small">{fileName(f.path)}: {f.message}</p>
      {/each}
    </div>
  {/if}
  {#if startError}<p class="bad" data-art-error>{startError}</p>{/if}
  <div class="buttons">
    <button class="primary" data-fix-art onclick={fix} disabled={job.running}>Fix cover art</button>
  </div>
</section>

<style>
  .card {
    margin-bottom: 16px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 16px 20px;
  }
  .buttons {
    display: flex;
    justify-content: flex-end;
    margin-top: 12px;
  }
  button {
    background: var(--accent);
    color: var(--on-accent);
    border: 1px solid var(--accent);
    border-radius: 8px;
    padding: 6px 14px;
    font: inherit;
    cursor: pointer;
    box-shadow:
      inset 0 1px 0 rgba(255, 255, 255, 0.12),
      0 1px 2px rgba(0, 0, 0, 0.3);
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .small {
    font-size: 12px;
    overflow-wrap: anywhere;
  }
  .muted {
    color: var(--muted);
  }
  .bad {
    color: var(--bad);
  }
</style>
