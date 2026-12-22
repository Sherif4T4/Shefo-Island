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
    bg_top: int          # --bggrad (top-left gradient start, 0xAARRGGBB)
    bg_bottom: int       # --bg (base background)
    panel: int           # --panel (recessed track/row fill)
    card_bg: int         # --card (base card surface)
    card_bg2: int        # --card2 (soft card top-left gradient surface)
    border: int          # --line (subtle hairline border)
    card_border: int     # card hairline border
    text: int            # --text (primary text)
    muted: int           # --muted (secondary text)
    faint: int           # --faint (eyebrow / hint / subtle icons)
    accent: int          # --sage (primary pill fill: active tab, Play, Start Timer)
    accent_strong: int   # --sage-d (ring, bars, sparkline stroke, active dot)
    accent_soft: int     # translucent accent tint
    accent2: int         # --peach (warm secondary fill: Light pill, + Add, active preset, Heart-on)
    accent2_strong: int  # --peach-d (upload speed, ping, RAM bar, weather icon)
    on_accent: int       # crisp text/icon color drawn ON accent fills
    on_accent2: int      # crisp text/icon color drawn ON accent2 fills
    glow1: int           # top-left radial bloom
    glow2: int           # bottom-right radial bloom
    swatch1: int         # left circle in overlapping palette swatch
    swatch2: int         # right circle in overlapping palette swatch
    is_light: bool = False


