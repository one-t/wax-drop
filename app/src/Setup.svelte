<script lang="ts">
  // First-run setup (task 6.1; desktop-app spec: "First-run setup", "Help opening an unsigned app",
  // "Replace the CLI schedule", "Launch at login"). A new user picks the music folder, sees the
  // DJay Pro steps and adds a first playlist. An existing CLI library (already migrated by the
  // engine) keeps its folder and playlists, so those two steps are skipped and its counts shown.
  import {
    appInfo,
    engineDo,
    engineJson,
    makeFolder,
    pickFolder,
    probePlaylist,
    saveSettings,
    type AppInfo,
    type AppSettings,
    type ConfigShow,
    type PlaylistStatus,
    type Probe,
    type ScheduleStatus,
  } from './engine'

  let { settings, onDone }: { settings: AppSettings; onDone: (existing: boolean) => void } = $props()

  type Step = 'welcome' | 'library' | 'folder' | 'djay' | 'playlist' | 'finish'

  let info = $state<AppInfo | null>(null)
  let loadError = $state('')
  let existing = $state(false)
  let library = $state<PlaylistStatus[]>([])
  let schedule = $state<ScheduleStatus>({ installed: false, active: false, hour: null })
  let step = $state<Step>('welcome')
  let steps = $derived<Step[]>(
    existing ? ['welcome', 'library', 'djay', 'finish'] : ['welcome', 'folder', 'djay', 'playlist', 'finish'],
  )

  let musicFolder = $state('')
  let folderError = $state('')
  let busy = $state(false)

  let url = $state('')
  let probe = $state<Probe | null>(null)
  let label = $state('')
  let playlistError = $state('')
  let added = $state<string[]>([])

  let launchAtLogin = $state(true)
  let replaceSchedule = $state(true)
  let finishError = $state('')

  const mac = $derived(info?.os === 'macos')
  const fmtHour = (h: number) => `${String(h).padStart(2, '0')}:00`

  async function load() {
    try {
      const [i, config] = await Promise.all([appInfo(), engineJson<ConfigShow>(['config', 'show', '--json'])])
      info = i
      existing = config.exists && config.playlists.length > 0
      musicFolder = config.exists ? config.output_dir : i.default_music_folder
      if (existing) library = (await engineJson<{ playlists: PlaylistStatus[] }>(['status', '--json'])).playlists
    } catch (e) {
      loadError = String(e instanceof Error ? e.message : e)
      return
    }
    // No schedule tool on this system (or it failed) means there is nothing to replace.
    schedule = await engineJson<ScheduleStatus>(['schedule', 'status', '--json']).catch(() => schedule)
  }
  load()

  function go(delta: number) {
    const i = steps.indexOf(step) + delta
    if (i >= 0 && i < steps.length) step = steps[i]
  }

  async function chooseFolder() {
    const picked = await pickFolder(musicFolder).catch(() => null)
    if (picked) musicFolder = picked
  }

  async function saveFolder() {
    busy = true
    folderError = ''
    try {
      await makeFolder(musicFolder)
      await engineDo(['config', 'set', 'output_dir', musicFolder.trim()])
      go(1)
    } catch (e) {
      folderError = String(e instanceof Error ? e.message : e)
    } finally {
      busy = false
    }
  }

  async function check() {
    busy = true
    playlistError = ''
    probe = null
    try {
      probe = await probePlaylist(url.trim())
      if (probe.ok) label = probe.title
      else playlistError = probe.reason
    } catch (e) {
      playlistError = String(e)
    } finally {
      busy = false
    }
  }

  async function addPlaylist() {
    if (!probe?.ok) return
    busy = true
    playlistError = ''
    try {
      await engineDo(['playlist', 'add', probe.url, '--label', label.trim()])
      added.push(label.trim())
      url = ''
      probe = null
      label = ''
    } catch (e) {
      playlistError = String(e instanceof Error ? e.message : e)
    } finally {
      busy = false
    }
  }

  async function finish() {
    busy = true
    finishError = ''
    try {
      const replacing = schedule.installed && replaceSchedule
      if (replacing) await engineDo(['schedule', 'remove'])
      await saveSettings({
        ...settings,
        launch_at_login: launchAtLogin,
        daily_sync: replacing ? true : settings.daily_sync,
        sync_hour: replacing && schedule.hour !== null ? schedule.hour : settings.sync_hour,
        setup_done: true,
      })
      onDone(existing)
    } catch (e) {
      finishError = String(e instanceof Error ? e.message : e)
    } finally {
      busy = false
    }
  }
