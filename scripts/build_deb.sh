#!/usr/bin/env bash
# Construye el paquete .deb de analizador (para Raspbian/Debian):
#   ./scripts/build_deb.sh
# Genera build/analizador_<version>_all.deb. Se instala con:
#   sudo apt install ./analizador_<version>_all.deb
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml")"
STAGE="$ROOT/build/deb_root"
DEB="$ROOT/build/analizador_${VERSION}_all.deb"

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" \
    "$STAGE/usr/bin" \
    "$STAGE/usr/lib/python3/dist-packages" \
    "$STAGE/usr/share/doc/analizador"

cp -r "$ROOT/src/analizador" "$STAGE/usr/lib/python3/dist-packages/analizador"
find "$STAGE/usr/lib/python3/dist-packages" -name '__pycache__' -type d -exec rm -rf {} +
find "$STAGE/usr/lib/python3/dist-packages" -name '*.pyc' -delete

cat > "$STAGE/usr/bin/analizador" <<'WRAPPER'
#!/usr/bin/python3
import sys

from analizador.cli import main

sys.exit(main())
WRAPPER
chmod 755 "$STAGE/usr/bin/analizador"

cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: analizador
Version: ${VERSION}
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.9)
Recommends: iw, wireless-tools
Installed-Size: $(du -sk "$STAGE/usr" | cut -f1)
Maintainer: kekotxu3 <kekotxu3@users.noreply.github.com>
Homepage: https://github.com/kekotxu3/analizador
Description: Analizador WiFi con TUI tipo wavemon y exportacion de datos
 Analizador de redes WiFi para terminal (Raspbian/Debian): escaneo en vivo,
 grafico de senal dBm, pestañas, grabación periódica y exportación en formato
 legible (TXT) y para IA (JSON/JSONL). Subida opcional a la nube
 (Koofr, Yandex, pCloud o Nextcloud).
CONTROL

cat > "$STAGE/usr/share/doc/analizador/README" <<'DOC'
analizador
==========
Ejecuta "sudo analizador" (necesita root para escanear) o "analizador --demo".
Documentación: https://github.com/kekotxu3/analizador
DOC
gzip -n -9 -c "$ROOT/README.md" > "$STAGE/usr/share/doc/analizador/README.gz"
rm "$STAGE/usr/share/doc/analizador/README"

mkdir -p "$ROOT/build"
dpkg-deb --build --root-owner-group "$STAGE" "$DEB"
cp "$DEB" "$ROOT/build/analizador.deb"
echo "Generado: $DEB (copia estable: build/analizador.deb)"
