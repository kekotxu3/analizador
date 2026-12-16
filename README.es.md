# analizador

**Monitor Wi-Fi para la terminal, inspirado en [wavemon](https://github.com/uoaerg/wavemon) — pensado para Raspberry Pi OS Lite por SSH.**

**[🇬🇧 English version](README.md)**

![Captura de la interfaz](docs/captura_tui.svg)

[![Release](https://img.shields.io/github/v/release/kekotxu3/analizador)](https://github.com/kekotxu3/analizador/releases/latest)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#instalaci%C3%B3n)
[![CI](https://github.com/kekotxu3/analizador/actions/workflows/test.yml/badge.svg)](https://github.com/kekotxu3/analizador/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi%20%7C%20Linux-lightgrey)](#instalaci%C3%B3n)

Monitor de red inalámbrica para la terminal, inspirado en **wavemon**, pensado
para **Raspberry Pi OS Lite** (funciona en cualquier Linux por SSH):

- **Todo desde la interfaz**: escribe `sudo analizador` y gestiona todo con
  teclas: refrescar, guardar, cambiar de interfaz, ayuda integrada (`h`).
- **Pestañas** (`1-4` o `Tab`): conexión, gráfico de señal en el tiempo (estilo
  wavemon), redes del entorno y exportación periódica. Solo ves lo que te
  interesa en cada momento.
- **Refresco rápido**: la conexión y la señal se actualizan cada segundo por
  defecto; el escaneo de redes va en segundo plano para no frenar la interfaz.
- **Guardar cómodamente**: tecla `s` y se generan dos ficheros: un informe
  `.txt` legible para ti y una instantánea `.json` con **todos** los datos
  importantes para dársela a una IA.
- **Grabación por periodos**: en la pestaña `EXPORTAR` eliges qué exportar
  (humanos / IA / ambos), cada cuánto y durante cuánto tiempo; también
  disponible sin interfaz con `--record`.

Escrito en Python 3 puro (solo librería estándar, incluida `curses`).

## Instalación

### Repositorio APT (recomendado: `apt install analizador`, se actualiza con `apt upgrade`)

Configuración única en Raspberry Pi OS / Debian:

```bash
echo "deb [trusted=yes] https://kekotxu3.github.io/analizador/apt ./" | sudo tee /etc/apt/sources.list.d/analizador.list
sudo apt update
sudo apt install analizador
```

A partir de ahí, cada release publicada en GitHub se recoge con el `apt` de
siempre:

```bash
sudo apt update && sudo apt upgrade
```

### Forma fácil (un comando, sin clonar nada)

Ejecuta el instalador publicado en el propio repositorio, que instala el
paquete sin que tengas que clonar nada:

```bash
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash
```

### Paquete .deb (con apt, sin pip)

Descarga el `.deb` de la última release e instálalo con apt:

```bash
wget -O analizador.deb https://github.com/kekotxu3/analizador/releases/latest/download/analizador.deb
sudo apt install ./analizador.deb
```

### Con pip (cuando esté publicado en PyPI)

```bash
sudo pip3 install analizador
```

> En Raspberry Pi OS reciente y Debian 12+, pip bloquea la instalación global
> (PEP 668). Usa el instalador de arriba, `pipx`, o añade
> `--break-system-packages`. Si ni siquiera tienes pip:
> `sudo apt install -y python3-pip`.

### En Raspberry Pi OS Lite

```bash
sudo apt update
sudo apt install -y python3-pip iw wireless-tools
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash
sudo analizador
```

(`sudo` es necesario para escanear las redes del entorno; sin él se ve la
conexión actual igualmente.)

## Uso

```bash
analizador        # interfaz visual estilo wavemon (esto es todo lo que necesitas)
```

### Todo se hace desde la interfaz

| Tecla | Acción |
|-------|--------|
| `1-4` / `Tab` | Cambiar de pestaña: CONEXIÓN · SEÑAL · REDES · EXPORTAR |
| `h` | Ayuda con todas las teclas |
| `r` | Refrescar datos |
| `s` | Guardar informe TXT (humano) + JSON (IA) con fecha y hora |
| `i` | Cambiar de interfaz inalámbrica |
| cursores / `j` `k` | Desplazarse por la lista de redes (pestaña REDES) |
| `+` / `-` | Más o menos velocidad de refresco |
| `d` / `c` / `u` | En EXPORTAR: destino, cadencia y duración de la grabación |
| `b` | En EXPORTAR: empezar o parar la grabación |
| `n` | En EXPORTAR: elegir tu nube (Koofr, Yandex, pCloud o Nextcloud) |
| `m` | En EXPORTAR: subir los análisis a la nube ahora |
| `q` | Salir |

Si prefieres no usar la interfaz, también existen `--txt`, `--json`,
`--save prefijo`, `--save-txt f.txt`, `--save-json f.json`,
`--record seg` (grabación por periodos), `--list-interfaces` y `--demo`
(datos de prueba sin hardware).

## Exportación de datos

| Destino | Formato | Contenido |
|---------|---------|-----------|
| Usuario | `.txt` | Informe legible: conexión, IP, señal, calidad y tabla de redes |
| IA | `.json` | Todo: metadatos (fecha, host, kernel), interfaz, enlace, IP, estadísticas de ruido/errores de `/proc/net/wireless`, redes detectadas con seguridad RSN/WPA y salidas crudas de `iw`/`wpa_cli`/`iwconfig` |

El formato del JSON está documentado en
[docs/FORMATO_DATOS.md](docs/FORMATO_DATOS.md) y hay un ejemplo en
[examples/](examples/). Los datos se recogen con `iw`, `wpa_cli` (nativo de
Raspberry Pi OS) o `iwconfig`, según lo que haya instalado.

## Grabación por periodos

Para guardar cómo evoluciona la red durante un tiempo (no solo el momento
actual) tienes dos caminos:

**Desde la interfaz**: pestaña `4` (EXPORTAR). Con `d` eliges el destino
(humano → IA → ambos), con `c` la cadencia (cada 1-60 s), con `u` la duración
(30 s hasta continuo) y con `b` empiezas o paras. Al parar se escriben:

- `analisis_(16-12-2026_18-45-30).txt` — una línea legible por muestra.
- `analisis_(16-12-2026_18-45-30).jsonl` — un JSON por muestra (para IA).
- `analisis_(...)_resumen.json` — media/mín/máx de señal y bitrate y
  todas las redes vistas con su señal media.

**Sin interfaz** (ideal para scripts o SSH largos):

```bash
sudo analizador --record 300 --every 5 --dest ambos
sudo analizador --record 0 --every 10 --dest ia --prefix noche   # hasta Ctrl+C
```

## Subir los análisis a la nube (gratis: Koofr, Yandex, pCloud o Nextcloud)

Los análisis se guardan en el directorio desde el que lanzas el programa
(`analisis_(...).txt/json` y las series). Para tenerlos además en la
nube sin hacer nada:

1. Crea una cuenta gratuita: [Koofr](https://app.koofr.net) (10 GB,
   **recomendada**), [Yandex Disk](https://disk.yandex.com) (5 GB),
   [pCloud](https://www.pcloud.com) (10 GB) o cualquier servidor Nextcloud.
   Con Koofr/Yandex, genera una **contraseña de aplicación** en su web
   (Koofr: Preferencias > Contraseñas) y úsala como contraseña.
2. Configura el login desde la terminal (recomendado, con diagnóstico completo):

```bash
sudo analizador --nube-test tu@email.com   # pregunta el servicio y la contraseña
```

   Si falla, muestra cada intento de login realizado (método, URL, código
   HTTP) para que se vea la causa exacta. También puedes hacerlo desde la
   interfaz: `sudo analizador`, pestaña `4` (EXPORTAR), tecla `n`.
3. Si el login es correcto, las credenciales se guardan en
   `~/.config/analizador/nube.json` con permisos 600 (en pCloud solo se guarda
   el token de sesión, nunca la contraseña). **Solo lo haces una vez**: la
   configuración sobrevive a las actualizaciones (`apt upgrade` no la toca) y
   se encuentra igual ejecutando `analizador` con o sin `sudo` (se guarda en
   tu home y es de tu usuario, no de root).
4. A partir de ahí, **cada grabación se sube sola** a tu nube al terminar
   (también si sales con `q` a mitad). En la nube se crea una **subcarpeta
   por día** con la fecha (p. ej. `analizador/16-12-2026`) y ahí se sube
   todo lo de ese día, para que sea fácil de gestionar. La tecla `m` sube
   cuando quieras los ficheros más recientes, y en la terminal:

```bash
sudo analizador --upload "analisis_(16-12-2026_18-45-30).txt"
sudo analizador --record 600 --every 5 --upload   # graba y sube al terminar
```

Koofr, Yandex y Nextcloud usan el protocolo estándar WebDAV (autenticación
básica por HTTPS), estable y sin depender de APIs propietarias que cambian con
el tiempo — pCloud retiró su autenticación por digest a finales de 2026 y eso
rompió todos los clientes externos. Con `ANALIZADOR_CLOUD_DEBUG=1` se escribe
un log detallado en `~/.config/analizador/nube_debug.log`.

## Problemas frecuentes

### `error: externally-managed-environment` al usar pip

Las versiones recientes de Raspberry Pi OS (y Debian 12+) bloquean
`pip3 install` global para proteger el sistema (PEP 668). Opciones, de mejor
a más directa:

```bash
# 1. Con el instalador (gestiona esto automáticamente):
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash

# 2. Con pipx, que crea un entorno virtual por ti:
sudo apt install -y pipx
pipx install analizador

# 3. Directo con la opción que recomienda el propio error:
sudo pip3 install --break-system-packages analizador
```

Nota: el instalador es el único que hace todo solo (instala `python3-pip`,
`iw` y `wireless-tools` si faltan).

### `apt upgrade` no actualiza analizador

Ejecuta este diagnóstico; casi siempre es una de estas causas:

```bash
analizador --version                 # lo que se ejecuta de verdad
dpkg -l analizador | tail -1         # versión instalada por apt
apt policy analizador                # versión candidata del repo
which analizador                     # /usr/bin = apt, /usr/local/bin = pip
```

- **¿Lo instalaste antes con pip3?** Entonces apt no lo gestiona y la copia
  de pip en `/usr/local/bin` tapa la de apt. Quítala y deja que apt se
  encargue a partir de ahora:

```bash
sudo pip3 uninstall -y analizador 2>/dev/null || \
  sudo pip3 uninstall -y --break-system-packages analizador
sudo apt update && sudo apt install analizador
```

- **¿La versión nueva se publicó hace pocos minutos?** GitHub Pages guarda
  caché hasta 10 minutos; espera un poco y repite `sudo apt update`.
- **¿No tienes el repo añadido?** Comprueba
  `cat /etc/apt/sources.list.d/analizador.list` — debe contener exactamente:
  `deb [trusted=yes] https://kekotxu3.github.io/analizador/apt ./`

### No se detectan redes del entorno

El escaneo (`iw scan`) necesita root: ejecuta `sudo analizador`.

## Publicar una versión nueva en PyPI

El paquete se publica automáticamente al crear una etiqueta:

```bash
git tag v0.2.0 && git push origin v0.2.0
```

Requisito único: activar "Trusted Publisher" en pypi.org para el proyecto
`analizador` apuntando al repositorio `kekotxu3/analizador` y el workflow
`.github/workflows/publish.yml` (o añadir el secret `PYPI_API_TOKEN`).

## Estructura del proyecto

```
analizador/
├── src/analizador/     # código (scanner, TUI, exportadores, CLI)
├── docs/               # uso y formato de datos
├── examples/           # capturas de ejemplo
├── tests/              # pruebas automáticas
├── install.sh          # instalación en un comando, sin clonar
├── .github/workflows/  # publicación automática en PyPI
├── Makefile            # make install / make test / make demo
└── pyproject.toml      # empaquetado (pip install analizador)
```

## Licencia

MIT — ver [LICENSE](LICENSE).
