<script lang="ts">
  import { invoke } from '@tauri-apps/api/core'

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
</style>
