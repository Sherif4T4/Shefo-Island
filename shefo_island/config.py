from __future__ import annotations
import json
import os
import sys
import winreg
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class ThemeColors:
    name: str
    bg_top: int       # 0xAARRGGBB
    bg_bottom: int    # 0xAARRGGBB
    border: int       # 0xAARRGGBB
    accent: int       # 0xAARRGGBB
    accent_soft: int  # 0xAARRGGBB
    card_bg: int      # 0xAARRGGBB
    card_border: int  # 0xAARRGGBB
    accent2: int = 0  # optional secondary gradient color (0 = single accent)


THEMES: List[ThemeColors] = [
    ThemeColors("Obsidian",  0xEB0C0F18, 0xF3131826, 0x30FFFFFF, 0xFF38BDF8, 0x3638BDF8, 0x13FFFFFF, 0x1EFFFFFF),
    ThemeColors("Dark",      0xFF000000, 0xFF020203, 0x1EFFFFFF, 0xFFFFFFFF, 0x22FFFFFF, 0x0AFFFFFF, 0x16FFFFFF),
    ThemeColors("Midnight",  0xEB091326, 0xF310203E, 0x3480C8FF, 0xFF60A5FA, 0x3660A5FA, 0x14A0D0FF, 0x2080C8FF),
    ThemeColors("Emerald",   0xEB091A16, 0xF30F2821, 0x306EE7B7, 0xFF34D399, 0x3634D399, 0x1380FFC8, 0x1E6EE7B7),
    ThemeColors("Amethyst",  0xEB160E24, 0xF322153A, 0x30C4B5FD, 0xFFA78BFA, 0x36A78BFA, 0x13D0B8FF, 0x1EC4B5FD),
    ThemeColors("Crimson",   0xEE180A0E, 0xF4260F16, 0x2EFDA4AF, 0xFFFB7185, 0x34FB7185, 0x13FFA0B0, 0x1EFDA4AF),
    ThemeColors("Sunset",    0xEE1A120A, 0xF4281B0E, 0x2EFCD34D, 0xFFF59E0B, 0x34F59E0B, 0x13FFD080, 0x1EFCD34D),
    ThemeColors("Carbon",    0xF509090B, 0xF8121216, 0x26FFFFFF, 0xFFE4E4E7, 0x2BFFFFFF, 0x11FFFFFF, 0x18FFFFFF),
    ThemeColors("Cyberpunk", 0xEE0B0618, 0xF5160A2B, 0x5200F0FF, 0xFFFF2E97, 0x38FF2E97, 0x16FF2E97, 0x2C00F0FF, accent2=0xFF00F0FF),
    ThemeColors("Aurora",    0xEB07191F, 0xF30F1B33, 0x382DD4BF, 0xFF2DD4BF, 0x362DD4BF, 0x145EEAD4, 0x24818CF8, accent2=0xFF818CF8),
    ThemeColors("Nord",      0xF01C222E, 0xF6262E3E, 0x3488C0D0, 0xFF88C0D0, 0x3488C0D0, 0x15D8DEE9, 0x2288C0D0, accent2=0xFF81A1C1),
    ThemeColors("Sakura",    0xEE1A0D18, 0xF5291426, 0x38F9A8D4, 0xFFF472B6, 0x36F472B6, 0x14FBCFE8, 0x24F472B6, accent2=0xFFC084FC),
]

STYLES = (
    ("pill",    "Pill"),
    ("notch",   "Notch"),
    ("glass",   "Glass"),
    ("neon",    "Neon"),
    ("minimal", "Minimal"),
)


def get_theme(idx: int) -> ThemeColors:
    if idx < 0 or idx >= len(THEMES):
        idx = 0
    return THEMES[idx]


@dataclass
class QuickApp:
    name: str
    path: str
    args: str = ""


@dataclass
class ClipItem:
    text: str
    pinned: bool = False


@dataclass
class ShelfItem:
    name: str
    full_path: str
    is_dir: bool = False
    size_bytes: int = 0


POSITIONS = (
    ("top_left",      "Top Left"),
    ("top_center",    "Top Center"),
    ("top_right",     "Top Right"),
    ("bottom_left",   "Bot Left"),
    ("bottom_center", "Bot Center"),
    ("bottom_right",  "Bot Right"),
)

