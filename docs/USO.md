# Guía de uso

## Comandos

| Comando | Descripción |
|---------|-------------|
| `analizador` | Abre el modo visual (TUI estilo wavemon) |
| `analizador -i wlan0` | Selecciona la interfaz a analizar |
| `analizador --txt` | Imprime el informe legible en pantalla |
| `analizador --json` | Imprime la instantánea JSON en pantalla |
| `analizador --save [prefijo]` | Guarda `<prefijo>.txt` y `<prefijo>.json` |
| `analizador --save-txt f.txt` | Guarda solo el informe TXT |
| `analizador --save-json f.json` | Guarda solo la instantánea JSON |
| `analizador --list-interfaces` | Lista interfaces inalámbricas |
| `analizador --demo` | Datos ficticios para probar sin hardware |
| `analizador --interval 1` | Segundos entre refrescos en el modo visual |

## Modo visual

Pantallas tipo wavemon:

1. **ANALIZADOR** — interfaz activa, host y kernel.
2. **CONEXIÓN** — estado, SSID, BSSID, señal (coloreada por calidad), bitrate, canal y potencia.
3. **NIVEL DE SEÑAL** — histórico reciente de la señal (sparkline).
4. **REDES DETECTADAS** — tabla de APs ordenada por señal.

Atajos: `r` refrescar, `s` guardar, `i` cambiar interfaz, `+`/`-` velocidad, `q` salir.

## Guardar datos cómodamente

- **Para ti (humano):** `analizador --save informe` → `informe.txt`.
- **Para la IA:** `analizador --save informe` → `informe.json` con todos los datos.
- **Desde la TUI:** tecla `s`; se crean dos ficheros con fecha y hora, p. ej.
  `analizador_20250101_130000.txt` y `.json` en el directorio actual.

## Ejemplos

```bash
# Vigilar la red y guardar una captura cada vez que pulses 's'
sudo analizador

# Captura única para adjuntar a una conversación con una IA
sudo analizador --save captura_red

# Solo los campos en JSON, sin ficheros
analizador --json | head -50
```
