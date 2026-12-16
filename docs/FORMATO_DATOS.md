# Formato de datos para IA (`--json` / `--save-json`)

**[🇬🇧 English version](DATA_FORMAT.md)**

El JSON incluye **todos** los datos importantes de una instantánea, en un
esquema estable y autocontenido: una IA puede leerlo sin contexto adicional.

## Esquema

```jsonc
{
  "meta": {
    "tool": "analizador",
    "version": "0.3.2",
    "mode": "live",
    "timestamp_utc": "...",
    "timestamp_local": "...",
    "epoch": 1735732800.0,
    "hostname": "mi-pc",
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
    "ssid": "MiRed",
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
      "ssid": "MiRed",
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

## Significado de los campos

| Sección | Campo | Descripción |
|---------|-------|-------------|
| `meta` | `mode` | `live` = datos reales, `demo` = ficticios |
| `meta` | `epoch` | Marca de tiempo numérica para graficar series |
| `interface` | `raw` | Salida cruda de `iw dev <if> info` |
| `link` | `signal_dbm` | Señal del enlace actual (rango típico -30 fuerte .. -90 inútil) |
| `link` | `bitrate_mbit_s` | Velocidad de transmisión negociada |
| `link` | `ip_address` | IP asignada (via `wpa_cli` en Raspberry Pi OS) |
| `link` | `raw` | Salida cruda de `iw dev <if> link` |
| `proc_wireless` | `noise_level_dbm` | `-256` suele significar "no informado" |
| `proc_wireless` | `discarded_*` | Paquetes descartados por la tarjeta (reintentos, cifrado...) |
| `access_points` | `security` | `WEP`, `WPA1`, `WPA2`, `WPA3`, mezclas o `abierta` |
| `access_points` | `raw` | Bloque crudo del escaneo cuando viene de `iwlist` |

`null` significa dato no disponible.

## Cómo dárselo a una IA

```bash
sudo analizador --json > captura.json
sudo analizador --save captura     # crea captura.json y captura.txt
```

Preguntas típicas que una IA puede responder con este JSON:

- ¿Por qué va lenta mi conexión? (`link.signal_dbm`, bitrate, canales congestionados)
- ¿Qué canal es mejor para mi router? (recuento de APs por canal/banda)
- ¿Hay redes con seguridad débil cerca? (`security` == `WEP` o `abierta`)
- ¿La tarjeta tiene problemas? (`discarded_retry`, `missed_beacon` altos)

## Notas

- El escaneo de `access_points` requiere `sudo` en la mayoría de sistemas; el
  resto de campos funcionan sin root.
- `analizador --demo` genera este mismo esquema con datos ficticios, útil para
  probar integraciones sin hardware.

## Grabación periódica (`--record` o pestaña EXPORTAR)

Al grabar durante un periodo se crean hasta tres ficheros con el mismo sello
de tiempo:

### Serie para IA: `analisis_(16-12-2026_18-45-30).jsonl`

Una línea por muestra, cada una es el mismo esquema de instantánea de arriba
pero **sin los volcados crudos** (`raw` va vacío) para que el fichero sea
compacto:

```jsonc
{"meta": {...}, "interfaces": [...], "selected_interface": "wlan0",
 "interface": {...}, "link": {...}, "proc_wireless": {...},
 "access_points": [...]}
```

### Serie para humanos: `analisis_(16-12-2026_18-45-30).txt`

Una línea por muestra:

```text
2025-01-01T13:00:00 SSID=MiRed señal=-52.0dBm calidad=58/70 bitrate=866.7Mbps IP=192.168.1.42 redes=5 mejor=-44dBm
```

### Resumen: `analisis_(...)_resumen.json`

Escrito al parar la grabación, con las estadísticas de todo el periodo:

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
      "ssid": "MiRed", "band": "2.4 GHz", "samples": 60,
      "signal_media_dbm": -44.1, "signal_max_dbm": -42.0
    }
  },
  "meta_ficheros": {
    "serie_ia": "...jsonl", "serie_humano": "...txt",
    "cadencia_s": 5, "destino": "ambos"
  }
}
```
