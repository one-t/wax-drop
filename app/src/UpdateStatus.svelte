<script lang="ts">
  // Task 8.3: offers a newer version (checked at startup and daily by the Rust side) and shows the
  // install. Shown on every screen and only while there is something to say.
  import { invoke } from '@tauri-apps/api/core'
  import { listen } from '@tauri-apps/api/event'
  import { updateText, type UpdateStatus } from './updates'

  let status = $state<UpdateStatus>({ state: 'none' })
  // "Later" hides this offer; the next daily check offers it again.
  let dismissed = $state('')
  let error = $state('')

  listen<UpdateStatus>('update', ({ payload }) => {
    status = payload
    error = ''
  })
  invoke<UpdateStatus>('update_status').then((s) => (status = s))

  function install() {
    error = ''
    invoke('update_install').catch((e) => (error = String(e)))
  }

  const key = $derived(status.state === 'none' ? '' : `${status.state}:${status.version}`)
</script>

{#if updateText(status) && dismissed !== key}
  <aside class="update card" data-update={status.state}>
    <p class={status.state === 'failed' ? 'bad' : ''}>{updateText(status)}</p>
    {#if status.state === 'available' && status.notes}
      <p class="muted">{status.notes}</p>
    {/if}
    {#if status.state === 'downloading'}
      <progress max={status.total || 1} value={status.received}></progress>
    {/if}
    {#if error}
      <p class="bad">{error}</p>
    {/if}
    {#if status.state === 'available'}
      <button class="primary" data-update-install onclick={install}>Install and restart</button>
      <button data-update-later onclick={() => (dismissed = key)}>Later</button>
    {:else if status.state === 'failed'}
      <button data-update-later onclick={() => (dismissed = key)}>Close</button>
    {/if}
  </aside>
{/if}

<style>
  .update {
    position: fixed;
    right: 16px;
    top: 16px;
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
  button {
    background: none;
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
    border: 1px solid var(--accent);
  }
</style>
