"""Exportación de datos: informe legible (TXT) y JSON completo para IA."""

import json
import os

from .models import WirelessSnapshot


def save_json(snapshot: WirelessSnapshot, path: str):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(snapshot.to_dict(), handle, ensure_ascii=False, indent=2)


def snapshot_to_json_string(snapshot: WirelessSnapshot) -> str:
    return json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2)


def _fmt(value, suffix=""):
    if value is None:
        return "-"
    return f"{value}{suffix}"


def format_txt(snapshot: WirelessSnapshot) -> str:
    lines = []
    meta = snapshot.meta
    lines.append("=" * 62)
    lines.append("ANALIZADOR - Informe de red inalámbrica")
    lines.append("=" * 62)
    lines.append(f"Fecha local : {meta.get('timestamp_local', '-')}")
    lines.append(f"Fecha UTC   : {meta.get('timestamp_utc', '-')}")
    lines.append(f"Host        : {meta.get('hostname', '-')}")
    lines.append(f"Kernel      : {meta.get('kernel', '-')} ({meta.get('architecture', '-')})")
    lines.append(f"Modo        : {meta.get('mode', '-')}")
    lines.append("")

    lines.append("-" * 62)
    lines.append("INTERFAZ")
    lines.append("-" * 62)
    lines.append(f"Disponibles : {', '.join(snapshot.interfaces) or 'ninguna'}")
    iface = snapshot.interface
    if iface:
        lines.append(f"Seleccionada: {iface.name}")
        lines.append(f"Tipo        : {_fmt(iface.type)}")
        lines.append(f"Canal       : {_fmt(iface.channel)}")
        lines.append(f"Frecuencia  : {_fmt(iface.frequency_mhz, ' MHz')}")
        lines.append(f"Potencia TX : {_fmt(iface.tx_power_dbm, ' dBm')}")
    lines.append("")

    lines.append("-" * 62)
    lines.append("CONEXIÓN ACTUAL")
    lines.append("-" * 62)
    link = snapshot.link
    if link and link.connected:
        lines.append("Estado      : conectado")
        lines.append(f"SSID        : {_fmt(link.ssid)}")
        lines.append(f"BSSID       : {_fmt(link.bssid)}")
        lines.append(f"Señal       : {_fmt(link.signal_dbm, ' dBm')}")
        lines.append(f"Calidad     : {_fmt(link.link_quality)}")
        lines.append(f"Bitrate TX  : {_fmt(link.bitrate_mbit_s, ' MBit/s')}")
        lines.append(f"IP          : {_fmt(link.ip_address)}")
        lines.append(f"Frecuencia  : {_fmt(link.frequency)}")
        lines.append(f"Potencia TX : {_fmt(link.tx_power_dbm, ' dBm')}")
    else:
        lines.append("Estado      : sin conexión")
    lines.append("")

    if snapshot.proc_wireless:
        proc = snapshot.proc_wireless
        lines.append("-" * 62)
        lines.append("ESTADÍSTICAS /proc/net/wireless")
        lines.append("-" * 62)
        lines.append(f"Calidad     : {_fmt(proc.link_quality)}")
        lines.append(f"Nivel señal : {_fmt(proc.signal_level_dbm, ' dBm')}")
        lines.append(f"Ruido       : {_fmt(proc.noise_level_dbm, ' dBm')}")
        lines.append(f"Perdidos    : nwid={_fmt(proc.discarded_nwid)} crypt={_fmt(proc.discarded_crypt)} frag={_fmt(proc.discarded_frag)} retry={_fmt(proc.discarded_retry)} misc={_fmt(proc.discarded_misc)} beacon={_fmt(proc.missed_beacon)}")
        lines.append("")

    lines.append("-" * 62)
    lines.append(f"REDES DETECTADAS ({len(snapshot.access_points)})")
    lines.append("-" * 62)
    if not snapshot.access_points:
        lines.append("No se detectaron redes (puede requerir permisos de root para escanear).")
    else:
        header = f"{'Señal':>7}  {'Canal':>5}  {'Banda':<7}  {'Seguridad':<10}  {'SSID':<20}  BSSID"
        lines.append(header)
        lines.append("-" * len(header))
        for ap in snapshot.access_points:
            ssid = ap.ssid or "(oculta)"
            lines.append(
                f"{_fmt(ap.signal_dbm):>7}  {_fmt(ap.channel):>5}  {ap.band or '-':<7}  "
                f"{(ap.security or '-'): <10}  {ssid[:20]:<20}  {ap.bssid}"
            )
    lines.append("")
    return "\n".join(lines)


def save_txt(snapshot: WirelessSnapshot, path: str):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(format_txt(snapshot))


def default_paths(prefix="analisis_"):
    stamp = __import__("datetime").datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
    json_path = os.path.abspath(f"{prefix}({stamp}).json")
    txt_path = os.path.abspath(f"{prefix}({stamp}).txt")
    return json_path, txt_path
