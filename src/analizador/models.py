"""Modelos de datos del analizador."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class InterfaceInfo:
    name: str
    type: Optional[str] = None
    channel: Optional[int] = None
    frequency_mhz: Optional[int] = None
    tx_power_dbm: Optional[float] = None
    raw: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.type,
            "channel": self.channel,
            "frequency_mhz": self.frequency_mhz,
            "tx_power_dbm": self.tx_power_dbm,
            "raw": self.raw,
        }


@dataclass
class LinkInfo:
    connected: bool = False
    ssid: Optional[str] = None
    bssid: Optional[str] = None
    signal_dbm: Optional[float] = None
    bitrate_mbit_s: Optional[float] = None
    frequency: Optional[str] = None
    tx_power_dbm: Optional[float] = None
    link_quality: Optional[str] = None
    ip_address: Optional[str] = None
    raw: str = ""

    def to_dict(self) -> dict:
        return {
            "connected": self.connected,
            "ssid": self.ssid,
            "bssid": self.bssid,
            "signal_dbm": self.signal_dbm,
            "bitrate_mbit_s": self.bitrate_mbit_s,
            "frequency": self.frequency,
            "tx_power_dbm": self.tx_power_dbm,
            "link_quality": self.link_quality,
            "ip_address": self.ip_address,
            "raw": self.raw,
        }


@dataclass
class ProcWireless:
    status: Optional[str] = None
    link_quality: Optional[float] = None
    signal_level_dbm: Optional[float] = None
    noise_level_dbm: Optional[float] = None
    discarded_nwid: Optional[int] = None
    discarded_crypt: Optional[int] = None
    discarded_frag: Optional[int] = None
    discarded_retry: Optional[int] = None
    discarded_misc: Optional[int] = None
    missed_beacon: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "link_quality": self.link_quality,
            "signal_level_dbm": self.signal_level_dbm,
            "noise_level_dbm": self.noise_level_dbm,
            "discarded_nwid": self.discarded_nwid,
            "discarded_crypt": self.discarded_crypt,
            "discarded_frag": self.discarded_frag,
            "discarded_retry": self.discarded_retry,
            "discarded_misc": self.discarded_misc,
            "missed_beacon": self.missed_beacon,
        }


@dataclass
class AccessPoint:
    bssid: str
    ssid: Optional[str] = None
    frequency_mhz: Optional[int] = None
    channel: Optional[int] = None
    band: Optional[str] = None
    signal_dbm: Optional[float] = None
    security: Optional[str] = None
    security_details: list = field(default_factory=list)
    capability: Optional[str] = None
    raw: str = ""

    def to_dict(self) -> dict:
        return {
            "bssid": self.bssid,
            "ssid": self.ssid,
            "frequency_mhz": self.frequency_mhz,
            "channel": self.channel,
            "band": self.band,
            "signal_dbm": self.signal_dbm,
            "security": self.security,
            "security_details": self.security_details,
            "capability": self.capability,
            "raw": self.raw,
        }


def band_from_freq(freq_mhz: Optional[int]) -> Optional[str]:
    if freq_mhz is None:
        return None
    if freq_mhz < 3000:
        return "2.4 GHz"
    if freq_mhz < 5900:
        return "5 GHz"
    if freq_mhz < 7200:
        return "6 GHz"
    return "otra"


def freq_to_channel(freq_mhz: Optional[int]) -> Optional[int]:
    if freq_mhz is None:
        return None
    if 2412 <= freq_mhz <= 2484:
        if freq_mhz == 2484:
            return 14
        return (freq_mhz - 2407) // 5
    if 5160 <= freq_mhz <= 5885:
        return (freq_mhz - 5000) // 5
    if 5955 <= freq_mhz <= 7115:
        return (freq_mhz - 5950) // 5
    return None


@dataclass
class WirelessSnapshot:
    interfaces: list
    selected_interface: Optional[str]
    interface: Optional[InterfaceInfo]
    link: LinkInfo
    proc_wireless: Optional[ProcWireless]
    access_points: list
    meta: dict

    def to_dict(self) -> dict:
        return {
            "meta": self.meta,
            "interfaces": self.interfaces,
            "selected_interface": self.selected_interface,
            "interface": self.interface.to_dict() if self.interface else None,
            "link": self.link.to_dict(),
            "proc_wireless": self.proc_wireless.to_dict() if self.proc_wireless else None,
            "access_points": [ap.to_dict() for ap in self.access_points],
        }
