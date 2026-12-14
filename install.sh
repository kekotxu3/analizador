#!/usr/bin/env bash
# Instalador del analizador (Linux).
# Uso: sudo ./install.sh        (instala para todos los usuarios)
#      ./install.sh --user      (instala solo para el usuario actual)
set -euo pipefail

cd "$(dirname "$0")"

MODE="system"
if [[ "${1:-}" == "--user" ]]; then
    MODE="user"
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: se necesita python3 (paquete python3 en tu gestor de paquetes)." >&2
    exit 1
fi

for tool in iw iwconfig iwlist; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "AVISO: no se encontró '$tool'; instálalo (p. ej. 'apt install iw wireless-tools') para capturar más datos." >&2
    fi
done

install_with_pip() {
    local extra=("$@")
    if [[ "$MODE" == "user" ]]; then
        extra+=(--user)
    elif [[ $EUID -ne 0 ]]; then
        extra+=(--user)
        echo "Sin permisos de root: se instala con --user." >&2
    fi
    python3 -m pip install "${extra[@]}" .
}

if install_with_pip; then
    :
else
    echo "pip bloqueó la instalación (externally-managed); reintentando..." >&2
    install_with_pip --break-system-packages
fi

if command -v analizador >/dev/null 2>&1; then
    echo "Listo: ejecuta 'analizador --help' para empezar."
    echo "Prueba rápida sin hardware: analizador --demo --txt"
else
    echo "Instalado, pero 'analizador' no está en el PATH. Prueba: python3 -m analizador --help" >&2
fi
