#!/usr/bin/env bash
# Genera un repositorio APT plano a partir de los .deb de un directorio:
#   ./scripts/build_apt_repo.sh build/apt
# Crea Packages, Packages.gz y Release para usarlo con:
#   deb [trusted=yes] https://<host>/<ruta> ./
set -euo pipefail

DIR="${1:?uso: build_apt_repo.sh <directorio-con-debs>}"
cd "$DIR"

: > Packages
for deb in *.deb; do
    [[ -e "$deb" ]] || continue
    dpkg-deb -f "$deb" >> Packages
    {
        printf 'Filename: ./%s\n' "$deb"
        printf 'Size: %s\n' "$(stat -c%s "$deb")"
        printf 'MD5Sum: %s\n' "$(md5sum "$deb" | cut -d' ' -f1)"
        printf 'SHA1: %s\n' "$(sha1sum "$deb" | cut -d' ' -f1)"
        printf 'SHA256: %s\n' "$(sha256sum "$deb" | cut -d' ' -f1)"
        printf '\n'
    } >> Packages
done

if [[ ! -s Packages ]]; then
    echo "ERROR: no hay .deb en $DIR" >&2
    exit 1
fi

gzip -9 -c Packages > Packages.gz

{
    printf 'Origin: analizador\n'
    printf 'Label: analizador\n'
    printf 'Suite: stable\n'
    printf 'Codename: stable\n'
    printf 'Architectures: all\n'
    printf 'Components: main\n'
    printf 'Description: Repositorio APT del analizador WiFi\n'
    printf 'Date: %s\n' "$(date -Ru)"
    for algo in MD5Sum SHA1 SHA256; do
        printf '%s:\n' "$algo"
        find . -type f ! -name Release ! -name '*.gpg' ! -name InRelease -printf '%P\n' \
            | LC_ALL=C sort | while read -r file; do
            hash=$(case "$algo" in
                MD5Sum) md5sum "$file";;
                SHA1) sha1sum "$file";;
                SHA256) sha256sum "$file";;
            esac | cut -d' ' -f1)
            printf ' %s %16d %s\n' "$hash" "$(stat -c%s "$file")" "$file"
        done
    done
} > Release

echo "Repositorio APT generado en $DIR ($(ls *.deb | wc -l) paquetes)"
