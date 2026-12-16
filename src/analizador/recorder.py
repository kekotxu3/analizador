"""Grabación de series temporales: exporta muestras periódicas para humanos e IA."""

import json
import os
import statistics
from datetime import datetime
from dataclasses import dataclass

DESTINOS = ("humano", "ia", "ambos")
CADENCIAS = (1, 2, 5, 10, 30, 60)
DURACIONES = (
    (None, "continuo"),
    (30, "30 s"),
    (60, "1 min"),
    (300, "5 min"),
    (900, "15 min"),
    (3600, "1 h"),
)


@dataclass
class RecordingConfig:
    destino: str = "ambos"
    cadencia_s: int = 5
    duracion_s: "int | None" = None

    def destino_label(self) -> str:
        return self.destino

    def duracion_label(self) -> str:
        for seconds, label in DURACIONES:
            if seconds == self.duracion_s:
                return label
        return f"{self.duracion_s} s"

    def next_destino(self):
        index = DESTINOS.index(self.destino) if self.destino in DESTINOS else 0
        self.destino = DESTINOS[(index + 1) % len(DESTINOS)]

    def next_cadencia(self):
        index = CADENCIAS.index(self.cadencia_s) if self.cadencia_s in CADENCIAS else 0
        self.cadencia_s = CADENCIAS[(index + 1) % len(CADENCIAS)]

    def next_duracion(self):
        index = [d for d, _ in DURACIONES].index(self.duracion_s)
        self.duracion_s = DURACIONES[(index + 1) % len(DURACIONES)][0]


def sample_from_snapshot(snapshot) -> dict:
    """Instantánea compacta pero completa: todos los datos, sin volcados crudos."""
    data = snapshot.to_dict()
    data["meta"] = dict(data.get("meta", {}))
    if data.get("interface"):
        data["interface"]["raw"] = ""
    if data.get("link"):
        data["link"]["raw"] = ""
    for ap in data.get("access_points", []):
        ap["raw"] = ""
    return data


def format_sample_txt(sample: dict) -> str:
    link = sample.get("link", {})
    quality = link.get("link_quality")
    signal = link.get("signal_dbm")
    bitrate = link.get("bitrate_mbit_s")
    ip = link.get("ip_address")
    ssid = link.get("ssid") or "-"
    aps = sample.get("access_points", [])
    best = max((ap.get("signal_dbm") or -999 for ap in aps), default=None)
    parts = [
        sample["meta"].get("timestamp_local", "-")[:19],
        f"SSID={ssid}",
        f"señal={signal}dBm",
        f"calidad={quality}" if quality else "",
        f"bitrate={bitrate}Mbps" if bitrate is not None else "",
        f"IP={ip}" if ip else "",
        f"redes={len(aps)}",
    ]
    if best is not None:
        parts.append(f"mejor={best}dBm")
    return " ".join(part for part in parts if part)


def build_summary(samples: list) -> dict:
    signals = [
        s["link"]["signal_dbm"]
        for s in samples
        if s.get("link") and s["link"].get("signal_dbm") is not None
    ]
    bitrates = [
        s["link"]["bitrate_mbit_s"]
        for s in samples
        if s.get("link") and s.get("link", {}).get("bitrate_mbit_s") is not None
    ]
    networks = {}
    for sample in samples:
        for ap in sample.get("access_points", []):
            entry = networks.setdefault(
                ap["bssid"],
                {"ssid": ap.get("ssid"), "band": ap.get("band"), "samples": 0, "signals": []},
            )
            entry["samples"] += 1
            if ap.get("signal_dbm") is not None:
                entry["signals"].append(ap["signal_dbm"])
    for entry in networks.values():
        signals_ap = entry.pop("signals")
        entry["signal_media_dbm"] = round(statistics.mean(signals_ap), 1) if signals_ap else None
        entry["signal_max_dbm"] = max(signals_ap) if signals_ap else None
    summary = {
        "tipo": "resumen_de_grabacion",
        "muestras": len(samples),
        "inicio": samples[0]["meta"]["timestamp_utc"] if samples else None,
        "fin": samples[-1]["meta"]["timestamp_utc"] if samples else None,
        "host": samples[0]["meta"].get("hostname") if samples else None,
        "interfaz": samples[0].get("selected_interface") if samples else None,
    }
    if signals:
        summary["señal"] = {
            "media_dbm": round(statistics.mean(signals), 1),
            "min_dbm": min(signals),
            "max_dbm": max(signals),
        }
    if bitrates:
        summary["bitrate_mbit_s"] = {
            "media": round(statistics.mean(bitrates), 1),
            "max": max(bitrates),
        }
    summary["redes_vistas"] = {
        bssid: entry for bssid, entry in sorted(
            networks.items(), key=lambda item: -(item[1]["signal_media_dbm"] or -999)
        )
    }
    return summary


