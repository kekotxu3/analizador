# Data format for AI (`--json` / `--save-json`)

**[🇪🇸 Versión en español](FORMATO_DATOS.md)**

The JSON includes **every** important value of a snapshot in a stable,
self-contained schema: an AI can read it without extra context.

## Schema

```jsonc
{
  "meta": {
    "tool": "analizador",
    "version": "0.3.2",
    "mode": "live",
    "timestamp_utc": "...",
    "timestamp_local": "...",
    "epoch": 1735732800.0,
    "hostname": "my-pc",
    "kernel": "6.1.0-13-amd64",
    "architecture": "x86_64",
    "python": "3.11.2"
  },
  "interfaces": ["wlan0"],
  "selected_interface": "wlan0",
  "interface": {
    "name": "wlan0",
    "type": "managed",
    "channel": 6,
    "frequency_mhz": 2437,
    "tx_power_dbm": 20.0,
    "raw": "..."
  },
  "link": {
    "connected": true,
    "ssid": "MyNet",
    "bssid": "a4:2b:b0:11:22:33",
    "signal_dbm": -52.0,
    "bitrate_mbit_s": 866.7,
    "frequency": "5.18 GHz",
    "tx_power_dbm": 22.0,
    "link_quality": "58/70",
    "ip_address": "192.168.1.42",
    "raw": "..."
  },
  "proc_wireless": {
    "status": "",
    "link_quality": 58.0,
    "signal_level_dbm": -52.0,
    "noise_level_dbm": -256.0,
    "discarded_nwid": 0,
    "discarded_crypt": 0,
    "discarded_frag": 0,
    "discarded_retry": 12,
    "discarded_misc": 3,
    "missed_beacon": 0
  },
  "access_points": [
    {
      "bssid": "a4:2b:b0:11:22:33",
      "ssid": "MyNet",
      "frequency_mhz": 2437,
      "channel": 6,
      "band": "2.4 GHz",
      "signal_dbm": -44.0,
      "security": "WPA2",
      "security_details": ["RSN:\t* AKM suite 8 (SAE)"],
      "capability": "ESS",
      "raw": ""
    }
  ]
}
```

## Field reference

| Section | Field | Meaning |
|---------|-------|---------|
| `meta` | `mode` | `live` = real data, `demo` = fake data |
| `meta` | `epoch` | Numeric timestamp for plotting series |
| `interface` | `raw` | Raw output of `iw dev <if> info` |
| `link` | `signal_dbm` | Current link signal (typical range -30 strong .. -90 useless) |
| `link` | `bitrate_mbit_s` | Negotiated transmission rate |
| `link` | `ip_address` | Assigned IP (via `wpa_cli` on Raspberry Pi OS) |
| `link` | `raw` | Raw output of `iw dev <if> link` |
| `proc_wireless` | `noise_level_dbm` | `-256` usually means "not reported" |
| `proc_wireless` | `discarded_*` | Packets dropped by the card (retries, crypto...) |
| `access_points` | `security` | `WEP`, `WPA1`, `WPA2`, `WPA3`, mixes or `abierta` (open) |
| `access_points` | `raw` | Raw scan block when it comes from `iwlist` |

`null` means the value is not available.

## Feeding it to an AI

```bash
sudo analizador --json > capture.json
sudo analizador --save capture     # creates capture.json and capture.txt
```

Typical questions an AI can answer from this JSON:

- Why is my connection slow? (`link.signal_dbm`, bitrate, congested channels)
- Which channel is best for my router? (AP count per channel/band)
- Are there weakly-secured networks nearby? (`security` == `WEP` or open)
- Does my card have problems? (high `discarded_retry`, `missed_beacon`)

## Periodic recording (`--record` or the EXPORT tab)

When you record over a period, up to three files are created with the same
timestamp:

### AI series: `analisis_(16-12-2026_18-45-30).jsonl`

One line per sample; each one is the snapshot schema above but **without the
raw dumps** (`raw` is emptied) to keep the file compact:

```jsonc
{"meta": {...}, "interfaces": [...], "selected_interface": "wlan0",
 "interface": {...}, "link": {...}, "proc_wireless": {...},
 "access_points": [...]}
```

### Human series: `analisis_(16-12-2026_18-45-30).txt`

One line per sample:

```text
2025-01-01T13:00:00 SSID=MyNet signal=-52.0dBm quality=58/70 bitrate=866.7Mbps IP=192.168.1.42 networks=5 best=-44dBm
```

### Summary: `analisis_(...)_resumen.json`

Written when the recording stops, with the statistics of the whole period:

```jsonc
{
  "tipo": "resumen_de_grabacion",
  "muestras": 60,
  "inicio": "...", "fin": "...",
  "host": "raspberrypi", "interfaz": "wlan0",
  "señal": {"media_dbm": -53.2, "min_dbm": -61.0, "max_dbm": -47.0},
  "bitrate_mbit_s": {"media": 820.1, "max": 866.7},
  "redes_vistas": {
    "a4:2b:b0:11:22:33": {
      "ssid": "MyNet", "band": "2.4 GHz", "samples": 60,
      "signal_media_dbm": -44.1, "signal_max_dbm": -42.0
    }
  },
  "meta_ficheros": {
    "serie_ia": "...jsonl", "serie_humano": "...txt",
    "cadencia_s": 5, "destino": "ambos"
  }
}
```

## Notes

- Scanning `access_points` requires `sudo` on most systems; everything else
  works without root.
- `analizador --demo` generates the same schema with fake data, useful to test
  integrations without hardware.