PALETTES_DARK: List[ThemeColors] = [
    ThemeColors(
        "Navy Lime",
        bg_top=0xF5182740, bg_bottom=0xFA0E1626, panel=0xFF16213A, card_bg=0xFF1A2745, card_bg2=0xFF213152,
        border=0x1AC8DCFF, card_border=0x1CC8DCFF, text=0xFFF2F6FF, muted=0xFFA9B8D4, faint=0xFF7E90B2,
        accent=0xFFC6F16D, accent_strong=0xFFA8DD4E, accent_soft=0x28C6F16D,
        accent2=0xFF8EC5FF, accent2_strong=0xFF6AA8E8, on_accent=0xFF14210A, on_accent2=0xFF102038,
        glow1=0x478EC5FF, glow2=0x29C6F16D, swatch1=0xFF16233F, swatch2=0xFFC6F16D, is_light=False,
    ),
    ThemeColors(
        "Sage Peach",
        bg_top=0xF5263B30, bg_bottom=0xFA1E2E27, panel=0xFF24382E, card_bg=0xFF2B4036, card_bg2=0xFF324A3E,
        border=0x17FFF6E8, card_border=0x1AFFF6E8, text=0xFFFFF6E8, muted=0xFFB9C8BB, faint=0xFF8FA695,
        accent=0xFFBFE3C6, accent_strong=0xFF7FB98E, accent_soft=0x2ABFE3C6,
        accent2=0xFFFFB89A, accent2_strong=0xFFE8956D, on_accent=0xFF1E2E27, on_accent2=0xFF1D2430,
        glow1=0x47FFB89A, glow2=0x38BFE3C6, swatch1=0xFF24382E, swatch2=0xFFBFE3C6, is_light=False,
    ),
    ThemeColors(
        "Violet Cyan",
        bg_top=0xF5211B45, bg_bottom=0xFA17142B, panel=0xFF1F1A3A, card_bg=0xFF262052, card_bg2=0xFF2F2870,
        border=0x1CD2C8FF, card_border=0x1ED2C8FF, text=0xFFF4F1FF, muted=0xFFB3AAD9, faint=0xFF8B82B8,
        accent=0xFF67E8F9, accent_strong=0xFF2FC6DD, accent_soft=0x2867E8F9,
        accent2=0xFFB7A6FF, accent2_strong=0xFF9A82F5, on_accent=0xFF0B2530, on_accent2=0xFF1B1538,
        glow1=0x4DA78BFA, glow2=0x2E67E8F9, swatch1=0xFF2A2160, swatch2=0xFF67E8F9, is_light=False,
    ),
    ThemeColors(
        "Ocean Teal",
        bg_top=0xF512333A, bg_bottom=0xFA0C2226, panel=0xFF123036, card_bg=0xFF163A40, card_bg2=0xFF1C474E,
        border=0x1ABEF0EB, card_border=0x1CBEF0EB, text=0xFFECFDFA, muted=0xFFA3C6C2, faint=0xFF7BA39E,
        accent=0xFF5EEAD4, accent_strong=0xFF2DD4BF, accent_soft=0x285EEAD4,
        accent2=0xFFFCD9A8, accent2_strong=0xFFE8B06A, on_accent=0xFF06231F, on_accent2=0xFF241B0E,
        glow1=0x38FCD9A8, glow2=0x335EEAD4, swatch1=0xFF123A40, swatch2=0xFF5EEAD4, is_light=False,
    ),
    ThemeColors(
        "Coral Rose",
        bg_top=0xF5341C28, bg_bottom=0xFA26141C, panel=0xFF301B25, card_bg=0xFF3A2230, card_bg2=0xFF472A3B,
        border=0x1AFFD2DC, card_border=0x1CFFD2DC, text=0xFFFFF5F2, muted=0xFFD3AEB8, faint=0xFFAB8692,
        accent=0xFFFFB3C2, accent_strong=0xFFFB8FAB, accent_soft=0x28FFB3C2,
        accent2=0xFFFFD6A5, accent2_strong=0xFFF0A868, on_accent=0xFF3A1220, on_accent2=0xFF2C1A0B,
        glow1=0x3DFFD6A5, glow2=0x38FFB3C2, swatch1=0xFF3A2230, swatch2=0xFFFFB3C2, is_light=False,
    ),
    ThemeColors(
        "OLED",
        bg_top=0xFF070709, bg_bottom=0xFF000000, panel=0xFF101216, card_bg=0xFF14161B, card_bg2=0xFF1B1E24,
        border=0x1EFFFFFF, card_border=0x1CFFFFFF, text=0xFFF8FAFC, muted=0xFFA1A1AA, faint=0xFF71717A,
        accent=0xFF30D158, accent_strong=0xFF28BD4E, accent_soft=0x2630D158,
        accent2=0xFFE4E4E7, accent2_strong=0xFFD4D4D8, on_accent=0xFF05200B, on_accent2=0xFF09090B,
        glow1=0x1230D158, glow2=0x0EFFFFFF, swatch1=0xFF09090B, swatch2=0xFF30D158, is_light=False,
    ),
    ThemeColors(
        "Cyberpunk",
        bg_top=0xF5190A30, bg_bottom=0xFA0B0618, panel=0xFF160E2A, card_bg=0xFF1D1235, card_bg2=0xFF271847,
        border=0x3800F0FF, card_border=0x2EFF2E97, text=0xFFFFF5FA, muted=0xFFCDB8E6, faint=0xFF937AB3,
        accent=0xFFFF2E97, accent_strong=0xFFFF4DA6, accent_soft=0x2EFF2E97,
        accent2=0xFF00F0FF, accent2_strong=0xFF00D1E0, on_accent=0xFF1E0414, on_accent2=0xFF052028,
        glow1=0x44FF2E97, glow2=0x3800F0FF, swatch1=0xFFFF2E97, swatch2=0xFF00F0FF, is_light=False,
    ),
    ThemeColors(
        "Nord",
        bg_top=0xF5262E3E, bg_bottom=0xFA1C222E, panel=0xFF242B39, card_bg=0xFF2B3445, card_bg2=0xFF333E52,
        border=0x1ED8DEE9, card_border=0x22D8DEE9, text=0xFFECEFF4, muted=0xFFB6C0D1, faint=0xFF8190A8,
        accent=0xFF88C0D0, accent_strong=0xFF81A1C1, accent_soft=0x2A88C0D0,
        accent2=0xFFEBCB8B, accent2_strong=0xFFD08770, on_accent=0xFF19222C, on_accent2=0xFF2B2112,
        glow1=0x3088C0D0, glow2=0x2481A1C1, swatch1=0xFF2E3440, swatch2=0xFF88C0D0, is_light=False,
    ),
    ThemeColors(
        "Dark",
        bg_top=0xFC0C0D10, bg_bottom=0xFF040406, panel=0xFF14151A, card_bg=0xFF181A20, card_bg2=0xFF21232B,
        border=0x22FFFFFF, card_border=0x1FFFFFFF, text=0xFFF5F5F7, muted=0xFFA1A1AA, faint=0xFF71717A,
        accent=0xFFE4E4E7, accent_strong=0xFFD4D4D8, accent_soft=0x24FFFFFF,
        accent2=0xFF3A3C46, accent2_strong=0xFFA1A1AA, on_accent=0xFF09090B, on_accent2=0xFFF4F4F5,
        glow1=0x0CFFFFFF, glow2=0x08A1A1AA, swatch1=0xFF050507, swatch2=0xFF52525B, is_light=False,
    ),
    ThemeColors(
        "Obsidian",
        bg_top=0xF50E131F, bg_bottom=0xFA080B12, panel=0xFF131926, card_bg=0xFF171E2E, card_bg2=0xFF1E273B,
        border=0x1EC8DCFF, card_border=0x1EC8DCFF, text=0xFFF1F5F9, muted=0xFF94A3B8, faint=0xFF64748B,
        accent=0xFF38BDF8, accent_strong=0xFF0EA5E9, accent_soft=0x2838BDF8,
        accent2=0xFF818CF8, accent2_strong=0xFF6366F1, on_accent=0xFF061B29, on_accent2=0xFF0F1030,
        glow1=0x3038BDF8, glow2=0x22818CF8, swatch1=0xFF0D111A, swatch2=0xFF38BDF8, is_light=False,
    ),
]

