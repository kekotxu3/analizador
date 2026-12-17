#!/usr/bin/env python3
"""Pruebas del analizador: python3 tests/run_tests.py (sin dependencias)."""

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from analizador import cloud, export, scanner, webdav  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mock_pcloud import MockPCloudServer, PASSWORD, PASSWORD_N, TOKEN, USER  # noqa: E402
from mock_webdav import MockWebdavServer, PASSWORD as WDAV_PASSWORD, USER as WDAV_USER  # noqa: E402
from analizador.demo import demo_snapshot  # noqa: E402
from analizador.models import freq_to_channel, band_from_freq  # noqa: E402
from analizador.ui import Tui, auto_range, graph_lines, histogram, quality_from_signal, rango_escala, ESPANA_MAX, ESPANA_MIN  # noqa: E402
from analizador.recorder import RecordingConfig, Recorder, build_summary, format_sample_txt, sample_from_snapshot  # noqa: E402

IW_SCAN_OUTPUT = """\
BSS a4:2b:b0:11:22:33(on wlan0) -- associated
\tfreq: 5180
\tsignal: -52.00 dBm
\tSSID: MiRed_5G
\tcapability: ESS Spectrum Mgmt
\tRSN:\t* Version: 1
\t * Group cipher: CCMP
BSS f8:1a:67:aa:bb:cc(on wlan0)
\tfreq: 2412
\tsignal: -71.00 dBm
\tSSID: Vodafone-2A4B
\tcapability: ESS
\tWPA:\t * Version: 1
BSS 66:77:88:99:aa:bb(on wlan0)
\tfreq: 5985
\tsignal: -77.00 dBm
\tSSID: CAFETERIA
\tcapability: ESS
\tRSN:\t * AKM suite 8
BSS 00:11:22:33:44:55(on wlan0)
\tfreq: 2462
\tsignal: -83.00 dBm
\tSSID:
\tcapability: ESS
"""

IWLIST_SCAN_OUTPUT = """\
          Cell 01 - Address: 24:F5:AA:12:34:56
                    Channel:6
                    Frequency:2.437 GHz (Channel 6)
                    Quality=70/70  Signal level=-40 dBm
                    Encryption key:on
                    ESSID:"Casa"
                    Bit Rate:54 Mb/s
          Cell 02 - Address: 00:1A:2B:3C:4D:5E
                    Channel:11
                    Frequency:2.462 GHz (Channel 11)
                    Quality:30/70  Signal level:-80 dBm
                    Encryption key:off
                    ESSID:""
"""


class TestModels(unittest.TestCase):
    def test_freq_to_channel(self):
        self.assertEqual(freq_to_channel(2412), 1)
        self.assertEqual(freq_to_channel(2437), 6)
        self.assertEqual(freq_to_channel(2484), 14)
        self.assertEqual(freq_to_channel(5180), 36)
        self.assertEqual(freq_to_channel(5985), 7)
        self.assertIsNone(freq_to_channel(1000))

    def test_band_from_freq(self):
        self.assertEqual(band_from_freq(2437), "2.4 GHz")
        self.assertEqual(band_from_freq(5180), "5 GHz")
        self.assertEqual(band_from_freq(6115), "6 GHz")
        self.assertIsNone(band_from_freq(None))


class TestIwScanParser(unittest.TestCase):
    def test_parse(self):
        aps = scanner.parse_iw_scan(IW_SCAN_OUTPUT)
        self.assertEqual(len(aps), 4)
        by_bssid = {ap.bssid: ap for ap in aps}

        mi_red = by_bssid["a4:2b:b0:11:22:33"]
        self.assertEqual(mi_red.ssid, "MiRed_5G")
        self.assertEqual(mi_red.frequency_mhz, 5180)
        self.assertEqual(mi_red.channel, 36)
        self.assertEqual(mi_red.band, "5 GHz")
        self.assertEqual(mi_red.signal_dbm, -52.0)
        self.assertEqual(mi_red.security, "WPA2")

        vodafone = by_bssid["f8:1a:67:aa:bb:cc"]
        self.assertEqual(vodafone.security, "WPA1")
        self.assertEqual(vodafone.channel, 1)

        cafeteria = by_bssid["66:77:88:99:aa:bb"]
        self.assertEqual(cafeteria.security, "WPA3")
        self.assertEqual(cafeteria.band, "6 GHz")

        oculta = by_bssid["00:11:22:33:44:55"]
        self.assertIsNone(oculta.ssid)


class TestIwlistScanParser(unittest.TestCase):
    def test_parse(self):
        aps = scanner.parse_iwlist_scan(IWLIST_SCAN_OUTPUT)
        self.assertEqual(len(aps), 2)
        casa = aps[0]
        self.assertEqual(casa.bssid, "24:f5:aa:12:34:56")
        self.assertEqual(casa.ssid, "Casa")
        self.assertEqual(casa.frequency_mhz, 2437)
        self.assertEqual(casa.signal_dbm, -40.0)
        self.assertEqual(casa.security, "WEP/WPA")
        abierta = aps[1]
        self.assertEqual(abierta.security, "abierta")


WPA_STATUS_OUTPUT = """\
bssid=a4:2b:b0:11:22:33
freq=5180
ssid=MiRed_5G
ip_address=192.168.1.42
wpa_state=COMPLETED
key_mgmt=WPA2-PSK
"""

