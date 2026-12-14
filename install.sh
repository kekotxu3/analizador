#!/usr/bin/env bash
# Instalador del analizador, sin clonar nada:
#   wget -qO- https://raw.githubusercontent.com/kekotxu3/analizador/main/install.sh | sudo bash
#   (o ./install.sh dentro del repositorio)
# Instala automáticamente lo que falte: python3-pip, iw, wireless-tools.
set -euo pipefail

MODE="system"
if [[ "${1:-}" == "--user" ]]; then
    MODE="user"
fi

APT_UPDATED=0
apt_install() {
    if command -v apt-get >/dev/null 2>&1; then
        if [[ "$APT_UPDATED" == "0" ]]; then
            echo "Actualizando índice de paquetes (apt-get update)..."
            apt-get update -y >/dev/null 2>&1 || true
            APT_UPDATED=1
        fi
        echo "Instalando paquetes del sistema: $*"
        apt-get install -y "$@"
    fi
}

if ! command -v python3 >/dev/null 2>&1; then
    apt_install python3 || true
    if ! command -v python3 >/dev/null 2>&1; then
        echo "ERROR: falta python3 y no se pudo instalar automáticamente." >&2
        echo "       Instálalo con: sudo apt install -y python3" >&2
        exit 1
    fi
fi

if ! python3 -m pip --version >/dev/null 2>&1; then
    if [[ $EUID -eq 0 ]]; then
        apt_install python3-pip || true
    else
        echo "Falta pip; se necesita sudo para instalarlo (python3-pip)." >&2
        apt_install python3-pip || true
    fi
    if ! python3 -m pip --version >/dev/null 2>&1; then
        echo "ERROR: falta pip y no se pudo instalar automáticamente." >&2
        echo "       Instálalo con: sudo apt install -y python3-pip" >&2
        exit 1
    fi
fi

MISSING_TOOLS=()
for tool in iw iwconfig; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        MISSING_TOOLS+=("$tool")
    fi
done
if [[ ${#MISSING_TOOLS[@]} -gt 0 ]]; then
    if [[ $EUID -eq 0 ]] && command -v apt-get >/dev/null 2>&1; then
        apt_install iw wireless-tools || true
    else
        echo "AVISO: faltan ${MISSING_TOOLS[*]}; se capturarán menos datos." >&2
        echo "       Instálalos con: sudo apt install -y iw wireless-tools" >&2
    fi
fi

PIP_ARGS=()
if [[ "$MODE" == "user" ]]; then
    PIP_ARGS+=(--user)
elif [[ $EUID -ne 0 ]]; then
    PIP_ARGS+=(--user)
    echo "Sin root: se instala con --user (usa 'sudo ./install.sh' si quieres 'sudo analizador')." >&2
fi

SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)" || SCRIPT_DIR=""
fi

HAS_BREAK=0
if python3 -m pip install --help 2>/dev/null | grep -q -- "--break-system-packages"; then
    HAS_BREAK=1
fi

install_target() {
    local target="$1"
    if python3 -m pip install "${PIP_ARGS[@]}" "$target" >/dev/null 2>&1; then
        return 0
    fi
    if [[ "$HAS_BREAK" == "1" ]]; then
        python3 -m pip install --break-system-packages "${PIP_ARGS[@]}" "$target" >/dev/null 2>&1
    fi
}

if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/pyproject.toml" ]]; then
    echo "Instalando desde el repositorio local..."
    install_target "$SCRIPT_DIR"
else
    echo "Instalando desde PyPI..."
    if install_target analizador; then
        :
    else
        echo "No está en PyPI todavía; instalando desde GitHub..." >&2
        install_target "analizador @ git+https://github.com/kekotxu3/analizador.git"
    fi
fi

if command -v analizador >/dev/null 2>&1; then
    echo "Listo. Ejecuta: analizador  (o 'sudo analizador' para escanear redes)"
    echo "Prueba sin hardware: analizador --demo"
else
    echo "Instalado, pero 'analizador' no está en el PATH (cierra y abre la terminal)." >&2
fi
