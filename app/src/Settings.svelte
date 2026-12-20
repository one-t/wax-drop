<script lang="ts">
  // Settings (task 6.9; desktop-app spec: "Settings", "Launch at login", "Managed download tools",
  // "In-app updates"). The music folder, workers and delay are engine settings (`config.toml`,
  // written by `config set`); daily sync, its hour and launch at login are the app's (`app.json`).
  // Changing the music folder asks whether to move the playlist folders and reminds about DJay Pro.
  import { getVersion } from '@tauri-apps/api/app'
  import { invoke } from '@tauri-apps/api/core'
  import {
    appInfo,
    engineDo,
    engineJson,
    getSettings,
    makeFolder,
    pickFolder,
    saveSettings,
    type ConfigShow,
  } from './engine'
  import { job } from './job.svelte'

  let { shown = false }: { shown?: boolean } = $props()

  let loadError = $state('')
  let mac = $state(false)

  // Music folder
  let currentFolder = $state('')
  let folder = $state('')
  let asking = $state(false)
  let folderBusy = $state(false)
  let folderResult = $state('')
  let folderError = $state('')

  // Everything else, saved together
  let saved = { workers: 0, delay: 0 }
  let workers = $state(3)
  let delay = $state(0)
  let dailySync = $state(true)
  let syncHour = $state(3)
  let launchAtLogin = $state(true)
  let saveBusy = $state(false)
  let saveResult = $state('')
  let saveError = $state('')

  type Tool = { found: boolean; version: string | null }
  let version = $state('')
  let tools = $state<[string, Tool][] | null>(null)
  let toolsError = $state('')

  const fmtHour = (h: number) => `${String(h).padStart(2, '0')}:00`
  const message = (e: unknown) => String(e instanceof Error ? e.message : e)

  async function load() {
    loadError = ''
    try {
      const [config, settings, info] = await Promise.all([
        engineJson<ConfigShow>(['config', 'show', '--json']),
        getSettings(),
        appInfo(),
      ])
      mac = info.os === 'macos'
      currentFolder = folder = config.output_dir
      saved = { workers: config.workers, delay: config.download_delay_seconds }
      workers = config.workers
      delay = config.download_delay_seconds
      dailySync = settings.daily_sync
      syncHour = settings.sync_hour
      launchAtLogin = settings.launch_at_login
    } catch (e) {
      loadError = message(e)
    }
  }

  // Read again each time the screen is opened, so it shows what is on disk now.
  $effect(() => {
    if (!shown) return
    asking = false
    folderResult = folderError = saveResult = saveError = ''
    load()
    if (!versionsAsked) loadVersions()
  })

  // Versions are read when the screen is first opened (the tools may still be downloading at start).
  let versionsAsked = false
  function loadVersions() {
    versionsAsked = true
    getVersion()
      .then((v) => (version = v))
      .catch(() => {})
    toolsError = ''
    invoke<string>('engine_doctor')
      .then((out) => (tools = Object.entries(JSON.parse(out).tools as Record<string, Tool>)))
      .catch((e) => (toolsError = message(e)))
  }

  async function choose() {
    const picked = await pickFolder(folder).catch(() => null)
    if (picked) folder = picked
  }

  async function changeFolder(move: boolean) {
    folderBusy = true
    folderError = ''
    try {
      const target = folder.trim()
      await makeFolder(target)
      const out = await engineDo(['config', 'set', 'output_dir', target, ...(move ? ['--move'] : [])])
      folderResult = move
        ? `${out.split(/\r?\n/)[0]}.`
        : `Music folder is now ${target}. Your playlist folders stayed in ${currentFolder}.`
      currentFolder = folder = target
      asking = false
    } catch (e) {
      folderError = message(e)
    } finally {
      folderBusy = false
    }
  }

  async function save() {
    saveBusy = true
    saveResult = saveError = ''
    try {
      if (workers !== saved.workers) await engineDo(['config', 'set', 'workers', String(workers)])
      if (delay !== saved.delay) await engineDo(['config', 'set', 'download_delay_seconds', String(delay)])
      saved = { workers, delay }
      // Read app.json again so fields this screen doesn't show (last run, setup) are kept.
      const settings = await getSettings()
      await saveSettings({ ...settings, daily_sync: dailySync, sync_hour: syncHour, launch_at_login: launchAtLogin })
      saveResult = 'Saved.'
    } catch (e) {
      saveError = message(e)
    } finally {
      saveBusy = false
    }
  }
</script>