</script>

<main class="setup">
  <h1>Welcome to Wax Drop</h1>
  {#if loadError}
    <section class="card"><p class="bad">The sync engine did not answer: {loadError}</p></section>
  {:else if !info}
    <p class="muted">Getting ready…</p>
  {:else}
    <ol class="progress">
      {#each steps as s, i}
        <li class={{ current: s === step, done: steps.indexOf(step) > i }}>{i + 1}</li>
      {/each}
    </ol>

    <section class="card" data-setup-step={step}>
      {#if step === 'welcome'}
        <h2>Before we start</h2>
        <p>
          Wax Drop copies YouTube playlists into a music folder as MP3s, ready for DJay Pro, and keeps them up to
          date every day.
        </p>
        <p>
          Wax Drop isn't signed by Apple or Microsoft yet, so your computer warns you the first time you open it,
          and again after installing a new version from a download. Keep these steps for then, or for another
          computer:
        </p>
        <div class={['platforms', { 'windows-first': !mac }]}>
          <div>
            <h3>Mac</h3>
            <ol>
              <li>Open Wax Drop. macOS says it can't check the app: click <b>Done</b>.</li>
              <li>Open <b>System Settings</b> › <b>Privacy &amp; Security</b> and scroll down.</li>
              <li>Next to "Wax Drop was blocked", click <b>Open Anyway</b>, then <b>Open Anyway</b> again.</li>
            </ol>
          </div>
          <div>
            <h3>Windows</h3>
            <ol>
              <li>Open the installer. If "Windows protected your PC" appears, click <b>More info</b>.</li>
              <li>Click <b>Run anyway</b>.</li>
            </ol>
          </div>
        </div>
      {:else if step === 'library'}
        <h2>Your library is here</h2>
        <p>
          Wax Drop found your auto-dj settings and moved them into its settings folder. Your music stays in
          <code>{musicFolder}</code>.
        </p>
        <table data-library>
          <thead><tr><th>Playlist</th><th>Downloaded</th><th>Pending</th><th>Failed</th></tr></thead>
          <tbody>
            {#each library as p}
              <tr><td>{p.label}</td><td>{p.downloaded}</td><td>{p.pending}</td><td>{p.failed}</td></tr>
            {/each}
          </tbody>
        </table>
      {:else if step === 'folder'}
        <h2>Where should the music go?</h2>
        <p>Each playlist gets its own folder inside this one.</p>
        <div class="row">
          <input data-music-folder bind:value={musicFolder} spellcheck="false" />
          <button onclick={chooseFolder}>Choose…</button>
        </div>
        {#if folderError}<p class="bad" data-folder-error>{folderError}</p>{/if}
      {:else if step === 'djay'}
        <h2>Show the folder to DJay Pro</h2>
        <p>Do this once, so new tracks appear in DJay Pro by themselves:</p>
        {#if mac}
          <ol>
            <li>Open DJay Pro and go to its music library.</li>
            <li>Open the <b>Files</b> tab, click <b>+</b> in the upper-right corner and choose <b>Add Folder</b>.</li>
            <li>Select <code>{musicFolder}</code> and confirm.</li>
          </ol>
        {:else}
          <ol>
            <li>Open DJay Pro and click the <b>Explorer</b> tab in the library sidebar.</li>
            <li>Click <b>Add Folder</b> (or <b>+</b>).</li>
            <li>Select <code>{musicFolder}</code> and click <b>Select folder</b>.</li>
          </ol>
        {/if}
      {:else if step === 'playlist'}
        <h2>Add your first playlist</h2>
        <p>Paste a link to a public YouTube playlist (in YouTube: Share › Copy link).</p>
        <div class="row">
          <input
            data-playlist-url
            bind:value={url}
            placeholder="https://www.youtube.com/playlist?list=…"
            spellcheck="false"
            oninput={() => (probe = null)}
          />
          <button data-probe onclick={check} disabled={busy || !url.trim()}>Check</button>
        </div>
        {#if busy && !probe}<p class="muted">Checking with YouTube…</p>{/if}
        {#if playlistError}<p class="bad" data-playlist-error>{playlistError}</p>{/if}
        {#if probe?.ok}
          <p data-probe-ok>Found <b>{probe.title}</b> ({probe.count} videos).</p>
          <label>Folder name <input data-playlist-label bind:value={label} /></label>
          <button class="primary" data-add-playlist onclick={addPlaylist} disabled={busy || !label.trim()}>
            Add playlist
          </button>
        {/if}
        {#if added.length}
          <p class="good" data-added>Added: {added.join(', ')}</p>
        {/if}
      {:else if step === 'finish'}
        <h2>Almost done</h2>
        <label class="check">
          <input type="checkbox" data-launch-at-login bind:checked={launchAtLogin} />
          Start Wax Drop when I log in (it waits in the {mac ? 'menu bar' : 'system tray'} and syncs every day)
        </label>
        {#if schedule.installed}
          <div class="notice" data-cli-schedule>
            <p>
              An older auto-dj schedule syncs every day{schedule.hour !== null ? ` at ${fmtHour(schedule.hour)}` : ''}.
              Wax Drop syncs daily by itself, so keeping both would sync twice.
            </p>
            <label class="check">
              <input type="checkbox" data-replace-schedule bind:checked={replaceSchedule} />
              Replace it with Wax Drop's daily sync{schedule.hour !== null ? `, at the same time` : ''} (recommended)
            </label>
          </div>
        {/if}
        {#if finishError}<p class="bad" data-finish-error>{finishError}</p>{/if}
      {/if}
    </section>

    <div class="nav">
      {#if step !== 'welcome'}<button onclick={() => go(-1)} disabled={busy}>Back</button>{/if}
      <span></span>
      {#if step === 'folder'}
        <button class="primary" data-next onclick={saveFolder} disabled={busy || !musicFolder.trim()}>Next</button>
      {:else if step === 'playlist'}
        <button class="primary" data-next onclick={() => go(1)} disabled={busy || !added.length}>Next</button>
      {:else if step === 'finish'}
        <button class="primary" data-finish onclick={finish} disabled={busy}>Finish</button>
      {:else}
        <button class="primary" data-next onclick={() => go(1)}>Next</button>
      {/if}
    </div>
  {/if}
</main>

<style>
  .setup {
    max-width: 680px;
    margin: 0 auto;
    padding: 24px 32px;
  }
  .card {
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 16px 20px;
  }
  .progress {
    display: flex;
    gap: 8px;
    list-style: none;
    padding: 0;
  }
  .progress li {
    width: 24px;
    height: 24px;
    border-radius: 12px;
    background: var(--track);
    color: var(--muted);
    text-align: center;
    line-height: 24px;
    font-size: 12px;
  }
  .progress li.done {
    background: var(--good-soft);
    color: var(--good);
  }
  .progress li.current {
    background: var(--accent-soft);
    color: var(--accent-ink);
  }
  .platforms {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .platforms.windows-first {
    flex-direction: column-reverse;
  }
  h3 {
    margin: 8px 0 0;
    font-size: 14px;
  }
  .row {
    display: flex;
    gap: 8px;
  }
  .row input {
    flex: 1;
  }
  input:not([type='checkbox']) {
    background: var(--bg);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 6px 10px;
    font: inherit;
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
  label {
    display: block;
    margin: 8px 0;
  }
  label.check {
    display: flex;
    gap: 8px;
    align-items: baseline;
  }
  .notice {
    margin-top: 12px;
    padding: 8px 12px;
    border-radius: 8px;
    background: var(--accent-soft);
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  th,
  td {
    text-align: left;
    padding: 4px 8px;
    border-bottom: 1px solid var(--line);
  }
  th:not(:first-child),
  td:not(:first-child) {
    text-align: right;
  }
  .nav {
    display: flex;
    justify-content: space-between;
    margin-top: 16px;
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
