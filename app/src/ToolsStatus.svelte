<script lang="ts">
  // Bug #34: progress while the app downloads its own tools, and a Retry when that failed. Shown on
  // every screen (setup too) and only while there is something to say.
  import { invoke } from '@tauri-apps/api/core'
  import { listen } from '@tauri-apps/api/event'
  import { toolsText, type ToolsStatus } from './tools'

  let status = $state<ToolsStatus>({ state: 'checking' })
  let retrying = $state(false)

  listen<ToolsStatus>('tools', ({ payload }) => {
    status = payload
    if (payload.state !== 'checking') retrying = false
  })
  invoke<ToolsStatus>('tools_status').then((s) => (status = s))

  function retry() {
    retrying = true
    invoke('tools_retry').catch(() => (retrying = false))
  }
</script>

{#if toolsText(status)}
  <aside class="tools card" data-tools={status.state}>
    <p class={status.state === 'failed' ? 'bad' : ''}>{toolsText(status)}</p>
    {#if status.state === 'downloading'}
      <progress max={status.total || 1} value={status.received}></progress>
    {:else if status.state === 'failed'}
      <p class="muted">Check the internet connection, then try again.</p>
      <button class="primary" data-tools-retry disabled={retrying} onclick={retry}>Retry</button>
    {/if}
  </aside>
{/if}

<style>
  .tools {
    position: fixed;
    right: 16px;
    bottom: 16px;
    max-width: 360px;
    z-index: 10;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 12px 16px;
    box-shadow: 0 4px 16px rgb(0 0 0 / 0.12);
  }
  p {
    margin: 0 0 8px;
  }
  progress {
    width: 100%;
  }
  .muted {
    color: var(--muted);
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
