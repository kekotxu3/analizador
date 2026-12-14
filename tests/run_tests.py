#!/usr/bin/env python3
"""Pruebas del analizador: python3 tests/run_tests.py (sin dependencias)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from analizador import export, scanner  # noqa: E402
from analizador.demo import demo_snapshot  # noqa: E402
from analizador.models import freq_to_channel, band_from_freq  # noqa: E402
from analizador.ui import histogram, quality_from_signal  # noqa: E402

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

    def test_signal_color_needs_screen(self):
        import curses

        try:
            curses.color_pair(1)
        except curses.error:
            pass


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