VERTICAL_POSITIONS = (
    ("left_top",      "Left Top"),
    ("left_center",   "Left Mid"),
    ("left_bottom",   "Left Bot"),
    ("right_top",     "Right Top"),
    ("right_center",  "Right Mid"),
    ("right_bottom",  "Right Bot"),
)


@dataclass
class AppConfig:
    theme_index: int = 0
    position: str = "top_center"
    style: str = "pill"             # "pill" | "notch" | "glass" | "neon" | "minimal"
    orientation: str = "horizontal" # "horizontal" | "vertical"
    weather_city: str = ""          # empty = Auto (IP geolocation)
    show_lyrics: bool = True        # Spotify / Media live synced lyrics plugin
    lyrics_pinned: bool = False     # Pin lyrics/media in collapsed notch instead of cycling loop
    smart_app_offset: bool = True   # Shift into browser address bar
    vscode_mode: str = "thin"       # "thin" (thin line) | "hide" (disappear) | "normal"
    launch_at_startup: bool = True
    hide_in_fullscreen: bool = True
    show_wifi_slide: bool = True
    show_stats_slide: bool = True
    show_weather: bool = True
    net_toasts: bool = True
    hud_toasts: bool = True
    dock_to_top: bool = False
    offset_x: int = 0
    offset_y: int = 0
    spotify_client_id: str = ""
    spotify_access_token: str = ""
    spotify_refresh_token: str = ""
    spotify_expires_at: float = 0.0
    pinned_apps: List[QuickApp] = field(default_factory=list)
    shelf_items: List[ShelfItem] = field(default_factory=list)
    pinned_clips: List[str] = field(default_factory=list)


def get_data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "ShefoIsland")
    os.makedirs(d, exist_ok=True)
    return d


def get_icon_path() -> str:
    # Prefer local deployed icon, fall back to project assets folder
    local_ico = os.path.join(get_data_dir(), "assets", "shefo_island.ico")
    if os.path.exists(local_ico):
        return local_ico
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proj_ico = os.path.join(here, "assets", "shefo_island.ico")
    return proj_ico


def get_pythonw_path() -> str:
    exe_dir = os.path.dirname(sys.executable)
    pyw = os.path.join(exe_dir, "pythonw.exe")
    return pyw if os.path.exists(pyw) else sys.executable


def get_launch_script_path() -> str:
    local_main = os.path.join(get_data_dir(), "main.pyw")
    if os.path.exists(local_main):
        return local_main
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(here, "main.pyw")


def is_startup_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, "ShefoIsland")
            return True
    except OSError:
        return False


