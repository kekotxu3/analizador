# analizador

**Wi-Fi monitor for the terminal, inspired by [wavemon](https://github.com/uoaerg/wavemon) — built for Raspberry Pi OS Lite over SSH.**

**[🇪🇸 Versión en español](README.es.md)**

![Captura de la interfaz](docs/captura_tui.svg)

[![Release](https://img.shields.io/github/v/release/kekotxu3/analizador)](https://github.com/kekotxu3/analizador/releases/latest)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#installation)
[![CI](https://github.com/kekotxu3/analizador/actions/workflows/test.yml/badge.svg)](https://github.com/kekotxu3/analizador/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi%20%7C%20Linux-lightgrey)](#installation)

- **Everything from the interface**: run `sudo analizador` and work with keys — no commands to memorize.
- **Tabs** (`1-4` / `Tab`): connection, live **dBm chart** (wavemon-style bars), nearby networks and periodic export. You only see what you need.
- **Fast refresh**: link and signal update every second; network scanning runs in the background so the UI never freezes.
- **Save data comfortably**: press `s` and get two files — a human-readable `.txt` report and a `.json` snapshot with **every** important value, ready to paste into an AI.
- **Periodic recording**: choose what to export (human / AI / both), how often and for how long; get JSONL time series plus a summary with averages.
- Pure Python 3 standard library (including `curses`). Zero dependencies.

## Installation

### APT repository (recommended: `apt install analizador`, updated with `apt upgrade`)

One-time setup on Raspberry Pi OS / Debian:

```bash
echo "deb [trusted=yes] https://kekotxu3.github.io/analizador/apt ./" | sudo tee /etc/apt/sources.list.d/analizador.list
sudo apt update
sudo apt install analizador
```

From then on, every release published on GitHub is picked up by the normal:

```bash
sudo apt update && sudo apt upgrade
```

### One command (nothing to clone)

```bash
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash
```

The installer sets up `python3-pip`, `iw` and `wireless-tools` automatically if missing, then installs the package.

### .deb package (apt, no pip needed)

Download the `.deb` from the latest release and install it with apt:

```bash
wget -O analizador.deb https://github.com/kekotxu3/analizador/releases/latest/download/analizador.deb
sudo apt install ./analizador.deb
```

### From PyPI

```bash
sudo pip3 install analizador
```

> On recent Raspberry Pi OS / Debian 12+, pip is blocked system-wide (PEP 668).
> Use the installer above, `pipx`, or add `--break-system-packages`.
> If pip itself is missing: `sudo apt install -y python3-pip`.

### On Raspberry Pi OS Lite

```bash
sudo apt update
sudo apt install -y python3-pip iw wireless-tools
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash
sudo analizador
```

(`sudo` is required to scan nearby networks; your current connection is visible without it.)

## Usage

```bash
analizador        # full TUI — this is all you need
```

### Keys

| Key | Action |
|-----|--------|
| `1-4` / `Tab` | Switch tab: CONNECTION · SIGNAL · NETWORKS · EXPORT |
| `h` | Help |
| `r` | Refresh data |
| `s` | Save human TXT + AI JSON report with timestamp |
| `i` | Switch wireless interface |
| arrows / `j` `k` | Scroll the network list (NETWORKS tab) |
| `+` / `-` | Faster / slower screen refresh |
| `d` / `c` / `u` | In EXPORT: destination, cadence, duration |
| `b` | In EXPORT: start / stop recording |
| `n` | In EXPORT: choose your cloud (Koofr, Yandex, pCloud or Nextcloud) |
| `m` | In EXPORT: upload analyses to the cloud now |
| `q` | Quit |

Fits an 80×24 terminal (default SSH size on Raspberry Pi OS Lite).

### Periodic recording

Two ways to record how your network evolves over time (not just a snapshot):

**From the UI**: tab `4` (EXPORT). `d` picks the destination (human → AI → both), `c` the cadence (every 1-60 s), `u` the duration (30 s up to unlimited), `b` starts/stops. When it stops you get:

- `analisis_(16-12-2026_18-45-30).txt` — one readable line per sample.
- `analisis_(16-12-2026_18-45-30).jsonl` — one JSON object per sample (for AI).
- `analisis_(...)_resumen.json` — signal/bitrate averages, min/max, and every network seen with its mean signal.

**Headless** (great for scripts and long SSH sessions):

```bash
sudo analizador --record 300 --every 5 --dest both
sudo analizador --record 0 --every 10 --dest ia --prefix night   # until Ctrl+C
```

### One-shot exports without the UI

`--txt`, `--json`, `--save prefix`, `--save-txt f.txt`, `--save-json f.json`, `--list-interfaces`, `--demo` (fake data, no hardware needed).

## Cloud upload (free: Koofr, Yandex, pCloud or Nextcloud)

Analyses are saved in the directory where you launch the program
(`analisis_(...).txt/json` and the series files). To also keep them in the
cloud, hands-free:

1. Create a free account: [Koofr](https://app.koofr.net) (10 GB,
   **recommended**), [Yandex Disk](https://disk.yandex.com) (5 GB),
   [pCloud](https://www.pcloud.com) (10 GB) or any Nextcloud server.
   With Koofr/Yandex, generate an **app password** in their web settings
   (Koofr: Preferences > Passwords) and use it as the password.
2. Configure the login from the terminal (recommended, with full diagnostics):

```bash
sudo analizador --nube-test your@email.com   # asks for the service and password
```

   If it fails, it prints every login attempt made (method, URL, HTTP status)
   so the exact cause is visible. You can also do it from the UI: run
   `sudo analizador`, go to tab `4` (EXPORT) and press `n`.
3. On success the credentials are stored in `~/.config/analizador/nube.json`
   with mode 600 (for pCloud only the session token is stored, never the
   password). **You only do this once**: the configuration survives updates
   (`apt upgrade` never touches it) and it is found whether you run
   `analizador` with or without `sudo` (it is stored in your home and owned
   by your user, not root).
4. From then on, **every recording uploads itself** to your cloud when it
   stops (also if you quit with `q` mid-recording). A **daily subfolder**
   named after the date (e.g. `analizador/16-12-2026`) is created in your
   cloud and everything from that day goes inside it, so it is easy to
   manage. The `m` key uploads the latest files on demand, and from the
   terminal:

```bash
sudo analizador --upload "analisis_(16-12-2026_18-45-30).txt"
sudo analizador --record 600 --every 5 --upload   # record and upload when done
```

Koofr, Yandex and Nextcloud use the standard WebDAV protocol (basic auth over
HTTPS), which is stable and does not depend on vendor APIs that change over
time — pCloud retired its digest authentication in late 2026, which broke
every third-party client. Set `ANALIZADOR_CLOUD_DEBUG=1` to write a detailed
log to `~/.config/analizador/nube_debug.log`.

## Where the data comes from

First available wins:

1. `iw` (link, scan, interface info)
2. `wpa_cli status` + `wpa_cli signal_poll` (native on Raspberry Pi OS: SSID, BSSID, IP, RSSI, rate)
3. `iwconfig` (fallback)
4. `/proc/net/wireless` (signal, noise, kernel error counters)

The AI-ready JSON schema is documented in [docs/DATA_FORMAT.md](docs/DATA_FORMAT.md), with an example in [examples/](examples/).

## Troubleshooting

### `error: externally-managed-environment` when using pip

Recent Raspberry Pi OS and Debian 12+ block system-wide `pip3 install` (PEP 668). Best options:

```bash
# 1. The installer handles this automatically:
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash

# 2. pipx creates a virtual environment for you:
sudo apt install -y pipx
pipx install analizador

# 3. Or the flag the error message itself suggests:
sudo pip3 install --break-system-packages analizador
```

### `apt upgrade` does not update analizador

Run the diagnostic below; the cause is usually one of these:

```bash
analizador --version                 # what is actually running
dpkg -l analizador | tail -1         # version installed by apt
apt policy analizador                # candidate version from the repo
which analizador                     # /usr/bin = apt, /usr/local/bin = pip
```

- **Installed with pip3 earlier?** Then apt does not manage it and the pip
  copy in `/usr/local/bin` shadows the apt one. Remove it and let apt handle
  the program from now on:

```bash
sudo pip3 uninstall -y analizador 2>/dev/null || \
  sudo pip3 uninstall -y --break-system-packages analizador
sudo apt update && sudo apt install analizador
```

- **New release published minutes ago?** GitHub Pages caches files for up to
  10 minutes; wait a bit and run `sudo apt update` again.
- **Repo not added?** Check `cat /etc/apt/sources.list.d/analizador.list` —
  it must contain exactly:
  `deb [trusted=yes] https://kekotxu3.github.io/analizador/apt ./`

### No nearby networks shown

Scanning (`iw scan`) needs root: run `sudo analizador`.

## Development

```bash
git clone https://github.com/kekotxu3/analizador.git
cd analizador
pip install pyte  # only for the PTY integration tests
make test         # unit tests + terminal integration tests
```

New PyPI releases publish automatically when a `v*` tag is pushed (GitHub Actions + Trusted Publisher).

## License

MIT — see [LICENSE](LICENSE).