<main data-settings>
  <h1>Settings</h1>
  {#if loadError}
    <p class="bad" data-settings-load-error>{loadError}</p>
  {:else}
    <section class="card" data-settings-folder-card>
      <h2>Music folder</h2>
      <p class="muted">Each playlist gets its own folder in here.</p>
      <div class="row">
        <input data-settings-folder bind:value={folder} disabled={asking || folderBusy} />
        <button onclick={choose} disabled={asking || folderBusy}>Choose…</button>
        <button
          class="primary"
          data-change-folder
          disabled={!folder.trim() || folder.trim() === currentFolder || asking || folderBusy || job.running}
          onclick={() => {
            folderResult = folderError = ''
            asking = true
          }}>Change</button
        >
      </div>
      {#if job.running && folder.trim() !== currentFolder}
        <p class="muted">You can change the folder when the current job has finished.</p>
      {/if}
      {#if asking}
        <div class="ask" data-move-prompt>
          <p>
            Move your playlist folders from <code>{currentFolder}</code> to <code>{folder.trim()}</code>, or leave them
            where they are?
          </p>
          <p data-djay-reminder>
            Then show the new folder to DJay Pro:
            {#if mac}
              in its library, open the <b>Files</b> tab, click <b>+</b>, choose <b>Add Folder</b> and select
            {:else}
              in its library, open the <b>Explorer</b> tab, click <b>Add Folder</b> and select
            {/if}
            <code>{folder.trim()}</code>.
          </p>
          <div class="buttons">
            <button data-cancel-move disabled={folderBusy} onclick={() => (asking = false)}>Cancel</button>
            <button data-move="leave" disabled={folderBusy} onclick={() => changeFolder(false)}>Leave them</button>
            <button class="primary" data-move="move" disabled={folderBusy} onclick={() => changeFolder(true)}
              >Move them</button
            >
          </div>
        </div>
      {/if}
      {#if folderResult}<p data-folder-result>{folderResult}</p>{/if}
      {#if folderError}<p class="bad" data-folder-error>{folderError}</p>{/if}
    </section>

    <section class="card" data-settings-form>
      <h2>Downloads</h2>
      <label>
        Downloads at the same time
        <input type="number" min="1" max="10" step="1" data-settings-workers bind:value={workers} />
      </label>
      <label>
        Seconds to wait between downloads
        <input type="number" min="0" max="600" step="0.5" data-settings-delay bind:value={delay} />
      </label>

      <h2>Daily sync</h2>
      <label class="check">
        <input type="checkbox" data-settings-daily bind:checked={dailySync} />
        Sync every day
      </label>
      <label>
        After
        <select data-settings-hour bind:value={syncHour} disabled={!dailySync}>
          {#each Array.from({ length: 24 }, (_, h) => h) as h}
            <option value={h}>{fmtHour(h)}</option>
          {/each}
        </select>
      </label>
      <label class="check">
        <input type="checkbox" data-settings-login bind:checked={launchAtLogin} />
        Start Wax Drop when I log in (it waits in the {mac ? 'menu bar' : 'system tray'})
      </label>

      {#if saveResult}<p data-settings-saved>{saveResult}</p>{/if}
      {#if saveError}<p class="bad" data-settings-error>{saveError}</p>{/if}
      <div class="buttons">
        <button class="primary" data-save-settings disabled={saveBusy} onclick={save}>Save</button>
      </div>
    </section>
  {/if}

  <section class="card" data-settings-about>
    <h2>About</h2>
    <p>Wax Drop <span data-app-version>{version}</span></p>
    {#if tools}
      <ul>
        {#each tools as [name, tool] (name)}
          <li data-tool-version={name}>{name}: {tool.found ? (tool.version ?? 'found') : 'not found'}</li>
        {/each}
      </ul>
    {:else if toolsError}
      <p class="bad">{toolsError}</p>
    {:else}
      <p class="muted">Checking the download tools…</p>
    {/if}
  </section>
</main>

<style>
  main {
    padding: 24px 32px;
    max-width: 720px;
  }
  .card {
    margin-bottom: 16px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 16px 20px;
  }
  .row {
    display: flex;
    gap: 8px;
  }
  .row input {
    flex: 1;
  }
  label {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 8px 0;
  }
  label input[type='number'] {
    width: 80px;
  }
  input,
  select {
    background: var(--bg);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 6px 10px;
    font: inherit;
  }
  .ask {
    margin-top: 12px;
    padding: 12px 16px;
    border: 1px solid var(--accent);
    border-radius: 8px;
    background: var(--accent-soft);
  }
  .buttons {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 12px;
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
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  code {
    overflow-wrap: anywhere;
  }
  .muted {
    color: var(--muted);
  }
  .bad {
    color: var(--bad);
  }
</style>
