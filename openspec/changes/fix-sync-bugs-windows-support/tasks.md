## 1. Bug fixes (macOS)

- [x] 1.1 launchd plist includes `EnvironmentVariables` → `PATH` from the installing shell
- [x] 1.2 Flat playlist entries without `thumbnail` fall back to `hqdefault.jpg`
- [x] 1.3 APIC MIME type taken from the thumbnail response
- [x] 1.4 `prune` removes the state row of each deleted file (`StateDB.forget_video`)
- [x] 1.5 `sync` prints the DJay setup message when it creates the output directory

## 2. Cover art backfill

- [x] 2.1 `auto-dj fix-art` command

## 3. Windows support

- [x] 3.1 Notify only on macOS
- [x] 3.2 UTF-8 for log reads/writes
- [x] 3.3 `sanitize_label` replaces `: * ? " < > |`
- [x] 3.4 Use `Path.replace` for the final rename
- [x] 3.5 Platform-specific install hint in `_check_deps`
- [x] 3.6 Task Scheduler install/remove/status via `sync.cmd` wrapper

## 4. Tests & docs

- [x] 4.1 Regression tests for 1.1–1.5, 2.1, 3.1–3.6 (written to fail first)
- [x] 4.2 README: Windows setup, `fix-art`, reinstall-schedule note

## 5. Apply on this machine

- [x] 5.1 Reinstall the launchd schedule; confirm PATH in the loaded job
- [ ] 5.2 Run `auto-dj fix-art` after the running sync finishes
