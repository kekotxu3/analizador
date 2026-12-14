"""Recolección de datos inalámbricos mediante iw, iwconfig y /proc/net/wireless."""

import os
import platform
import re
import subprocess
import time
from datetime import datetime, timezone

from . import __version__, TOOL_NAME
from .models import (
    AccessPoint,
    InterfaceInfo,
    LinkInfo,
    ProcWireless,
    WirelessSnapshot,
    band_from_freq,
    freq_to_channel,
)

CMD_TIMEOUT = 10


def run(cmd):
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=CMD_TIMEOUT,
            errors="replace",
        )
        return result.stdout if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def detect_interfaces(sys_base="/sys/class/net"):
    interfaces = []
    if os.path.isdir(sys_base):
        for name in sorted(os.listdir(sys_base)):
            dev = os.path.join(sys_base, name)
            if os.path.isdir(os.path.join(dev, "wireless")) or os.path.isdir(
                os.path.join(dev, "phy80211")
            ):
                interfaces.append(name)
        if interfaces:
            return interfaces

    out = run(["iw", "dev"])
    if out:
        for match in re.finditer(r"^\s*Interface\s+(\S+)", out, re.MULTILINE):
            interfaces.append(match.group(1))
        if interfaces:
            return interfaces

    out = run(["iwconfig"])
    if out is not None:
        for line in out.splitlines():
            match = re.match(r"^(\S+)\s+.*IEEE 802\.11", line)
            if match:
                interfaces.append(match.group(1))
        if interfaces:
            return interfaces

    if os.path.exists("/proc/net/wireless"):
        with open("/proc/net/wireless", "r", errors="replace") as handle:
            for line in handle.readlines()[2:]:
                match = re.match(r"\s*([^:]+):", line)
                if match:
                    interfaces.append(match.group(1).strip())
    return interfaces


def get_interface_info(interface):
    raw = ""
    info = InterfaceInfo(name=interface)
    out = run(["iw", "dev", interface, "info"])
    if out:
        raw = out
        match = re.search(r"type\s+(\S+)", out)
        if match:
            info.type = match.group(1)
        match = re.search(r"channel\s+(\d+)\s+\((\d+)\s*MHz\)", out)
        if match:
            info.channel = int(match.group(1))
            info.frequency_mhz = int(match.group(2))
        match = re.search(r"txpower\s+([\d.-]+)\s*b?dBm", out)
        if match:
            info.tx_power_dbm = float(match.group(1))
        return info

    out = run(["iwconfig", interface])
    if out is not None:
        raw = out
        match = re.search(r"Mode:(\S+)", out)
        if match:
            info.type = match.group(1).lower()
        match = re.search(r"Frequency[=:]([\d.]+)\s*GHz", out)
        if match:
            info.frequency_mhz = int(float(match.group(1)) * 1000)
        match = re.search(r"Tx-Power[=:](-?\d+)\s*dBm", out)
        if match:
            info.tx_power_dbm = float(match.group(1))
        if info.frequency_mhz is not None:
            info.channel = freq_to_channel(info.frequency_mhz)
    info.raw = raw
    return info


def get_link_iw(interface):
    out = run(["iw", "dev", interface, "link"])
    if out is None:
        return None
    link = LinkInfo(raw=out)
    if "Not connected" in out:
        return link
    link.connected = True
    match = re.search(r"Connected to\s+([0-9a-fA-F:]{17})", out)
    if match:
        link.bssid = match.group(1).lower()
    match = re.search(r"SSID:\s*(.*)", out)
    if match:
        link.ssid = match.group(1).strip() or None
    match = re.search(r"signal:\s*(-?\d+)\s*dBm", out)
    if match:
        link.signal_dbm = float(match.group(1))
    match = re.search(r"tx bitrate:\s*([\d.]+)\s*MBit/s", out)
    if match:
        link.bitrate_mbit_s = float(match.group(1))
    match = re.search(r"tx power:\s*([\d.-]+)\s*dBm", out)
    if match:
        link.tx_power_dbm = float(match.group(1))
    return link


