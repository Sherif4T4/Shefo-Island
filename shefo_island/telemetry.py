from __future__ import annotations
import ctypes
import ctypes.wintypes as wt
import hashlib
import html.parser
import json
import os
import re
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import winreg
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ---------- Low-level Windows COM & Win32 helpers ----------
ole32 = ctypes.WinDLL("ole32")
oleaut32 = ctypes.WinDLL("oleaut32")
iphlpapi = ctypes.WinDLL("iphlpapi")
kernel32 = ctypes.WinDLL("kernel32")
user32 = ctypes.WinDLL("user32")

# Set argtypes/restypes for 64-bit pointer safety
ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p]
ole32.CLSIDFromString.restype = ctypes.c_long
ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.c_long
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
iphlpapi.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
iphlpapi.GetIfTable2.restype = ctypes.c_uint32
iphlpapi.FreeMibTable.argtypes = [ctypes.c_void_p]
iphlpapi.GetBestInterface.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
iphlpapi.GetBestInterface.restype = ctypes.c_uint32
iphlpapi.IcmpCreateFile.restype = ctypes.c_void_p
iphlpapi.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
iphlpapi.IcmpSendEcho.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint16,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
]
iphlpapi.IcmpSendEcho.restype = ctypes.c_uint32

user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetDesktopWindow.restype = ctypes.c_void_p
user32.GetShellWindow.restype = ctypes.c_void_p
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.RECT)]
user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, wt.DWORD]
user32.MonitorFromWindow.restype = ctypes.c_void_p
user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.IsZoomed.argtypes = [ctypes.c_void_p]
user32.IsIconic.argtypes = [ctypes.c_void_p]
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @staticmethod
    def from_str(s: str) -> "GUID":
        g = GUID()
        ole32.CLSIDFromString(s, ctypes.byref(g))
        return g


class MIB_IF_ROW2(ctypes.Structure):
    _fields_ = [
        ("InterfaceLuid", ctypes.c_uint64),
        ("InterfaceIndex", ctypes.c_uint32),
        ("InterfaceGuid", GUID),
        ("Alias", ctypes.c_wchar * 257),
        ("Description", ctypes.c_wchar * 257),
        ("PhysicalAddressLength", ctypes.c_uint32),
        ("PhysicalAddress", ctypes.c_ubyte * 32),
        ("PermanentPhysicalAddress", ctypes.c_ubyte * 32),
        ("Mtu", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("TunnelType", ctypes.c_uint32),
        ("MediaType", ctypes.c_uint32),
        ("PhysicalMediumType", ctypes.c_uint32),
        ("AccessType", ctypes.c_uint32),
        ("DirectionType", ctypes.c_uint32),
        ("InterfaceAndOperStatusFlags", ctypes.c_ubyte),
        ("OperStatus", ctypes.c_uint32),
        ("AdminStatus", ctypes.c_uint32),
        ("MediaConnectState", ctypes.c_uint32),
        ("NetworkGuid", GUID),
        ("ConnectionType", ctypes.c_uint32),
        ("TransmitLinkSpeed", ctypes.c_uint64),
        ("ReceiveLinkSpeed", ctypes.c_uint64),
        ("InOctets", ctypes.c_uint64),
        ("InUcastPkts", ctypes.c_uint64),
        ("InNUcastPkts", ctypes.c_uint64),
        ("InDiscards", ctypes.c_uint64),
        ("InErrors", ctypes.c_uint64),
        ("InUnknownProtos", ctypes.c_uint64),
        ("InUcastOctets", ctypes.c_uint64),
        ("InMulticastOctets", ctypes.c_uint64),
        ("InBroadcastOctets", ctypes.c_uint64),
        ("OutOctets", ctypes.c_uint64),
        ("OutUcastPkts", ctypes.c_uint64),
        ("OutNUcastPkts", ctypes.c_uint64),
        ("OutDiscards", ctypes.c_uint64),
        ("OutErrors", ctypes.c_uint64),
        ("OutUcastOctets", ctypes.c_uint64),
        ("OutMulticastOctets", ctypes.c_uint64),
        ("OutBroadcastOctets", ctypes.c_uint64),
        ("OutQLen", ctypes.c_uint64),
    ]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_uint32),
        ("BatteryFullLifeTime", ctypes.c_uint32),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


def _com_call(ptr: ctypes.c_void_p, idx: int, restype, *typed_args):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    fn_addr = ctypes.cast(vtbl, ctypes.POINTER(ctypes.c_void_p))[idx]
    argtypes = [ctypes.c_void_p] + [t for t, _ in typed_args]
    args = [ptr] + [v for _, v in typed_args]
    fn = ctypes.WINFUNCTYPE(restype, *argtypes)(fn_addr)
    return fn(*args)


def _com_release(ptr: Optional[ctypes.c_void_p]) -> None:
    if ptr and ptr.value:
        try:
            _com_call(ptr, 2, ctypes.c_ulong)
        except Exception:
            pass


# ---------- Data Models ----------
@dataclass
class WifiTelemetry:
    link_type: str = "none"        # "wifi" | "ethernet" | "none"
    wifi_connected: bool = False   # True iff hardware Wi-Fi adapter is connected
    internet_connected: bool = False
    ssid: str = ""
    adapter_name: str = ""
    wifi_gen: str = ""
    signal_quality: int = 0        # 0..100
    link_mbps: int = 0
    rx_bps: float = 0.0
    tx_bps: float = 0.0
    total_rx: int = 0
    total_tx: int = 0
    ping_ms: int = -1              # live ICMP ping to 1.1.1.1 (-1 if unavailable)
    speed_mbps: float = -1.0       # measured real internet download speed (Mbps)
    speed_testing: bool = False
    public_ip: str = ""            # e.g. "156.x.x.x"
    ip_location: str = ""          # e.g. "Cairo, EG"
    history: List[float] = field(default_factory=lambda: [0.0] * 28)
    history_head: int = 0


@dataclass
class SystemTelemetry:
    cpu_pct: int = 0
    ram_pct: int = 0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    has_battery: bool = False
    battery_charging: bool = False
    battery_pct: int = 100
    mic_in_use: bool = False
    cam_in_use: bool = False
    privacy_app: str = ""
    net: WifiTelemetry = field(default_factory=WifiTelemetry)


@dataclass
class WeatherData:
    valid: bool = False
    temp_c: float = 0.0
    feels_like_c: float = 0.0
    humidity: int = 0
    weather_code: int = 0
    is_day: bool = True
    city: str = ""
    condition: str = ""


@dataclass
class LyricsState:
    track_key: str = ""
    loading: bool = False
    found: bool = False
    synced: bool = False
    source: str = ""
    sync_offset: float = 0.0
    prev_line: str = ""
    current_line: str = ""
    next_line: str = ""


@dataclass
class MediaState:
    has_media: bool = False
    is_playing: bool = False
    title: str = ""
    artist: str = ""
    album: str = ""
    app_name: str = ""
    is_spotify: bool = False
    audio_peak: float = 0.0
    position_sec: float = 0.0
    duration_sec: float = 0.0
    art_path: str = ""
    art_ver: int = 0
    lyrics: LyricsState = field(default_factory=LyricsState)


def format_speed(bps: float) -> str:
    kbps = max(0.0, bps) / 1000.0
    if kbps < 1000.0:
        return f"{int(round(kbps))} KB/s"
    mbps = kbps / 1000.0
    if mbps < 1000.0:
        if mbps >= 10.0 or abs(mbps - round(mbps)) < 0.05:
            return f"{mbps:.0f} MB/s"
        return f"{mbps:.1f} MB/s"
    return f"{mbps / 1000.0:.1f} GB/s"


def format_bytes(b: int) -> str:
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b / 1024.0:.1f} KB"
    if b < 1024 * 1024 * 1024:
        return f"{b / (1024.0 * 1024.0):.1f} MB"
    return f"{b / (1024.0 * 1024.0 * 1024.0):.2f} GB"


def _detect_wifi_gen(desc: str) -> str:
    lo = desc.lower()
    if "wi-fi 7" in lo or "wifi 7" in lo or "802.11be" in lo:
        return "Wi-Fi 7"
    if "6e" in lo:
        return "Wi-Fi 6E"
    if "wi-fi 6" in lo or "wifi 6" in lo or "802.11ax" in lo or "ax2" in lo or "8852" in lo:
        return "Wi-Fi 6"
    if "802.11ac" in lo or "wi-fi 5" in lo:
        return "Wi-Fi 5"
    if "802.11n" in lo:
        return "Wi-Fi 4"
    return "Wi-Fi"


def _wmo_to_condition(code: int) -> str:
    if code == 0:
        return "Clear sky"
    if code <= 2:
        return "Partly cloudy"
    if code == 3:
        return "Overcast"
    if code in (45, 48):
        return "Foggy"
    if 51 <= code <= 57:
        return "Drizzle"
    if 61 <= code <= 67:
        return "Rain"
    if 71 <= code <= 77:
        return "Snow"
    if 80 <= code <= 82:
        return "Showers"
    if code >= 95:
        return "Thunderstorm"
    return "Clear"


