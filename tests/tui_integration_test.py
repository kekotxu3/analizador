#!/usr/bin/env python3
"""Test de integración de la TUI en un terminal real (PTY) de 80x24.

Requiere la librería opcional `pyte` (emulador de terminal): pip install pyte.
Verifica que la interfaz se dibuja sin excepciones con señal fuerte y débil,
y que las teclas principales funcionan.

Uso: python3 tests/tui_integration_test.py
"""

import os
import pty
import select
import struct
import sys
import termios
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
COLS, ROWS = 80, 24

try:
    import pyte
except ImportError:
    pyte = None

CHILD_CODE = """
import sys
sys.path.insert(0, {src!r})
from analizador.demo import demo_snapshot
from analizador.ui import run_tui
signal = float(sys.argv[1])
snap = demo_snapshot()
snap.link.signal_dbm = signal
run_tui(snap, interval=3600.0)
""".format(src=SRC)


@unittest.skipIf(pyte is None, "requiere pyte (pip install pyte)")
class TestTuiIntegration(unittest.TestCase):
    def run_tui_scenario(self, signal_dbm, keys):
        pid, fd = pty.fork()
        if pid == 0:
            os.environ["PYTHONPATH"] = SRC
            os.environ["TERM"] = "xterm-256color"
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

        time.sleep(2.0)
        drain()
        text = "\n".join(screen.display)
        for key in keys:
            os.write(fd, key)
            time.sleep(0.3)
            drain(1.0)
        text_after = "\n".join(screen.display)
        os.write(fd, b"q")
        time.sleep(0.5)
        drain(0.5)
        _, status = os.waitpid(pid, 0)
        exit_code = os.waitstatus_to_exitcode(status)
        return text, text_after, exit_code

    def test_renders_with_strong_signal(self):
        text, _, exit_code = self.run_tui_scenario(-35.0, [])
        self.assertIn("ANALIZADOR", text)
        self.assertIn("CONEXIÓN", text)
        self.assertIn("NIVEL DE SEÑAL", text)
        self.assertIn("REDES (1-5 de 5)", text)
        self.assertIn("-35.0 dBm", text)
        self.assertEqual(exit_code, 0)

    def test_renders_with_weak_signal(self):
        text, _, exit_code = self.run_tui_scenario(-88.0, [])
        self.assertIn("-88.0 dBm", text)
        self.assertEqual(exit_code, 0)

    def test_help_and_save(self):
        _, text_after, exit_code = self.run_tui_scenario(-35.0, [b"h", b" ", b"s"])
        self.assertIn("Guardado:", text_after)
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
