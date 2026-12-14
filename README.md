# analizador

Monitor de red inalámbrica para la terminal, inspirado en **wavemon**, con dos
formas cómodas de guardar los datos:

- **Modo visual**: interfaz de texto (TUI) con paneles de conexión, señal
  histórica y redes del entorno, como wavemon.
- **Modo humano**: informe `.txt` legible de un vistazo.
- **Modo IA**: instantánea `.json` con **todos** los datos importantes
  (metadatos, interfaz, enlace, estadísticas de `/proc/net/wireless`, redes
  detectadas y salidas crudas de los comandos), pensada para dársela a una IA.

Escrito en Python 3 puro (solo librería estándar, incluida `curses`).

## Instalación

En el repositorio clonado:

```bash
git clone https://github.com/kekotxu3/analizador
cd analizador
sudo ./install.sh          # instalar para todos los usuarios
./install.sh --user        # o solo para tu usuario (sin root)
```

Con `make` también vale:

```bash
sudo make install
```

Requisitos del sistema (la mayoría de distribuciones ya los traen):
`python3` y, para más datos, `iw` / `wireless-tools` (`apt install iw wireless-tools`).

## Uso

```bash
analizador                     # interfaz visual estilo wavemon
analizador -i wlan1            # analizar una interfaz concreta
analizador --txt               # informe legible por pantalla
analizador --json              # instantánea JSON completa por pantalla
analizador --save captura      # guarda captura.txt (humano) + captura.json (IA)
analizador --save-json datos.json --save-txt informe.txt
analizador --list-interfaces   # listar interfaces inalámbricas
analizador --demo              # datos de demostración (sin hardware real)
```

También funciona sin instalar: `python3 -m analizador`.

### Atajos en el modo visual

| Tecla | Acción |
|-------|--------|
| `r` | Refrescar datos |
| `s` | Guardar TXT + JSON con marca de tiempo |
| `i` | Cambiar de interfaz |
| `+` / `-` | Más/menos velocidad de refresco |
| `q` | Salir |

## Exportación de datos

| Destino | Formato | Contenido |
|---------|---------|-----------|
| Usuario | `.txt` | Informe legible: conexión, señal, calidad y tabla de redes |
| IA | `.json` | Todo: metadatos (fecha, host, kernel), interfaz, enlace, estadísticas de ruido/errores, redes detectadas con seguridad y detalles RSN/WPA, y las salidas crudas de `iw`/`iwconfig` |

Consulta [docs/FORMATO_DATOS.md](docs/FORMATO_DATOS.md) para el detalle del
JSON y ejemplos de uso con una IA. Un ejemplo real está en
[examples/](examples/).

## Estructura del proyecto

```
analizador/
├── src/analizador/     # código (scanner, TUI, exportadores, CLI)
├── docs/               # uso y formato de datos
├── examples/           # capturas de ejemplo
├── tests/              # pruebas automáticas
├── install.sh          # instalación sencilla
├── Makefile            # make install / make test / make demo
└── pyproject.toml      # empaquetado (pip install .)
```

## Permisos

Ver la conexión actual funciona sin privilegios. **Escanear redes del
entorno** (`iw scan`) necesita root en la mayoría de sistemas:
`sudo analizador` o `sudo setcap cap_net_admin+ep $(which python3)`.

## Licencia

MIT — ver [LICENSE](LICENSE).
