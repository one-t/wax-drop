<script lang="ts">
  import Home from './Home.svelte'
  import Library from './Library.svelte'
  import Logs from './Logs.svelte'
  import Playlists from './Playlists.svelte'
  import Prune from './Prune.svelte'
  import Settings from './Settings.svelte'
  import Setup from './Setup.svelte'
  import Sync from './Sync.svelte'
  import ToolsStatus from './ToolsStatus.svelte'
  import Tracks from './Tracks.svelte'
  import UpdateStatus from './UpdateStatus.svelte'
  import { getSettings, type AppSettings } from './engine'
  import { job, startSync } from './job.svelte'
  import { listen } from '@tauri-apps/api/event'
  import { tick } from 'svelte'

  // First launch (no finished setup in app.json) opens the setup screens (task 6.1).
  let settings = $state<AppSettings | null>(null)
  let justSetUp = $state(false)
  let error = $state('')

  const screens = [
    ['home', 'Home'],
    ['sync', 'Sync'],
    ['library', 'Library'],
    ['tracks', 'Tracks'],
    ['playlists', 'Playlists'],
    ['logs', 'Logs'],
    ['prune', 'Prune'],
    ['settings', 'Settings'],
  ] as const
  let screen = $state<(typeof screens)[number][0]>('home')
  // Bumped when the Playlists screen changes the config, so Home shows the new list.
  let refresh = $state(0)
  // Failed tracks in the library, shown as a badge on the Library nav item (task 6.10).
  let failedCount = $state(0)

  // Home's Sync now opens the Sync screen and starts the sync there (task 6.3).
  function syncFromHome() {
    screen = 'sync'
    if (!job.running) startSync()
  }

  // A click on a sync's completion notification (task 7.2) opens the Library's failed list.
  listen('open-failed', async () => {
    screen = 'library'
    await tick()
    document.querySelector('[data-failed-list]')?.scrollIntoView()
  })

  getSettings()
    .then((s) => (settings = s))
    .catch((e) => (error = String(e)))
</script>

{#if error}
  <main>
    <h1>Wax Drop</h1>
    <section class="card" data-doctor="error">
      <h2>The sync engine did not answer</h2>
      <pre>{error}</pre>
    </section>
  </main>
{:else if !settings}
  <main><p>Starting…</p></main>
{:else if !settings.setup_done}
  <Setup
    {settings}
    onDone={() => {
      justSetUp = true
      getSettings().then((s) => (settings = s))
    }}
  />
{:else}
  <!-- Sidebar navigation (design: no router). Screens stay mounted so a running job's output
       survives switching screens; the hidden ones are just not shown. -->
  <div class="shell">
    <nav>
      <div class="brand">Wax Drop</div>
      {#each screens as [id, name]}
        <button data-nav={id} class={{ current: screen === id }} onclick={() => (screen = id)}>
          {name}
          {#if id === 'library' && failedCount}<span class="badge" data-failed-badge>{failedCount.toLocaleString()}</span>{/if}
        </button>
      {/each}
    </nav>
    <div class="screen" hidden={screen !== 'home'}><Home {justSetUp} {refresh} onSync={syncFromHome} /></div>
    <div class="screen" hidden={screen !== 'sync'}><Sync /></div>
    <div class="screen" hidden={screen !== 'library'}><Library {refresh} onSync={syncFromHome} onFailedCount={(n) => (failedCount = n)} /></div>
    <div class="screen" hidden={screen !== 'tracks'}><Tracks {refresh} shown={screen === 'tracks'} /></div>
    <div class="screen" hidden={screen !== 'playlists'}><Playlists onChange={() => refresh++} /></div>
    <div class="screen" hidden={screen !== 'logs'}><Logs shown={screen === 'logs'} /></div>
    <div class="screen" hidden={screen !== 'prune'}><Prune shown={screen === 'prune'} /></div>
    <div class="screen" hidden={screen !== 'settings'}><Settings shown={screen === 'settings'} /></div>
  </div>
{/if}

<ToolsStatus />
<UpdateStatus />

<style>
  main {
    padding: 24px 32px;
  }
  /* The window never scrolls as a whole: each screen scrolls by itself, and list screens keep
     their list scrolling inside the window (task 6.10). */
  .shell {
    display: flex;
    height: 100vh;
    overflow: hidden;
  }
  nav {
    width: 180px;
    flex: none;
    background: var(--side);
    border-right: 1px solid var(--line);
    padding: 16px 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .brand {
    font-family: var(--font-display);
    font-size: 18px;
    font-weight: 600;
    padding: 4px 10px 14px;
  }
  nav button {
    display: flex;
    justify-content: space-between;
    align-items: center;
    text-align: left;
    background: none;
    border: none;
    border-radius: 8px;
    color: var(--fg);
    padding: 8px 10px;
    font: inherit;
    cursor: pointer;
  }
  nav button:hover {
    background: rgba(255, 255, 255, 0.03);
  }
  nav button.current {
    background: var(--accent-soft);
    color: var(--accent-ink);
    font-weight: 600;
  }
  .badge {
    background: var(--bad-soft);
    color: var(--bad);
    border-radius: 99px;
    font-size: 11px;
    font-weight: 400;
    padding: 1px 7px;
    font-variant-numeric: tabular-nums;
  }
  .screen {
    flex: 1;
    min-width: 0;
    height: 100%;
    overflow: auto;
  }
  .screen[hidden] {
    display: none;
  }
  pre {
    color: var(--bad);
    white-space: pre-wrap;
  }
</style>