def set_startup_enabled(enable: bool) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                cmd = f'"{get_pythonw_path()}" "{get_launch_script_path()}"'
                winreg.SetValueEx(k, "ShefoIsland", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, "ShefoIsland")
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def _default_apps() -> List[QuickApp]:
    apps: List[QuickApp] = []

    def try_add(name: str, path: str, args: str = "") -> None:
        if len(apps) >= 8:
            return
        if path.startswith("ms-") or path in ("explorer.exe", "notepad.exe", "calc.exe", "taskmgr.exe", "wt.exe") or os.path.exists(path):
            apps.append(QuickApp(name, path, args))

    chrome1 = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    chrome2 = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if os.path.exists(chrome1):
        try_add("Chrome", chrome1)
    elif os.path.exists(chrome2):
        try_add("Chrome", chrome2)
    elif os.path.exists(edge):
        try_add("Edge", edge)

    try_add("Explorer", "explorer.exe")

    wt = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe")
    if os.path.exists(wt):
        try_add("Terminal", "wt.exe")
    else:
        try_add("PowerShell", r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")

    vscode = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe")
    if os.path.exists(vscode):
        try_add("VS Code", vscode)

    spotify = os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe")
    if os.path.exists(spotify):
        try_add("Spotify", spotify)

    try_add("Notepad", "notepad.exe")
    try_add("Calculator", "calc.exe")
    try_add("Settings", "ms-settings:")
    try_add("Task Mgr", "taskmgr.exe")
    return apps[:8]


def load_config() -> AppConfig:
    cfg = AppConfig()
    path = os.path.join(get_data_dir(), "config.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            cfg.theme_index = int(raw.get("theme_index", 0))
            ori = str(raw.get("orientation", "horizontal"))
            cfg.orientation = ori if ori in ("horizontal", "vertical") else "horizontal"
            sty = str(raw.get("style", "notch" if raw.get("dock_to_top", False) else "pill"))
            valid_styles = {s[0] for s in STYLES}
            cfg.style = sty if sty in valid_styles else "pill"
            pos = str(raw.get("position", "top_center"))
            valid_pos = {p[0] for p in POSITIONS} | {p[0] for p in VERTICAL_POSITIONS}
            cfg.position = pos if pos in valid_pos else ("left_center" if cfg.orientation == "vertical" else "top_center")
            cfg.weather_city = str(raw.get("weather_city", "")).strip()
            cfg.show_lyrics = bool(raw.get("show_lyrics", True))
            cfg.lyrics_pinned = bool(raw.get("lyrics_pinned", False))
            cfg.smart_app_offset = bool(raw.get("smart_app_offset", True))
            vsm = str(raw.get("vscode_mode", "thin"))
            cfg.vscode_mode = vsm if vsm in ("thin", "hide", "normal") else "thin"
            cfg.hide_in_fullscreen = bool(raw.get("hide_in_fullscreen", True))
            cfg.show_wifi_slide = bool(raw.get("show_wifi_slide", True))
            cfg.show_stats_slide = bool(raw.get("show_stats_slide", True))
            cfg.show_weather = bool(raw.get("show_weather", True))
            cfg.net_toasts = bool(raw.get("net_toasts", True))
            cfg.hud_toasts = bool(raw.get("hud_toasts", True))
            cfg.dock_to_top = (cfg.style == "notch")
            cfg.offset_x = int(raw.get("offset_x", 0))
            cfg.offset_y = int(raw.get("offset_y", 0))
            cfg.spotify_client_id = str(raw.get("spotify_client_id", "")).strip()
            cfg.spotify_access_token = str(raw.get("spotify_access_token", ""))
            cfg.spotify_refresh_token = str(raw.get("spotify_refresh_token", ""))
            cfg.spotify_expires_at = float(raw.get("spotify_expires_at", 0.0))

            for a in raw.get("pinned_apps", []):
                if a.get("name") and a.get("path"):
                    cfg.pinned_apps.append(QuickApp(a["name"], a["path"], a.get("args", "")))

            for fp in raw.get("shelf_paths", []):
                if os.path.exists(fp):
                    is_dir = os.path.isdir(fp)
                    sz = 0 if is_dir else os.path.getsize(fp)
                    cfg.shelf_items.append(ShelfItem(os.path.basename(fp) or fp, fp, is_dir, sz))

            cfg.pinned_clips = [str(s) for s in raw.get("pinned_clips", []) if isinstance(s, str) and s.strip()][:5]
        except Exception:
            pass

    if not cfg.pinned_apps:
        cfg.pinned_apps = _default_apps()
    cfg.launch_at_startup = is_startup_enabled()
    return cfg


def save_config(cfg: AppConfig) -> None:
    path = os.path.join(get_data_dir(), "config.json")
    data = {
        "theme_index": cfg.theme_index,
        "position": cfg.position,
        "style": cfg.style,
        "orientation": cfg.orientation,
        "weather_city": cfg.weather_city,
        "show_lyrics": cfg.show_lyrics,
        "lyrics_pinned": cfg.lyrics_pinned,
        "smart_app_offset": cfg.smart_app_offset,
        "vscode_mode": cfg.vscode_mode,
        "hide_in_fullscreen": cfg.hide_in_fullscreen,
        "show_wifi_slide": cfg.show_wifi_slide,
        "show_stats_slide": cfg.show_stats_slide,
        "show_weather": cfg.show_weather,
        "net_toasts": cfg.net_toasts,
        "hud_toasts": cfg.hud_toasts,
        "dock_to_top": cfg.dock_to_top,
        "offset_x": cfg.offset_x,
        "offset_y": cfg.offset_y,
        "spotify_client_id": cfg.spotify_client_id,
        "spotify_access_token": cfg.spotify_access_token,
        "spotify_refresh_token": cfg.spotify_refresh_token,
        "spotify_expires_at": cfg.spotify_expires_at,
        "pinned_apps": [{"name": a.name, "path": a.path, "args": a.args} for a in cfg.pinned_apps],
        "shelf_paths": [it.full_path for it in cfg.shelf_items],
        "pinned_clips": cfg.pinned_clips[:5],
    }
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass
