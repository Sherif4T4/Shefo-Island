from __future__ import annotations
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import winreg
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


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
    prev_line: str = ""
    current_line: str = ""
    next_line: str = ""


@dataclass
class MediaState:
    has_media: bool = False
    is_playing: bool = False
    title: str = ""
    artist: str = ""
    app_name: str = ""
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
        self._lyrics_cache: dict = {}  # key -> (synced_bool, List[(sec, line)])
        self._lyrics_fetching: set = set()
        self._lyrics_track_key = ""
        self._lyrics_elapsed = 0.0
        self._lyrics_last_t = time.monotonic()
        self._smtc_last_raw_pos = -1.0
        self._smtc_last_tl_upd = -1.0

        self._art_lock = threading.Lock()
        self._art_cache: dict = {}     # key -> local file path
        self._art_fetching: set = set()
        self._art_ver_counter = 100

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
    def media_like_spotify(app_name: str = "") -> bool:
        # Sends Spotify's official Save-to-Liked-Songs shortcut (Alt+Shift+B) to Spotify Desktop or Web Player!
        prev_fg = user32.GetForegroundWindow()
        target_hwnd = 0
        lo_app = (app_name or "").lower()

        WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        candidates: List[Tuple[int, int]] = []  # (priority, hwnd)

        def enum_cb(hwnd, _lp):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = ctypes.c_uint32(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            hproc = kernel32.OpenProcess(0x1000, False, pid.value)
            if not hproc:
                return True
            try:
                pbuf = ctypes.create_unicode_buffer(260)
                psz = ctypes.c_uint32(260)
                if not kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(psz)):
                    return True
                exe = os.path.basename(pbuf.value).lower()
                ln = user32.GetWindowTextLengthW(hwnd)
                title = ""
                if 0 < ln < 300:
                    tbuf = ctypes.create_unicode_buffer(ln + 1)
                    user32.GetWindowTextW(hwnd, tbuf, ln + 1)
                    title = tbuf.value.lower()
                if exe == "spotify.exe":
                    candidates.append((0, hwnd))
                elif "spotify" in title and exe in ("brave.exe", "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "vivaldi.exe"):
                    candidates.append((1, hwnd))
                elif lo_app and lo_app in exe and exe in ("brave.exe", "chrome.exe", "msedge.exe", "firefox.exe"):
                    candidates.append((2, hwnd))
            finally:
                kernel32.CloseHandle(hproc)
            return True

        try:
            user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        except Exception:
            pass

        if not candidates:
            return False
        candidates.sort(key=lambda x: x[0])
        target_hwnd = candidates[0][1]

        def send_shortcut():
            try:
                user32.ShowWindow(target_hwnd, 9)  # SW_RESTORE if minimized
                user32.SetForegroundWindow(target_hwnd)
                time.sleep(0.08)
                # Alt + Shift + B (Spotify's built-in "Save to Liked Songs" shortcut)
                VK_MENU, VK_SHIFT, VK_B = 0x12, 0x10, 0x42
                KEYUP = 0x0002
                user32.keybd_event(VK_MENU, 0, 0, 0)
                user32.keybd_event(VK_SHIFT, 0, 0, 0)
                user32.keybd_event(VK_B, 0, 0, 0)
                time.sleep(0.04)
                user32.keybd_event(VK_B, 0, KEYUP, 0)
                user32.keybd_event(VK_SHIFT, 0, KEYUP, 0)
                user32.keybd_event(VK_MENU, 0, KEYUP, 0)
                time.sleep(0.05)
                if prev_fg and prev_fg != target_hwnd and user32.IsWindow(prev_fg):
                    user32.SetForegroundWindow(prev_fg)
            except Exception:
                pass

        threading.Thread(target=send_shortcut, daemon=True).start()
        return True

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
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-ArtDir", art_dir],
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
            ms.title = str(smtc.get("title", "")).strip()
            ms.artist = str(smtc.get("artist", "")).strip()
            dur = float(smtc.get("dur", 0.0) or 0.0)
            raw_pos = float(smtc.get("pos", 0.0) or 0.0)
            tl_upd = float(smtc.get("tl_upd", 0.0) or 0.0)
            ms.duration_sec = max(0.0, dur)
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

    def _fetch_lyrics_async(self, key: str, artist: str, title: str) -> None:
        def worker():
            clean_t = self._clean_track_text(title)
            clean_a = self._clean_track_text(artist)
            # If YouTube title has "Artist - Track", split it
            if (not clean_a or clean_a.lower() in ("browser", "youtube", "youtube music")) and " - " in clean_t:
                p1, p2 = clean_t.split(" - ", 1)
                clean_a, clean_t = p1.strip(), p2.strip()

            synced = False
            parsed: List[Tuple[float, str]] = []
            try:
                urls = []
                if clean_a and clean_t:
                    urls.append(
                        "https://lrclib.net/api/get?"
                        f"artist_name={urllib.parse.quote(clean_a)}&track_name={urllib.parse.quote(clean_t)}"
                    )
                q = f"{clean_a} {clean_t}".strip() or title
                urls.append(f"https://lrclib.net/api/search?q={urllib.parse.quote(q)}")

                for url in urls:
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": "ShefoIsland/1.0 (https://github.com/Sherif4T4/Shefo-Island)"})
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        item = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else None)
                        if not item:
                            continue
                        if item.get("syncedLyrics"):
                            parsed = self._parse_lrc(str(item["syncedLyrics"]))
                            if parsed:
                                synced = True
                                break
                        if item.get("plainLyrics") and not parsed:
                            raw_lines = [ln.strip() for ln in str(item["plainLyrics"]).splitlines() if ln.strip()]
                            parsed = [(i * 4.2, ln) for i, ln in enumerate(raw_lines)]
                            if parsed:
                                synced = False
                                break
                    except Exception:
                        continue
            finally:
                with self._lyrics_lock:
                    self._lyrics_fetching.discard(key)
                    if len(self._lyrics_cache) >= 30:
                        self._lyrics_cache.pop(next(iter(self._lyrics_cache)))
                    self._lyrics_cache[key] = (synced, parsed)

        threading.Thread(target=worker, daemon=True).start()

    def _ensure_artwork_for_media(self, ms: MediaState) -> None:
        if not ms.has_media or not ms.title or ms.app_name == "Audio":
            return
        key = f"{ms.artist}|{ms.title}".lower()
        art_dir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ShefoIsland", "art_cache")
        h = hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()[:12]
        disk_path = os.path.join(art_dir, f"{h}.jpg")

        with self._art_lock:
            cached = self._art_cache.get(key)
            if cached is not None:
                path, ver, failed_at = cached
                if path and os.path.exists(path):
                    ms.art_path = path
                    ms.art_ver = ver
                    return
                # Retry failed lookups after 12 seconds instead of caching failure forever
                if failed_at > 0 and (time.monotonic() - failed_at) < 12.0:
                    return
            # Instant load if already cached on disk from a previous session!
            if os.path.exists(disk_path) and os.path.getsize(disk_path) > 512:
                self._art_ver_counter += 1
                ver = self._art_ver_counter
                self._art_cache[key] = (disk_path, ver, 0.0)
                ms.art_path = disk_path
                ms.art_ver = ver
                return
            if key in self._art_fetching:
                return
            self._art_fetching.add(key)

        clean_a = self._clean_track_text(ms.artist)
        clean_t = self._clean_track_text(ms.title)

        def worker():
            saved_path = ""
            try:
                q_raw = re.sub(r"[^\w\s]", " ", f"{clean_a} {clean_t}").strip() or ms.title
                q = " ".join(q_raw.split())
                art_url = ""

                # 1. Deezer public search (great coverage for indie/Spotify tracks)
                try:
                    durl = f"https://api.deezer.com/search?q={urllib.parse.quote(q)}&limit=1"
                    req = urllib.request.Request(durl, headers={"User-Agent": "ShefoIsland/1.0"})
                    with urllib.request.urlopen(req, timeout=6) as resp:
                        ddata = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    items = ddata.get("data") or []
                    if items and items[0].get("album"):
                        art_url = str(items[0]["album"].get("cover_medium") or items[0]["album"].get("cover") or "")
                except Exception:
                    pass

                # 2. iTunes Search fallback
                if not art_url:
                    try:
                        iurl = f"https://itunes.apple.com/search?term={urllib.parse.quote(q)}&entity=song&limit=1"
                        req = urllib.request.Request(iurl, headers={"User-Agent": "ShefoIsland/1.0"})
                        with urllib.request.urlopen(req, timeout=6) as resp:
                            idata = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        results = idata.get("results") or []
                        if results:
                            art_url = str(results[0].get("artworkUrl100") or "").replace("100x100", "300x300")
                    except Exception:
                        pass

                if art_url:
                    req2 = urllib.request.Request(art_url, headers={"User-Agent": "ShefoIsland/1.0"})
                    with urllib.request.urlopen(req2, timeout=6) as r2:
                        img_bytes = r2.read()
                    if len(img_bytes) > 512:
                        os.makedirs(art_dir, exist_ok=True)
                        with open(disk_path, "wb") as f:
                            f.write(img_bytes)
                        saved_path = disk_path
            except Exception:
                pass
            finally:
                with self._art_lock:
                    self._art_fetching.discard(key)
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
            # Only re-anchor when SMTC actually reports a NEW seek/timeline update (never reset on frozen pos!)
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
            if cached is None and not fetching:
                self._lyrics_fetching.add(key)
                self._fetch_lyrics_async(key, ms.artist, ms.title)
                fetching = True

        if cached is None:
            ms.lyrics = LyricsState(track_key=key, loading=fetching)
            return

        synced, lines = cached
        if not lines:
            ms.lyrics = LyricsState(track_key=key, loading=False, found=False)
            return

        t = self._lyrics_elapsed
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
            track_key=key, loading=False, found=True, synced=synced,
            prev_line=prev_l, current_line=cur_l, next_line=next_l,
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
        self._nlm_tick += 1
        if self._nlm_tick > 1 and (self._nlm_tick % 3 != 0):
            return self._cached_nlm_ssid, self._cached_nlm_inet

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
            w.adapter_name = alias
            w.ssid = nlm_ssid or alias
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
            for _ in range(50):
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
    def get_foreground_app_offset_dip(self_hwnd: int) -> float:
        fg = user32.GetForegroundWindow()
        if not fg or fg == self_hwnd:
            return 0.0
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if not pid.value:
            return 0.0
        hproc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not hproc:
            return 0.0
        try:
            pbuf = ctypes.create_unicode_buffer(260)
            psz = ctypes.c_uint32(260)
            if not kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(psz)):
                return 0.0
            exe = os.path.basename(pbuf.value).lower()
            if exe in ("chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe", "vivaldi.exe", "arc.exe"):
                return 42.0  # Lives neatly inside the browser address bar!
            if exe in ("code.exe", "code - insiders.exe", "cursor.exe"):
                return 36.0  # Lives neatly below VS Code title/command bar!
            return 0.0
        finally:
            kernel32.CloseHandle(hproc)
