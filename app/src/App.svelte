<script lang="ts">
  import Home from './Home.svelte'
  import Setup from './Setup.svelte'
  import { getSettings, type AppSettings } from './engine'

  // First launch (no finished setup in app.json) opens the setup screens (task 6.1).
  let settings = $state<AppSettings | null>(null)
  let justSetUp = $state(false)
  let error = $state('')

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
  <Home {justSetUp} />
{/if}

<style>
  main {
    padding: 24px 32px;
  }
  pre {
    color: var(--bad);
    white-space: pre-wrap;
  }
</style>
