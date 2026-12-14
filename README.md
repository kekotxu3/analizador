# analizador

Monitor de red inalámbrica para la terminal, inspirado en **wavemon**, pensado
para **Raspberry Pi OS Lite** (funciona en cualquier Linux por SSH):

- **Todo desde la interfaz**: escribe `sudo analizador` y gestiona todo con
  teclas: refrescar, guardar, cambiar de interfaz, ayuda integrada (`h`).
- **Guardar cómodamente**: tecla `s` y se generan dos ficheros: un informe
  `.txt` legible para ti y una instantánea `.json` con **todos** los datos
  importantes para dársela a una IA.

Escrito en Python 3 puro (solo librería estándar, incluida `curses`).

## Instalación

### Forma fácil (un comando, sin clonar nada)

Ejecuta el instalador publicado en el propio repositorio, que instala el
paquete sin que tengas que clonar nada:

```bash
wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash
```

Cuando el paquete esté publicado en PyPI, bastará con:

```bash
sudo pip3 install analizador
```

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
| `h` | Ayuda con todas las teclas |
| `r` | Refrescar datos |
| `s` | Guardar informe TXT (humano) + JSON (IA) con fecha y hora |
| `i` | Cambiar de interfaz inalámbrica |
| cursores / `j` `k` | Desplazarse por la lista de redes |
| `+` / `-` | Más o menos velocidad de refresco |
| `q` | Salir |

Si prefieres no usar la interfaz, también existen `--txt`, `--json`,
`--save prefijo`, `--save-txt f.txt`, `--save-json f.json`,
`--list-interfaces` y `--demo` (datos de prueba sin hardware).

## Exportación de datos

| Destino | Formato | Contenido |
|---------|---------|-----------|
| Usuario | `.txt` | Informe legible: conexión, IP, señal, calidad y tabla de redes |
| IA | `.json` | Todo: metadatos (fecha, host, kernel), interfaz, enlace, IP, estadísticas de ruido/errores de `/proc/net/wireless`, redes detectadas con seguridad RSN/WPA y salidas crudas de `iw`/`wpa_cli`/`iwconfig` |

El formato del JSON está documentado en
[docs/FORMATO_DATOS.md](docs/FORMATO_DATOS.md) y hay un ejemplo en
[examples/](examples/). Los datos se recogen con `iw`, `wpa_cli` (nativo de
Raspberry Pi OS) o `iwconfig`, según lo que haya instalado.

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
