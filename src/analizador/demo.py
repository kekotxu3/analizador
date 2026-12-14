"""Instantánea de demostración para probar sin hardware inalámbrico."""

from . import __version__
from .models import (
    AccessPoint,
    InterfaceInfo,
    LinkInfo,
    ProcWireless,
    WirelessSnapshot,
)


def demo_snapshot():
    interface = InterfaceInfo(
        name="wlan0",
        type="managed",
        channel=6,
        frequency_mhz=2437,
        tx_power_dbm=20.0,
        raw="Interface wlan0\n\tifindex 3\n\ttype managed\n\tchannel 6 (2437 MHz), width: 20 MHz\n\ttxpower 20.00 dBm\n",
    )
    link = LinkInfo(
        connected=True,
        ssid="MiRed_5G",
        bssid="a4:2b:b0:11:22:33",
        signal_dbm=-52.0,
        bitrate_mbit_s=866.7,
        frequency="5.18 GHz",
        tx_power_dbm=22.0,
        link_quality="58/70",
        ip_address="192.168.1.42",
        raw="Connected to a4:2b:b0:11:22:33 (on wlan0)\n\tSSID: MiRed_5G\n\tfreq: 5180\n\tsignal: -52 dBm\n\ttx bitrate: 866.7 MBit/s VHT-MCS 8 80MHz\n",
    )
    proc = ProcWireless(
        status="",
        link_quality=58,
        signal_level_dbm=-52,
        noise_level_dbm=-256,
        discarded_nwid=0,
        discarded_crypt=0,
        discarded_frag=0,
        discarded_retry=12,
        discarded_misc=3,
        missed_beacon=0,
    )
    access_points = [
        AccessPoint(
            bssid="a4:2b:b0:11:22:32",
            ssid="MiRed",
            frequency_mhz=2437,
            channel=6,
            band="2.4 GHz",
            signal_dbm=-44.0,
            security="WPA2/WPA3",
            security_details=["WPA:\t* Version: 1", "RSN:\t* AKM suite 8 (SAE)"],
            capability="ESS",
        ),
        AccessPoint(
            bssid="a4:2b:b0:11:22:33",
            ssid="MiRed_5G",
            frequency_mhz=5180,
            channel=36,
            band="5 GHz",
            signal_dbm=-52.0,
            security="WPA2",
            security_details=["RSN:\t* Version: 1\n\t * Group cipher: CCMP"],
            capability="ESS Spectrum Mgmt",
        ),
        AccessPoint(
            bssid="f8:1a:67:aa:bb:cc",
            ssid="Vodafone-2A4B",
            frequency_mhz=2412,
            channel=1,
            band="2.4 GHz",
            signal_dbm=-71.0,
            security="WPA2",
            security_details=["RSN:\t* Version: 1"],
            capability="ESS",
        ),
        AccessPoint(
            bssid="66:77:88:99:aa:bb",
            ssid="CAFETERIA_WIFI",
            frequency_mhz=5500,
            channel=100,
            band="5 GHz",
            signal_dbm=-77.0,
            security="WPA3",
            security_details=["RSN:\t* AKM suite 8 (SAE)"],
            capability="ESS",
        ),
        AccessPoint(
            bssid="00:11:22:33:44:55",
            ssid=None,
            frequency_mhz=2462,
            channel=11,
            band="2.4 GHz",
            signal_dbm=-83.0,
            security="abierta",
            security_details=[],
            capability="ESS",
        ),
    ]
    return WirelessSnapshot(
        interfaces=["wlan0", "wlan1"],
        selected_interface="wlan0",
        interface=interface,
        link=link,
        proc_wireless=proc,
        access_points=access_points,
        meta={
            "tool": "analizador",
            "version": __version__,
            "mode": "demo",
            "timestamp_utc": "2025-01-01T12:00:00+00:00",
            "timestamp_local": "2025-01-01T13:00:00+01:00",
            "epoch": 1735732800,
            "hostname": "demo-host",
            "kernel": "6.1.0-demo",
            "architecture": "x86_64",
            "python": "3.12.0",
            "nota": "Datos ficticios generados con --demo para pruebas y documentación.",
        },
    )