PALETTES_LIGHT: List[ThemeColors] = [
    ThemeColors(
        "Navy Lime",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFF3F7FF, panel=0xFFE6EDF9, card_bg=0xFFFFFFFF, card_bg2=0xFFEAF1FF,
        border=0x18142850, card_border=0x16142850, text=0xFF14213D, muted=0xFF5D6F8F, faint=0xFF8798B4,
        accent=0xFFDFF5AE, accent_strong=0xFF6DA32C, accent_soft=0x66DFF5AE,
        accent2=0xFFCFE5FF, accent2_strong=0xFF3D78C2, on_accent=0xFF1C2B0E, on_accent2=0xFF14213D,
        glow1=0x8CA0C8FF, glow2=0x73C6F16D, swatch1=0xFF16233F, swatch2=0xFFC6F16D, is_light=True,
    ),
    ThemeColors(
        "Sage Peach",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFFFF8F0, panel=0xFFF2ECE2, card_bg=0xFFFFFFFF, card_bg2=0xFFFDF1E3,
        border=0x1824382E, card_border=0x1624382E, text=0xFF24382E, muted=0xFF6D7D6E, faint=0xFF8F9E8F,
        accent=0xFFCDE8D0, accent_strong=0xFF4C7A5A, accent_soft=0x66CDE8D0,
        accent2=0xFFFFD9C0, accent2_strong=0xFFCF7A4A, on_accent=0xFF24382E, on_accent2=0xFF24382E,
        glow1=0x78FFD9C0, glow2=0x68CDE8D0, swatch1=0xFF24382E, swatch2=0xFFBFE3C6, is_light=True,
    ),
    ThemeColors(
        "Violet Cyan",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFF5F3FF, panel=0xFFEAE5FA, card_bg=0xFFFFFFFF, card_bg2=0xFFECE8FF,
        border=0x1832236E, card_border=0x1632236E, text=0xFF241D4D, muted=0xFF6A6396, faint=0xFF938CBA,
        accent=0xFFBFF3FB, accent_strong=0xFF0E8FA3, accent_soft=0x66BFF3FB,
        accent2=0xFFDDD2FF, accent2_strong=0xFF6D4BD8, on_accent=0xFF12303A, on_accent2=0xFF241D4D,
        glow1=0x99C7B6FF, glow2=0x8096EBFA, swatch1=0xFF2A2160, swatch2=0xFF67E8F9, is_light=True,
    ),
    ThemeColors(
        "Ocean Teal",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFEFFAF8, panel=0xFFDCF0EC, card_bg=0xFFFFFFFF, card_bg2=0xFFDDF3EF,
        border=0x180F3C41, card_border=0x160F3C41, text=0xFF0F2E33, muted=0xFF577A7D, faint=0xFF81A4A4,
        accent=0xFFB9F2E6, accent_strong=0xFF0D9488, accent_soft=0x66B9F2E6,
        accent2=0xFFFFE7C2, accent2_strong=0xFFC07F2E, on_accent=0xFF07332E, on_accent2=0xFF2E1E0A,
        glow1=0xB3FFE7C2, glow2=0x8C96F0E1, swatch1=0xFF123A40, swatch2=0xFF5EEAD4, is_light=True,
    ),
    ThemeColors(
        "Coral Rose",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFFFF6F3, panel=0xFFF6E7E2, card_bg=0xFFFFFFFF, card_bg2=0xFFFFECE6,
        border=0x185A2837, card_border=0x165A2837, text=0xFF3D1F28, muted=0xFF8A6570, faint=0xFFAE8C96,
        accent=0xFFFFD3DD, accent_strong=0xFFD94F70, accent_soft=0x66FFD3DD,
        accent2=0xFFFFE3C2, accent2_strong=0xFFCC7A2E, on_accent=0xFF401624, on_accent2=0xFF3A220C,
        glow1=0xBFFFE3C2, glow2=0xA6FFCDA0, swatch1=0xFF3A2230, swatch2=0xFFFFB3C2, is_light=True,
    ),
    ThemeColors(
        "OLED",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFF8FAFC, panel=0xFFE9EEF5, card_bg=0xFFFFFFFF, card_bg2=0xFFF1F5F9,
        border=0x180F172A, card_border=0x160F172A, text=0xFF0F172A, muted=0xFF475569, faint=0xFF7B8AA0,
        accent=0xFFBBF7D0, accent_strong=0xFF16A34A, accent_soft=0x66BBF7D0,
        accent2=0xFFE2E8F0, accent2_strong=0xFF334155, on_accent=0xFF052E16, on_accent2=0xFF0F172A,
        glow1=0x3094A3B8, glow2=0x3086EFAC, swatch1=0xFF0F172A, swatch2=0xFF16A34A, is_light=True,
    ),
    ThemeColors(
        "Cyberpunk",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFFDF2F8, panel=0xFFF4E4EE, card_bg=0xFFFFFFFF, card_bg2=0xFFFCE7F3,
        border=0x2286198F, card_border=0x1CDB2777, text=0xFF2B1038, muted=0xFF7A4E86, faint=0xFFA47DB0,
        accent=0xFFFBCFE8, accent_strong=0xFFDB2777, accent_soft=0x66FBCFE8,
        accent2=0xFFCFFAFE, accent2_strong=0xFF0891B2, on_accent=0xFF500724, on_accent2=0xFF083344,
        glow1=0x70F9A8D4, glow2=0x6667E8F9, swatch1=0xFFFF2E97, swatch2=0xFF00F0FF, is_light=True,
    ),
    ThemeColors(
        "Nord",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFECEFF4, panel=0xFFDEE4EE, card_bg=0xFFFFFFFF, card_bg2=0xFFE5E9F0,
        border=0x182E3440, card_border=0x162E3440, text=0xFF2E3440, muted=0xFF5A657A, faint=0xFF818EA6,
        accent=0xFFCFE6ED, accent_strong=0xFF4C7F94, accent_soft=0x66CFE6ED,
        accent2=0xFFF4DFCE, accent2_strong=0xFFB86B53, on_accent=0xFF1C2D36, on_accent2=0xFF3B2219,
        glow1=0x6688C0D0, glow2=0x4DEBCB8B, swatch1=0xFF2E3440, swatch2=0xFF88C0D0, is_light=True,
    ),
    ThemeColors(
        "Dark",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFF4F4F5, panel=0xFFE4E4E7, card_bg=0xFFFFFFFF, card_bg2=0xFFF4F4F5,
        border=0x1A18181B, card_border=0x1818181B, text=0xFF09090B, muted=0xFF52525B, faint=0xFF71717A,
        accent=0xFF18181B, accent_strong=0xFF27272A, accent_soft=0x2218181B,
        accent2=0xFFE4E4E7, accent2_strong=0xFF3F3F46, on_accent=0xFFFAFAFA, on_accent2=0xFF18181B,
        glow1=0x1618181B, glow2=0x1071717A, swatch1=0xFF050507, swatch2=0xFF52525B, is_light=True,
    ),
    ThemeColors(
        "Obsidian",
        bg_top=0xFFFFFFFF, bg_bottom=0xFFF1F5F9, panel=0xFFE2E8F0, card_bg=0xFFFFFFFF, card_bg2=0xFFE8F1FA,
        border=0x180F172A, card_border=0x160F172A, text=0xFF0F172A, muted=0xFF475569, faint=0xFF64748B,
        accent=0xFFBAE6FD, accent_strong=0xFF0284C7, accent_soft=0x66BAE6FD,
        accent2=0xFFE0E7FF, accent2_strong=0xFF4F46E5, on_accent=0xFF082F49, on_accent2=0xFF1E1B4B,
        glow1=0x6638BDF8, glow2=0x55818CF8, swatch1=0xFF0D111A, swatch2=0xFF38BDF8, is_light=True,
    ),
]

