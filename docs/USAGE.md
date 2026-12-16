# Usage guide

**[🇪🇸 Guía en español](USO.md)**

## The basics

```bash
sudo analizador
```

That's it: the visual mode opens (wavemon-style TUI) and **everything is done
with keys from the interface**. Press `h` inside the program to see the help.

## Screens (tabs)

The app is organized in 4 tabs so you don't have to look at everything all the
time. Switch with `1`-`4` or `Tab`:

| # | Tab | Content |
|---|-----|---------|
| 1 | CONNECTION | Link status: SSID, BSSID, signal, quality, bitrate, IP and `/proc/net/wireless` stats |
| 2 | SIGNAL | Bar chart of the dBm level over time (wavemon-style) with mean, min and max, auto-scaled axis |
| 3 | NETWORKS | Every nearby network with signal, channel, band and security (arrow keys to scroll) |
| 4 | EXPORT | Periodic recording: what to export, how often, for how long, and status |

Connection and signal refresh every 1 s by default (adjust with `+` / `-`);
network scanning runs in the background every 10 s so the UI never freezes.

## Keys

| Key | Action |
|-----|--------|
| `1-4` / `Tab` | Switch tab |
| `h` | Help |
| `r` | Refresh data |
| `s` | Save human TXT + AI JSON report with timestamp |
| `i` | Switch wireless interface |
| arrows / `j` `k` | Scroll the network list (NETWORKS tab) |
| `+` / `-` | Faster / slower screen refresh |
| `d` / `c` / `u` | In EXPORT: destination, cadence and duration |
| `b` | In EXPORT: start / stop recording |
| `n` | In EXPORT: choose your cloud (Koofr, Yandex, pCloud or Nextcloud) |
| `m` | In EXPORT: upload analyses to the cloud now |
| `q` | Quit |

The screen is designed to fit 80×24 (default SSH terminal on Raspberry Pi OS
Lite) and uses plain characters.

## Saving data comfortably

- **From the UI**: press `s`; two timestamped files are created, e.g.
  `analizador_20250101_130000.txt` and `.json` in the current directory.
- **Headless**: `analizador --save report` creates `report.txt` and
  `report.json`; or `--save-txt` / `--save-json` separately.

## Command line options (optional)

| Command | Description |
|---------|-------------|
| `analizador -i wlan0` | Pick the interface to analyze |
| `analizador --txt` | Print the human-readable report |
| `analizador --json` | Print the full JSON snapshot |
| `analizador --list-interfaces` | List wireless interfaces |
| `analizador --demo` | Fake data to try it without hardware |
| `analizador --interval 1` | Seconds between refreshes (default 1 s) |
| `analizador --record 300` | Record samples for 300 s headless (`0` = until Ctrl+C) |
| `analizador --every 5` | Sample cadence while recording (default 5 s) |
| `analizador --dest both` | Recording destination: `humano`, `ia` or `ambos` |
| `analizador --prefix night` | Prefix for recording files |

## Cloud: keep your analyses in your cloud (free)

Files are saved in the directory where you launch the program. With a free
cloud account they can also be uploaded automatically:

- **Services**: [Koofr](https://app.koofr.net) (10 GB, recommended),
  [Yandex Disk](https://disk.yandex.com) (5 GB), pCloud (10 GB) or any
  Nextcloud server — all via the standard WebDAV protocol (plus the pCloud
  API). Koofr and Yandex require an **app password** generated in their web
  settings (Koofr: Preferences > Passwords).
- **Sign in**: recommended way from the terminal, with full diagnostics:
  `analizador --nube-test email@example.com` (asks for the service and the
  password; on success it saves the credentials). If it fails it prints every
  login attempt (method, URL, HTTP status). Also from the UI: tab `4`
  (EXPORT), key `n`. Credentials are stored in
  `~/.config/analizador/nube.json` with mode 600.
- **Automatic**: when a recording stops (with `b`, with `q` or when the
  duration is reached) the `.jsonl`, `.txt` and `_resumen.json` files are
  uploaded to your cloud. A daily subfolder named after the date (e.g.
  `analizador/16-12-2026`) is created there and everything from that day
  goes inside it.
- **Manual**: key `m` in EXPORT, or `analizador --upload file...` from the
  terminal.
- **Debugging**: `ANALIZADOR_CLOUD_DEBUG=1` writes a detailed log to
  `~/.config/analizador/nube_debug.log`.

## Data sources

Uses the first available:

1. `iw` (link, scan, interface info)
2. `wpa_cli status` + `wpa_cli signal_poll` (native on Raspberry Pi OS: SSID,
   BSSID, IP, RSSI, rate)
3. `iwconfig` (fallback)
4. `/proc/net/wireless` (signal, noise and kernel error counters)

## Examples

```bash
# Watch the network and save a capture whenever you press 's'
sudo analizador

# One-shot capture to paste into an AI chat
sudo analizador --save capture

# Record 10 minutes, one sample every 5 s, in both formats
sudo analizador --record 600 --every 5

# Or from the UI: tab 4 (EXPORT), configure with d/c/u and press b
```
