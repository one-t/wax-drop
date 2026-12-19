# Wax Drop visual style

Chosen 2026-12-19: icon option 4 (Wax Seal) with the matching "slate and oxblood" theme.
Reference mockup: `mockup.html` (open in a browser).

## Icon
- `icon/wax-drop-icon-1024.png`: app icon source, 1024 px RGBA, 824 px rounded tile with a soft shadow on a transparent canvas (macOS grid). Feed it to `tauri icon` to make every macOS/Windows size.
- `icon/tray-*.png`: menu-bar / tray glyph (record rim, grooves, down arrow), black on transparent at 16, 22, 32, 44 and 64 px. macOS uses it as a template image (the OS tints it); on Windows tint it white or black to match the taskbar theme.
- `icon/source-generated.png`: the original generated artwork, kept for reference.
- The detailed seal is unreadable below 32 px, so it is never used for the tray.

## Colour tokens
| Token | Value | Use |
|---|---|---|
| `--bg` | `#1d2125` | window background |
| `--chrome` | `#171a1d` | title bar |
| `--side` | `#181b1f` | sidebar |
| `--card` | `#23282d` | cards, lists |
| `--line` | `#323940` | borders, dividers |
| `--fg` | `#e8e4df` | text |
| `--muted` | `#959ba3` | secondary text |
| `--accent` | `#8e1b24` | primary buttons, progress bar |
| `--on-accent` | `#f7e9e6` | text on accent |
| `--accent-soft` | `rgba(176,46,58,.2)` | selected nav item, running pill |
| `--accent-ink` | `#f08d95` | text on accent-soft |
| `--track` | `#2d3339` | progress track, waiting pill |
| `--good` / `--good-soft` | `#7cc69b` / `rgba(124,198,155,.13)` | added |
| `--bad` / `--bad-soft` | `#f08d95` / `rgba(240,141,149,.12)` | failed, error text |

## Type and shape
- Display (screen titles, stat numbers, brand): serif, `"Iowan Old Style", "Palatino Linotype", Georgia, serif` (all three ship with macOS or Windows; no bundled font needed).
- Everything else: system sans, `-apple-system, "Segoe UI", Inter, sans-serif`.
- Radius 8 px for controls, 12 px for cards; primary buttons have a slight inner highlight and drop shadow.
- Dark only in v1. A light variant is a later change if anyone asks.