def get_link_iwconfig(interface):
    out = run(["iwconfig", interface])
    if out is None:
        return None
    link = LinkInfo(raw=out)
    match = re.search(r'ESSID:"([^"]*)"', out)
    if match and match.group(1):
        link.connected = True
        link.ssid = match.group(1)
    match = re.search(r"Access Point:\s*([0-9a-fA-F:]{17})", out)
    if match:
        link.connected = True
        link.bssid = match.group(1).lower()
    match = re.search(r"Signal level[=:](-?\d+)\s*dBm", out)
    if match:
        link.signal_dbm = float(match.group(1))
    match = re.search(r"Link Quality[=:](\S+)", out)
    if match:
        link.link_quality = match.group(1).rstrip()
    match = re.search(r"Bit Rate[=:]([\d.]+)\s*Mb/s", out)
    if match:
        link.bitrate_mbit_s = float(match.group(1))
    match = re.search(r"Frequency[=:]([\d.]+)\s*GHz", out)
    if match:
        link.frequency = f"{match.group(1)} GHz"
    match = re.search(r"Tx-Power[=:](-?\d+)\s*dBm", out)
    if match:
        link.tx_power_dbm = float(match.group(1))
    return link


def parse_wpa_status(out):
    fields = {}
    for line in out.splitlines():
        if "=" in line:
            key, _, value = line.strip().partition("=")
            fields[key.strip()] = value.strip()
    return fields


def parse_signal_poll(out):
    fields = {}
    for line in out.splitlines():
        if "=" in line:
            key, _, value = line.strip().partition("=")
            fields[key.strip()] = value.strip()
    return fields


def get_link_wpa_cli(interface):
    out = run(["wpa_cli", "-i", interface, "status"])
    if out is None or "Failed to connect" in out:
        return None
    fields = parse_wpa_status(out)
    if not fields:
        return None
    link = LinkInfo(raw=out)
    if fields.get("wpa_state") == "COMPLETED":
        link.connected = True
    link.ssid = fields.get("ssid") or None
    link.bssid = fields.get("bssid") or None
    link.ip_address = fields.get("ip_address") or None
    if fields.get("freq"):
        link.frequency = f"{int(fields['freq']) / 1000:.2g} GHz"

    poll = run(["wpa_cli", "-i", interface, "signal_poll"])
    if poll:
        link.raw += "\n" + poll
        polled = parse_signal_poll(poll)
        if polled.get("RSSI"):
            link.signal_dbm = float(polled["RSSI"])
        if polled.get("LINKSPEED"):
            link.bitrate_mbit_s = float(polled["LINKSPEED"])
        if polled.get("FREQUENCY"):
            link.frequency = f"{int(int(polled['FREQUENCY']) / 1000):g} GHz"
    return link


def get_link(interface):
    link = get_link_iw(interface)
    if link is not None and link.connected:
        return link
    wpa = get_link_wpa_cli(interface)
    if wpa is not None and wpa.connected:
        return wpa
    if link is not None:
        return link
    return get_link_iwconfig(interface)


def get_proc_wireless(interface):
    if not os.path.exists("/proc/net/wireless"):
        return None
    with open("/proc/net/wireless", "r", errors="replace") as handle:
        for line in handle.readlines()[2:]:
            if not line.startswith(interface):
                continue
            fields = line.split(":", 1)[1].split()
            if len(fields) < 4:
                return None

            def num(index, cast=float):
                value = fields[index].rstrip(".")
                return cast(value) if value != "-" else None

            stats = ProcWireless(
                status=fields[0],
                link_quality=num(1),
                signal_level_dbm=num(2),
                noise_level_dbm=num(3),
            )
            if len(fields) > 10:
                stats.discarded_nwid = num(4, int)
                stats.discarded_crypt = num(5, int)
                stats.discarded_frag = num(6, int)
                stats.discarded_retry = num(7, int)
                stats.discarded_misc = num(8, int)
                stats.missed_beacon = num(9, int)
            return stats
    return None


