#!/usr/bin/env python3
"""Test de integración de la TUI en un terminal real (PTY) de 80x24.

Requiere la librería opcional `pyte` (emulador de terminal): pip install pyte.
Verifica las 4 pantallas (conexión, gráfico, redes, exportación), la grabación
periódica y las teclas principales.

Uso: python3 tests/tui_integration_test.py
"""

import glob
import json
import os
import pty
import select
import struct
import sys
import tempfile
import termios
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mock_pcloud import PASSWORD_N  # noqa: E402  (secretañ, para el test de ñ)
from mock_webdav import MockWebdavServer, PASSWORD as WDAV_PASSWORD, USER as WDAV_USER  # noqa: E402
COLS, ROWS = 80, 24
WORKDIR = tempfile.mkdtemp(prefix="analizador_tui_")

try:
    import pyte
except ImportError:
    pyte = None

CHILD_CODE = """
import os, sys
sys.path.insert(0, {src!r})
os.chdir({workdir!r})
from analizador.demo import demo_snapshot
from analizador.ui import run_tui
signal = float(sys.argv[1])
snap = demo_snapshot()
snap.link.signal_dbm = signal
run_tui(snap, interval=3600.0)
""".format(src=SRC, workdir=WORKDIR)


@unittest.skipIf(pyte is None, "requiere pyte (pip install pyte)")
class TestTuiIntegration(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        import shutil

        shutil.rmtree(WORKDIR, ignore_errors=True)

    def run_tui_scenario(self, signal_dbm, keys, extra_env=None):
        pid, fd = pty.fork()
        if pid == 0:
            os.environ["PYTHONPATH"] = SRC
            os.environ["TERM"] = "xterm-256color"
            for key, value in (extra_env or {}).items():
                os.environ[key] = value
            os.execv(
                sys.executable,
                [sys.executable, "-c", CHILD_CODE, str(signal_dbm)],
            )

        import fcntl

        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        screen = pyte.Screen(COLS, ROWS)
        stream = pyte.ByteStream(screen)

        def drain(timeout=1.5):
            while True:
                ready, _, _ = select.select([fd], [], [], timeout)
                if not ready:
                    break
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                stream.feed(chunk)

        def text():
            return "\n".join(screen.display)

        def press(key, settle=0.35):
            os.write(fd, key)
            time.sleep(settle)
            drain(0.8)

        time.sleep(2.0)
        drain()
        frames = {"0": text()}
        for tag, key, expect in keys:
            press(key)
            frames[tag] = text()
            if expect:
                self.assertIn(expect, frames[tag], f"paso {tag}: pantalla:\n{frames[tag]}")
        press(b"q", settle=0.5)
        drain(0.5)
        _, status = os.waitpid(pid, 0)
        exit_code = os.waitstatus_to_exitcode(status)
        return frames, text(), exit_code

    def test_renders_with_strong_signal(self):
        frames, _, exit_code = self.run_tui_scenario(-35.0, [])
        self.assertIn("ANALIZADOR", frames["0"])
        self.assertIn("CONEXIÓN", frames["0"])
        self.assertIn("-35.0 dBm", frames["0"])
        # Con las pestañas, la lista de redes solo se ve en la pantalla 3
        self.assertNotIn("REDES (", frames["0"])
        self.assertEqual(exit_code, 0)

    def test_renders_with_weak_signal(self):
        frames, _, exit_code = self.run_tui_scenario(-88.0, [])
        self.assertIn("-88.0 dBm", frames["0"])
        self.assertEqual(exit_code, 0)

    def test_tabs_and_graph(self):
        keys = [
            ("pantalla 2", b"2", "SEÑAL dBm EN EL TIEMPO"),
            ("pantalla 3", b"3", "REDES (1-5 de 5)"),
            ("pantalla 4", b"4", "EXPORTACIÓN PERIÓDICA"),
            ("tab cicla", b"\t", "CONEXIÓN"),
        ]
        frames, _, exit_code = self.run_tui_scenario(-35.0, keys)
        graph_frame = frames["pantalla 2"]
        self.assertIn("\u2500", graph_frame)  # curva de trazos estilo wavemon
        self.assertIn("-", graph_frame)      # rejilla
        self.assertIn("-30", graph_frame)
        self.assertIn("muestras", graph_frame)
        self.assertIn("REDES (1-5 de 5)", frames["pantalla 3"])
        self.assertEqual(exit_code, 0)

    def test_graph_scale_arrows(self):
        # En SEÑAL, flechas arriba/abajo cambian la escala (solo visual);
        # la tecla a vuelve a la automática.
        keys = [
            ("pantalla señal", b"2", "SEÑAL dBm EN EL TIEMPO"),
            ("zoom in", b"\x1b[A", "Escala del gráfico:"),
            ("zoom out", b"\x1b[B", "Escala del gráfico:"),
            ("automática", b"a", "Escala del gráfico: automática"),
        ]
        frames, _, exit_code = self.run_tui_scenario(-35.0, keys)
        self.assertIn("Escala del gráfico:", frames["zoom in"])
        self.assertIn("escala", frames["zoom out"])
        self.assertIn("automática", frames["automática"])
        self.assertEqual(exit_code, 0)

    def test_export_tab_and_recording(self):
        keys = [
            ("pantalla exportar", b"4", "EXPORTACIÓN PERIÓDICA"),
            ("destino humano", b"d", "Qué exportar: humano"),
            ("destino ia", b"d", "Qué exportar: ia"),
            ("destino ambos", b"d", "Qué exportar: ambos"),
            ("cadencia", b"c", None),
            ("duración", b"u", None),
            ("grabar", b"b", "GRABANDO"),
            ("parar", b"b", "Grabación terminada"),
        ]
        frames, _, exit_code = self.run_tui_scenario(-35.0, keys)
        self.assertIn("Grabación terminada", frames["parar"])
        self.assertEqual(exit_code, 0)

        files = os.listdir(WORKDIR)
        self.assertTrue(any(f.endswith(".jsonl") for f in files), files)
        self.assertTrue(any(f.endswith(".txt") for f in files), files)
        self.assertTrue(any(f.endswith("_resumen.json") for f in files), files)
        summary_file = glob.glob(os.path.join(WORKDIR, "*_resumen.json"))[0]
        with open(summary_file, encoding="utf-8") as handle:
            summary = json.load(handle)
        self.assertGreaterEqual(summary["muestras"], 1)

    def test_help_and_save(self):
        keys = [
            ("ayuda", b"h", "AYUDA"),
            ("cerrar ayuda", b" ", "1-4 pantallas"),
            ("guardar", b"s", "Guardado:"),
        ]
        frames, _, exit_code = self.run_tui_scenario(-35.0, keys)
        self.assertEqual(exit_code, 0)

    def test_cloud_login_koofr_and_auto_upload(self):
        # La nube de la interfaz es Koofr (WebDAV) sin menu de servicios.
        with MockWebdavServer() as server:
            env = {
                "ANALIZADOR_KOOFR_DAV": server.url,
                "ANALIZADOR_CONFIG_DIR": os.path.join(WORKDIR, "cfg"),
            }
            keys = [
                ("pantalla exportar", b"4", "EXPORTACI\u00d3N PERI\u00d3DICA"),
                ("formulario koofr", b"n", "NUBE \u00b7 KOOFR"),
                ("email", WDAV_USER.encode(), None),
                ("campo contrase\u00f1a", b"\r", None),
                ("contrase\u00f1a", WDAV_PASSWORD.encode(), None),
                ("entrar", b"\r", "Nube configurada: " + WDAV_USER),
                ("grabar", b"b", "GRABANDO"),
                ("parar y subir", b"b", "Grabaci\u00f3n terminada"),
            ]
            frames, _, exit_code = self.run_tui_scenario(-35.0, keys, extra_env=env)
            self.assertEqual(exit_code, 0)
            config = json.load(open(os.path.join(WORKDIR, "cfg", "nube.json"), encoding="utf-8"))
            self.assertEqual(config["tipo"], "webdav")
            self.assertEqual(config["user"], WDAV_USER)
            subidos = []
            for _ in range(50):  # la subida va en segundo plano
                subidos = list(server.files)
                if any(path.endswith(".jsonl") for path in subidos) and \
                        any(path.endswith("_resumen.json") for path in subidos):
                    break
                time.sleep(0.1)
            self.assertTrue(any(path.endswith(".jsonl") for path in subidos), subidos)
            self.assertTrue(any(path.endswith("_resumen.json") for path in subidos), subidos)

    def test_cloud_login_non_ascii_password(self):
        # Regresión: con getch() el formulario partía la ñ en bytes (mojibake)
        # y la nube rechazaba el login con credenciales correctas.
        with MockWebdavServer() as server:
            env = {
                "ANALIZADOR_KOOFR_DAV": server.url,
                "ANALIZADOR_CONFIG_DIR": os.path.join(WORKDIR, "cfg_n"),
                "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8",
            }
            keys = [
                ("pantalla exportar", b"4", "EXPORTACI\u00d3N PERI\u00d3DICA"),
                ("formulario koofr", b"n", "NUBE \u00b7 KOOFR"),
                ("email", WDAV_USER.encode(), None),
                ("campo contrase\u00f1a", b"\r", None),
                ("contrase\u00f1a con \u00f1", PASSWORD_N.encode(), None),
                ("entrar", b"\r", "Nube configurada: " + WDAV_USER),
            ]
            frames, _, exit_code = self.run_tui_scenario(-35.0, keys, extra_env=env)
            self.assertEqual(exit_code, 0)
            self.assertIn("Nube configurada: " + WDAV_USER, frames["entrar"])
            config = json.load(open(os.path.join(WORKDIR, "cfg_n", "nube.json"), encoding="utf-8"))
            self.assertEqual(config["password"], PASSWORD_N)

    def test_cloud_login_koofr_webdav_and_auto_upload(self):
        # Nueva nube por defecto: Koofr vía WebDAV (contraseña de aplicación).
        with MockWebdavServer() as server:
            env = {
                "ANALIZADOR_KOOFR_DAV": server.url,
                "ANALIZADOR_CONFIG_DIR": os.path.join(WORKDIR, "cfg_koofr"),
            }
            keys = [
                ("pantalla exportar", b"4", "EXPORTACI\u00d3N PERI\u00d3DICA"),
                ("formulario koofr", b"n", "NUBE \u00b7 KOOFR"),
                ("email", WDAV_USER.encode(), None),
                ("campo contrase\u00f1a", b"\r", None),
                ("contrase\u00f1a con \u00f1", WDAV_PASSWORD.encode(), None),
                ("entrar", b"\r", "Nube configurada: " + WDAV_USER),
                ("grabar", b"b", "GRABANDO"),
                ("parar y subir", b"b", "Grabaci\u00f3n terminada"),
            ]
            frames, _, exit_code = self.run_tui_scenario(-35.0, keys, extra_env=env)
            self.assertEqual(exit_code, 0)
            config = json.load(open(os.path.join(WORKDIR, "cfg_koofr", "nube.json"), encoding="utf-8"))
            self.assertEqual(config["tipo"], "webdav")
            self.assertEqual(config["user"], WDAV_USER)
            self.assertEqual(config["password"], WDAV_PASSWORD)
            subidos = []
            for _ in range(50):  # la subida va en segundo plano
                subidos = list(server.files)
                if any(path.endswith(".jsonl") for path in subidos) and \
                        any(path.endswith("_resumen.json") for path in subidos):
                    break
                time.sleep(0.1)
            self.assertTrue(any(path.endswith(".jsonl") for path in subidos), subidos)
            self.assertTrue(any(path.endswith("_resumen.json") for path in subidos), subidos)

    def test_cloud_login_non_ascii_password_posix_locale(self):
        # Regresión del entorno real de Raspbian Lite: sin locale UTF-8, la TUI
        # debe forzar C.UTF-8 para que la ñ llegue intacta.
        with MockWebdavServer() as server:
            env = {
                "ANALIZADOR_KOOFR_DAV": server.url,
                "ANALIZADOR_CONFIG_DIR": os.path.join(WORKDIR, "cfg_posix"),
                "LANG": "C",
                "LC_ALL": "C",
                "LC_CTYPE": "C",
            }
            keys = [
                ("pantalla exportar", b"4", "EXPORTACI\u00d3N PERI\u00d3DICA"),
                ("formulario koofr", b"n", "NUBE \u00b7 KOOFR"),
                ("email", WDAV_USER.encode(), None),
                ("campo contrase\u00f1a", b"\r", None),
                ("contrase\u00f1a con \u00f1", PASSWORD_N.encode(), None),
                ("entrar", b"\r", "Nube configurada: " + WDAV_USER),
            ]
            frames, _, exit_code = self.run_tui_scenario(-35.0, keys, extra_env=env)
            self.assertEqual(exit_code, 0)
            self.assertIn("Nube configurada: " + WDAV_USER, frames["entrar"])
            config = json.load(open(os.path.join(WORKDIR, "cfg_posix", "nube.json"), encoding="utf-8"))
            self.assertEqual(config["password"], PASSWORD_N)


if __name__ == "__main__":
    unittest.main(verbosity=2)
