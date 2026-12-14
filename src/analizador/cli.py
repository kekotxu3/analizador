"""Interfaz de línea de comandos del analizador."""

import argparse
import os
import sys

from . import __version__
from .demo import demo_snapshot
from .export import format_txt, save_json, save_txt, snapshot_to_json_string


def build_parser():
    parser = argparse.ArgumentParser(
        prog="analizador",
        description="Monitor inalámbrico estilo wavemon con exportación de datos "
        "para humanos (TXT) y para IA (JSON completo).",
    )
    parser.add_argument("-i", "--interface", help="Interfaz inalámbrica a analizar (por defecto, la primera detectada)")
    parser.add_argument("--list-interfaces", action="store_true", help="Listar interfaces inalámbricas disponibles y salir")
    parser.add_argument("--txt", action="store_true", help="Imprimir informe legible en la salida estándar (sin interfaz)")
    parser.add_argument("--json", action="store_true", help="Imprimir la instantánea JSON completa en la salida estándar")
    parser.add_argument("--save-txt", metavar="FICHERO", help="Guardar informe legible en FICHERO")
    parser.add_argument("--save-json", metavar="FICHERO", help="Guardar instantánea JSON en FICHERO")
    parser.add_argument("--save", nargs="?", const="", metavar="PREFIJO", help="Guardar TXT y JSON (prefijo opcional de los ficheros)")
    parser.add_argument("--demo", action="store_true", help="Usar una instantánea de demostración (sin hardware real)")
    parser.add_argument("--interval", type=float, default=2.0, metavar="SEG", help="Intervalo de refresco de la interfaz (por defecto 2 s)")
    parser.add_argument("--version", action="version", version=f"analizador {__version__}")
    return parser


def get_snapshot(args):
    if args.demo:
        return demo_snapshot()
    from . import scanner

    if args.list_interfaces:
        interfaces = scanner.detect_interfaces()
        if interfaces:
            print("\n".join(interfaces))
        else:
            print("No se detectaron interfaces inalámbricas.", file=sys.stderr)
        return None
    return scanner.snapshot(interface=args.interface)


def run_headless(args, snapshot):
    if args.json:
        print(snapshot_to_json_string(snapshot))
    if args.txt:
        print(format_txt(snapshot))
    if args.save is not None:
        prefix = args.save or "analizador"
        json_path = os.path.abspath(f"{prefix}.json")
        txt_path = os.path.abspath(f"{prefix}.txt")
        save_json(snapshot, json_path)
        save_txt(snapshot, txt_path)
        print(f"Guardado: {json_path}")
        print(f"Guardado: {txt_path}")
    if args.save_txt:
        save_txt(snapshot, args.save_txt)
        print(f"Guardado: {args.save_txt}")
    if args.save_json:
        save_json(snapshot, args.save_json)
        print(f"Guardado: {args.save_json}")
    if not (args.json or args.txt or args.save is not None or args.save_txt or args.save_json):
        from .ui import run_tui

        run_tui(snapshot, interval=args.interval)
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.save is not None or args.save_txt or args.save_json:
        if not args.save and not args.save_txt and not args.save_json:
            args.save = ""

    snapshot = get_snapshot(args)
    if snapshot is None:
        return 0 if args.list_interfaces else 1
    return run_headless(args, snapshot)
