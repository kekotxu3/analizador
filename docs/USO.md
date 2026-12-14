# Guía de uso

## Lo básico

```bash
sudo analizador
```

Eso es todo: se abre el modo visual (TUI estilo wavemon) y **todo se hace con
teclas desde la interfaz**. Usa `h` dentro del programa para ver la ayuda.

## Teclas en el modo visual

| Tecla | Acción |
|-------|--------|
| `h` | Ayuda con todas las teclas |
| `r` | Refrescar los datos |
| `s` | Guardar informe TXT (humano) + JSON (IA) con fecha y hora |
| `i` | Cambiar de interfaz inalámbrica |
| cursores / `j` `k` | Desplazarse por la lista de redes |
| `+` / `-` | Más o menos velocidad de refresco |
| `q` | Salir |

La pantalla está pensada para caber en 80×24 (terminal por SSH en Raspberry Pi
OS Lite) y usa solo caracteres ASCII en la consola.

## Guardar datos cómodamente

- **Desde la interfaz**: tecla `s`; se crean dos ficheros con fecha y hora,
  p. ej. `analizador_20250101_130000.txt` y `.json` en el directorio actual.
- **Sin interfaz**: `analizador --save informe` crea `informe.txt` e
  `informe.json`; o `--save-txt` / `--save-json` por separado.

## Opciones de línea de comandos (opcionales)

| Comando | Descripción |
|---------|-------------|
| `analizador -i wlan0` | Selecciona la interfaz a analizar |
| `analizador --txt` | Imprime el informe legible en pantalla |
| `analizador --json` | Imprime la instantánea JSON en pantalla |
| `analizador --list-interfaces` | Lista interfaces inalámbricas |
| `analizador --demo` | Datos ficticios para probar sin hardware |
| `analizador --interval 1` | Segundos entre refrescos |

## Origen de los datos

Se usa lo primero que esté disponible:

1. `iw` (enlace, escaneo, info de interfaz)
2. `wpa_cli status` + `wpa_cli signal_poll` (nativo de Raspberry Pi OS: SSID,
   BSSID, IP, RSSI, velocidad)
3. `iwconfig` (compatibilidad)
4. `/proc/net/wireless` (señal, ruido y contadores de errores del kernel)

## Ejemplos

```bash
# Vigilar la red y guardar una captura cada vez que pulses 's'
sudo analizador

# Captura única para pegársela a una IA
sudo analizador --save captura_red
```