# ---------- Telemetry Manager ----------
CLSID_NLM = GUID.from_str("{DCB00C01-570F-4A9B-8D69-199FDBA5723B}")
IID_NLM = GUID.from_str("{DCB00000-570F-4A9B-8D69-199FDBA5723B}")
CLSID_MMDEVENUM = GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_MMDEVENUM = GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_AUDIOVOL = GUID.from_str("{5CDF2C82-841E-4546-9722-0CF74078229A}")
IID_AUDIOMETER = GUID.from_str("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")


class TelemetryManager:
    def __init__(self) -> None:
        self._prev_idle = 0
        self._prev_kernel = 0
        self._prev_user = 0

        self._has_net_baseline = False
        self._prev_rx = 0
        self._prev_tx = 0
        self._prev_net_t = 0.0
        self._prev_adapter_key = ""
        self._net_history: List[float] = [0.0] * 28
        self._net_head = 0
        self._privacy_tick = 0
        self._nlm_tick = 0
        self._cached_nlm_ssid = ""
        self._cached_nlm_inet = False

        # CoreAudio COM pointers
        self._p_vol: Optional[ctypes.c_void_p] = None
        self._p_meter: Optional[ctypes.c_void_p] = None
        self._init_audio()

        # Weather & IP/Ping state
        self._weather_lock = threading.Lock()
        self._weather = WeatherData()
        self._net_meta_lock = threading.Lock()
        self._ping_ms = -1
        self._speed_mbps = -1.0
        self._speed_testing = False
        self._public_ip = ""
        self._ip_location = ""
        self._ping_running = True
        threading.Thread(target=self._ping_worker, daemon=True).start()

        # Media & Synced Lyrics Plugin (Windows SMTC + LRCLIB)
        self._media = MediaState()
        self._smtc_lock = threading.Lock()
        self._smtc_data: Optional[dict] = None
        self._smtc_updated_at = 0.0
        self._smtc_proc: Optional[subprocess.Popen] = None
        self._start_smtc_worker()

        self._lyrics_lock = threading.Lock()
        # key -> (synced_bool, source_str, lines[(sec, text)], raw_plain[(text, break_weight)]|None, paced_dur, failed_at, starts_intro)
        self._lyrics_cache: dict = {}
        self._lyrics_fetching: set = set()
        self._lyrics_offsets: Dict[str, float] = {}
        self._lyrics_track_key = ""
        self._lyrics_elapsed = 0.0
        self._lyrics_last_t = time.monotonic()
        self._smtc_last_raw_pos = -1.0
        self._smtc_last_tl_upd = -1.0

        self._art_lock = threading.Lock()
        self._art_cache: dict = {}     # key -> (local_file_path, ver, failed_at)
        self._art_fetching: set = set()
        self._art_ver_counter = 100
        self._spotify_meta: Dict[str, dict] = {}  # key -> {album, art_url, duration_sec, is_spotify}
        self._track_meta: Dict[str, dict] = {}    # key -> {duration_sec, album} from Deezer/iTunes

    def _init_audio(self) -> None:
        p_enum = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(ctypes.byref(CLSID_MMDEVENUM), None, 23, ctypes.byref(IID_MMDEVENUM), ctypes.byref(p_enum))
        if hr != 0 or not p_enum.value:
            return
        try:
            p_dev = ctypes.c_void_p()
            hr2 = _com_call(p_enum, 4, ctypes.c_long, (ctypes.c_int, 0), (ctypes.c_int, 0),
                            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(p_dev)))
            if hr2 == 0 and p_dev.value:
                try:
                    pv = ctypes.c_void_p()
                    if _com_call(p_dev, 3, ctypes.c_long,
                                 (ctypes.POINTER(GUID), ctypes.byref(IID_AUDIOVOL)),
                                 (ctypes.c_ulong, 23), (ctypes.c_void_p, None),
                                 (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(pv))) == 0 and pv.value:
                        self._p_vol = pv
                    pm = ctypes.c_void_p()
                    if _com_call(p_dev, 3, ctypes.c_long,
                                 (ctypes.POINTER(GUID), ctypes.byref(IID_AUDIOMETER)),
                                 (ctypes.c_ulong, 23), (ctypes.c_void_p, None),
                                 (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(pm))) == 0 and pm.value:
                        self._p_meter = pm
                finally:
                    _com_release(p_dev)
        finally:
            _com_release(p_enum)

    def shutdown(self) -> None:
        self._ping_running = False
        if self._smtc_proc is not None:
            try:
                self._smtc_proc.terminate()
            except Exception:
                pass
            self._smtc_proc = None
        _com_release(self._p_vol)
        _com_release(self._p_meter)
        self._p_vol = None
        self._p_meter = None

    # ---------- Volume & Live Audio Peak ----------
    def get_volume(self) -> Tuple[float, bool]:
        if not self._p_vol or not self._p_vol.value:
            return 50.0, False
        lvl = ctypes.c_float(0.5)
        muted = ctypes.c_int(0)
        try:
            _com_call(self._p_vol, 9, ctypes.c_long, (ctypes.POINTER(ctypes.c_float), ctypes.byref(lvl)))
            _com_call(self._p_vol, 15, ctypes.c_long, (ctypes.POINTER(ctypes.c_int), ctypes.byref(muted)))
        except Exception:
            pass
        return max(0.0, min(100.0, lvl.value * 100.0)), bool(muted.value)

    def set_volume(self, pct: float) -> None:
        if not self._p_vol or not self._p_vol.value:
            return
        pct = max(0.0, min(100.0, pct))
        try:
            _com_call(self._p_vol, 7, ctypes.c_long, (ctypes.c_float, pct / 100.0), (ctypes.c_void_p, None))
            if pct > 0.5:
                _com_call(self._p_vol, 14, ctypes.c_long, (ctypes.c_int, 0), (ctypes.c_void_p, None))
        except Exception:
            pass

    def toggle_mute(self) -> None:
        if not self._p_vol or not self._p_vol.value:
            return
        _, is_m = self.get_volume()
        try:
            _com_call(self._p_vol, 14, ctypes.c_long, (ctypes.c_int, 0 if is_m else 1), (ctypes.c_void_p, None))
        except Exception:
            pass

    def get_audio_peak(self) -> float:
        if not self._p_meter or not self._p_meter.value:
            return 0.0
        peak = ctypes.c_float(0.0)
        try:
            _com_call(self._p_meter, 3, ctypes.c_long, (ctypes.POINTER(ctypes.c_float), ctypes.byref(peak)))
        except Exception:
            return 0.0
        return max(0.0, min(1.0, peak.value))

    # ---------- Media Transport & Active Media Detection ----------
    @staticmethod
    def media_play_pause() -> None:
        user32.keybd_event(0xB3, 0, 0, 0)
        user32.keybd_event(0xB3, 0, 2, 0)

    @staticmethod
    def media_next() -> None:
        user32.keybd_event(0xB0, 0, 0, 0)
        user32.keybd_event(0xB0, 0, 2, 0)

    @staticmethod
    def media_prev() -> None:
        user32.keybd_event(0xB1, 0, 0, 0)
        user32.keybd_event(0xB1, 0, 2, 0)

    @staticmethod
    def media_like_spotify_async(app_name: str = "", title: str = "", on_result=None) -> None:
        # Uses Windows UI Automation (spotify_like.ps1) to directly invoke Spotify's real
        # "Add to Liked Songs" / "Save to Your Library" button — avoids Brave eating Alt+Shift+B!
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spotify_like.ps1")

        def worker():
            res = "not_found"
            try:
                if os.path.exists(script):
                    out = subprocess.check_output(
                        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                         "-File", script, "-AppName", app_name or "", "-TrackTitle", title or ""],
                        stderr=subprocess.DEVNULL,
                        text=True,
                        timeout=6,
                        creationflags=0x08000000,  # CREATE_NO_WINDOW
                    ).strip().lower()
                    if out in ("liked", "unliked"):
                        res = out
            except Exception:
                pass
            if on_result:
                on_result(res)

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _friendly_smtc_app(aumid: str) -> str:
        lo = (aumid or "").lower()
        if "spotify" in lo:
            return "Spotify"
        if "brave" in lo:
            return "Brave"
        if "chrome" in lo:
            return "Chrome"
        if "msedge" in lo or "edge" in lo:
            return "Edge"
        if "firefox" in lo:
            return "Firefox"
        if "vlc" in lo:
            return "VLC"
        if "applemusic" in lo:
            return "Apple Music"
        if "zunemusic" in lo or "mediaplayer" in lo:
            return "Media Player"
        s = aumid.split("!", 1)[0].rsplit(".", 1)[-1].strip()
        return s[:16] if s else "Media"

    def _start_smtc_worker(self) -> None:
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "smtc_worker.ps1")
        if not os.path.exists(script):
            return
        art_dir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ShefoIsland")

        def reader():
            try:
                flags = 0x08000000  # CREATE_NO_WINDOW
                proc = subprocess.Popen(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        script,
                        "-ArtDir",
                        art_dir,
                        "-ParentPid",
                        str(os.getpid()),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=flags,
                )
                self._smtc_proc = proc
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.strip()
                    if not line or not line.startswith("{"):
                        continue
                    try:
                        obj = json.loads(line)
                        with self._smtc_lock:
                            self._smtc_data = obj
                            self._smtc_updated_at = time.monotonic()
                    except Exception:
                        continue
            except Exception:
                pass

        threading.Thread(target=reader, daemon=True).start()

    def poll_media(self) -> MediaState:
        peak = self.get_audio_peak()
        ms = MediaState(audio_peak=peak)

        # 1. Prefer real Windows SMTC session (works for Spotify, Brave, Chrome, Edge, Apple Music, VLC, etc.)
        smtc = None
        smtc_t = 0.0
        with self._smtc_lock:
            if self._smtc_data and self._smtc_data.get("has"):
                smtc = dict(self._smtc_data)
                smtc_t = self._smtc_updated_at

        if smtc and smtc.get("title"):
            ms.has_media = True
            ms.is_playing = bool(smtc.get("playing", False))
            ms.app_name = self._friendly_smtc_app(str(smtc.get("app", "")))
            ms.is_spotify = (ms.app_name.lower() == "spotify")
            ms.title = str(smtc.get("title", "")).strip()
            ms.artist = str(smtc.get("artist", "")).strip()
            dur = float(smtc.get("dur", 0.0) or 0.0)
            raw_pos = float(smtc.get("pos", 0.0) or 0.0)
            tl_upd = float(smtc.get("tl_upd", 0.0) or 0.0)
            ms.duration_sec = max(0.0, dur)

            key = f"{ms.artist}|{ms.title}".lower()
            with self._art_lock:
                sp = self._spotify_meta.get(key)
                tm = self._track_meta.get(key)
            if sp and sp.get("is_spotify"):
                ms.is_spotify = True
                ms.app_name = "Spotify"
                if sp.get("album"):
                    ms.album = str(sp["album"])
                sp_dur = float(sp.get("duration_sec", 0.0) or 0.0)
                if sp_dur > 1.0 and ms.duration_sec <= 1.0:
                    ms.duration_sec = sp_dur
            if tm:
                if not ms.album and tm.get("album"):
                    ms.album = str(tm["album"])
                tm_dur = float(tm.get("duration_sec", 0.0) or 0.0)
                if tm_dur > 1.0 and ms.duration_sec <= 1.0:
                    ms.duration_sec = tm_dur

            ms.art_ver = int(smtc.get("art_ver", 0) or 0)
            ap = str(smtc.get("art", "") or "")
            if ap and os.path.exists(ap):
                ms.art_path = ap
            else:
                self._ensure_artwork_for_media(ms)
            self._update_lyrics_for_media(ms, raw_pos=raw_pos, tl_upd=tl_upd)
            ms.position_sec = self._lyrics_elapsed
            self._media = ms
            return ms

        # 2. Fallback: active system audio meter
        if peak > 0.004:
            ms.has_media = True
            ms.is_playing = True
            ms.app_name = "Audio"
            ms.title = "System Audio Playing"
            ms.artist = "Active media stream"
        self._update_lyrics_for_media(ms)
        self._media = ms
        return ms

    @staticmethod
    def _clean_track_text(s: str) -> str:
        s = re.sub(r"\s*[\(\[](?:official|lyric|lyrics|audio|video|hd|4k|remaster|feat\.?|ft\.?)[^\)\]]*[\)\]]", "", s, flags=re.IGNORECASE)
        return " ".join(s.split()).strip()

    @staticmethod
    def _norm_tokens(s: str) -> set:
        if not s:
            return set()
        s = unicodedata.normalize("NFKD", s)
        s = "".join(ch for ch in s if not unicodedata.combining(ch))
        return {t for t in re.findall(r"[a-z0-9]+", s.lower()) if t}

    @classmethod
    def _match_score(cls, cand_artist: str, cand_title: str, want_artist: str, want_title: str,
                     cand_dur: float = 0.0, want_dur: float = 0.0) -> float:
        wt = cls._norm_tokens(want_title)
        ct = cls._norm_tokens(cand_title)
        if not wt or not ct:
            return -1.0
        t_inter = len(wt & ct)
        if t_inter == 0:
            return -1.0
        t_recall = t_inter / len(wt)
        t_prec = t_inter / len(ct)
        t_score = 0.65 * t_recall + 0.35 * t_prec

        wa = cls._norm_tokens(want_artist)
        ca = cls._norm_tokens(cand_artist)
        if wa:
            if not ca:
                return -1.0
            a_inter = len(wa & ca)
            if a_inter == 0:
                return -1.0
            a_recall = a_inter / len(wa)
            a_prec = a_inter / len(ca)
            a_score = 0.7 * a_recall + 0.3 * a_prec
            score = 0.55 * t_score + 0.45 * a_score
        else:
            score = t_score

        if cand_dur > 1.0 and want_dur > 1.0:
            diff = abs(cand_dur - want_dur)
            if diff <= 4.0:
                score += 0.15
            elif diff <= 10.0:
                score += 0.06
            elif diff > 45.0:
                score -= 0.18
        return score

    @staticmethod
    def _parse_lrc(lrc_text: str) -> List[Tuple[float, str]]:
        lines: List[Tuple[float, str]] = []
        pat = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]")
        for raw in lrc_text.splitlines():
            matches = list(pat.finditer(raw))
            if not matches:
                continue
            lyric = pat.sub("", raw).strip()
            if not lyric:
                continue
            for m in matches:
                mm = int(m.group(1))
                ss = int(m.group(2))
                frac = m.group(3) or "0"
                ms_val = int(frac.ljust(3, "0")[:3]) / 1000.0
                lines.append((mm * 60.0 + ss + ms_val, lyric))
        lines.sort(key=lambda x: x[0])
        return lines

    @staticmethod
    def _clean_plain_lyrics(text: str) -> Tuple[List[Tuple[str, float]], bool]:
        out: List[Tuple[str, float]] = []
        pending_break = 0.0
        starts_intro = False
        sec_pat = re.compile(r"^[\[\(]\s*(?:verse|chorus|pre[- ]?chorus|post[- ]?chorus|bridge|outro|intro|hook|refrain|interlude|instrumental|break|solo|guitar solo|drop|beat switch|part)[^\]\)]*[\]\)]\s*$", re.I)
        long_break_pat = re.compile(r"(?:instrumental|guitar\s*solo|solo|interlude|drop|beat\s*switch|break)", re.I)
        intro_pat = re.compile(r"^[\[\(]\s*intro\b", re.I)
        boiler_pat = re.compile(r"(?:^\d*\s*contributors?|you might also like|translations?\s*$|embed\s*$|lyrics\s*$)", re.I)
        for raw in text.splitlines():
            ln = " ".join(raw.split()).strip()
            if not ln:
                if out:
                    pending_break = max(pending_break, 0.55)
                continue
            if sec_pat.match(ln) or (ln.startswith("[") and ln.endswith("]") and len(ln) <= 48):
                if not out and intro_pat.search(ln):
                    starts_intro = True
                elif out:
                    if long_break_pat.search(ln):
                        pending_break = max(pending_break, 2.8)
                    else:
                        pending_break = max(pending_break, 0.75)
                continue
            if boiler_pat.search(ln) and len(ln) <= 60:
                continue
            if ln.endswith("Embed"):
                ln = re.sub(r"\d*Embed$", "", ln).strip()
                if not ln:
                    continue
            if ln.lower().startswith("paroles de la chanson "):
                continue
            out.append((ln, pending_break))
            pending_break = 0.0
        return out, starts_intro

    @staticmethod
    def _pace_plain_lyrics(raw_plain: List[Tuple[str, float]], duration_sec: float, starts_intro: bool = False) -> List[Tuple[float, str]]:
        if not raw_plain:
            return []
        dur = duration_sec if duration_sec > 20.0 else 195.0
        intro = min(5.0, dur * 0.03) if starts_intro else min(9.5, max(4.5, dur * 0.045))
        outro = max(intro + 20.0, dur * 0.93)
        span = max(10.0, outro - intro)

        def _brk_val(b) -> float:
            if b is True:
                return 0.75
            if b is False or b is None:
                return 0.0
            try:
                return max(0.0, float(b))
            except Exception:
                return 0.0

        def _line_w(txt: str) -> float:
            words = max(1, len(txt.split()))
            return 1.0 + 0.24 * (words ** 0.72)

        brks = [_brk_val(b) for _, b in raw_plain]
        lws = [_line_w(t) for t, _ in raw_plain]
        total_w = sum(lws) + sum(brks[1:])
        total_w = total_w if total_w > 0 else 1.0

        res: List[Tuple[float, str]] = []
        acc = 0.0
        for i, (txt, _b) in enumerate(raw_plain):
            if i > 0 and brks[i] > 0.0:
                acc += brks[i]
            ts = intro + (acc / total_w) * span
            res.append((round(ts, 2), txt))
            acc += lws[i]
        return res

    @staticmethod
    def _persist_offset_to_disk(key: str, offset: float) -> None:
        disk_path = TelemetryManager._lyrics_cache_path(key)
        if not os.path.exists(disk_path):
            return
        try:
            with open(disk_path, "r", encoding="utf-8") as f:
                cj = json.load(f)
            cj["offset"] = round(float(offset), 2)
            with open(disk_path, "w", encoding="utf-8") as f:
                json.dump(cj, f, ensure_ascii=False)
        except Exception:
            pass

    def nudge_lyrics_offset(self, delta_sec: float) -> float:
        key = self._lyrics_track_key
        if not key:
            return 0.0
        with self._lyrics_lock:
            cur = self._lyrics_offsets.get(key, 0.0)
            nxt = max(-45.0, min(45.0, round((cur + delta_sec) * 2.0) / 2.0))
            self._lyrics_offsets[key] = nxt
        self._persist_offset_to_disk(key, nxt)
        return nxt

    def reset_lyrics_offset(self) -> None:
        key = self._lyrics_track_key
        if not key:
            return
        with self._lyrics_lock:
            self._lyrics_offsets[key] = 0.0
        self._persist_offset_to_disk(key, 0.0)

    @staticmethod
    def _lyrics_cache_path(key: str) -> str:
        cache_dir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ShefoIsland", "lyrics_cache")
        h = hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()[:12]
        return os.path.join(cache_dir, f"{h}.json")

    def apply_spotify_context(self, key: str, album: str, art_url: str, duration_sec: float,
                              progress_sec: float, fetched_at: float, is_spotify: bool) -> None:
        if not key or not is_spotify:
            return
        with self._art_lock:
            self._spotify_meta[key] = {
                "album": album,
                "art_url": art_url,
                "duration_sec": duration_sec,
                "is_spotify": True,
            }

        # Re-anchor playback clock & re-pace plain lyrics if real Spotify duration arrived
        if key == self._lyrics_track_key:
            if progress_sec >= 0.0:
                extra = max(0.0, time.monotonic() - fetched_at)
                est = progress_sec + extra
                if duration_sec > 1.0:
                    est = min(duration_sec, est)
                self._lyrics_elapsed = est
            if duration_sec > 1.0:
                with self._lyrics_lock:
                    cached = self._lyrics_cache.get(key)
                    if cached and not cached[0] and cached[3] and abs(cached[4] - duration_sec) > 3.0:
                        starts_i = cached[6] if len(cached) > 6 else False
                        new_lines = self._pace_plain_lyrics(cached[3], duration_sec, starts_i)
                        self._lyrics_cache[key] = (False, cached[1], new_lines, cached[3], duration_sec, 0.0, starts_i)

        if not art_url:
            return
        art_dir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ShefoIsland", "art_cache")
        h = hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()[:12]
        sp_path = os.path.join(art_dir, f"{h}_sp.jpg")
        if os.path.exists(sp_path) and os.path.getsize(sp_path) > 512:
            with self._art_lock:
                self._art_ver_counter += 1
                self._art_cache[key] = (sp_path, self._art_ver_counter, 0.0)
            return

        def dl_worker():
            try:
                req = urllib.request.Request(art_url, headers={"User-Agent": "ShefoIsland/1.0"})
                with urllib.request.urlopen(req, timeout=6) as resp:
                    img_bytes = resp.read()
                if len(img_bytes) > 512:
                    os.makedirs(art_dir, exist_ok=True)
                    with open(sp_path, "wb") as f:
                        f.write(img_bytes)
                    with self._art_lock:
                        self._art_ver_counter += 1
                        self._art_cache[key] = (sp_path, self._art_ver_counter, 0.0)
            except Exception:
                pass

        threading.Thread(target=dl_worker, daemon=True).start()

    def _fetch_lyrics_async(self, key: str, artist: str, title: str, duration_sec: float = 0.0) -> None:
        ua_browser = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ua_app = "ShefoIsland/1.0 (https://github.com/Sherif4T4/Shefo-Island)"

        class _GeniusParser(html.parser.HTMLParser):
            def __init__(self):
                super().__init__()
                self.in_lyrics = 0
                self.skip_depth = 0
                self.chunks: List[str] = []

            def handle_starttag(self, tag, attrs):
                ad = dict(attrs)
                if self.in_lyrics > 0:
                    self.in_lyrics += 1
                    if self.skip_depth > 0:
                        self.skip_depth += 1
                    elif ad.get("data-exclude-from-selection") == "true" or "LyricsHeader" in (ad.get("class") or ""):
                        self.skip_depth = 1
                    elif tag == "br" and self.skip_depth == 0:
                        self.chunks.append("\n")
                elif tag == "div" and ad.get("data-lyrics-container") == "true":
                    self.in_lyrics = 1

            def handle_endtag(self, tag):
                if self.in_lyrics > 0:
                    if self.skip_depth > 0:
                        self.skip_depth -= 1
                    self.in_lyrics -= 1
                    if self.in_lyrics == 0:
                        self.chunks.append("\n")

            def handle_data(self, data):
                if self.in_lyrics > 0 and self.skip_depth == 0:
                    self.chunks.append(data)

        def worker():
            clean_t = self._clean_track_text(title)
            clean_a = self._clean_track_text(artist)
            if (not clean_a or clean_a.lower() in ("browser", "youtube", "youtube music")) and " - " in clean_t:
                p1, p2 = clean_t.split(" - ", 1)
                clean_a, clean_t = p1.strip(), p2.strip()

            q_clean_a = " ".join(re.sub(r"[^\w\s]", " ", clean_a).split())
            q_clean_t = " ".join(re.sub(r"[^\w\s]", " ", clean_t).split())
            primary_a = re.split(r"\s*(?:,|&|feat\.?|ft\.?|x)\s*", clean_a, maxsplit=1, flags=re.I)[0].strip()
            q_str = f"{q_clean_a} {q_clean_t}".strip() or title

            disk_path = self._lyrics_cache_path(key)
            synced = False
            source = ""
            starts_intro = False
            parsed: List[Tuple[float, str]] = []
            raw_plain: Optional[List[Tuple[str, float]]] = None
            lrclib_plain_backup: Optional[Tuple[List[Tuple[str, float]], bool]] = None
            from_disk = False
            disk_offset: Optional[float] = None

            try:
                # Stage 0: Local disk cache
                if os.path.exists(disk_path) and os.path.getsize(disk_path) > 10:
                    try:
                        with open(disk_path, "r", encoding="utf-8") as f:
                            cj = json.load(f)
                        if "offset" in cj:
                            disk_offset = float(cj["offset"])
                        starts_intro = bool(cj.get("starts_intro", False))
                        if cj.get("synced") and cj.get("lrc"):
                            parsed = [(float(p[0]), str(p[1])) for p in cj["lrc"]]
                            synced = True
                            source = str(cj.get("source") or "Synced")
                            from_disk = True
                        elif cj.get("plain"):
                            raw_plain = [
                                (str(p[0]), 0.75 if p[1] is True else (0.0 if p[1] is False else float(p[1])))
                                for p in cj["plain"]
                            ]
                            parsed = self._pace_plain_lyrics(raw_plain, duration_sec, starts_intro)
                            synced = False
                            source = str(cj.get("source") or "Auto")
                            from_disk = True
                    except Exception:
                        pass

                # Stage 1: LRCLIB (exact get + primary artist + scored normalized search)
                if not parsed:
                    artist_tries = [clean_a] if clean_a else []
                    if primary_a and primary_a.lower() != clean_a.lower():
                        artist_tries.append(primary_a)
                    for try_a in artist_tries:
                        if not clean_t or parsed:
                            break
                        try:
                            url = (
                                "https://lrclib.net/api/get?"
                                f"artist_name={urllib.parse.quote(try_a)}&track_name={urllib.parse.quote(clean_t)}"
                            )
                            req = urllib.request.Request(url, headers={"User-Agent": ua_app})
                            with urllib.request.urlopen(req, timeout=4.5) as resp:
                                item = json.loads(resp.read().decode("utf-8", errors="ignore"))
                            if isinstance(item, dict):
                                if item.get("syncedLyrics"):
                                    lrc = self._parse_lrc(str(item["syncedLyrics"]))
                                    if lrc:
                                        parsed, synced, source = lrc, True, "Synced"
                                elif item.get("plainLyrics") and not lrclib_plain_backup:
                                    pl, s_in = self._clean_plain_lyrics(str(item["plainLyrics"]))
                                    if len(pl) >= 3:
                                        lrclib_plain_backup = (pl, s_in)
                        except Exception:
                            pass

                if not parsed:
                    try:
                        url = f"https://lrclib.net/api/search?q={urllib.parse.quote(q_str)}"
                        req = urllib.request.Request(url, headers={"User-Agent": ua_app})
                        with urllib.request.urlopen(req, timeout=4.5) as resp:
                            arr = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        if isinstance(arr, list):
                            best_sync = (-1.0, None)
                            best_plain = (-1.0, None)
                            for item in arr[:8]:
                                if not isinstance(item, dict):
                                    continue
                                ca_i = str(item.get("artistName") or "")
                                ct_i = str(item.get("trackName") or "")
                                cd_i = float(item.get("duration") or 0.0)
                                sc = self._match_score(ca_i, ct_i, clean_a, clean_t, cd_i, duration_sec)
                                if primary_a and primary_a.lower() != clean_a.lower():
                                    sc = max(sc, self._match_score(ca_i, ct_i, primary_a, clean_t, cd_i, duration_sec))
                                if sc < 0.45:
                                    continue
                                if item.get("syncedLyrics") and sc > best_sync[0]:
                                    lrc = self._parse_lrc(str(item["syncedLyrics"]))
                                    if lrc:
                                        best_sync = (sc, lrc)
                                elif item.get("plainLyrics") and sc > best_plain[0]:
                                    pl, s_in = self._clean_plain_lyrics(str(item["plainLyrics"]))
                                    if len(pl) >= 3:
                                        best_plain = (sc, (pl, s_in))
                            if best_sync[1]:
                                parsed, synced, source = best_sync[1], True, "Synced"
                            elif best_plain[1] and not lrclib_plain_backup:
                                lrclib_plain_backup = best_plain[1]
                    except Exception:
                        pass

                # Stage 2: NetEase Cloud Music (synced LRC fallback)
                if not parsed:
                    try:
                        ndata = urllib.parse.urlencode({"s": q_str, "type": 1, "limit": 5}).encode("utf-8")
                        nreq = urllib.request.Request(
                            "https://music.163.com/api/cloudsearch/pc",
                            data=ndata,
                            headers={"User-Agent": ua_browser, "Referer": "https://music.163.com/"},
                        )
                        with urllib.request.urlopen(nreq, timeout=4.5) as resp:
                            nd = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        songs = (nd.get("result") or {}).get("songs") or []
                        best_sid = None
                        best_sc = 0.64
                        for s in songs[:5]:
                            s_art = ", ".join(str(a.get("name") or "") for a in (s.get("ar") or []) if a.get("name"))
                            s_tit = str(s.get("name") or "")
                            s_dur = float(s.get("dt") or 0.0) / 1000.0
                            sc = self._match_score(s_art, s_tit, clean_a, clean_t, s_dur, duration_sec)
                            if primary_a and primary_a.lower() != clean_a.lower():
                                sc = max(sc, self._match_score(s_art, s_tit, primary_a, clean_t, s_dur, duration_sec))
                            if sc > best_sc and s.get("id"):
                                best_sc = sc
                                best_sid = s["id"]
                        if best_sid:
                            lreq = urllib.request.Request(
                                f"https://music.163.com/api/song/lyric?id={best_sid}&lv=1&kv=1&tv=-1",
                                headers={"User-Agent": ua_browser, "Referer": "https://music.163.com/"},
                            )
                            with urllib.request.urlopen(lreq, timeout=4.5) as lresp:
                                ld = json.loads(lresp.read().decode("utf-8", errors="ignore"))
                            lrc_raw = (ld.get("lrc") or {}).get("lyric") or ""
                            if lrc_raw:
                                lrc = self._parse_lrc(str(lrc_raw))
                                filtered = [(t, tx) for t, tx in lrc if not re.match(r"^(?:作词|作曲|编曲|混音|制作人|母带)\s*[:：]", tx)]
                                if len(filtered) >= 4:
                                    parsed, synced, source = filtered, True, "Synced"
                    except Exception:
                        pass

                # Stage 3: Genius public scraper (stdlib HTMLParser)
                if not parsed:
                    try:
                        gq = urllib.parse.urlencode({"q": q_str})
                        greq = urllib.request.Request(
                            f"https://genius.com/api/search/multi?{gq}",
                            headers={"User-Agent": ua_browser},
                        )
                        with urllib.request.urlopen(greq, timeout=5.5) as gresp:
                            gd = json.loads(gresp.read().decode("utf-8", errors="ignore"))
                        best_url = ""
                        best_sc = 0.49
                        skip_artists = ("genius english translations", "genius romanizations", "genius traducciones", "genius deutsch", "genius francais")
                        for sec in gd.get("response", {}).get("sections", []):
                            if sec.get("type") not in ("top_hit", "song"):
                                continue
                            for h in sec.get("hits", []):
                                res = h.get("result") or {}
                                if not res.get("url") or res.get("_type", "song") != "song":
                                    continue
                                g_art = str(res.get("artist_names") or "")
                                if any(sk in g_art.lower() for sk in skip_artists):
                                    continue
                                g_tit = str(res.get("title") or "")
                                sc = self._match_score(g_art, g_tit, clean_a, clean_t)
                                if sc > best_sc:
                                    best_sc = sc
                                    best_url = str(res["url"])
                        if best_url:
                            preq = urllib.request.Request(best_url, headers={"User-Agent": ua_browser})
                            with urllib.request.urlopen(preq, timeout=5.5) as presp:
                                page_html = presp.read().decode("utf-8", errors="ignore")
                            gp = _GeniusParser()
                            gp.feed(page_html)
                            pl, s_in = self._clean_plain_lyrics("".join(gp.chunks))
                            if len(pl) >= 3:
                                raw_plain = pl
                                starts_intro = s_in
                                parsed = self._pace_plain_lyrics(pl, duration_sec, starts_intro)
                                synced, source = False, "Auto"
                    except Exception:
                        pass

                # Stage 4: LRCLIB plainLyrics backup / Lyrics.ovh fallback
                if not parsed and lrclib_plain_backup:
                    raw_plain, starts_intro = lrclib_plain_backup
                    parsed = self._pace_plain_lyrics(raw_plain, duration_sec, starts_intro)
                    synced, source = False, "Auto"

                if not parsed and clean_a and clean_t:
                    try:
                        a_q = urllib.parse.quote(clean_a.strip("."))
                        t_q = urllib.parse.quote(clean_t)
                        oreq = urllib.request.Request(
                            f"https://api.lyrics.ovh/v1/{a_q}/{t_q}",
                            headers={"User-Agent": ua_browser},
                        )
                        with urllib.request.urlopen(oreq, timeout=4.0) as oresp:
                            od = json.loads(oresp.read().decode("utf-8", errors="ignore"))
                        olyr = str(od.get("lyrics") or "").strip()
                        if olyr:
                            pl, s_in = self._clean_plain_lyrics(olyr)
                            if len(pl) >= 3:
                                raw_plain = pl
                                starts_intro = s_in
                                parsed = self._pace_plain_lyrics(pl, duration_sec, starts_intro)
                                synced, source = False, "Auto"
                    except Exception:
                        pass

                # Persist found lyrics to disk cache for instant reload
                if parsed and not from_disk:
                    try:
                        os.makedirs(os.path.dirname(disk_path), exist_ok=True)
                        payload = {
                            "synced": synced,
                            "source": source,
                            "starts_intro": starts_intro,
                            "offset": 0.0,
                            "lrc": [[round(t, 2), tx] for t, tx in parsed] if synced else [],
                            "plain": [[tx, brk] for tx, brk in (raw_plain or [])],
                        }
                        with open(disk_path, "w", encoding="utf-8") as f:
                            json.dump(payload, f, ensure_ascii=False)
                    except Exception:
                        pass
            finally:
                paced_dur = duration_sec if duration_sec > 20.0 else 195.0
                failed_at = 0.0 if parsed else time.monotonic()
                with self._lyrics_lock:
                    if disk_offset is not None and key not in self._lyrics_offsets:
                        self._lyrics_offsets[key] = disk_offset
                    self._lyrics_fetching.discard(key)
                    if len(self._lyrics_cache) >= 40:
                        self._lyrics_cache.pop(next(iter(self._lyrics_cache)))
                    self._lyrics_cache[key] = (synced, source, parsed, raw_plain, paced_dur, failed_at, starts_intro)

        threading.Thread(target=worker, daemon=True).start()

    def _ensure_artwork_for_media(self, ms: MediaState) -> None:
        if not ms.has_media or not ms.title or ms.app_name == "Audio":
            return
        key = f"{ms.artist}|{ms.title}".lower()
        art_dir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ShefoIsland", "art_cache")
        h = hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()[:12]
        sp_disk_path = os.path.join(art_dir, f"{h}_sp.jpg")
        disk_path = os.path.join(art_dir, f"{h}.jpg")
        meta_path = os.path.join(art_dir, f"{h}_meta.json")

        with self._art_lock:
            cached = self._art_cache.get(key)
            if cached is not None:
                path, ver, failed_at = cached
                if path and os.path.exists(path):
                    ms.art_path = path
                    ms.art_ver = ver
                    return
                if failed_at > 0 and (time.monotonic() - failed_at) < 12.0:
                    return
            # Load persisted track metadata (exact duration & album) if available
            if key not in self._track_meta and os.path.exists(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        mj = json.load(f)
                    if isinstance(mj, dict):
                        self._track_meta[key] = mj
                except Exception:
                    pass
            # Prefer persisted official Spotify cover art first
            if os.path.exists(sp_disk_path) and os.path.getsize(sp_disk_path) > 512:
                self._art_ver_counter += 1
                ver = self._art_ver_counter
                self._art_cache[key] = (sp_disk_path, ver, 0.0)
                ms.art_path = sp_disk_path
                ms.art_ver = ver
                if key in self._track_meta:
                    return
            elif os.path.exists(disk_path) and os.path.getsize(disk_path) > 512:
                self._art_ver_counter += 1
                ver = self._art_ver_counter
                self._art_cache[key] = (disk_path, ver, 0.0)
                ms.art_path = disk_path
                ms.art_ver = ver
                if key in self._track_meta:
                    return
            if key in self._art_fetching:
                return
            self._art_fetching.add(key)

        clean_a = self._clean_track_text(ms.artist)
        clean_t = self._clean_track_text(ms.title)

        def worker():
            saved_path = ""
            found_dur = 0.0
            found_album = ""
            try:
                q_raw = re.sub(r"[^\w\s]", " ", f"{clean_a} {clean_t}").strip() or ms.title
                q = " ".join(q_raw.split())
                art_url = ""

                # 1. Deezer public search with strict artist+title scoring (also captures real duration & album!)
                try:
                    durl = f"https://api.deezer.com/search?q={urllib.parse.quote(q)}&limit=5"
                    req = urllib.request.Request(durl, headers={"User-Agent": "ShefoIsland/1.0"})
                    with urllib.request.urlopen(req, timeout=6) as resp:
                        ddata = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    best_sc = 0.34
                    for item in (ddata.get("data") or []):
                        c_art = str((item.get("artist") or {}).get("name") or "")
                        c_tit = str(item.get("title") or "")
                        sc = self._match_score(c_art, c_tit, clean_a, clean_t)
                        alb = item.get("album") or {}
                        cand_url = str(alb.get("cover_medium") or alb.get("cover") or "")
                        if sc > best_sc and cand_url:
                            best_sc = sc
                            art_url = cand_url
                            found_dur = float(item.get("duration") or 0.0)
                            found_album = str(alb.get("title") or "")
                except Exception:
                    pass

                # 2. iTunes Search fallback with strict scoring
                if not art_url:
                    try:
                        iurl = f"https://itunes.apple.com/search?term={urllib.parse.quote(q)}&entity=song&limit=5"
                        req = urllib.request.Request(iurl, headers={"User-Agent": "ShefoIsland/1.0"})
                        with urllib.request.urlopen(req, timeout=6) as resp:
                            idata = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        best_sc = 0.34
                        for res in (idata.get("results") or []):
                            c_art = str(res.get("artistName") or "")
                            c_tit = str(res.get("trackName") or "")
                            sc = self._match_score(c_art, c_tit, clean_a, clean_t)
                            cand_url = str(res.get("artworkUrl100") or "").replace("100x100", "300x300")
                            if sc > best_sc and cand_url:
                                best_sc = sc
                                art_url = cand_url
                                found_dur = float(res.get("trackTimeMillis") or 0.0) / 1000.0
                                found_album = str(res.get("collectionName") or "")
                    except Exception:
                        pass

                if found_dur > 1.0 or found_album:
                    meta_obj = {"duration_sec": round(found_dur, 1), "album": found_album}
                    with self._art_lock:
                        self._track_meta[key] = meta_obj
                    try:
                        os.makedirs(art_dir, exist_ok=True)
                        with open(meta_path, "w", encoding="utf-8") as f:
                            json.dump(meta_obj, f, ensure_ascii=False)
                    except Exception:
                        pass

                if art_url and not (os.path.exists(disk_path) and os.path.getsize(disk_path) > 512):
                    req2 = urllib.request.Request(art_url, headers={"User-Agent": "ShefoIsland/1.0"})
                    with urllib.request.urlopen(req2, timeout=6) as r2:
                        img_bytes = r2.read()
                    if len(img_bytes) > 512:
                        os.makedirs(art_dir, exist_ok=True)
                        with open(disk_path, "wb") as f:
                            f.write(img_bytes)
                        saved_path = disk_path
                elif os.path.exists(disk_path) and os.path.getsize(disk_path) > 512:
                    saved_path = disk_path
            except Exception:
                pass
            finally:
                with self._art_lock:
                    self._art_fetching.discard(key)
                    cur = self._art_cache.get(key)
                    if not (cur and cur[0] and cur[0].endswith("_sp.jpg")):
                        self._art_ver_counter += 1
                        self._art_cache[key] = (saved_path, self._art_ver_counter, 0.0 if saved_path else time.monotonic())

        threading.Thread(target=worker, daemon=True).start()

    def _update_lyrics_for_media(self, ms: MediaState, raw_pos: float = -1.0, tl_upd: float = 0.0) -> None:
        now = time.monotonic()
        dt = max(0.0, min(2.0, now - self._lyrics_last_t))
        self._lyrics_last_t = now

        if not ms.has_media or not ms.title or ms.app_name == "Audio":
            ms.lyrics = LyricsState()
            return

        key = f"{ms.artist}|{ms.title}".lower()
        track_changed = (key != self._lyrics_track_key)
        if track_changed:
            self._lyrics_track_key = key
            self._smtc_last_raw_pos = raw_pos
            self._smtc_last_tl_upd = tl_upd
            if raw_pos >= 0.0:
                extra = max(0.0, min(ms.duration_sec or 600.0, time.time() - tl_upd)) if (ms.is_playing and tl_upd > 1_000_000_000) else 0.0
                self._lyrics_elapsed = raw_pos + extra
            else:
                self._lyrics_elapsed = 0.0
        else:
            pos_changed = (raw_pos >= 0.0 and (abs(raw_pos - self._smtc_last_raw_pos) > 0.5 or
                                               (tl_upd > 1_000_000_000 and abs(tl_upd - self._smtc_last_tl_upd) > 0.5)))
            if pos_changed:
                self._smtc_last_raw_pos = raw_pos
                self._smtc_last_tl_upd = tl_upd
                extra = max(0.0, min(ms.duration_sec or 600.0, time.time() - tl_upd)) if (ms.is_playing and tl_upd > 1_000_000_000) else 0.0
                self._lyrics_elapsed = raw_pos + extra
            elif ms.is_playing:
                self._lyrics_elapsed += dt
                if ms.duration_sec > 1.0:
                    self._lyrics_elapsed = min(ms.duration_sec, self._lyrics_elapsed)

        with self._lyrics_lock:
            cached = self._lyrics_cache.get(key)
            fetching = key in self._lyrics_fetching
            if cached is not None and not cached[2] and cached[5] > 0.0 and (now - cached[5]) >= 60.0 and not fetching:
                cached = None
            if cached is None and not fetching:
                self._lyrics_fetching.add(key)
                self._fetch_lyrics_async(key, ms.artist, ms.title, ms.duration_sec)
                fetching = True
            elif cached is not None:
                # Dynamically re-pace plain/scraped lyrics whenever real duration arrives!
                if (not cached[0] and cached[3] and ms.duration_sec > 20.0 and
                        abs(cached[4] - ms.duration_sec) > 3.0):
                    starts_i = cached[6] if len(cached) > 6 else False
                    new_lines = self._pace_plain_lyrics(cached[3], ms.duration_sec, starts_i)
                    cached = (False, cached[1], new_lines, cached[3], ms.duration_sec, 0.0, starts_i)
                    self._lyrics_cache[key] = cached
            off = self._lyrics_offsets.get(key, 0.0)

        if cached is None:
            ms.lyrics = LyricsState(track_key=key, loading=fetching)
            return

        synced, source, lines = cached[0], cached[1], cached[2]
        if not lines:
            ms.lyrics = LyricsState(track_key=key, loading=False, found=False)
            return

        t = self._lyrics_elapsed + off
        idx = 0
        # Slight 0.5s karaoke visual lead so each line appears right on the beat
        for i, (ts, _) in enumerate(lines):
            if ts <= t + 0.50:
                idx = i
            else:
                break
        prev_l = lines[idx - 1][1] if idx > 0 else ""
        cur_l = lines[idx][1]
        next_l = lines[idx + 1][1] if idx + 1 < len(lines) else ""
        ms.lyrics = LyricsState(
            track_key=key, loading=False, found=True, synced=synced, source=source,
            sync_offset=off, prev_line=prev_l, current_line=cur_l, next_line=next_l,
        )

    # ---------- CPU / RAM / Battery / Privacy ----------
    def _poll_cpu_ram(self, out: SystemTelemetry) -> None:
        idle, kern, usr = FILETIME(), FILETIME(), FILETIME()
        if kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(usr)):
            i = (idle.dwHighDateTime << 32) | idle.dwLowDateTime
            k = (kern.dwHighDateTime << 32) | kern.dwLowDateTime
            u = (usr.dwHighDateTime << 32) | usr.dwLowDateTime
            if self._prev_kernel != 0:
                di = i - self._prev_idle
                dt = (k - self._prev_kernel) + (u - self._prev_user)
                if dt > 0:
                    out.cpu_pct = max(0, min(100, round(100.0 * (dt - di) / dt)))
            self._prev_idle, self._prev_kernel, self._prev_user = i, k, u

        ms = MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            out.ram_pct = int(ms.dwMemoryLoad)
            out.ram_total_gb = ms.ullTotalPhys / (1024.0 ** 3)
            out.ram_used_gb = (ms.ullTotalPhys - ms.ullAvailPhys) / (1024.0 ** 3)

    def _poll_battery(self, out: SystemTelemetry) -> None:
        sps = SYSTEM_POWER_STATUS()
        if kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            out.has_battery = (sps.BatteryFlag not in (128, 255) and sps.BatteryLifePercent <= 100)
            out.battery_pct = int(sps.BatteryLifePercent) if sps.BatteryLifePercent <= 100 else 100
            out.battery_charging = (sps.ACLineStatus == 1)

    def _check_consent_in_use(self, subkey: str) -> Tuple[bool, str]:
        def scan(hkey) -> Tuple[bool, str]:
            idx = 0
            while True:
                try:
                    name = winreg.EnumKey(hkey, idx)
                    idx += 1
                except OSError:
                    break
                if name == "NonPackaged":
                    continue
                try:
                    with winreg.OpenKey(hkey, name) as sk:
                        start_t, _ = winreg.QueryValueEx(sk, "LastUsedTimeStart")
                        stop_t, _ = winreg.QueryValueEx(sk, "LastUsedTimeStop")
                        if start_t > 0 and stop_t == 0:
                            app = name.rsplit("#", 1)[-1]
                            if app.lower().endswith(".exe"):
                                app = app[:-4]
                            if "_" in app and "." in app:
                                app = app.split("_", 1)[0]
                            return True, app[:18]
                except OSError:
                    continue
            return False, ""

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as root:
                ok, app = scan(root)
                if ok:
                    return True, app
                try:
                    with winreg.OpenKey(root, "NonPackaged") as np:
                        return scan(np)
                except OSError:
                    pass
        except OSError:
            pass
        return False, ""

    def _poll_privacy(self, out: SystemTelemetry) -> None:
        self._privacy_tick += 1
        if self._privacy_tick % 2 != 1:
            return
        mic, m_app = self._check_consent_in_use(
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone")
        cam, c_app = self._check_consent_in_use(
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam")
        out.mic_in_use = mic
        out.cam_in_use = cam
        out.privacy_app = c_app if cam and c_app else (m_app if mic else "")

    # ---------- LIVE WI-FI ACTIVITY (FIXED FOR WINDOWS 11 24H2!) ----------
    def _query_nlm(self) -> Tuple[str, bool]:
        # INetworkListManager works even when Windows 11 Location Services are OFF!
        ssid = ""
        inet = False
        p_nlm = ctypes.c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(CLSID_NLM), None, 23, ctypes.byref(IID_NLM), ctypes.byref(p_nlm)) == 0 and p_nlm.value:
            try:
                p_enum = ctypes.c_void_p()
                if _com_call(p_nlm, 7, ctypes.c_long, (ctypes.c_int, 1),
                             (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(p_enum))) == 0 and p_enum.value:
                    try:
                        while True:
                            p_net = ctypes.c_void_p()
                            fetched = ctypes.c_ulong(0)
                            hr = _com_call(p_enum, 8, ctypes.c_long, (ctypes.c_ulong, 1),
                                           (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(p_net)),
                                           (ctypes.POINTER(ctypes.c_ulong), ctypes.byref(fetched)))
                            if hr != 0 or fetched.value == 0 or not p_net.value:
                                break
                            try:
                                bstr = ctypes.c_void_p()
                                _com_call(p_net, 7, ctypes.c_long, (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(bstr)))
                                name = ctypes.wstring_at(bstr.value) if bstr.value else ""
                                if bstr.value:
                                    oleaut32.SysFreeString(bstr)
                                is_inet = ctypes.c_short(0)
                                _com_call(p_net, 15, ctypes.c_long, (ctypes.POINTER(ctypes.c_short), ctypes.byref(is_inet)))
                                if is_inet.value != 0:
                                    inet = True
                                    ssid = name
                                    break
                                if not ssid and name:
                                    ssid = name
                            finally:
                                _com_release(p_net)
                    finally:
                        _com_release(p_enum)
            finally:
                _com_release(p_nlm)
        self._cached_nlm_ssid = ssid
        self._cached_nlm_inet = inet
        return ssid, inet

    def _poll_wifi_and_network(self, out: SystemTelemetry) -> None:
        w = WifiTelemetry()
        nlm_ssid, nlm_inet = self._query_nlm()

        p_table = ctypes.c_void_p()
        chosen = None
        chosen_is_wifi = False

        if iphlpapi.GetIfTable2(ctypes.byref(p_table)) == 0 and p_table.value:
            try:
                num = ctypes.c_uint32.from_address(p_table.value).value
                row_sz = ctypes.sizeof(MIB_IF_ROW2)
                best_wifi = None
                best_eth = None
                for i in range(num):
                    row = MIB_IF_ROW2.from_address(p_table.value + 8 + i * row_sz)
                    if row.OperStatus != 1 or row.MediaConnectState != 1:
                        continue
                    if row.Type in (24, 131):  # loopback / tunnel
                        continue
                    is_hw = bool(row.InterfaceAndOperStatusFlags & 1)
                    is_flt = bool(row.InterfaceAndOperStatusFlags & 2)
                    if is_flt:
                        continue

                    alias = row.Alias
                    desc = row.Description
                    lo_a = alias.lower()
                    lo_d = desc.lower()
                    if any(bad in lo_a or bad in lo_d for bad in (
                        "vethernet", "wsl", "hyper-v", "loopback", "virtualbox", "vmware", "npcap", "bluetooth", "wan miniport"
                    )):
                        continue

                    is_wifi = (row.Type == 71) or ("wi-fi" in lo_a) or ("wifi" in lo_a) or ("wireless" in lo_d) or ("802.11" in lo_d)
                    if is_wifi:
                        if best_wifi is None or (row.InOctets + row.OutOctets) > (best_wifi[0] + best_wifi[1]):
                            best_wifi = (row.InOctets, row.OutOctets, row.ReceiveLinkSpeed, row.TransmitLinkSpeed, alias, desc)
                    elif row.Type == 6 and is_hw:
                        if best_eth is None or (row.InOctets + row.OutOctets) > (best_eth[0] + best_eth[1]):
                            best_eth = (row.InOctets, row.OutOctets, row.ReceiveLinkSpeed, row.TransmitLinkSpeed, alias, desc)

                if best_wifi is not None:
                    chosen = best_wifi
                    chosen_is_wifi = True
                elif best_eth is not None:
                    chosen = best_eth
                    chosen_is_wifi = False
            finally:
                iphlpapi.FreeMibTable(p_table)

        now = time.monotonic()
        if chosen is not None:
            rx_tot, tx_tot, rx_spd, tx_spd, alias, desc = chosen
            w.link_type = "wifi" if chosen_is_wifi else "ethernet"
            w.wifi_connected = chosen_is_wifi
            w.adapter_name = alias
            w.ssid = (nlm_ssid or alias) if chosen_is_wifi else alias
            w.wifi_gen = _detect_wifi_gen(desc) if chosen_is_wifi else "Ethernet"
            w.link_mbps = int(max(rx_spd, tx_spd) // 1_000_000)

            # Signal quality estimate from link rate if WlanQueryInterface is gated by Win11 Location Services
            if chosen_is_wifi:
                if w.link_mbps >= 300:
                    w.signal_quality = 98
                elif w.link_mbps >= 130:
                    w.signal_quality = 90
                elif w.link_mbps >= 65:
                    w.signal_quality = 80
                elif w.link_mbps >= 30:
                    w.signal_quality = 62
                elif w.link_mbps > 0:
                    w.signal_quality = 45
                else:
                    w.signal_quality = 75
            else:
                w.signal_quality = 100

            # Confirm routable internet via NLM or GetBestInterface(1.1.1.1)
            best_idx = ctypes.c_uint32(0)
            has_route = (iphlpapi.GetBestInterface(0x01010101, ctypes.byref(best_idx)) == 0)
            w.internet_connected = nlm_inet or has_route

            key = f"{w.link_type}:{alias}"
            if self._has_net_baseline and key == self._prev_adapter_key and now > self._prev_net_t:
                dt = now - self._prev_net_t
                if dt >= 0.15:
                    w.rx_bps = max(0, rx_tot - self._prev_rx) / dt
                    w.tx_bps = max(0, tx_tot - self._prev_tx) / dt
            self._prev_rx = rx_tot
            self._prev_tx = tx_tot
            self._prev_net_t = now
            self._prev_adapter_key = key
            self._has_net_baseline = True
            w.total_rx = rx_tot
            w.total_tx = tx_tot
        else:
            self._has_net_baseline = False
            w.link_type = "none"
            w.wifi_connected = False
            w.internet_connected = False

        total_kbps = (w.rx_bps + w.tx_bps) / 1024.0
        self._net_history[self._net_head] = float(total_kbps)
        self._net_head = (self._net_head + 1) % len(self._net_history)
        w.history = list(self._net_history)
        w.history_head = self._net_head
        with self._net_meta_lock:
            w.ping_ms = self._ping_ms if w.internet_connected else -1
            w.speed_mbps = self._speed_mbps if w.internet_connected else -1.0
            w.speed_testing = self._speed_testing
            w.public_ip = self._public_ip
            w.ip_location = self._ip_location
        out.net = w

    def run_speed_test_async(self, on_done=None) -> None:
        with self._net_meta_lock:
            if self._speed_testing:
                return
            self._speed_testing = True

        def worker():
            measured = -1.0
            try:
                # 3 parallel streams, timer starts AFTER TLS handshake & first byte (matches Fast.com / Speedtest!)
                total_bytes = [0]
                first_byte_t = [0.0]
                lock = threading.Lock()
                stop_t = time.perf_counter() + 4.5

                def stream_worker():
                    try:
                        url = "https://speed.cloudflare.com/__down?bytes=4000000"
                        req = urllib.request.Request(url, headers={"User-Agent": "ShefoIsland/1.0"})
                        with urllib.request.urlopen(req, timeout=6) as resp:
                            while time.perf_counter() < stop_t:
                                chunk = resp.read(32768)
                                if not chunk:
                                    break
                                now = time.perf_counter()
                                with lock:
                                    if first_byte_t[0] == 0.0:
                                        first_byte_t[0] = now
                                    else:
                                        total_bytes[0] += len(chunk)
                    except Exception:
                        pass

                threads = [threading.Thread(target=stream_worker, daemon=True) for _ in range(3)]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join(timeout=6.0)
                end_t = time.perf_counter()
                if first_byte_t[0] > 0.0 and end_t > first_byte_t[0] + 0.15 and total_bytes[0] > 32768:
                    measured = (total_bytes[0] * 8.0) / ((end_t - first_byte_t[0]) * 1_000_000.0)
            except Exception:
                pass
            finally:
                with self._net_meta_lock:
                    if measured > 0:
                        self._speed_mbps = measured
                    self._speed_testing = False
                if on_done:
                    on_done()

        threading.Thread(target=worker, daemon=True).start()

    def _ping_worker(self) -> None:
        # Native zero-subprocess ICMP echo to 1.1.1.1 every 5 seconds
        class ICMP_ECHO_REPLY(ctypes.Structure):
            _fields_ = [
                ("Address", ctypes.c_uint32),
                ("Status", ctypes.c_uint32),
                ("RoundTripTime", ctypes.c_uint32),
                ("DataSize", ctypes.c_uint16),
                ("Reserved", ctypes.c_uint16),
                ("Data", ctypes.c_void_p),
                ("OptionsTtl", ctypes.c_ubyte),
                ("OptionsTos", ctypes.c_ubyte),
                ("OptionsFlags", ctypes.c_ubyte),
                ("OptionsSize", ctypes.c_ubyte),
                ("OptionsData", ctypes.c_void_p),
            ]

        payload = b"ShefoIslandPing!"
        reply_buf = ctypes.create_string_buffer(ctypes.sizeof(ICMP_ECHO_REPLY) + 64)
        while self._ping_running:
            rtt = -1
            h_icmp = iphlpapi.IcmpCreateFile()
            if h_icmp and h_icmp != ctypes.c_void_p(-1).value:
                try:
                    # 1.1.1.1 in network byte order = 0x01010101
                    cnt = iphlpapi.IcmpSendEcho(
                        h_icmp, 0x01010101, payload, len(payload),
                        None, reply_buf, len(reply_buf), 1500
                    )
                    if cnt > 0:
                        rep = ICMP_ECHO_REPLY.from_buffer(reply_buf)
                        if rep.Status == 0:
                            rtt = int(rep.RoundTripTime)
                except Exception:
                    pass
                finally:
                    iphlpapi.IcmpCloseHandle(h_icmp)
            with self._net_meta_lock:
                self._ping_ms = rtt
            for _ in range(150):
                if not self._ping_running:
                    break
                time.sleep(0.1)

    def poll_fast(self, out: SystemTelemetry) -> None:
        self._poll_cpu_ram(out)
        self._poll_battery(out)
        self._poll_privacy(out)
        self._poll_wifi_and_network(out)

    # ---------- Async Weather (Open-Meteo + Geocoding, zero API key) ----------
    def refresh_weather_async(self, custom_city: str = "", on_ready=None) -> None:
        city_query = (custom_city or "").strip()

        def worker():
            lat, lon, city = 30.0444, 31.2357, "Local"
            resolved = False
            if city_query:
                try:
                    q = urllib.parse.quote(city_query)
                    gurl = f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=1&language=en&format=json"
                    req = urllib.request.Request(gurl, headers={"User-Agent": "ShefoIsland/1.0"})
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        res = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    items = res.get("results") or []
                    if items:
                        top = items[0]
                        lat = float(top["latitude"])
                        lon = float(top["longitude"])
                        city = str(top.get("name") or city_query)
                        resolved = True
                except Exception:
                    pass

            # Always fetch current IP & IP location (lightweight ipwho.is JSON)
            try:
                req = urllib.request.Request("https://ipwho.is/", headers={"User-Agent": "ShefoIsland/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    geo = json.loads(resp.read().decode("utf-8", errors="ignore"))
                ip_addr = str(geo.get("ip") or "")
                ip_city = str(geo.get("city") or "")
                ip_cc = str(geo.get("country_code") or "")
                loc_str = f"{ip_city}, {ip_cc}" if (ip_city and ip_cc) else (ip_city or ip_cc)
                if ip_addr or loc_str:
                    with self._net_meta_lock:
                        self._public_ip = ip_addr
                        self._ip_location = loc_str
                if not resolved:
                    if geo.get("latitude") is not None and geo.get("longitude") is not None:
                        lat = float(geo["latitude"])
                        lon = float(geo["longitude"])
                    if ip_city:
                        city = ip_city
            except Exception:
                pass
            try:
                url = (
                    f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
                    "&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code"
                )
                req = urllib.request.Request(url, headers={"User-Agent": "ShefoIsland/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    wx = json.loads(resp.read().decode("utf-8", errors="ignore"))
                cur = wx.get("current", {})
                if "temperature_2m" in cur:
                    d = WeatherData(
                        valid=True,
                        temp_c=float(cur["temperature_2m"]),
                        feels_like_c=float(cur.get("apparent_temperature", cur["temperature_2m"])),
                        humidity=int(cur.get("relative_humidity_2m", 0)),
                        weather_code=int(cur.get("weather_code", 0)),
                        is_day=bool(cur.get("is_day", 1)),
                        city=city,
                        condition=_wmo_to_condition(int(cur.get("weather_code", 0))),
                    )
                    with self._weather_lock:
                        self._weather = d
                    if on_ready:
                        on_ready()
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def get_weather(self) -> WeatherData:
        with self._weather_lock:
            return self._weather

    # ---------- Fullscreen Detector ----------
    @staticmethod
    def is_foreground_fullscreen(self_hwnd: int) -> bool:
        fg = user32.GetForegroundWindow()
        if not fg or fg == self_hwnd:
            return False
        if fg == user32.GetDesktopWindow() or fg == user32.GetShellWindow():
            return False
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(fg, cls, 64)
        if cls.value in ("WorkerW", "Progman", "Shell_TrayWnd"):
            return False
        wr = wt.RECT()
        if not user32.GetWindowRect(fg, ctypes.byref(wr)):
            return False
        mon = user32.MonitorFromWindow(fg, 2)  # MONITOR_DEFAULTTONEAREST
        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return False
        # Normal maximized desktop windows keep WS_CAPTION (0x00C00000); true fullscreen games/videos strip it
        style = user32.GetWindowLongW(fg, -16)  # GWL_STYLE
        if (style & 0x00C00000) == 0x00C00000:
            return False
        return (wr.left <= mi.rcMonitor.left and wr.top <= mi.rcMonitor.top and
                wr.right >= mi.rcMonitor.right and wr.bottom >= mi.rcMonitor.bottom)

    @staticmethod
    def _get_foreground_exe(self_hwnd: int) -> str:
        fg = user32.GetForegroundWindow()
        if not fg or fg == self_hwnd:
            return ""
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if not pid.value:
            return ""
        hproc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not hproc:
            return ""
        try:
            pbuf = ctypes.create_unicode_buffer(260)
            psz = ctypes.c_uint32(260)
            if not kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(psz)):
                return ""
            return os.path.basename(pbuf.value).lower()
        finally:
            kernel32.CloseHandle(hproc)

    @staticmethod
    def is_foreground_vscode(self_hwnd: int) -> bool:
        exe = TelemetryManager._get_foreground_exe(self_hwnd)
        return exe in ("code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe")

    @staticmethod
    def get_foreground_app_offset_dip(self_hwnd: int, flat_top: bool = False, dpi_scale: float = 1.0) -> float:
        fg = user32.GetForegroundWindow()
        if not fg or fg == self_hwnd or user32.IsIconic(fg):
            return 0.0
        exe = TelemetryManager._get_foreground_exe(self_hwnd)
        browsers = (
            "chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe",
            "opera_gx.exe", "vivaldi.exe", "arc.exe", "zen.exe", "floorp.exe",
            "waterfox.exe", "thorium.exe", "comet.exe",
        )
        if exe not in browsers:
            return 0.0
        base_dip = 40.0 if flat_top else 35.0
        scale = max(1.0, float(dpi_scale))
        if user32.IsZoomed(fg):
            return base_dip
        wr = wt.RECT()
        if user32.GetWindowRect(fg, ctypes.byref(wr)):
            if wr.top <= 0:
                return base_dip
            if wr.top <= int(180 * scale):
                return wr.top / scale + base_dip
        return base_dip
