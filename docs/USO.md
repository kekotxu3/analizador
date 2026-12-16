# Guía de uso

**[🇬🇧 English version](USAGE.md)**

## Lo básico

```bash
sudo analizador
```

Eso es todo: se abre el modo visual (TUI estilo wavemon) y **todo se hace con
teclas desde la interfaz**. Usa `h` dentro del programa para ver la ayuda.

## Pantallas (pestañas)

El programa se organiza en 4 pestañas, para que no tengas que ver todo el
rato. Cambia con las teclas `1`-`4` o con `Tab`:

| # | Pestaña | Contenido |
|---|---------|-----------|
| 1 | CONEXIÓN | Estado del enlace: SSID, BSSID, señal, calidad, bitrate, IP y datos de `/proc/net/wireless` |
| 2 | SEÑAL | Gráfico de barras del nivel dBm en el tiempo (estilo wavemon) con media, mín y máx |
| 3 | REDES | Todas las redes del entorno con señal, canal, banda y seguridad (cursores para hacer scroll) |
| 4 | EXPORTAR | Grabación periódica: qué exportar, cada cuánto, cuánto tiempo y estado |

La conexión y la señal se refrescan cada 1 s por defecto (ajustable con `+` /
`-`); el escaneo de redes se hace en segundo plano cada 10 s para que la
interfaz no se congele.

## Teclas en el modo visual

| Tecla | Acción |
|-------|--------|
| `1-4` / `Tab` | Cambiar de pestaña |
| `h` | Ayuda con todas las teclas |
| `r` | Refrescar los datos |
| `s` | Guardar informe TXT (humano) + JSON (IA) con fecha y hora |
| `i` | Cambiar de interfaz inalámbrica |
| cursores / `j` `k` | Desplazarse por la lista de redes (pestaña REDES) |
| `+` / `-` | Más o menos velocidad de refresco |
| `d` / `c` / `u` | En EXPORTAR: destino, cadencia y duración |
| `b` | En EXPORTAR: empezar o parar la grabación |
| `n` | En EXPORTAR: elegir tu nube (Koofr, Yandex, pCloud o Nextcloud) |
| `m` | En EXPORTAR: subir los análisis a la nube ahora |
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
| `analizador --interval 1` | Segundos entre refrescos (por defecto 1 s) |
| `analizador --record 300` | Graba muestras durante 300 s sin interfaz (`0` = hasta Ctrl+C) |
| `analizador --every 5` | Cadencia de las muestras al grabar (por defecto 5 s) |
| `analizador --dest ambos` | Destino de la grabación: `humano`, `ia` o `ambos` |
| `analizador --prefix noche` | Prefijo de los ficheros de grabación |

## Nube: guardar los análisis en tu nube (gratis)

Los ficheros se guardan en el directorio desde el que lanzas el programa.
Además, con una cuenta gratuita de nube se pueden subir solos:

- **Servicios**: [Koofr](https://app.koofr.net) (10 GB, recomendada),
  [Yandex Disk](https://disk.yandex.com) (5 GB), pCloud (10 GB) o cualquier
  servidor Nextcloud — todos por el protocolo estándar WebDAV (más la API de
  pCloud). Koofr y Yandex exigen una **contraseña de aplicación** generada en
  su web (Koofr: Preferencias > Contraseñas).
- **Entrar**: forma recomendada desde la terminal, con diagnóstico completo:
  `analizador --nube-test email@ejemplo.com` (pregunta el servicio y la
  contraseña; si es correcta guarda las credenciales). Si falla muestra cada
  intento de login (método, URL, código HTTP). También desde la interfaz:
  pestaña `4` (EXPORTAR), tecla `n`. Las credenciales se guardan en
  `~/.config/analizador/nube.json` con permisos 600.
- **Automático**: al parar una grabación (con `b`, con `q` o al cumplirse la
  duración) los ficheros `.jsonl`, `.txt` y `_resumen.json` se suben a tu
  nube. En la nube se crea una subcarpeta por día con la fecha (p. ej.
  `analizador/16-12-2026`) y ahí se mete todo lo de ese día.
- **Manual**: tecla `m` en EXPORTAR, o `analizador --upload fichero...`
  desde la terminal.
- **Depuración**: con `ANALIZADOR_CLOUD_DEBUG=1` se escribe un log detallado
  en `~/.config/analizador/nube_debug.log`.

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

# Grabar 10 minutos, una muestra cada 5 s, en ambos formatos
sudo analizador --record 600 --every 5

# O desde la interfaz: pestaña 4 (EXPORTAR), configura con d/c/u y pulsa b
```
