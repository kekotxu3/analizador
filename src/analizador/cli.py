"""Interfaz de línea de comandos del analizador."""

import argparse
import getpass
import os
import sys
import time

from . import __version__
from .demo import demo_snapshot
from .export import format_txt, save_json, save_txt, snapshot_to_json_string
from .recorder import DESTINOS, RecordingConfig, Recorder


def build_parser():
    parser = argparse.ArgumentParser(
        prog="analizador",
        description="Monitor inalámbrico estilo wavemon con pestañas, gráfico de señal, "
        "exportación para humanos (TXT) y para IA (JSON), y grabación por periodos.",
    )
    parser.add_argument("-i", "--interface", help="Interfaz inalámbrica a analizar (por defecto, la primera detectada)")
    parser.add_argument("--list-interfaces", action="store_true", help="Listar interfaces inalámbricas disponibles y salir")
    parser.add_argument("--txt", action="store_true", help="Imprimir informe legible en la salida estándar (sin interfaz)")
    parser.add_argument("--json", action="store_true", help="Imprimir la instantánea JSON completa en la salida estándar")
    parser.add_argument("--save-txt", metavar="FICHERO", help="Guardar informe legible en FICHERO")
    parser.add_argument("--save-json", metavar="FICHERO", help="Guardar instantánea JSON en FICHERO")
    parser.add_argument("--save", nargs="?", const="", metavar="PREFIJO", help="Guardar TXT y JSON (prefijo opcional de los ficheros)")
    parser.add_argument("--record", type=float, default=None, metavar="SEG", help="Grabar muestras durante SEG segundos (0 = hasta Ctrl+C) sin interfaz")
    parser.add_argument("--upload", nargs="*", metavar="FICHERO", help="Subir ficheros de análisis a la nube (Koofr, sesión configurada con --nube-test o desde la interfaz); con --record sube la grabación al terminar")
    parser.add_argument("--nube-test", nargs="?", const="", metavar="EMAIL", help="Configurar y probar el login en Koofr con diagnóstico detallado; pide la contraseña de aplicación por teclado")
    parser.add_argument("--every", type=float, default=5.0, metavar="SEG", help="Cadencia de las muestras al grabar (por defecto 5 s)")
    parser.add_argument("--dest", choices=DESTINOS, default="ambos", help="Destino de la grabación: humano, ia o ambos")
    parser.add_argument("--prefix", default=None, metavar="PREFIJO", help="Prefijo de los ficheros de grabación")
    parser.add_argument("--demo", action="store_true", help="Usar una instantánea de demostración (sin hardware real)")
    parser.add_argument("--interval", type=float, default=1.0, metavar="SEG", help="Intervalo de refresco de la interfaz (por defecto 1 s)")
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


def run_recording(args):
    config = RecordingConfig(
        destino=args.dest,
        cadencia_s=max(1, int(args.every)),
        duracion_s=int(args.record) if args.record > 0 else None,
    )
    recorder = Recorder(config, prefix=args.prefix or "analisis_")
    recorder.start()
    print(f"Grabando ({config.destino}, cada {config.cadencia_s} s, "
          f"duración {config.duracion_label()}). Ctrl+C para parar.")
    try:
        while recorder.active:
            if args.demo:
                from .demo import demo_snapshot

                snapshot = demo_snapshot()
            else:
                from . import scanner

                snapshot = scanner.snapshot(interface=args.interface)
            recorder.record(snapshot)
            time.sleep(min(0.5, config.cadencia_s))
    except KeyboardInterrupt:
        pass
    finally:
        paths = recorder.stop() or {}  # None si ya estaba parada
    for destino in ("ia", "humano", "resumen"):
        if paths.get(destino):
            print(f"Guardado ({destino}): {paths[destino]}")
    if args.upload is not None:
        files = [
            paths[key]
            for key in ("ia", "humano", "resumen")
            if paths.get(key) and os.path.exists(paths[key])
        ] or args.upload
        return upload_files_cli(files)
    return 0


def upload_files_cli(files):
    from . import cloud

    if not cloud.load_config():
        print("Nube sin configurar: abre la interfaz (analizador), pestaña EXPORTAR "
              "y pulsa n para configurar tu nube, o usa 'analizador --nube-test'.", file=sys.stderr)
        return 1
    uploaded, errors = cloud.upload_files(files)
    for name in uploaded:
        print(f"Subido: {name}")
    for error in errors:
        print(f"Fallo: {error}", file=sys.stderr)
    return 0 if uploaded and not errors else (0 if uploaded else 1)


def cloud_login_test(email):
    """Diagnóstico completo del login en Koofr; deja la sesión guardada si acierta."""
    from . import cloud
    from . import webdav

    url = webdav.koofr_url()
    if not email:
        try:
            email = input("Email de Koofr: ").strip()
        except EOFError:
            return 1
    password = getpass.getpass("Contraseña de aplicación de Koofr: ")
    if not email or not password:
        print("Faltan el email o la contraseña.", file=sys.stderr)
        return 1

    client = webdav.Webdav(url=url, user=email, password=password)
    print(f"Probando el login en Koofr ({url})...")
    try:
        client.check()
    except webdav.WebdavError as error:
        print(f"\nFALLO: {error}", file=sys.stderr)
        if client.attempts:
            print("\nIntentos realizados:", file=sys.stderr)
            for attempt in client.attempts:
                estado = "ok" if attempt["ok"] else "fallo"
                print(f"  {attempt['method']} {attempt['url']} -> {estado} "
                      f"{attempt['status']} {attempt['error']}", file=sys.stderr)
        print("\nPistas:", file=sys.stderr)
        print(" - Koofr exige una contraseña de aplicación (NO la de la cuenta):", file=sys.stderr)
        print("   koofr.com > Preferencias > Contraseñas > Generate new password", file=sys.stderr)
        print(" - Repite con ANALIZADOR_CLOUD_DEBUG=1 para ver cada respuesta en "
              f"{cloud.config_dir()}/nube_debug.log", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"\nSin conexión con Koofr: {error}", file=sys.stderr)
        return 1
    path = cloud.save_config({"tipo": "webdav", "user": email.strip(), "password": password, "url": url})
    print("\nLogin correcto en Koofr.")
    print(f"Credenciales guardadas en {path}: las grabaciones ya se subirán solas.")
    return 0


def run_headless(args, snapshot):
    if args.json:
        print(snapshot_to_json_string(snapshot))
    if args.txt:
        print(format_txt(snapshot))
    if args.save is not None:
        prefix = args.save or "analisis_"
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

    if args.upload is not None and args.record is None:
        if not args.upload:
            parser.error("--upload necesita al menos un fichero (o úsalo junto a --record)")
        return upload_files_cli(args.upload)

    if args.nube_test is not None:
        return cloud_login_test(args.nube_test)

    if args.record is not None:
        return run_recording(args)

    snapshot = get_snapshot(args)
    if snapshot is None:
        return 0 if args.list_interfaces else 1
    return run_headless(args, snapshot)