class Recorder:
    """Escribe muestras periódicas mientras está activo; genera un resumen al parar."""

    def __init__(self, config: RecordingConfig, prefix: str = "analisis_"):
        self.config = config
        self.prefix = prefix
        self.active = False
        self.samples = []
        self.paths = {}
        self._handles = {}
        self._t0 = None
        self._last = None

    def start(self):
        if self.active:
            return
        # Formato pedido: analisis_(16-12-2026_18-45-30).  La barra "/" no se
        # puede usar en nombres de fichero en Linux, por eso van guiones.
        stamp = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
        base = f"{self.prefix}({stamp})"
        sufijo = 2
        while os.path.exists(base + ".jsonl") or os.path.exists(base + ".txt") \
                or os.path.exists(base + "_resumen.json"):
            base = f"{self.prefix}({stamp})-{sufijo}"  # no machacar la anterior
            sufijo += 1
        self.samples = []
        self.paths = {}  # sin rutas de la grabación anterior
        self._t0 = None
        self._last = None
        if self.config.destino in ("ia", "ambos"):
            self._open(base + ".jsonl", "w")
        if self.config.destino in ("humano", "ambos"):
            self._open(base + ".txt", "w")
        self.active = True

    def _open(self, path, mode):
        self._handles[path] = open(path, "w", encoding="utf-8")
        self.paths["ia" if path.endswith(".jsonl") else "humano"] = path

    def record(self, snapshot, now=None):
        if not self.active:
            return False
        now = now if now is not None else __import__("time").monotonic()
        if self._t0 is None:
            self._t0 = now
        if self._last is not None and now - self._last < self.config.cadencia_s:
            return False
        self._last = now
        sample = sample_from_snapshot(snapshot)
        self.samples.append(sample)
        handle = self._handles.get(self.paths.get("ia"))
        if handle:
            handle.write(json.dumps(sample, ensure_ascii=False) + "\n")
            handle.flush()
        handle = self._handles.get(self.paths.get("humano"))
        if handle:
            handle.write(format_sample_txt(sample) + "\n")
            handle.flush()
        if self.config.duracion_s is not None and now - self._t0 >= self.config.duracion_s:
            self.stop()
            return True
        return False

    def stop(self):
        if not self.active:
            return None  # ya parada: evita subir otra vez lo mismo al salir
        base = None
        if self.paths.get("ia"):
            base = self.paths["ia"][: -len(".jsonl")]
        elif self.paths.get("humano"):
            base = self.paths["humano"][: -len(".txt")]
        if base:
            summary_path = base + "_resumen.json"
            summary = build_summary(self.samples)
            summary["meta_ficheros"] = {
                "serie_ia": self.paths.get("ia"),
                "serie_humano": self.paths.get("humano"),
                "cadencia_s": self.config.cadencia_s,
                "destino": self.config.destino,
            }
            with open(summary_path, "w", encoding="utf-8") as handle:
                json.dump(summary, handle, ensure_ascii=False, indent=2)
            self.paths["resumen"] = summary_path
        for handle in self._handles.values():
            handle.close()
        self._handles = {}
        self.active = False
        return self.paths

    def elapsed_s(self, now=None) -> float:
        if self._t0 is None:
            return 0.0
        now = now if now is not None else __import__("time").monotonic()
        return now - self._t0