DEFAULT_EXP_W = 640
DEFAULT_EXP_H = 288
MIN_EXP_W = 580
MAX_EXP_W = 900
MIN_EXP_H = 256
MAX_EXP_H = 440

THEMES: List[ThemeColors] = PALETTES_DARK

STYLES = (
    ("pill",      "Pill"),
    ("notch",     "Notch"),
    ("thin_line", "Thin Line"),
    ("dot",       "Dot"),
    ("glass",     "Glass"),
    ("aura",      "Aura"),
    ("neon",      "Neon"),
    ("minimal",   "Minimal"),
)


def get_theme(idx: int, light: bool = False) -> ThemeColors:
    arr = PALETTES_LIGHT if light else PALETTES_DARK
    if idx < 0 or idx >= len(arr):
        idx = 0
    return arr[idx]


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
    light_mode: bool = False
    position: str = "top_center"
    style: str = "pill"             # "pill" | "notch" | "thin_line" | "dot" | "glass" | "aura" | "neon" | "minimal"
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
    expanded_w: int = DEFAULT_EXP_W
    expanded_h: int = DEFAULT_EXP_H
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
            t_i = int(raw.get("theme_index", 0))
            cfg.theme_index = t_i if 0 <= t_i < len(THEMES) else 0
            cfg.light_mode = bool(raw.get("light_mode", False))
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
            ew = int(raw.get("expanded_w", DEFAULT_EXP_W))
            eh = int(raw.get("expanded_h", DEFAULT_EXP_H))
            cfg.expanded_w = max(MIN_EXP_W, min(MAX_EXP_W, ew))
            cfg.expanded_h = max(MIN_EXP_H, min(MAX_EXP_H, eh))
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
        "light_mode": cfg.light_mode,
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
        "expanded_w": cfg.expanded_w,
        "expanded_h": cfg.expanded_h,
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