SIGNAL_POLL_OUTPUT = """\
RSSI=-52
LINKSPEED=866
NOISE=-95
FREQUENCY=5180
"""


class TestWpaCliParsers(unittest.TestCase):
    def test_status(self):
        fields = scanner.parse_wpa_status(WPA_STATUS_OUTPUT)
        self.assertEqual(fields["ssid"], "MiRed_5G")
        self.assertEqual(fields["wpa_state"], "COMPLETED")
        self.assertEqual(fields["ip_address"], "192.168.1.42")

    def test_signal_poll(self):
        fields = scanner.parse_signal_poll(SIGNAL_POLL_OUTPUT)
        self.assertEqual(fields["RSSI"], "-52")
        self.assertEqual(fields["LINKSPEED"], "866")

    def test_histogram_uses_ascii(self):
        line = histogram([-50, -70, -90], 40)
        self.assertEqual(len(line), 3)
        self.assertEqual(histogram([None], 40), "(sin datos)")
        self.assertEqual(histogram([None, None], 40), "(sin datos)")

    def test_histogram_never_crashes_on_any_signal(self):
        for dbm in range(-120, 21):
            line = histogram([float(dbm)], 40)
            self.assertEqual(len(line), 1)
            self.assertIn(line, " .:-=+*#%@")

    def test_histogram_strong_signals_regression(self):
        for dbm in (-44, -40, -35, -30, -10, 0):
            self.assertEqual(len(histogram([float(dbm)], 40)), 1)