def parse_iw_scan(out):
    access_points = []
    current = None

    def finish():
        nonlocal current
        if current is not None:
            current.band = band_from_freq(current.frequency_mhz)
            current.channel = freq_to_channel(current.frequency_mhz)
            access_points.append(current)

    for line in out.splitlines():
        match = re.match(r"BSS\s+([0-9a-fA-F:]{17})", line)
        if match:
            finish()
            current = AccessPoint(bssid=match.group(1).lower())
            continue
        if current is None:
            continue
        match = re.match(r"\s*freq:\s*(\d+)", line)
        if match:
            current.frequency_mhz = int(match.group(1))
            continue
        match = re.match(r"\s*signal:\s*(-?[\d.]+)\s*dBm", line)
        if match:
            current.signal_dbm = float(match.group(1))
            continue
        match = re.match(r"\s*SSID:\s*(.*)$", line)
        if match:
            current.ssid = match.group(1).strip() or None
            continue
        match = re.match(r"\s*capability:\s*(.*)$", line)
        if match:
            current.capability = match.group(1).strip()
            continue
        if re.match(r"\s*RSN:", line):
            current.security_details.append(line.strip())
            if current.security is None:
                current.security = "WPA2"
            if re.search(r"(SAE|AKM suite 8)", line):
                current.security = "WPA3"
            continue
        if re.match(r"\s*WPA:", line):
            current.security_details.append(line.strip())
            if current.security == "WPA3":
                current.security = "WPA2/WPA3"
            elif current.security == "WPA2":
                current.security = "WPA1/WPA2"
            else:
                current.security = "WPA1"
            continue
        if re.match(r"\s*WEP:", line):
            current.security_details.append(line.strip())
            current.security = "WEP"
    finish()
    return access_points


def parse_iwlist_scan(out):
    access_points = []
    current = None

    def finish():
        nonlocal current
        if current is not None:
            current.band = band_from_freq(current.frequency_mhz)
            if current.frequency_mhz is None:
                match = re.search(r"Frequency[=: ]([\d.]+)\s*GHz", current.raw)
                if match:
                    current.frequency_mhz = int(float(match.group(1)) * 1000)
            current.channel = freq_to_channel(current.frequency_mhz)
            access_points.append(current)

    for line in out.splitlines():
        match = re.match(r"\s*Cell\s+\d+\s+-\s+Address:\s*([0-9a-fA-F:]{17})", line)
        if match:
            finish()
            current = AccessPoint(bssid=match.group(1).lower(), raw="")
            continue
        if current is None:
            continue
        current.raw += line + "\n"
        match = re.search(r"ESSID:\"([^\"]*)\"", line)
        if match:
            current.ssid = match.group(1) or None
            continue
        match = re.search(r"Frequency[=: ]([\d.]+)\s*GHz", line)
        if match:
            current.frequency_mhz = int(float(match.group(1)) * 1000)
            continue
        match = re.search(r"Signal level[=: ](-?\d+)\s*dBm", line)
        if match:
            current.signal_dbm = float(match.group(1))
            continue
        if "Encryption key:off" in line:
            current.security = "abierta"
            continue
        if "Encryption key:on" in line:
            current.security = "WEP/WPA"
    finish()
    return access_points


def get_access_points(interface):
    out = run(["iw", "dev", interface, "scan"])
    if out:
        access_points = parse_iw_scan(out)
        if access_points:
            return access_points
    out = run(["iwlist", interface, "scan"])
    if out:
        return parse_iwlist_scan(out)
    return []


def build_meta(mode="live", extra=None):
    meta = {
        "tool": TOOL_NAME,
        "version": __version__,
        "mode": mode,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "timestamp_local": datetime.now().astimezone().isoformat(),
        "epoch": time.time(),
        "hostname": platform.node(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
    }
    if extra:
        meta.update(extra)
    return meta


def snapshot(interface=None, interfaces=None):
    if interfaces is None:
        interfaces = detect_interfaces()
    if interface is None:
        interface = interfaces[0] if interfaces else None

    iface_info = get_interface_info(interface) if interface else None
    link = get_link(interface) if interface else LinkInfo()
    proc = get_proc_wireless(interface) if interface else None
    access_points = get_access_points(interface) if interface else []
    access_points.sort(key=lambda ap: (ap.signal_dbm is None, -(ap.signal_dbm or -999)))

    return WirelessSnapshot(
        interfaces=interfaces,
        selected_interface=interface,
        interface=iface_info,
        link=link,
        proc_wireless=proc,
        access_points=access_points,
        meta=build_meta(),
    )
