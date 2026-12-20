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

<main class="page" data-settings>
  <div class="top">
    <div>
      <h1>Settings</h1>
      <div class="sub">Where your music goes, how Wax Drop downloads, and when it syncs.</div>
    </div>
  </div>
  <div class="column">
    {#if loadError}
      <p class="card bad" data-settings-load-error>{loadError}</p>
    {:else}
      <section class="card" data-settings-folder-card>
        <h2>Music folder</h2>
        <p class="muted">Each playlist gets its own folder in here.</p>
        <div class="line">
          <input class="input grow" data-settings-folder bind:value={folder} disabled={asking || folderBusy} />
          <button class="btn" onclick={choose} disabled={asking || folderBusy}>Choose…</button>
          <button
            class="btn primary"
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
          <div class="callout" data-move-prompt>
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
              <button class="btn" data-cancel-move disabled={folderBusy} onclick={() => (asking = false)}>Cancel</button>
              <button class="btn" data-move="leave" disabled={folderBusy} onclick={() => changeFolder(false)}>Leave them</button>
              <button class="btn primary" data-move="move" disabled={folderBusy} onclick={() => changeFolder(true)}
                >Move them</button
              >
            </div>
          </div>
        {/if}
        {#if folderResult}<p class="good" data-folder-result>{folderResult}</p>{/if}
        {#if folderError}<p class="bad" data-folder-error>{folderError}</p>{/if}
      </section>

      <section class="card" data-settings-form>
        <h2>Downloads</h2>
        <label class="field">
          <span>Downloads at the same time</span>
          <input class="input" type="number" min="1" max="10" step="1" data-settings-workers bind:value={workers} />
        </label>
        <label class="field">
          <span>Seconds to wait between downloads</span>
          <input class="input" type="number" min="0" max="600" step="0.5" data-settings-delay bind:value={delay} />
        </label>

        <h2 class="next">Daily sync</h2>
        <label class="field">
          <span>Sync every day</span>
          <input type="checkbox" data-settings-daily bind:checked={dailySync} />
        </label>
        <label class="field">
          <span>After</span>
          <select class="input" data-settings-hour bind:value={syncHour} disabled={!dailySync}>
            {#each Array.from({ length: 24 }, (_, h) => h) as h}
              <option value={h}>{fmtHour(h)}</option>
            {/each}
          </select>
        </label>
        <label class="field">
          <span>Start Wax Drop when I log in (it waits in the {mac ? 'menu bar' : 'system tray'})</span>
          <input type="checkbox" data-settings-login bind:checked={launchAtLogin} />
        </label>

        {#if saveResult}<p class="good" data-settings-saved>{saveResult}</p>{/if}
        {#if saveError}<p class="bad" data-settings-error>{saveError}</p>{/if}
        <div class="buttons">
          <button class="btn primary" data-save-settings disabled={saveBusy} onclick={save}>Save</button>
        </div>
      </section>
    {/if}

    <section class="card" data-settings-about>
      <h2>About</h2>
      <p>Wax Drop <span data-app-version>{version}</span></p>
      {#if tools}
        <ul class="tools">
          {#each tools as [name, tool] (name)}
            <li class={['pill', tool.found ? 'done' : 'fail']} data-tool-version={name}>
              {name}: {tool.found ? (tool.version ?? 'found') : 'not found'}
            </li>
          {/each}
        </ul>
      {:else if toolsError}
        <p class="bad">{toolsError}</p>
      {:else}
        <p class="muted">Checking the download tools…</p>
      {/if}
    </section>
  </div>
</main>

<style>
  .column {
    max-width: 720px;
  }
  .card p {
    margin: 0 0 10px;
  }
  .line {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .card > p + .line,
  .line + p,
  .line + .callout {
    margin-top: 10px;
  }
  /* One setting per row: the words on the left, the control on the right. */
  .field {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 9px 0;
    border-top: 1px solid var(--line);
    cursor: pointer;
  }
  h2 + .field {
    border-top: 0;
  }
  .field input[type='number'] {
    width: 90px;
  }
  .field input[type='checkbox'] {
    accent-color: var(--accent);
    width: 16px;
    height: 16px;
  }
  .next {
    margin-top: 18px;
  }
  .buttons {
    margin-top: 12px;
  }
  .tools {
    list-style: none;
    padding: 0;
    margin: 0;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  code {
    overflow-wrap: anywhere;
  }
</style>