class TestSysDetection(unittest.TestCase):
    def test_detect_via_sysfs(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "wlan0", "wireless"))
            os.makedirs(os.path.join(tmp, "eth0"))
            os.makedirs(os.path.join(tmp, "wlan1", "phy80211"))
            self.assertEqual(scanner.detect_interfaces(sys_base=tmp), ["wlan0", "wlan1"])

    def test_empty_sysfs(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            result = scanner.detect_interfaces(sys_base=tmp)
            self.assertIsInstance(result, list)


class TestDemoSnapshot(unittest.TestCase):
    def test_snapshot_valid(self):
        snap = demo_snapshot()
        data = snap.to_dict()
        self.assertEqual(data["selected_interface"], "wlan0")
        self.assertTrue(data["link"]["connected"])
        self.assertEqual(len(data["access_points"]), 5)
        signals = [ap["signal_dbm"] for ap in data["access_points"]]
        self.assertEqual(signals, sorted(signals, reverse=True))


class TestExporters(unittest.TestCase):
    def test_json_and_txt_files(self):
        snap = demo_snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            json_path = os.path.join(tmp, "captura.json")
            txt_path = os.path.join(tmp, "captura.txt")
            export.save_json(snap, json_path)
            export.save_txt(snap, txt_path)

            with open(json_path, encoding="utf-8") as handle:
                data = json.load(handle)
            self.assertEqual(data["meta"]["tool"], "analizador")
            self.assertIn("access_points", data)

            with open(txt_path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("ANALIZADOR", text)
            self.assertIn("REDES DETECTADAS (5)", text)
            self.assertIn("MiRed_5G", text)


class TestUiHelpers(unittest.TestCase):
    def test_histogram(self):
        self.assertEqual(histogram([], 40), "(sin datos)")
        line = histogram([-50, -70, -90], 40)
        self.assertEqual(len(line), 3)

    def test_quality_and_color(self):
        self.assertEqual(quality_from_signal(-100), 0)
        self.assertEqual(quality_from_signal(-40), 100)
        self.assertEqual(quality_from_signal(-70), 50)
        self.assertIsNone(quality_from_signal(None))

    def test_demo_refresh_data_no_crash(self):
        # En modo demo, refresh_data() se ejecuta cada intervalo sin hilo de
        # escaneo: no debe fallar por atributos sin inicializar (bug real).
        tui = Tui(demo_snapshot(), interval=1.0)
        self.assertFalse(tui.live)
        tui.refresh_data()
        self.assertTrue(tui.history)
        self.assertIsInstance(tui.aps, list)

    def test_signal_color_needs_screen(self):
        import curses

        try:
            curses.color_pair(1)
        except curses.error:
            pass


class TestGraph(unittest.TestCase):
    def test_shape_wavemon_style(self):
        lines = graph_lines([-52.0] * 5, width=14, height=11)
        self.assertEqual(len(lines), 11)
        for line in lines:
            self.assertEqual(len(line), 14)
        joined = "\n".join(lines)
        # curva de trazos (un caracter por muestra) como en wavemon
        self.assertIn("\u2500", joined)
        # rejilla de '-' cada 5 filas contando desde abajo
        self.assertIn("-", lines[-1])
        # etiquetas dBm: arriba el maximo, abajo el minimo
        self.assertIn("-30", lines[0])
        self.assertIn("-100", lines[-1])

    def test_curve_rises_with_signal(self):
        def curve_row(dbm):
            lines = graph_lines([float(dbm)], width=1, height=10)
            return [index for index, line in enumerate(lines) if "\u2500" in line][0]

        # cuanto mejor la senal, mas arriba (fila menor) el trazo
        self.assertLess(curve_row(-40), curve_row(-60))
        self.assertLess(curve_row(-60), curve_row(-90))

    def test_grid_every_five_rows(self):
        height = 11
        lines = graph_lines([-52.0] * 3, width=8, height=height)
        for row in range(height):
            if (height - 1 - row) % 5 == 0:
                # '-' en toda la fila, salvo donde la pisa la etiqueta dBm
                self.assertTrue(set(lines[row]) <= set("-0123456789"), lines[row])
        # filas sin rejilla: solo espacios y posibles trazos de curva
        for row in range(height):
            if (height - 1 - row) % 5 != 0:
                self.assertTrue(set(lines[row]) <= {" ", "\u2500"})

    def test_labels_end_before_right_edge(self):
        width, height = 30, 11
        lines = graph_lines([-52.0] * 3, width=width, height=height)
        for row in range(height):
            if (height - 1 - row) % 5 == 0 or row == 0:
                etiqueta = f"{round(-100 + (height - 1 - row) * 70 / (height - 1))}"
                self.assertIn(etiqueta, lines[row])
                self.assertLess(lines[row].index(etiqueta) + len(etiqueta), width - 4 + len(etiqueta) + 1)

    def test_never_crashes_on_any_signal(self):
        for dbm in range(-120, 21):
            graph_lines([float(dbm)], width=3, height=6)

    def test_empty_history(self):
        lines = graph_lines([], width=4, height=6)
        self.assertEqual(len(lines), 6)
        self.assertTrue(all("\u2500" not in line for line in lines))


class TestEscala(unittest.TestCase):
    """Escala manual del gráfico con las flechas (solo visual)."""

    def test_span_respected(self):
        top, bottom = rango_escala([-52.0] * 10, 30)
        self.assertEqual(top - bottom, 30)

    def test_centered_on_data(self):
        top, bottom = rango_escala([-80.0, -78.0], 40)
        self.assertGreaterEqual(top, max([-80.0, -78.0]))
        self.assertLessEqual(bottom, min([-80.0, -78.0]))

    def test_rounded_to_multiples_of_five(self):
        top, bottom = rango_escala([-47.0], 30)
        self.assertEqual(top % 5, 0)
        self.assertEqual(bottom % 5, 0)

    def test_span_clamped(self):
        self.assertEqual(
            rango_escala([-50.0], 500)[0] - rango_escala([-50.0], 500)[1], ESPANA_MAX)
        self.assertEqual(
            rango_escala([-50.0], 1)[0] - rango_escala([-50.0], 1)[1], ESPANA_MIN)

    def test_empty_history_does_not_crash(self):
        top, bottom = rango_escala([], 30)
        self.assertEqual(top - bottom, 30)


class TestAutoRange(unittest.TestCase):
    def test_defaults_without_data(self):
        self.assertEqual(auto_range([]), (-30, -100))
        self.assertEqual(auto_range([None, None]), (-30, -100))

    def test_strong_signal_not_saturated(self):
        # Señal muy fuerte: el máximo no debe ocupar todo el alto del gráfico
        history = [-27.0 + (i % 3) for i in range(20)]
        top, bottom = auto_range(history)
        self.assertGreater(top, max(history))
        self.assertGreater(top - bottom, 0)
        lines = graph_lines(history, width=10, height=10, top=top, bottom=bottom)
        column_heights = [
            sum(1 for row in range(10) if lines[row][5 + col: 6 + col] == "#")
            for col in range(10)
        ]
        self.assertLess(max(column_heights), 10)

    def test_weak_signal_not_flat(self):
        history = [-85.0 + (i % 5) for i in range(20)]
        top, bottom = auto_range(history)
        self.assertLess(bottom, min(history))
        self.assertGreaterEqual(top, max(history))

    def test_flat_signal_gets_minimum_span(self):
        top, bottom = auto_range([-52.0] * 10)
        self.assertGreaterEqual(top - bottom, 10)
        self.assertGreater(top, -52.0)
        self.assertLess(bottom, -52.0)

    def test_wide_range_keeps_all_data_inside(self):
        history = [-30.0, -50.0, -70.0, -90.0]
        top, bottom = auto_range(history)
        self.assertGreater(top, -30.0)
        self.assertLess(bottom, -90.0)

    def test_bounds_are_multiples_of_five(self):
        for history in ([-27.3, -44.7], [-88.1], [-33.0, -34.0, -35.0]):
            top, bottom = auto_range(history)
            self.assertEqual(top % 5, 0)
            self.assertEqual(bottom % 5, 0)


class TestRecorder(unittest.TestCase):
    def test_config_cycles(self):
        config = RecordingConfig()
        self.assertEqual(config.destino, "ambos")
        config.next_destino()
        self.assertEqual(config.destino, "humano")
        config.next_cadencia()
        self.assertEqual(config.cadencia_s, 10)
        config.next_duracion()
        self.assertEqual(config.duracion_s, 30)
        self.assertEqual(config.duracion_label(), "30 s")

    def test_sample_strips_raw_but_keeps_data(self):
        sample = sample_from_snapshot(demo_snapshot())
        self.assertEqual(sample["link"]["raw"], "")
        for ap in sample["access_points"]:
            self.assertEqual(ap["raw"], "")
        self.assertEqual(sample["link"]["ssid"], "MiRed_5G")
        self.assertEqual(len(sample["access_points"]), 5)

    def test_format_sample_txt(self):
        line = format_sample_txt(sample_from_snapshot(demo_snapshot()))
        self.assertIn("MiRed_5G", line)
        self.assertIn("señal=-52.0dBm", line)
        self.assertIn("IP=192.168.1.42", line)
        self.assertIn("redes=5", line)

    def test_build_summary(self):
        samples = [sample_from_snapshot(demo_snapshot()) for _ in range(3)]
        summary = build_summary(samples)
        self.assertEqual(summary["muestras"], 3)
        self.assertEqual(summary["señal"]["max_dbm"], -52.0)
        self.assertIn("a4:2b:b0:11:22:32", summary["redes_vistas"])

    def test_recorder_names_and_double_stop(self):
        # Nombres pedidos: analisis_(16-12-2026_18-45-30)... y stop() solo
        # devuelve rutas la primera vez (evita subir dos veces lo mismo).
        import re

        with tempfile.TemporaryDirectory() as tmp:
            config = RecordingConfig(destino="ambos", cadencia_s=1)
            recorder = Recorder(config, prefix=os.path.join(tmp, "analisis_"))
            recorder.start()
            recorder.record(demo_snapshot(), now=0)
            patron = re.compile(r"analisis_\(\d{2}-\d{2}-\d{4}_\d{2}-\d{2}-\d{2}\)\.jsonl$")
            self.assertRegex(recorder.paths["ia"], patron)
            primero = dict(recorder.paths)
            paths = recorder.stop()
            self.assertIsNotNone(paths)
            self.assertIn("resumen", paths)
            self.assertIsNone(recorder.stop())  # segunda parada: ya no hay rutas
            recorder.start()  # nueva grabación: rutas limpias, nombre nuevo
            recorder.record(demo_snapshot(), now=0)
            self.assertNotEqual(recorder.paths["ia"], primero["ia"])

    def test_default_paths_format(self):
        import re

        from analizador.export import default_paths

        json_path, txt_path = default_paths()
        patron = re.compile(r"analisis_\(\d{2}-\d{2}-\d{4}_\d{2}-\d{2}-\d{2}\)\.json$")
        self.assertRegex(json_path, patron)
        self.assertTrue(txt_path.endswith(".txt"))

    def test_recorder_full_flow(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            config = RecordingConfig(destino="ambos", cadencia_s=1, duracion_s=3)
            recorder = Recorder(config, prefix=os.path.join(tmp, "serie"))
            recorder.start()
            for now in (0, 0.5, 1, 2, 3):
                recorder.record(demo_snapshot(), now=now)
            self.assertFalse(recorder.active)
            self.assertEqual(len(recorder.samples), 4)

            with open(recorder.paths["ia"], encoding="utf-8") as handle:
                lines = [json.loads(line) for line in handle if line.strip()]
            self.assertEqual(len(lines), 4)
            self.assertEqual(lines[0]["link"]["ssid"], "MiRed_5G")

            with open(recorder.paths["humano"], encoding="utf-8") as handle:
                txt = handle.read()
            self.assertEqual(txt.count("\n"), 4)

            with open(recorder.paths["resumen"], encoding="utf-8") as handle:
                summary = json.load(handle)
            self.assertEqual(summary["muestras"], 4)
            self.assertEqual(summary["meta_ficheros"]["cadencia_s"], 1)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        return subprocess.run(
            [sys.executable, "-m", "analizador", *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=tempfile.gettempdir(),
            timeout=60,
        )

    def test_version(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn("analizador", result.stdout)

    def test_demo_txt(self):
        result = self.run_cli("--demo", "--txt")
        self.assertEqual(result.returncode, 0)
        self.assertIn("REDES DETECTADAS (5)", result.stdout)
        self.assertIn("MiRed_5G", result.stdout)

    def test_demo_json(self):
        result = self.run_cli("--demo", "--json")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertEqual(data["meta"]["mode"], "demo")

    def test_demo_save(self):
        result = self.run_cli("--demo", "--save", "prueba_cli")
        self.assertEqual(result.returncode, 0)
        cwd = result.stdout.split("Guardado: ")[1].split("\n")[0]
        directory = os.path.dirname(cwd)
        self.assertTrue(os.path.exists(os.path.join(directory, "prueba_cli.json")))
        self.assertTrue(os.path.exists(os.path.join(directory, "prueba_cli.txt")))
        with open(os.path.join(directory, "prueba_cli.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["selected_interface"], "wlan0")

    def test_list_interfaces_without_hardware(self):
        result = self.run_cli("--list-interfaces")
        self.assertIn(result.returncode, (0,))

    def test_record_headless(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            prefix = os.path.join(tmp, "serie")
            result = self.run_cli("--demo", "--record", "2", "--every", "1",
                                  "--dest", "ambos", "--prefix", prefix)
            self.assertEqual(result.returncode, 0, result.stderr)
            files = [f for f in os.listdir(tmp) if f.startswith("serie")]
            self.assertTrue(any(f.endswith(".jsonl") for f in files), files)
            self.assertTrue(any(f.endswith(".txt") for f in files), files)
            self.assertTrue(any(f.endswith("_resumen.json") for f in files), files)



class TestCloud(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = MockPCloudServer()
        cls.server.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.httpd.shutdown()
        cls.server.httpd.server_close()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nube_test_")
        # el servidor es compartido por la clase: limpiar el historial de logins
        self.server.login_attempts.clear()
        self.server.login_params = None
        self._old = {key: os.environ.get(key) for key in ("ANALIZADOR_CONFIG_DIR", "ANALIZADOR_PCLOUD_API")}
        os.environ["ANALIZADOR_CONFIG_DIR"] = os.path.join(self.tmp, "cfg")
        os.environ["ANALIZADOR_PCLOUD_API"] = self.server.url

    def tearDown(self):
        for key, value in self._old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_login_ok_returns_token(self):
        client = cloud.PCloud()
        data = client.login(USER, PASSWORD)
        self.assertEqual(data["auth"], "TOKEN123")
        self.assertEqual(client.auth, "TOKEN123")

    def test_login_sends_username_parameter(self):
        # Regresión: la API de pCloud exige el parámetro "username" (error 1153
        # con "user": Please provide 'username').
        cloud.PCloud().login(USER, PASSWORD)
        self.assertEqual(self.server.login_params.get("username"), USER)

    def test_login_by_plain_password_over_https(self):
        # Desde noviembre de 2026 pCloud retiró el digest: la contraseña plana
        # por HTTPS es el primer intento (en /login).
        client = cloud.PCloud()
        client.login(USER, PASSWORD)
        self.assertEqual(self.server.login_params.get("username"), USER)
        self.assertEqual(self.server.login_params.get("password"), PASSWORD)

    def test_login_first_attempt_sends_plain_password(self):
        # Regresión: el primer intento debe ser /login con la contraseña plana
        # (el digest quedó retirado por pCloud y siempre devuelve error).
        client = cloud.PCloud()
        client.login(USER, PASSWORD)
        first = self.server.login_attempts[0]
        self.assertEqual(first.get("username"), USER)
        self.assertEqual(first.get("password"), PASSWORD)
        self.assertNotIn("passworddigest", first)

    def test_login_username_is_lowercased(self):
        # Como el SDK oficial: el email se normaliza a minúsculas antes de
        # autenticar (mayúsculas en el email no deben romper el login).
        client = cloud.PCloud()
        client.login("TEST@EXAMPLE.COM", PASSWORD)
        self.assertEqual(self.server.login_params.get("username"), "test@example.com")

    def test_login_error_mentions_hosts_and_records_attempts(self):
        with self.assertRaises(cloud.PCloudError) as ctx:
            cloud.PCloud().login(USER, "incorrecta")
        self.assertIn(self.server.url, str(ctx.exception))
        client = cloud.PCloud()
        with self.assertRaises(cloud.PCloudError):
            client.login(USER, "incorrecta")
        endpoints = [a["endpoint"] for a in client.attempts]
        self.assertIn("login", endpoints)
        self.assertIn("userinfo", endpoints)
        self.assertIn("login+digest", endpoints)

    def test_debug_log_written_when_enabled(self):
        os.environ["ANALIZADOR_CLOUD_DEBUG"] = "1"
        try:
            with self.assertRaises(cloud.PCloudError):
                cloud.PCloud().login(USER, "incorrecta")
        finally:
            os.environ.pop("ANALIZADOR_CLOUD_DEBUG", None)
        log = os.path.join(cloud.config_dir(), "nube_debug.log")
        self.assertTrue(os.path.exists(log))
        with open(log, encoding="utf-8") as handle:
            self.assertIn("/login", handle.read())

    def test_login_by_official_digest_formula(self):
        # Último recurso: passworddigest = sha1(password + sha1(username_minusculas) + digest)
        import hashlib as _hashlib

        client = cloud.PCloud()
        original_call = client._call

        def plain_rejects(endpoint, params=None, files=None, method="GET"):
            if endpoint in ("login", "userinfo") and params and "password" in params:
                raise cloud.PCloudError(2000, "Log in failed.")
            return original_call(endpoint, params, files, method=method)

        client._call = plain_rejects
        data = client.login(USER, PASSWORD)
        self.assertEqual(data["auth"], "TOKEN123")
        self.assertEqual(self.server.login_params.get("username"), USER)
        self.assertIn("passworddigest", self.server.login_params)
        expected = _hashlib.sha1(
            (PASSWORD + _hashlib.sha1(USER.lower().encode()).hexdigest() + "deadbeefdigest").encode()
        ).hexdigest()
        self.assertEqual(self.server.login_params["passworddigest"], expected)

    def test_password_digest_formula(self):
        digest = "deadbeefdigest"
        expected = "abc"
        import hashlib as _hashlib

        value = cloud.password_digest("USER@Example.com", "pw", digest)
        manual = _hashlib.sha1(
            ("pw" + _hashlib.sha1(b"user@example.com").hexdigest() + digest).encode()
        ).hexdigest()
        self.assertEqual(value, manual)
        self.assertNotEqual(value, expected)

    def test_login_bad_password(self):
        with self.assertRaises(cloud.PCloudError):
            cloud.PCloud().login(USER, "incorrecta")

    def test_login_password_with_non_ascii(self):
        # Regresión: una contraseña con ñ/acentos debe llegar intacta a la API
        # (antes el formulario TUI la corrompía con getch() byte a byte).
        client = cloud.PCloud()
        data = client.login(USER, PASSWORD_N)
        self.assertEqual(data["auth"], "TOKEN123")
        self.assertEqual(self.server.login_params.get("password"), PASSWORD_N)

    def test_cli_nube_test_koofr_direct_without_menu(self):
        "--nube-test ya no pregunta el servicio: va directo a Koofr (WebDAV)."
        import contextlib
        import io

        from analizador import cli

        with MockWebdavServer() as server:
            self._old_koofr = os.environ.get("ANALIZADOR_KOOFR_DAV")
            os.environ["ANALIZADOR_KOOFR_DAV"] = server.url
            original_getpass = cli.getpass.getpass
            cli.getpass.getpass = lambda *a: WDAV_PASSWORD
            try:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = cli.main(["--nube-test", WDAV_USER])
            finally:
                cli.getpass.getpass = original_getpass
                if self._old_koofr is None:
                    os.environ.pop("ANALIZADOR_KOOFR_DAV", None)
                else:
                    os.environ["ANALIZADOR_KOOFR_DAV"] = self._old_koofr
        self.assertEqual(code, 0)
        self.assertIn("Login correcto en Koofr", buffer.getvalue())
        self.assertNotIn("Elige 1-4", buffer.getvalue())
        config = cloud.load_config()
        self.assertEqual(config["tipo"], "webdav")
        self.assertEqual(config["user"], WDAV_USER)

    def test_config_fallback_between_homes(self):
        # La sesión no se "pierde" al actualizar o por usar sudo: si no está
        # en el home del usuario, se busca en el de root (y viceversa).
        usuario, root = os.path.join(self.tmp, "home_usuario", ".config", "analizador"), \
            os.path.join(self.tmp, "home_root", ".config", "analizador")
        os.makedirs(root, exist_ok=True)
        originales = (cloud.config_candidates, os.environ.get("SUDO_USER"))
        cloud.config_candidates = lambda: [usuario, root]
        os.environ.pop("ANALIZADOR_CONFIG_DIR", None)
        try:
            self.assertIsNone(cloud.load_config())  # aún no hay nada
            with open(os.path.join(root, "nube.json"), "w", encoding="utf-8") as handle:
                json.dump({"user": USER, "auth": "TOKEN123", "api": "https://api.pcloud.com"}, handle)
            config = cloud.load_config()
            self.assertIsNotNone(config)
            self.assertEqual(config["user"], USER)
            # al guardar de nuevo va al primer directorio (el del usuario real)
            path = cloud.save_config({"user": USER, "auth": "TOKEN_NUEVO", "api": "https://api.pcloud.com"})
            self.assertTrue(path.startswith(usuario))
        finally:
            cloud.config_candidates = originales[0]
            if originales[1] is not None:
                os.environ["ANALIZADOR_CONFIG_DIR"] = originales[1]

    def test_save_config_owns_file_as_sudo_user(self):
        import getpass

        usuario = getpass.getuser()
        os.environ["SUDO_USER"] = usuario
        try:
            path = cloud.save_config({"user": USER, "auth": "TOKEN123", "api": "x"})
            self.assertEqual(os.stat(path).st_uid, os.getuid())
            self.assertEqual(cloud.load_config()["user"], USER)
        finally:
            os.environ.pop("SUDO_USER", None)

    def test_config_roundtrip_and_permissions(self):
        cloud.save_config({"user": USER, "auth": "TOKEN123", "api": self.server.url})
        self.assertEqual(cloud.load_config()["user"], USER)
        mode = os.stat(cloud.config_path()).st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_upload_with_saved_session(self):
        cloud.save_config({"user": USER, "auth": "TOKEN123", "api": self.server.url})
        path = os.path.join(self.tmp, "serie.txt")
        content = "LINEA-DE-PRUEBA-12345"
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        uploaded, errors = cloud.upload_files([path])
        self.assertEqual(errors, [])
        self.assertIn("serie.txt", uploaded)
        self.assertIn(b"LINEA-DE-PRUEBA-12345", self.server.bodies[-1])

    def test_upload_without_session_fails_softly(self):
        uploaded, errors = cloud.upload_files(["/tmp/loquesea.txt"])
        self.assertEqual(uploaded, [])
        self.assertTrue(errors)

    def test_cli_upload(self):
        import contextlib
        import io

        cloud.save_config({"user": USER, "auth": "TOKEN123", "api": self.server.url})
        path = os.path.join(self.tmp, "captura.json")
        open(path, "w", encoding="utf-8").close()
        from analizador import cli

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cli.main(["--upload", path])
        self.assertEqual(code, 0)
        self.assertIn("Subido: captura.json", buffer.getvalue())

    def test_cli_upload_without_session(self):
        import contextlib
        import io

        from analizador import cli

        path = os.path.join(self.tmp, "captura.json")
        open(path, "w", encoding="utf-8").close()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(buffer):
            code = cli.main(["--upload", path])
        self.assertEqual(code, 1)
        self.assertIn("Nube sin configurar", buffer.getvalue())


class TestWebdav(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="webdav_test_")
        self._old_cfg = os.environ.get("ANALIZADOR_CONFIG_DIR")
        os.environ["ANALIZADOR_CONFIG_DIR"] = os.path.join(self.tmp, "cfg")

    def tearDown(self):
        if self._old_cfg is None:
            os.environ.pop("ANALIZADOR_CONFIG_DIR", None)
        else:
            os.environ["ANALIZADOR_CONFIG_DIR"] = self._old_cfg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_check_ok(self):
        with MockWebdavServer() as server:
            client = webdav.Webdav(url=server.url, user=WDAV_USER, password=WDAV_PASSWORD)
            self.assertTrue(client.check())

    def test_check_wrong_password_rejected(self):
        with MockWebdavServer() as server:
            client = webdav.Webdav(url=server.url, user=WDAV_USER, password="mala")
            with self.assertRaises(webdav.WebdavError) as ctx:
                client.check()
            self.assertEqual(ctx.exception.status, 401)
            self.assertIn("contraseña de aplicación", str(ctx.exception))

    def test_upload_creates_folder_and_puts_content(self):
        with MockWebdavServer() as server:
            client = webdav.Webdav(url=server.url, user=WDAV_USER, password=WDAV_PASSWORD)
            ruta = os.path.join(self.tmp, "analizador_serie_1.txt")
            with open(ruta, "w", encoding="utf-8") as handle:
                handle.write("datos de prueba")
            name = client.upload(ruta)
            self.assertEqual(name, "analizador_serie_1.txt")
            self.assertIn(f"{server.url}/analizador", server.folders)
            stored = server.files[f"{server.url}/analizador/analizador_serie_1.txt"]
            self.assertEqual(stored.decode("utf-8"), "datos de prueba")

    def test_config_roundtrip_and_upload_files(self):
        with MockWebdavServer() as server:
            cloud.save_config({"tipo": "webdav", "user": WDAV_USER,
                               "password": WDAV_PASSWORD, "url": server.url})
            mode = os.stat(cloud.config_path()).st_mode & 0o777
            self.assertEqual(mode, 0o600)
            client = cloud.client_from_config()
            self.assertIsInstance(client, webdav.Webdav)
            ruta = os.path.join(self.tmp, "analizador_20260101_000000.json")
            with open(ruta, "w", encoding="utf-8") as handle:
                handle.write("{}")
            uploaded, errors = cloud.upload_files([ruta])
            self.assertEqual(uploaded, ["analizador_20260101_000000.json"])
            self.assertEqual(errors, [])
            # sin fecha en el nombre -> cae en la subcarpeta del dia (mtime)
            self.assertIn(
                f"{server.url}/analizador/{cloud.fecha_subcarpeta(ruta)}/analizador_20260101_000000.json",
                server.files,
            )

    def test_upload_daily_subfolder_from_filename(self):
        """La fecha sale del nombre del analisis: analisis_(16-12-2026_...)."""
        with MockWebdavServer() as server:
            cloud.save_config({"tipo": "webdav", "user": WDAV_USER,
                               "password": WDAV_PASSWORD, "url": server.url})
            ruta = os.path.join(self.tmp, "analisis_(16-12-2026_18-45-30).jsonl")
            with open(ruta, "w", encoding="utf-8") as handle:
                handle.write("{}")
            uploaded, errors = cloud.upload_files([ruta])
            self.assertEqual(errors, [])
            self.assertIn(f"{server.url}/analizador", server.folders)
            self.assertIn(f"{server.url}/analizador/16-12-2026", server.folders)
            self.assertTrue(
                any(
                    key.startswith(f"{server.url}/analizador/16-12-2026/")
                    for key in server.files
                ),
                f"no hay fichero en la subcarpeta diaria: {sorted(server.files)}",
            )

    def test_upload_daily_subfolder_pcloud(self):
        """pCloud: mkdir encadenado analizador -> fecha y upload con folderid."""
        with MockPCloudServer() as server:
            cloud.save_config({"user": USER, "auth": TOKEN, "api": server.url})
            ruta = os.path.join(self.tmp, "analisis_(16-12-2026_18-45-30).jsonl")
            with open(ruta, "w", encoding="utf-8") as handle:
                handle.write("{}")
            uploaded, errors = cloud.upload_files([ruta])
            self.assertEqual(errors, [])
            self.assertEqual(uploaded, ["analisis_(16-12-2026_18-45-30).jsonl"])
            self.assertIn((0, "analizador"), server.folders)
            self.assertIn((101, "16-12-2026"), server.folders)
            self.assertEqual(server.upload_folderids, [102])

    def test_upload_files_without_config(self):
        uploaded, errors = cloud.upload_files(["/no/existe.txt"])
        self.assertEqual(uploaded, [])
        self.assertTrue(errors and "No hay sesi" in errors[0])

    def test_cli_nube_test_koofr_saves_config(self):
        import contextlib
        import io

        from analizador import cli

        with MockWebdavServer() as server:
            self._old_koofr = os.environ.get("ANALIZADOR_KOOFR_DAV")
            os.environ["ANALIZADOR_KOOFR_DAV"] = server.url
            respuestas = iter([WDAV_USER])
            original_getpass, original_input = cli.getpass.getpass, __builtins__.input
            cli.getpass.getpass = lambda *a: WDAV_PASSWORD
            __builtins__.input = lambda *a: next(respuestas)
            try:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = cli.main(["--nube-test"])
            finally:
                cli.getpass.getpass = original_getpass
                __builtins__.input = original_input
                if self._old_koofr is None:
                    os.environ.pop("ANALIZADOR_KOOFR_DAV", None)
                else:
                    os.environ["ANALIZADOR_KOOFR_DAV"] = self._old_koofr
            self.assertEqual(code, 0)
            self.assertIn("Login correcto en Koofr", buffer.getvalue())
            config = cloud.load_config()
            self.assertEqual(config["tipo"], "webdav")
            self.assertEqual(config["url"], server.url)


@unittest.skipIf(shutil.which("dpkg-deb") is None, "requiere dpkg-deb (Linux/Debian)")
class TestAptRepo(unittest.TestCase):
    """El repo APT (Packages/Release) debe describir bien los .deb."""

    @classmethod
    def setUpClass(cls):
        subprocess.run(
            ["bash", os.path.join(ROOT, "scripts", "build_deb.sh")],
            check=True, cwd=ROOT, capture_output=True,
        )
        from analizador import __version__

        cls.version = __version__
        cls.dir = tempfile.mkdtemp(prefix="apt_repo_")
        shutil.copy(
            os.path.join(ROOT, "build", f"analizador_{__version__}_all.deb"),
            os.path.join(cls.dir, f"analizador_{__version__}_all.deb"),
        )
        subprocess.run(
            ["bash", os.path.join(ROOT, "scripts", "build_apt_repo.sh"), cls.dir],
            check=True, cwd=ROOT, capture_output=True,
        )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_packages_describes_the_deb(self):
        with open(os.path.join(self.dir, "Packages"), encoding="utf-8") as handle:
            packages = handle.read()
        self.assertIn("Package: analizador", packages)
        self.assertIn(f"Version: {self.version}", packages)
        self.assertIn(f"Filename: ./analizador_{self.version}_all.deb", packages)
        deb = os.path.join(self.dir, f"analizador_{self.version}_all.deb")
        sha256 = hashlib.sha256(open(deb, "rb").read()).hexdigest()
        self.assertIn(f"SHA256: {sha256}", packages)
        self.assertIn(f"Size: {os.path.getsize(deb)}", packages)

    def test_packages_gz_is_valid_and_matches(self):
        with gzip.open(os.path.join(self.dir, "Packages.gz"), "rt", encoding="utf-8") as handle:
            self.assertIn("Package: analizador", handle.read())

    def test_release_lists_checksums(self):
        with open(os.path.join(self.dir, "Release"), encoding="utf-8") as handle:
            release = handle.read()
        self.assertIn("SHA256:", release)
        self.assertIn("Packages", release)
        self.assertIn(f"analizador_{self.version}_all.deb", release)
        self.assertIn("Architectures: all", release)


@unittest.skipIf(shutil.which("dpkg-deb") is None, "requiere dpkg-deb (Linux/Debian)")
class TestDeb(unittest.TestCase):
    """El .deb debe construirse y llevar el código y wrapper correctos."""

    @classmethod
    def setUpClass(cls):
        subprocess.run(
            ["bash", os.path.join(ROOT, "scripts", "build_deb.sh")],
            check=True, cwd=ROOT, capture_output=True,
        )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(os.path.join(ROOT, "build", "deb_root"), ignore_errors=True)

    def deb_path(self):
        from analizador import __version__

        return os.path.join(ROOT, "build", f"analizador_{__version__}_all.deb")

    def test_deb_builds_with_right_metadata(self):
        from analizador import __version__

        self.assertTrue(os.path.exists(self.deb_path()))
        info = subprocess.run(
            ["dpkg-deb", "-I", self.deb_path()],
            check=True, capture_output=True, text=True,
        ).stdout
        self.assertIn(f"Version: {__version__}", info)
        self.assertIn("Depends: python3", info)
        self.assertIn("Architecture: all", info)

    def test_deb_contains_package_and_wrapper(self):
        files = subprocess.run(
            ["dpkg-deb", "-c", self.deb_path()],
            check=True, capture_output=True, text=True,
        ).stdout
        self.assertIn("./usr/bin/analizador", files)
        self.assertIn("./usr/lib/python3/dist-packages/analizador/ui.py", files)
        self.assertIn("./usr/lib/python3/dist-packages/analizador/cli.py", files)

    def test_deb_wrapper_runs_with_system_python(self):
        tarball = subprocess.run(
            ["dpkg-deb", "--fsys-tarfile", self.deb_path()],
            check=True, capture_output=True,
        ).stdout
        entry = subprocess.run(
            ["tar", "-xO", "./usr/bin/analizador"],
            input=tarball, check=True, capture_output=True,
        ).stdout.decode()
        self.assertTrue(entry.startswith("#!/usr/bin/python3"), entry)
        self.assertIn("from analizador.cli import main", entry)

    def test_deb_payload_imports(self):
        from analizador import __version__

        extract = tempfile.mkdtemp(prefix="deb_payload_")
        try:
            subprocess.run(
                ["dpkg-deb", "-x", self.deb_path(), extract],
                check=True, capture_output=True,
            )
            dist = os.path.join(extract, "usr", "lib", "python3", "dist-packages")
            env = dict(os.environ, PYTHONPATH=dist)
            code = "import analizador, analizador.ui, analizador.cloud; print(analizador.__version__)"
            result = subprocess.run(
                [sys.executable, "-c", code], env=env,
                check=True, capture_output=True, text=True,
            )
            self.assertEqual(result.stdout.strip(), __version__)
        finally:
            shutil.rmtree(extract, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
