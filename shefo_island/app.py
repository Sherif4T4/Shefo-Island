from __future__ import annotations
import ctypes
import ctypes.wintypes as wt
import datetime
import hashlib
import math
import os
import time
from typing import List, Optional

from .config import (
    AppConfig, ClipItem, DEFAULT_EXP_H, DEFAULT_EXP_W, MAX_EXP_H, MAX_EXP_W,
    MIN_EXP_H, MIN_EXP_W, POSITIONS, STYLES, VERTICAL_POSITIONS, QuickApp, ShelfItem,
    get_data_dir, get_icon_path, get_theme, load_config, save_config, set_startup_enabled,
)
from .renderer import RenderState, SpringVal, TimerState, ToastState, UiRenderer
from .spotify_api import REDIRECT_URI, SpotifyClient
from .telemetry import MediaState, SystemTelemetry, TelemetryManager, WeatherData


user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
shell32 = ctypes.WinDLL("shell32")
kernel32 = ctypes.WinDLL("kernel32")
comdlg32 = ctypes.WinDLL("comdlg32")
ole32 = ctypes.WinDLL("ole32")
winmm = ctypes.WinDLL("winmm")
winmm.timeBeginPeriod.argtypes = [wt.UINT]
winmm.timeEndPeriod.argtypes = [wt.UINT]

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

# Explicit 64-bit safe prototypes
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID
]
user32.CreateWindowExW.restype = wt.HWND
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.AddClipboardFormatListener.argtypes = [wt.HWND]
user32.RemoveClipboardFormatListener.argtypes = [wt.HWND]
user32.SetCapture.argtypes = [wt.HWND]
user32.ReleaseCapture.argtypes = []
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.LoadImageW.restype = wt.HANDLE
user32.LoadCursorW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = wt.HANDLE
user32.SetCursor.argtypes = [wt.HANDLE]
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.OpenClipboard.argtypes = [wt.HWND]
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
user32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wt.UINT
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.EmptyClipboard.argtypes = []
user32.CloseClipboard.argtypes = []
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
user32.MessageBeep.argtypes = [wt.UINT]
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.MonitorFromPoint.restype = wt.HMONITOR
user32.ScreenToClient.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]

kernel32.GlobalLock.argtypes = [wt.HANDLE]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalSize.argtypes = [wt.HANDLE]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalUnlock.argtypes = [wt.HANDLE]
kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HANDLE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HINSTANCE

shell32.DragAcceptFiles.argtypes = [wt.HWND, wt.BOOL]
shell32.DragQueryFileW.argtypes = [wt.HANDLE, wt.UINT, wt.LPWSTR, wt.UINT]
shell32.DragQueryFileW.restype = wt.UINT
shell32.DragFinish.argtypes = [wt.HANDLE]
shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON),
    ]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("dwFlags", wt.DWORD), ("hwndTrack", wt.HWND), ("dwHoverTime", wt.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", ctypes.c_wchar * 128),
        ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", ctypes.c_wchar * 256),
        ("uVersion", wt.UINT), ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", wt.DWORD),
        ("guidItem", GUID), ("hBalloonIcon", wt.HICON),
    ]


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wt.DWORD), ("hwndOwner", wt.HWND), ("hInstance", wt.HINSTANCE),
        ("lpstrFilter", wt.LPCWSTR), ("lpstrCustomFilter", wt.LPWSTR), ("nMaxCustFilter", wt.DWORD),
        ("nFilterIndex", wt.DWORD), ("lpstrFile", wt.LPWSTR), ("nMaxFile", wt.DWORD),
        ("lpstrFileTitle", wt.LPWSTR), ("nMaxFileTitle", wt.DWORD), ("lpstrInitialDir", wt.LPCWSTR),
        ("lpstrTitle", wt.LPCWSTR), ("Flags", wt.DWORD), ("nFileOffset", wt.WORD),
        ("nFileExtension", wt.WORD), ("lpstrDefExt", wt.LPCWSTR), ("lCustData", wt.LPARAM),
        ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wt.LPCWSTR),
        ("pvReserved", ctypes.c_void_p), ("dwReserved", wt.DWORD), ("FlagsEx", wt.DWORD),
    ]


user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]

# Window messages & IDs
WM_DESTROY = 0x0002
WM_DISPLAYCHANGE = 0x007E
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEWHEEL = 0x020A
WM_DROPFILES = 0x0233
WM_MOUSELEAVE = 0x02A3
WM_DPICHANGED = 0x02E0
WM_HOTKEY = 0x0312
WM_CLIPBOARDUPDATE = 0x031D
WM_APP_TRAY = 0x8000 + 20
WM_APP_WEATHER = 0x8000 + 21
WM_APP_WAKE = 0x8000 + 22
WM_APP_LIKE_RESULT = 0x8000 + 23

TIMER_POLL_1S = 1
TIMER_FAST_250 = 2
TIMER_ANIM = 3
TIMER_CLICK_OUT = 4
HOTKEY_TOGGLE = 1001

IDM_EXPAND = 2001
IDM_VISIBLE = 2002
IDM_CENTER = 2003
IDM_STARTUP = 2004
IDM_EXIT = 2005
IDM_POS_BASE = 2100


def _signed_loword(lp: int) -> int:
    v = lp & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def _signed_hiword(lp: int) -> int:
    v = (lp >> 16) & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


class IslandApp:
    def __init__(self) -> None:
        self.cfg: AppConfig = load_config()
        self.tel = TelemetryManager()
        self.spotify = SpotifyClient(
            self.cfg.spotify_client_id,
            self.cfg.spotify_access_token,
            self.cfg.spotify_refresh_token,
            self.cfg.spotify_expires_at,
        )
        self.ui = UiRenderer()

        self.hwnd: int = 0
        self.hinst: int = kernel32.GetModuleHandleW(None)
        self.hicon: int = 0
        self._tray_added = False
        self._wndproc_ref = WNDPROC(self._wnd_proc)

        self.sys = SystemTelemetry()
        self.media = MediaState()
        self.weather = WeatherData()
        self.toast = ToastState()
        self.timer = TimerState()
        self.clips: List[ClipItem] = [ClipItem(t, pinned=True) for t in self.cfg.pinned_clips]
        self._cf_png = int(user32.RegisterClipboardFormatW("PNG") or 0)
        self._shelf_img_hashes: dict = {}
        self._liked_keys: set = set()

        self.mode = "idle"
        self.tab = 0
        self.user_hidden = False
        self.fs_hidden = False
        self.vscode_active = False
        self.expanded = False
        self.pinned = False
        self.hovering = False
        self.tracking_mouse = False
        self.apps_edit = False

        self.idle_slide = 0
        self.slide_sec = 0
        self.toast_until = 0.0
        self.peek_until = 0.0
        self.hover_expand_at = 0.0
        self.hover_collapse_at = 0.0

        # Previous telemetry states for change toasts
        self._has_prev_net = False
        self._prev_link = "none"
        self._prev_wifi = False
        self._prev_inet = False
        self._prev_ssid = ""
        self._net_down_at = 0.0
        self._wifi_down_at = 0.0

        self._has_prev_batt = False
        self._prev_charging = False
        self._low_batt_warned = False

        self._prev_vol = -1.0
        self._prev_muted = False
        self._prev_caps = False
        self._prev_num = False
        self._ignore_next_clip = False
        self._last_peek_key = ""
        self._weather_sec = 0
        self._fg_poll_toggle = False

        # Springs
        self.sp_w = SpringVal(48.0 if self.cfg.orientation == "vertical" else 266.0)
        self.sp_h = SpringVal(216.0 if self.cfg.orientation == "vertical" else 34.0)
        self.sp_r = SpringVal(22.0 if self.cfg.orientation == "vertical" else 17.0)
        self.sp_morph = SpringVal(0.0)
        self.sp_app_y = SpringVal(0.0)
        self.sp_tab_idx = SpringVal(0.0)
        self.sp_tab_enter = SpringVal(1.0)
        self.tab_dir = 0
        self.sp_slide_enter = SpringVal(1.0)
        self.sp_resize = SpringVal(0.0)
        self.sp_heart = SpringVal(1.0)
        self.heart_ripple = 0.0
        self.sp_play = SpringVal(1.0)
        self.sp_light = SpringVal(1.0 if self.cfg.light_mode else 0.0)
        self.sp_ori = SpringVal(1.0 if self.cfg.orientation == "vertical" else 0.0)
        self.sp_toggles = [
            SpringVal(1.0 if v else 0.0) for v in (
                self.cfg.launch_at_startup,
                self.cfg.show_lyrics,
                self.cfg.smart_app_offset,
                self.cfg.hide_in_fullscreen,
                False,
                self.cfg.net_toasts and self.cfg.hud_toasts,
            )
        ]
        self.sp_app_lifts = [SpringVal(0.0) for _ in range(8)]
        self._last_lyric_line = ""
        self._lyric_anim_until = 0.0
        self.anim_running = False
        self.last_anim_t = time.monotonic()
        self.anim_time = 0.0

        # Interaction state
        self.hover_id = ""
        self.hover_index = -1
        self.dragging_vol = False
        self.dragging_pos = False
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.drag_start_off_x = 0
        self.drag_start_off_y = 0
        self.drag_moved = False
        self.resize_mode = False
        self.resizing_edge = ""
        self.resize_start_x = 0
        self.resize_start_y = 0
        self.resize_start_w = DEFAULT_EXP_W
        self.resize_start_h = DEFAULT_EXP_H
        self.resize_start_off_x = 0
        self.resize_start_off_y = 0
        self._click_out_watching = False
        self._prev_mouse_down = False

        self.dpi_scale = 1.0
        self.win_x = 0
        self.win_y = 0

    def init(self) -> bool:
        ico_path = get_icon_path()
        if os.path.exists(ico_path):
            self.hicon = user32.LoadImageW(None, ico_path, 1, 32, 32, 0x0010) or 0  # IMAGE_ICON, LR_LOADFROMFILE

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = self.hinst
        wc.hIcon = self.hicon
        wc.hIconSm = self.hicon
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))  # IDC_ARROW
        wc.lpszClassName = "ShefoIslandWindowClass"
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            return False

        hdc = user32.GetDC(None)
        dpi = gdi32.GetDeviceCaps(hdc, 88) if hdc else 96  # LOGPIXELSX
        if hdc:
            user32.ReleaseDC(None, hdc)
        self.dpi_scale = max(1.0, dpi / 96.0)

        self.ui.ensure_canvas(self.cfg.expanded_w, self.cfg.expanded_h)
        w = int(math.ceil(self.ui.canvas_w * self.dpi_scale))
        h = int(math.ceil(self.ui.canvas_h * self.dpi_scale))

        # WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        ex_style = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000
        self.hwnd = user32.CreateWindowExW(
            ex_style, "ShefoIslandWindowClass", "Shefo Island", 0x80000000,  # WS_POPUP
            0, 0, w, h, None, None, self.hinst, None)
        if not self.hwnd:
            return False

        if not self.ui.init(self.dpi_scale):
            return False

        self._update_window_pos()

        shell32.DragAcceptFiles(self.hwnd, True)
        user32.AddClipboardFormatListener(self.hwnd)
        user32.RegisterHotKey(self.hwnd, HOTKEY_TOGGLE, 0x0002 | 0x0001, ord("I"))  # Ctrl+Alt+I
        self._add_tray_icon()

        self._prev_caps = bool(user32.GetKeyState(0x14) & 1)
        self._prev_num = bool(user32.GetKeyState(0x90) & 1)
        self._prev_vol, self._prev_muted = self.tel.get_volume()

        # Immediate first telemetry snapshot
        self.tel.poll_fast(self.sys)
        self.media = self.tel.poll_media()
        self._has_prev_net = True
        self._prev_link = self.sys.net.link_type
        self._prev_wifi = self.sys.net.wifi_connected
        self._prev_inet = self.sys.net.internet_connected
        self._prev_ssid = self.sys.net.ssid
        if self.sys.has_battery:
            self._has_prev_batt = True
            self._prev_charging = self.sys.battery_charging

        self.tel.refresh_weather_async(self.cfg.weather_city, on_ready=lambda: user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0))

        user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
        self._render_now()

        user32.SetTimer(self.hwnd, TIMER_POLL_1S, 1000, None)
        user32.SetTimer(self.hwnd, TIMER_FAST_250, 120, None)
        return True

    def run(self) -> int:
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        return int(msg.wParam)

    def shutdown(self) -> None:
        self._stop_anim()
        if self.hwnd:
            user32.KillTimer(self.hwnd, TIMER_POLL_1S)
            user32.KillTimer(self.hwnd, TIMER_FAST_250)
            user32.KillTimer(self.hwnd, TIMER_ANIM)
            user32.KillTimer(self.hwnd, TIMER_CLICK_OUT)
            user32.UnregisterHotKey(self.hwnd, HOTKEY_TOGGLE)
            user32.RemoveClipboardFormatListener(self.hwnd)
            self._remove_tray_icon()
        self.tel.shutdown()
        self.ui.shutdown()

    def _update_window_pos(self) -> None:
        mon = user32.MonitorFromPoint(wt.POINT(0, 0), 1)  # MONITOR_DEFAULTTOPRIMARY
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(mon, ctypes.byref(mi))

        w = int(math.ceil(self.ui.canvas_w * self.dpi_scale))
        h = int(math.ceil(self.ui.canvas_h * self.dpi_scale))
        mon_w = mi.rcMonitor.right - mi.rcMonitor.left
        mon_h = mi.rcWork.bottom - mi.rcWork.top
        pos = self.cfg.position or "top_center"

        if self.cfg.orientation == "vertical":
            base_x = (mi.rcMonitor.right - w) if pos.startswith("right_") else mi.rcMonitor.left
            if pos.endswith("_top"):
                base_y = mi.rcWork.top
            elif pos.endswith("_bottom"):
                base_y = mi.rcWork.bottom - h
            else:
                base_y = mi.rcWork.top + (mon_h - h) // 2
        else:
            if pos.endswith("_left"):
                base_x = mi.rcWork.left
            elif pos.endswith("_right"):
                base_x = mi.rcWork.right - w
            else:
                base_x = mi.rcMonitor.left + (mon_w - w) // 2
            base_y = (mi.rcWork.bottom - h) if pos.startswith("bottom_") else mi.rcMonitor.top

        off_px = round(self.cfg.offset_x * self.dpi_scale)
        off_py = round(self.cfg.offset_y * self.dpi_scale)

        min_x = mi.rcMonitor.left - int(18.0 * self.dpi_scale)
        max_x = mi.rcMonitor.right - w + int(18.0 * self.dpi_scale)
        min_y = mi.rcMonitor.top
        max_y = max(min_y, mi.rcWork.bottom - int(44.0 * self.dpi_scale))

        final_x = max(min_x, min(max_x, base_x + off_px))
        final_y = max(min_y, min(max_y, base_y + off_py))
        self.cfg.offset_x = round((final_x - base_x) / self.dpi_scale)
        self.cfg.offset_y = round((final_y - base_y) / self.dpi_scale)
        self.win_x = final_x
        self.win_y = final_y

    def _sync_click_out_watcher(self) -> None:
        want = bool(self.expanded and not self.pinned and self.hwnd)
        if want and not self._click_out_watching:
            self._click_out_watching = True
            self._prev_mouse_down = bool((user32.GetAsyncKeyState(0x01) & 0x8000) or (user32.GetAsyncKeyState(0x02) & 0x8000))
            user32.SetTimer(self.hwnd, TIMER_CLICK_OUT, 40, None)
        elif not want and self._click_out_watching:
            self._click_out_watching = False
            user32.KillTimer(self.hwnd, TIMER_CLICK_OUT)

    def _tick_click_out(self) -> None:
        if not self.expanded or self.pinned or self.dragging_vol or self.dragging_pos or self.resizing_edge:
            self._sync_click_out_watcher()
            return
        down = bool((user32.GetAsyncKeyState(0x01) & 0x8000) or (user32.GetAsyncKeyState(0x02) & 0x8000))
        if down and not self._prev_mouse_down:
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            px, py, pw, ph = self.ui.get_last_pill()
            pad_out = (14.0 if self.resize_mode else 0.0) * self.dpi_scale
            left = self.win_x + px * self.dpi_scale - pad_out
            top = self.win_y + round(self.sp_app_y.cur * self.dpi_scale) + py * self.dpi_scale - pad_out
            right = self.win_x + (px + pw) * self.dpi_scale + pad_out
            bottom = self.win_y + round(self.sp_app_y.cur * self.dpi_scale) + (py + ph) * self.dpi_scale + (38.0 * self.dpi_scale if self.resize_mode else 0.0)
            if not (left <= pt.x <= right and top <= pt.y <= bottom):
                self.resize_mode = False
                self.sp_resize.target = 0.0
                self.expanded = False
                self.apps_edit = False
                self.hover_expand_at = 0.0
                self.hover_collapse_at = 0.0
                self.ui.ensure_canvas(self.cfg.expanded_w, self.cfg.expanded_h, shrink_ok=True)
                self._update_window_pos()
                self._sync_click_out_watcher()
                self._compute_targets()
                self._start_anim()
        self._prev_mouse_down = down

    def _compute_targets(self) -> None:
        now = time.monotonic()
        has_toast = bool(self.toast.kind and now < self.toast_until)
        has_peek = bool(self.media.has_media and now < self.peek_until)
        media_playing = bool(self.media.has_media and self.media.is_playing)
        # Show compact media/lyrics continuously ONLY when lyrics_pinned is ON, or when the idle loop is on slide 3!
        show_media_compact = media_playing and (self.cfg.lyrics_pinned or self.idle_slide == 3)
        has_compact = bool(show_media_compact or self.timer.running)

        self._sync_click_out_watcher()
        is_vert = (self.cfg.orientation == "vertical")
        is_min = (self.cfg.style == "minimal")
        if self.expanded or self.pinned:
            self.mode = "expanded"
            self.sp_w.target = float(self.cfg.expanded_w)
            self.sp_h.target = float(self.cfg.expanded_h)
            self.sp_r.target = 18.0 if is_min else (32.0 if self.cfg.style == "dot" else 30.0)
            self.sp_morph.target = 1.0
        elif (self.cfg.style == "thin_line" or (self.vscode_active and self.cfg.vscode_mode == "thin")) and not has_toast:
            self.mode = "thin"
            if is_vert:
                self.sp_w.target, self.sp_h.target, self.sp_r.target = 6.0, 116.0, 3.0
            else:
                self.sp_w.target, self.sp_h.target, self.sp_r.target = (132.0 if media_playing else 120.0), 6.0, 3.0
            self.sp_morph.target = 0.0
        elif self.cfg.style == "dot" and not has_toast:
            self.mode = "dot"
            self.sp_w.target, self.sp_h.target, self.sp_r.target = 36.0, 36.0, 18.0
            self.sp_morph.target = 0.0
        elif has_toast:
            self.mode = "toast"
            self.sp_w.target, self.sp_h.target, self.sp_r.target = 356.0, 38.0, (10.0 if is_min else 19.0)
            self.sp_morph.target = 0.0
        elif has_peek:
            self.mode = "peek"
            self.sp_w.target, self.sp_h.target, self.sp_r.target = 416.0, 82.0, (16.0 if is_min else 26.0)
            self.sp_morph.target = 0.0
        elif has_compact:
            self.mode = "compact"
            if is_vert:
                self.sp_w.target, self.sp_h.target, self.sp_r.target = 48.0, 128.0, (10.0 if is_min else 22.0)
            else:
                has_lyr = bool(self.cfg.show_lyrics and self.media.has_media and self.media.lyrics.found and self.media.lyrics.current_line)
                if has_lyr:
                    self.sp_w.target, self.sp_h.target, self.sp_r.target = 392.0, 44.0, (10.0 if is_min else 22.0)
                else:
                    self.sp_w.target, self.sp_h.target, self.sp_r.target = 336.0, 36.0, (10.0 if is_min else 18.0)
            self.sp_morph.target = 0.0
        else:
            self.mode = "idle"
            if is_vert:
                self.sp_w.target, self.sp_h.target, self.sp_r.target = 48.0, 216.0, (10.0 if is_min else 22.0)
            else:
                self.sp_w.target = 292.0 if self.idle_slide == 1 else 266.0
                self.sp_h.target = 34.0
                self.sp_r.target = 10.0 if is_min else 17.0
            self.sp_morph.target = 0.0

    def _start_anim(self) -> None:
        if not self.anim_running and self.hwnd:
            self.anim_running = True
            self.last_anim_t = time.monotonic()
            winmm.timeBeginPeriod(1)
            user32.SetTimer(self.hwnd, TIMER_ANIM, 8, None)

    def _stop_anim(self) -> None:
        if self.anim_running and self.hwnd:
            self.anim_running = False
            user32.KillTimer(self.hwnd, TIMER_ANIM)
            winmm.timeEndPeriod(1)

    def _show_toast(self, kind: str, title: str, val: str, progress: float, accent: int, dur_sec: float) -> None:
        self.toast = ToastState(kind, title, val, progress, accent)
        self.toast_until = time.monotonic() + dur_sec
        self._compute_targets()
        self._start_anim()

    def _ensure_topmost(self) -> None:
        if self.hwnd:
            # HWND_TOPMOST (-1), SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
            user32.SetWindowPos(ctypes.c_void_p(self.hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def _poll_foreground_state(self) -> None:
        fs = bool(self.cfg.hide_in_fullscreen and not self.expanded and TelemetryManager.is_foreground_fullscreen(self.hwnd))
        vs_now = TelemetryManager.is_foreground_vscode(self.hwnd)
        if fs != self.fs_hidden or vs_now != self.vscode_active:
            self.fs_hidden = fs
            self.vscode_active = vs_now
            self._compute_targets()
            self._start_anim()

        want_y = 0.0
        if (self.cfg.smart_app_offset and self.cfg.orientation == "horizontal" and
                self.cfg.position.startswith("top_") and abs(self.cfg.offset_y) <= 24 and not self.vscode_active):
            flat_top = (self.cfg.style == "notch")
            raw_off = TelemetryManager.get_foreground_app_offset_dip(self.hwnd, flat_top=flat_top, dpi_scale=self.dpi_scale)
            if raw_off > 0.0:
                want_y = max(0.0, raw_off - self.cfg.offset_y)
        if abs(want_y - self.sp_app_y.target) > 0.5:
            self.sp_app_y.target = want_y
            self._ensure_topmost()
            self._start_anim()

    def _render_now(self) -> None:
        vs_hide = bool(self.vscode_active and self.cfg.vscode_mode == "hide" and not self.expanded and not self.pinned)
        if self.user_hidden or self.fs_hidden or vs_hide:
            if user32.IsWindowVisible(self.hwnd):
                user32.ShowWindow(self.hwnd, 0)  # SW_HIDE
            return
        if not user32.IsWindowVisible(self.hwnd):
            user32.ShowWindow(self.hwnd, 4)
            self._ensure_topmost()

        vol, muted = self.tel.get_volume()
        cur_track_key = f"{self.media.artist}|{self.media.title}".lower() if (self.media.has_media and self.media.title) else ""
        st = RenderState(
            mode=self.mode,
            tab=self.tab,
            pinned=self.pinned,
            lyrics_pinned=self.cfg.lyrics_pinned,
            media_liked=(cur_track_key in self._liked_keys),
            apps_edit=self.apps_edit,
            idle_slide=self.idle_slide,
            anim_time=self.anim_time,
            pill_w=self.sp_w.cur,
            pill_h=self.sp_h.cur,
            pill_r=self.sp_r.cur,
            pill_top=6.0,
            dock_to_top=(self.cfg.style == "notch"),
            position=self.cfg.position,
            style=self.cfg.style,
            orientation=self.cfg.orientation,
            morph_t=max(0.0, min(1.0, self.sp_morph.cur)),
            hover_id=self.hover_id,
            hover_index=self.hover_index,
            resize_mode=self.resize_mode,
            resizing_edge=self.resizing_edge,
            tab_anim_pos=self.sp_tab_idx.cur,
            tab_enter=max(0.0, min(1.0, self.sp_tab_enter.cur)),
            tab_dir=self.tab_dir,
            slide_enter=max(0.0, min(1.0, self.sp_slide_enter.cur)),
            resize_anim=max(0.0, min(1.0, self.sp_resize.cur)),
            heart_scale=self.sp_heart.cur,
            heart_ripple=self.heart_ripple,
            play_scale=self.sp_play.cur,
            light_anim=max(0.0, min(1.0, self.sp_light.cur)),
            ori_anim=max(0.0, min(1.0, self.sp_ori.cur)),
            toggle_anims=tuple(max(0.0, min(1.0, sp.cur)) for sp in self.sp_toggles),
            app_lifts=tuple(max(0.0, min(1.0, sp.cur)) for sp in self.sp_app_lifts),
            cfg=self.cfg,
            sys=self.sys,
            media=self.media,
            weather=self.weather,
            toast=self.toast,
            timer=self.timer,
            clips=self.clips,
            volume_pct=vol,
            muted=muted,
        )
        self.ui.render_and_present(self.hwnd, self.win_x, self.win_y + round(self.sp_app_y.cur * self.dpi_scale), st)

    def _tick_anim(self) -> None:
        now = time.monotonic()
        dt = max(0.004, min(0.040, now - self.last_anim_t))
        self.last_anim_t = now
        self.anim_time += dt

        if self.hover_expand_at > 0 and now >= self.hover_expand_at:
            self.hover_expand_at = 0.0
            if self.hovering and not self.expanded:
                self.expanded = True
        if self.hover_collapse_at > 0 and now >= self.hover_collapse_at:
            self.hover_collapse_at = 0.0
            if not self.hovering and not self.pinned and not self.resize_mode and not self.resizing_edge and not self.dragging_vol and not self.dragging_pos:
                self.expanded = False
                self.apps_edit = False

        if self.toast.kind and now >= self.toast_until:
            self.toast.kind = ""

        # Sample real audio peak while equalizer is visible for smooth real-time reaction!
        eq_active = bool(self.media.has_media and self.media.is_playing and
                         (self.mode in ("compact", "peek") or (self.mode == "expanded" and self.tab == 0)))
        if eq_active:
            self.media.audio_peak = self.tel.get_audio_peak()

        self._compute_targets()
        # Staggered Apple Dynamic Island spring curves (lively organic open, crisp settle close)
        opening = (self.sp_morph.target > 0.5)
        if opening:
            mw = self.sp_w.step(dt, 240.0, 24.5)
            mh = self.sp_h.step(dt, 195.0, 23.5)
            mr = self.sp_r.step(dt, 210.0, 25.0)
            mm = self.sp_morph.step(dt, 215.0, 26.5)
        else:
            mw = self.sp_w.step(dt, 245.0, 30.5)
            mh = self.sp_h.step(dt, 285.0, 33.0)
            mr = self.sp_r.step(dt, 255.0, 31.0)
            mm = self.sp_morph.step(dt, 260.0, 31.5)
        my = self.sp_app_y.step(dt, 190.0, 27.0)

        # Micro-interaction springs
        mtab = self.sp_tab_idx.step(dt, 310.0, 29.0)
        mte = self.sp_tab_enter.step(dt, 260.0, 28.0)
        msl = self.sp_slide_enter.step(dt, 230.0, 26.0)
        mrz = self.sp_resize.step(dt, 280.0, 27.0)
        mht = self.sp_heart.step(dt, 420.0, 19.0)
        mpl = self.sp_play.step(dt, 380.0, 21.0)
        mlt = self.sp_light.step(dt, 320.0, 29.0)
        mori = self.sp_ori.step(dt, 320.0, 29.0)
        mtg = False
        for sp in self.sp_toggles:
            if sp.step(dt, 340.0, 28.0):
                mtg = True
        mlf = False
        for sp in self.sp_app_lifts:
            if sp.step(dt, 310.0, 25.0):
                mlf = True

        mrip = False
        if self.heart_ripple > 0.0:
            self.heart_ripple += dt * 2.6
            if self.heart_ripple >= 1.0:
                self.heart_ripple = 0.0
            else:
                mrip = True

        lyr_anim = (now < self._lyric_anim_until)
        pending = (self.hover_expand_at > 0 or self.hover_collapse_at > 0 or
                   bool(self.toast.kind) or now < self.peek_until or lyr_anim)
        any_move = (mw or mh or mr or mm or my or mtab or mte or msl or mrz or
                    mht or mpl or mlt or mori or mtg or mlf or mrip)

        self._render_now()
        if not (any_move or eq_active or pending):
            self._stop_anim()

    def _tick_fast_250(self) -> None:
        # Fast responsive check for Volume keys and CapsLock/NumLock HUDs (< 0.05ms!)
        vol, muted = self.tel.get_volume()
        if self._prev_vol >= 0.0 and not self.dragging_vol:
            if abs(vol - self._prev_vol) >= 0.8 or muted != self._prev_muted:
                if self.cfg.hud_toasts:
                    pct = 0 if muted else round(vol)
                    ac = 0xFFFF453A if muted else get_theme(self.cfg.theme_index, self.cfg.light_mode).accent_strong
                    self._show_toast("volume", "Muted" if muted else "Volume", f"{pct}%", pct / 100.0, ac, 1.8)
                elif self.expanded and self.tab == 0:
                    self._render_now()
        self._prev_vol, self._prev_muted = vol, muted

        caps = bool(user32.GetKeyState(0x14) & 1)
        num = bool(user32.GetKeyState(0x90) & 1)
        if self.cfg.hud_toasts:
            if caps != self._prev_caps:
                self._show_toast("lock", "Caps Lock", "ON" if caps else "OFF", -1.0,
                                 0xFF38BDF8 if caps else 0xFF94A3B8, 1.5)
            elif num != self._prev_num:
                self._show_toast("lock", "Num Lock", "ON" if num else "OFF", -1.0,
                                 0xFF38BDF8 if num else 0xFF94A3B8, 1.5)
        self._prev_caps, self._prev_num = caps, num

        # Fast foreground transition check (~240ms) for snappy browser URL bar & VS Code mode
        self._fg_poll_toggle = not self._fg_poll_toggle
        if self._fg_poll_toggle:
            self._poll_foreground_state()

        # Fast 120ms synced lyrics & album artwork arrival refresh!
        if self.media.has_media:
            prev_line = self.media.lyrics.current_line
            prev_found = self.media.lyrics.found
            prev_art = self.media.art_ver
            self.media = self.tel.poll_media()
            if (self.media.lyrics.current_line != prev_line or
                    self.media.lyrics.found != prev_found or
                    self.media.art_ver != prev_art):
                self._compute_targets()
                if not self.anim_running:
                    self._render_now()

    def _tick_1s(self) -> None:
        # 1. Fullscreen hide + VS Code mode (Thin Line / Hide / Normal) + Browser address bar offset
        self._poll_foreground_state()

        # 2. Poll CPU, RAM, Battery, Privacy, LIVE Wi-Fi Activity, and Media!
        self.tel.poll_fast(self.sys)
        self.media = self.tel.poll_media()

        if self.media.has_media and self.media.title and self.media.app_name != "Audio":
            key = f"{self.media.artist}|{self.media.title}".lower()
            if self.spotify.is_connected() and key != getattr(self, "_last_sp_prefetch_key", ""):
                self._last_sp_prefetch_key = key

                def on_prefetch(k: str, is_liked: bool):
                    if is_liked:
                        self._liked_keys.add(k)
                    else:
                        self._liked_keys.discard(k)
                    user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0)

                def on_ctx(ctx):
                    if ctx.is_spotify_live:
                        self.tel.apply_spotify_context(
                            ctx.track_key, ctx.album, ctx.art_url,
                            ctx.duration_sec, ctx.progress_sec, ctx.fetched_at, True,
                        )
                        user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0)

                self.spotify.prefetch_track_state_async(
                    key, self.media.title, self.media.artist,
                    on_save=self._save_spotify_tokens, on_ready=on_prefetch, on_context=on_ctx,
                )

        if self.media.has_media and self.media.is_playing and self.media.title:
            key = f"{self.media.app_name}|{self.media.title}"
            if key != self._last_peek_key:
                self._last_peek_key = key
                if not self.expanded and self.media.app_name != "Audio":
                    self.peek_until = time.monotonic() + 3.0
                    self._start_anim()

        # 3. Wi-Fi / Network disconnect & reconnect alerts
        if self.cfg.net_toasts and self._has_prev_net:
            n = self.sys.net
            if self._prev_wifi and not n.wifi_connected:
                self._wifi_down_at = time.monotonic()
                sub = "Using LAN" if n.link_type == "ethernet" else "Offline"
                self._show_toast("wifi_off", "Wi-Fi Disconnected", sub, -1.0, 0xFFFF453A, 4.5)
            elif not self._prev_wifi and n.wifi_connected:
                sub = n.ssid or "Wi-Fi"
                if self._wifi_down_at > 0:
                    sec = int(time.monotonic() - self._wifi_down_at)
                    dur_s = f"{sec}s" if sec < 60 else f"{sec // 60}m"
                    sub = f"{sub} \u00b7 after {dur_s}" if sub else f"after {dur_s}"
                    self._wifi_down_at = 0.0
                self._show_toast("wifi_on", "Wi-Fi Connected", sub, -1.0, 0xFF30D158, 4.0)
            elif self._prev_inet and not n.internet_connected:
                self._net_down_at = time.monotonic()
                self._show_toast("wifi_off", "Internet Lost", "No connection", -1.0, 0xFFFF453A, 4.5)
            elif not self._prev_inet and n.internet_connected:
                sub = n.ssid or ("Wi-Fi" if n.link_type == "wifi" else "Ethernet")
                if self._net_down_at > 0:
                    sec = int(time.monotonic() - self._net_down_at)
                    sub = f"after {sec}s" if sec < 60 else f"after {sec // 60}m"
                    self._net_down_at = 0.0
                self._show_toast("wifi_on", "Back Online", sub, -1.0, 0xFF30D158, 3.8)
            elif n.wifi_connected and n.ssid and self._prev_ssid and n.ssid != self._prev_ssid:
                self._show_toast("wifi_on", "Wi-Fi Switched", n.ssid, -1.0, 0xFF30D158, 3.5)
        self._has_prev_net = True
        self._prev_link = self.sys.net.link_type
        self._prev_wifi = self.sys.net.wifi_connected
        self._prev_inet = self.sys.net.internet_connected
        self._prev_ssid = self.sys.net.ssid

        # 4. Battery HUD toasts
        if self.cfg.hud_toasts and self.sys.has_battery:
            if self._has_prev_batt and self.sys.battery_charging != self._prev_charging:
                self._show_toast("battery", "Charging" if self.sys.battery_charging else "On Battery",
                                 f"{self.sys.battery_pct}%", self.sys.battery_pct / 100.0,
                                 0xFF30D158 if self.sys.battery_charging else 0xFF38BDF8, 2.8)
            if not self.sys.battery_charging and self.sys.battery_pct <= 20 and not self._low_batt_warned:
                self._low_batt_warned = True
                self._show_toast("battery", "Low Battery", f"{self.sys.battery_pct}%",
                                 self.sys.battery_pct / 100.0, 0xFFFF453A, 4.0)
            elif self.sys.battery_pct > 25 or self.sys.battery_charging:
                self._low_batt_warned = False
            self._has_prev_batt = True
            self._prev_charging = self.sys.battery_charging

        # 5. Timer / Focus countdown
        if self.timer.running and self.timer.remaining_sec > 0:
            self.timer.remaining_sec -= 1
            if self.timer.remaining_sec == 0:
                user32.MessageBeep(0x00000040)
                if self.timer.focus_mode and not self.timer.on_break:
                    self.timer.on_break = True
                    self.timer.total_sec = 5 * 60
                    self.timer.remaining_sec = 5 * 60
                    self._show_toast("timer_done", "Focus Complete!", "5m Break started", -1.0, 0xFF30D158, 4.5)
                else:
                    self.timer.running = False
                    self.timer.on_break = False
                    self._show_toast("timer_done", "Timer Finished!", "00:00", -1.0, 0xFFFF9F0A, 4.5)

        # 6. Auto-cycle slides every 5s (Clock -> Wi-Fi -> CPU/RAM -> Media/Lyrics if playing & unpinned!)
        can_cycle = (self.mode == "idle") or (self.mode == "compact" and not self.cfg.lyrics_pinned and not self.timer.running)
        if can_cycle:
            self.slide_sec += 1
            if self.slide_sec >= 5:
                self.slide_sec = 0
                slides = [0]
                if self.cfg.show_wifi_slide:
                    slides.append(1)
                if self.cfg.show_stats_slide:
                    slides.append(2)
                if self.media.has_media and self.media.is_playing:
                    slides.append(3)
                idx = (slides.index(self.idle_slide) + 1) % len(slides) if self.idle_slide in slides else 0
                self.idle_slide = slides[idx]
                self.sp_slide_enter.reset(0.0)
                self.sp_slide_enter.target = 1.0
                self._compute_targets()
                self._start_anim()

        # 6b. Trigger lyric float-in animation when the current lyric line advances
        cur_lyr = self.media.lyrics.current_line if (self.media.has_media and self.media.lyrics.found) else ""
        if cur_lyr != self._last_lyric_line:
            self._last_lyric_line = cur_lyr
            if cur_lyr and self.media.is_playing and (self.mode in ("compact", "peek") or (self.mode == "expanded" and self.tab == 0)):
                self._lyric_anim_until = time.monotonic() + 0.35
                self._start_anim()

        # 7. Refresh weather every 30 min
        self._weather_sec += 1
        if self._weather_sec >= 1800:
            self._weather_sec = 0
            self.tel.refresh_weather_async(self.cfg.weather_city, on_ready=lambda: user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0))

        self._compute_targets()
        if self.media.has_media and self.media.is_playing and (self.mode in ("compact", "peek") or (self.mode == "expanded" and self.tab == 0)):
            self._start_anim()
        elif not self.anim_running:
            self._render_now()

    def _apply_cursor(self) -> None:
        key = self.resizing_edge or self.hover_id
        if key in ("left", "right", "resize_left", "resize_right"):
            cid = 32644  # IDC_SIZEWE
        elif key in ("top", "bottom", "resize_top", "resize_bottom"):
            cid = 32645  # IDC_SIZENS
        elif key in ("br", "resize_br"):
            cid = 32642  # IDC_SIZENWSE
        elif key and key != "pill_body":
            cid = 32649  # IDC_HAND
        else:
            cid = 32512  # IDC_ARROW
        user32.SetCursor(user32.LoadCursorW(None, ctypes.c_void_p(cid)))

    # ---------- Mouse & Drag ----------
    def _on_mouse_move(self, px: int, py: int) -> None:
        if not self.tracking_mouse:
            tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), 2, self.hwnd, 0)  # TME_LEAVE
            user32.TrackMouseEvent(ctypes.byref(tme))
            self.tracking_mouse = True

        dx, dy = px / self.dpi_scale, py / self.dpi_scale

        if self.resizing_edge:
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            ddx = (pt.x - self.resize_start_x) / self.dpi_scale
            ddy = (pt.y - self.resize_start_y) / self.dpi_scale
            sw, sh = float(self.resize_start_w), float(self.resize_start_h)
            nw, nh = sw, sh
            edge = self.resizing_edge
            pos = self.cfg.position or "top_center"
            is_vert = (self.cfg.orientation == "vertical")

            if edge == "right":
                nw = sw + ddx
            elif edge == "left":
                nw = sw - ddx
            elif edge == "bottom":
                nh = sh + ddy
            elif edge == "top":
                nh = sh - ddy
            elif edge == "br":
                nw = sw + ddx
                nh = sh + ddy

            nw = max(float(MIN_EXP_W), min(float(MAX_EXP_W), nw))
            nh = max(float(MIN_EXP_H), min(float(MAX_EXP_H), nh))
            dw = nw - sw
            dh = nh - sh

            # Keep opposite edge anchored smoothly while resizing
            new_off_x = float(self.resize_start_off_x)
            new_off_y = float(self.resize_start_off_y)
            if edge == "left":
                if is_vert and pos.startswith("right_"):
                    pass
                elif (not is_vert) and pos.endswith("_right"):
                    pass
                elif (not is_vert) and pos.endswith("_left"):
                    new_off_x -= dw
                else:
                    new_off_x -= dw * 0.5
            elif edge in ("right", "br"):
                if is_vert and pos.startswith("right_"):
                    new_off_x += dw
                elif (not is_vert) and pos.endswith("_right"):
                    new_off_x += dw
                elif (not is_vert) and pos.endswith("_left"):
                    pass
                else:
                    new_off_x += dw * 0.5

            if edge == "top":
                if is_vert and pos.endswith("_bottom"):
                    pass
                elif (not is_vert) and pos.startswith("bottom_"):
                    pass
                elif is_vert and (not pos.endswith("_top")):
                    new_off_y -= dh * 0.5
                else:
                    new_off_y -= dh
            elif edge in ("bottom", "br"):
                if is_vert and pos.endswith("_bottom"):
                    new_off_y += dh
                elif (not is_vert) and pos.startswith("bottom_"):
                    new_off_y += dh
                elif is_vert and (not pos.endswith("_top")):
                    new_off_y += dh * 0.5

            self.cfg.expanded_w = int(round(nw))
            self.cfg.expanded_h = int(round(nh))
            self.cfg.offset_x = int(round(new_off_x))
            self.cfg.offset_y = int(round(new_off_y))
            self.sp_w.reset(float(self.cfg.expanded_w))
            self.sp_h.reset(float(self.cfg.expanded_h))
            self.ui.ensure_canvas(self.cfg.expanded_w, self.cfg.expanded_h)
            self._update_window_pos()
            self._apply_cursor()
            self._render_now()
            return

        if self.dragging_pos:
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            dx_p = pt.x - self.drag_start_x
            dy_p = pt.y - self.drag_start_y
            if abs(dx_p) > 4 or abs(dy_p) > 4:
                self.drag_moved = True
            self.cfg.offset_x = self.drag_start_off_x + round(dx_p / self.dpi_scale)
            self.cfg.offset_y = self.drag_start_off_y + round(dy_p / self.dpi_scale)
            self._update_window_pos()
            self._render_now()
            return

        if self.dragging_vol:
            left, right = self.ui.get_last_vol_bar()
            if right <= left:
                px0, _, pw, _ = self.ui.get_last_pill()
                left = px0 + 16.0 + 4.0 + 108.0 + 18.0 + 106.0 + 34.0 + 26.0
                right = px0 + pw - 16.0 - 38.0
            frac = max(0.0, min(1.0, (dx - left) / max(10.0, right - left)))
            self.tel.set_volume(frac * 100.0)
            self._render_now()
            return

        hit = self.ui.hit_test(dx, dy)
        inside = hit is not None
        now = time.monotonic()

        if inside:
            self.hovering = True
            self.hover_collapse_at = 0.0
            if not self.expanded and self.hover_expand_at == 0.0:
                self.hover_expand_at = now + 0.18
                self._start_anim()
        else:
            self.hovering = False
            self.hover_expand_at = 0.0
            if self.expanded and not self.pinned and not self.resize_mode and not self.resizing_edge and self.hover_collapse_at == 0.0:
                self.hover_collapse_at = now + 0.38
                self._start_anim()

        nid = hit.hit_id if hit else ""
        nidx = hit.index if hit else -1
        if nid != self.hover_id or nidx != self.hover_index:
            self.hover_id, self.hover_index = nid, nidx
            need_anim = False
            for i, sp in enumerate(self.sp_app_lifts):
                t_val = 1.0 if (nid == "app_tile" and nidx == i) else 0.0
                if sp.target != t_val:
                    sp.target = t_val
                    need_anim = True
            p_tgt = 1.07 if nid == "media_toggle" else 1.0
            if self.sp_play.target != p_tgt:
                self.sp_play.target = p_tgt
                need_anim = True
            self._apply_cursor()
            if need_anim:
                self._start_anim()
            elif not self.anim_running:
                self._render_now()

    def _on_mouse_leave(self) -> None:
        self.tracking_mouse = False
        self.hovering = False
        self.hover_expand_at = 0.0
        self.hover_id, self.hover_index = "", -1
        need_anim = False
        for sp in self.sp_app_lifts:
            if sp.target != 0.0:
                sp.target = 0.0
                need_anim = True
        if self.sp_play.target != 1.0:
            self.sp_play.target = 1.0
            need_anim = True
        if self.expanded and not self.pinned and not self.resize_mode and not self.resizing_edge and not self.dragging_vol and not self.dragging_pos:
            self.hover_collapse_at = time.monotonic() + 0.38
            self._start_anim()
        elif need_anim:
            self._start_anim()
        elif not self.anim_running:
            self._render_now()

    def _on_mouse_down(self, px: int, py: int) -> None:
        dx, dy = px / self.dpi_scale, py / self.dpi_scale
        hit = self.ui.hit_test(dx, dy)
        if not hit:
            return

        # Clicking the Pin icon on the collapsed notch toggles lyrics_pinned directly without expanding!
        if not self.expanded and hit.hit_id == "lyrics_pin":
            self.cfg.lyrics_pinned = not self.cfg.lyrics_pinned
            save_config(self.cfg)
            self.hover_expand_at = 0.0
            self._compute_targets()
            self._start_anim()
            return

        if not self.expanded or hit.hit_id == "pill_body":
            self.dragging_pos = True
            self.drag_moved = False
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            self.drag_start_x = pt.x
            self.drag_start_y = pt.y
            self.drag_start_off_x = self.cfg.offset_x
            self.drag_start_off_y = self.cfg.offset_y
            user32.SetCapture(self.hwnd)
            return

        hid, idx = hit.hit_id, hit.index
        if hid == "tab":
            new_tab = max(0, min(4, idx))
            if new_tab != self.tab:
                self.tab_dir = 1 if new_tab > self.tab else -1
                self.tab = new_tab
                self.sp_tab_idx.target = float(new_tab)
                self.sp_tab_enter.reset(0.0)
                self.sp_tab_enter.target = 1.0
                self._start_anim()
            self.apps_edit = False
        elif hid == "pin":
            self.pinned = not self.pinned
        elif hid == "resize_mode":
            self.resize_mode = not self.resize_mode
            self.sp_resize.target = 1.0 if self.resize_mode else 0.0
            if self.resize_mode:
                self.expanded = True
                self.hover_collapse_at = 0.0
            else:
                self.ui.ensure_canvas(self.cfg.expanded_w, self.cfg.expanded_h, shrink_ok=True)
                self._update_window_pos()
            self._compute_targets()
            self._start_anim()
        elif hid == "resize_reset":
            self.cfg.expanded_w = DEFAULT_EXP_W
            self.cfg.expanded_h = DEFAULT_EXP_H
            save_config(self.cfg)
            self.ui.ensure_canvas(self.cfg.expanded_w, self.cfg.expanded_h, shrink_ok=True)
            self._update_window_pos()
            self._compute_targets()
            self._start_anim()
        elif hid in ("resize_left", "resize_right", "resize_top", "resize_bottom", "resize_br"):
            self.resizing_edge = hid[7:]
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            self.resize_start_x = pt.x
            self.resize_start_y = pt.y
            self.resize_start_w = self.cfg.expanded_w
            self.resize_start_h = self.cfg.expanded_h
            self.resize_start_off_x = self.cfg.offset_x
            self.resize_start_off_y = self.cfg.offset_y
            user32.SetCapture(self.hwnd)
            self._apply_cursor()
            self._render_now()
            return
        elif hid == "lyrics_pin":
            # Media-tab own pin: sticks ONLY the collapsed media/lyrics notch (not the whole expanded card!)
            self.cfg.lyrics_pinned = not self.cfg.lyrics_pinned
            save_config(self.cfg)
        elif hid == "lyrics_back":
            self.tel.nudge_lyrics_offset(-1.5)
            self.media = self.tel.poll_media()
        elif hid == "lyrics_fwd":
            self.tel.nudge_lyrics_offset(1.5)
            self.media = self.tel.poll_media()
        elif hid == "lyrics_reset":
            self.tel.reset_lyrics_offset()
            self.media = self.tel.poll_media()
        elif hid == "media_like":
            if self.media.has_media and self.media.title:
                key = f"{self.media.artist}|{self.media.title}".lower()
                title_snap = self.media.title
                artist_snap = self.media.artist
                self._pending_like_key = key
                self._pending_like_title = title_snap
                self.sp_heart.vel = 10.5
                if key not in self._liked_keys:
                    self.heart_ripple = 0.02
                self._start_anim()

                if self.spotify.is_connected():
                    # Optimistic instant UI flip (0ms feedback!) + single PUT/DELETE call in background
                    want_liked = (key not in self._liked_keys)
                    if want_liked:
                        self._liked_keys.add(key)
                    else:
                        self._liked_keys.discard(key)
                    self._render_now()

                    def api_worker():
                        res = self.spotify.set_like_fast(
                            key, want_liked, title_snap, artist_snap, on_save=self._save_spotify_tokens
                        )
                        code = 1 if res == "liked" else (2 if res == "unliked" else 3)
                        user32.PostMessageW(self.hwnd, WM_APP_LIKE_RESULT, code, 0)
                    import threading
                    threading.Thread(target=api_worker, daemon=True).start()
                else:
                    # Try Spotify Desktop UIA first; if not found (Brave Web Player), open 1-time Spotify Connect!
                    def on_done(res: str):
                        code = 1 if res == "liked" else (2 if res == "unliked" else 4)
                        user32.PostMessageW(self.hwnd, WM_APP_LIKE_RESULT, code, 0)
                    self.tel.media_like_spotify_async(self.media.app_name, self.media.title, on_result=on_done)
        elif hid == "settings":
            new_tab = 4 if self.tab == 5 else 5
            self.tab_dir = 1 if new_tab > self.tab else -1
            self.tab = new_tab
            if new_tab <= 4:
                self.sp_tab_idx.target = float(new_tab)
            self.sp_tab_enter.reset(0.0)
            self.sp_tab_enter.target = 1.0
            self._start_anim()
        elif hid == "toggle_light":
            self.cfg.light_mode = not self.cfg.light_mode
            self.sp_light.target = 1.0 if self.cfg.light_mode else 0.0
            save_config(self.cfg)
            self._start_anim()
        elif hid == "light_mode":
            self.cfg.light_mode = (idx == 1)
            self.sp_light.target = 1.0 if self.cfg.light_mode else 0.0
            save_config(self.cfg)
            self._start_anim()
        elif hid == "media_prev":
            self.tel.media_prev()
        elif hid == "media_toggle":
            self.sp_play.vel = -4.2
            self._start_anim()
            self.tel.media_play_pause()
        elif hid == "media_next":
            self.tel.media_next()
        elif hid == "media_mute":
            self.tel.toggle_mute()
        elif hid == "media_vol":
            self.dragging_vol = True
            user32.SetCapture(self.hwnd)
            left, right = self.ui.get_last_vol_bar()
            if right <= left:
                left, right = hit.x, hit.x + hit.w
            frac = max(0.0, min(1.0, (dx - left) / max(10.0, right - left)))
            self.tel.set_volume(frac * 100.0)
        elif hid == "app_tile" and 0 <= idx < len(self.cfg.pinned_apps):
            a = self.cfg.pinned_apps[idx]
            shell32.ShellExecuteW(None, "open", a.path, a.args or None, None, 1)
            if not self.pinned:
                self.expanded = False
                self._start_anim()
        elif hid == "app_remove" and 0 <= idx < len(self.cfg.pinned_apps):
            self.cfg.pinned_apps.pop(idx)
            save_config(self.cfg)
        elif hid == "app_add":
            self._open_add_app_dialog()
        elif hid == "app_edit":
            self.apps_edit = not self.apps_edit
        elif hid == "shelf_item" and 0 <= idx < len(self.cfg.shelf_items):
            shell32.ShellExecuteW(None, "open", self.cfg.shelf_items[idx].full_path, None, None, 1)
        elif hid == "shelf_copy" and 0 <= idx < len(self.cfg.shelf_items):
            if self._copy_image_to_clipboard(self.cfg.shelf_items[idx].full_path):
                self._show_toast("clip", "Image copied", "Ready to paste", -1.0, get_theme(self.cfg.theme_index, self.cfg.light_mode).accent_strong, 1.6)
        elif hid == "shelf_remove" and 0 <= idx < len(self.cfg.shelf_items):
            rem = self.cfg.shelf_items.pop(idx)
            self._cleanup_shelf_image_if_managed(rem.full_path)
            save_config(self.cfg)
        elif hid == "shelf_clear":
            for it in self.cfg.shelf_items:
                self._cleanup_shelf_image_if_managed(it.full_path)
            self.cfg.shelf_items.clear()
            save_config(self.cfg)
        elif hid == "timer_preset":
            mins = (1, 5, 10, 25, 25)[max(0, min(4, idx))]
            self.timer.focus_mode = (idx == 4)
            self.timer.on_break = False
            self.timer.total_sec = mins * 60
            self.timer.remaining_sec = mins * 60
            self.timer.running = True
        elif hid == "timer_start":
            if self.timer.remaining_sec <= 0:
                self.timer.total_sec = self.timer.remaining_sec = 5 * 60
                self.timer.running = True
            else:
                self.timer.running = not self.timer.running
        elif hid == "timer_reset":
            self.timer = TimerState()
        elif hid == "clip_item" and 0 <= idx < len(self.clips):
            self._copy_to_clipboard(self.clips[idx].text)
            self._show_toast("clip", "Copied from history", "Ready to paste", -1.0, 0xFF38BDF8, 1.5)
        elif hid == "clip_pin" and 0 <= idx < len(self.clips):
            self.clips[idx].pinned = not self.clips[idx].pinned
            self._sort_and_save_clips(persist=True)
        elif hid == "clip_delete" and 0 <= idx < len(self.clips):
            was_pinned = self.clips[idx].pinned
            self.clips.pop(idx)
            self._sort_and_save_clips(persist=was_pinned)
        elif hid == "clip_clear":
            self.clips = [c for c in self.clips if c.pinned]
        elif hid == "speed_test":
            self.tel.run_speed_test_async(on_done=lambda: user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0))
            self.sys.net.speed_testing = True
        elif hid == "theme":
            self.cfg.theme_index = idx
            save_config(self.cfg)
        elif hid == "style":
            if 0 <= idx < len(STYLES):
                self.cfg.style = STYLES[idx][0]
                self.cfg.dock_to_top = (self.cfg.style == "notch")
                save_config(self.cfg)
                self._update_window_pos()
                self._poll_foreground_state()
                self._compute_targets()
                self._start_anim()
        elif hid == "orientation":
            new_ori = "vertical" if idx == 1 else "horizontal"
            if new_ori != self.cfg.orientation:
                self.cfg.orientation = new_ori
                self.sp_ori.target = 1.0 if new_ori == "vertical" else 0.0
                self.cfg.position = "left_center" if new_ori == "vertical" else "top_center"
                self.cfg.offset_x = 0
                self.cfg.offset_y = 0
                save_config(self.cfg)
                self._update_window_pos()
                self._compute_targets()
                self._start_anim()
        elif hid == "position":
            pos_list = VERTICAL_POSITIONS if self.cfg.orientation == "vertical" else POSITIONS
            if 0 <= idx < len(pos_list):
                self.cfg.position = pos_list[idx][0]
                self.cfg.offset_x = 0
                self.cfg.offset_y = 0
                save_config(self.cfg)
                self._update_window_pos()
        elif hid == "set_city":
            self._open_set_city_dialog()
        elif hid == "auto_city":
            self.cfg.weather_city = ""
            save_config(self.cfg)
            self.tel.refresh_weather_async("", on_ready=lambda: user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0))
            self._show_toast("clip", "Weather Location", "Auto (IP)", -1.0, get_theme(self.cfg.theme_index, self.cfg.light_mode).accent_strong, 2.0)
        elif hid == "toggle":
            if idx == 0:
                self.cfg.launch_at_startup = not self.cfg.launch_at_startup
                set_startup_enabled(self.cfg.launch_at_startup)
                self.sp_toggles[0].target = 1.0 if self.cfg.launch_at_startup else 0.0
            elif idx == 1:
                self.cfg.show_lyrics = not self.cfg.show_lyrics
                self.sp_toggles[1].target = 1.0 if self.cfg.show_lyrics else 0.0
            elif idx == 2:
                self.cfg.smart_app_offset = not self.cfg.smart_app_offset
                self.sp_toggles[2].target = 1.0 if self.cfg.smart_app_offset else 0.0
                if self.cfg.smart_app_offset:
                    if self.cfg.offset_y != 0:
                        self.cfg.offset_y = 0
                        self._update_window_pos()
                    self._poll_foreground_state()
                else:
                    self.sp_app_y.target = 0.0
                    self._start_anim()
            elif idx == 3:
                self.cfg.hide_in_fullscreen = not self.cfg.hide_in_fullscreen
                self.sp_toggles[3].target = 1.0 if self.cfg.hide_in_fullscreen else 0.0
            elif idx == 4:
                order = ("thin", "hide", "normal")
                cur = self.cfg.vscode_mode if self.cfg.vscode_mode in order else "thin"
                self.cfg.vscode_mode = order[(order.index(cur) + 1) % len(order)]
                self._compute_targets()
                self._start_anim()
            elif idx == 5:
                nxt = not (self.cfg.net_toasts and self.cfg.hud_toasts)
                self.cfg.net_toasts = nxt
                self.cfg.hud_toasts = nxt
                self.sp_toggles[5].target = 1.0 if nxt else 0.0
            save_config(self.cfg)
            self._start_anim()

        self._render_now()

    def _on_mouse_up(self) -> None:
        if self.resizing_edge:
            user32.ReleaseCapture()
            self.resizing_edge = ""
            save_config(self.cfg)
            self.ui.ensure_canvas(self.cfg.expanded_w, self.cfg.expanded_h, shrink_ok=True)
            self._update_window_pos()
            self._apply_cursor()
            self._render_now()
            return
        if self.dragging_pos:
            user32.ReleaseCapture()
            self.dragging_pos = False
            if self.drag_moved:
                save_config(self.cfg)
            elif not self.expanded:
                self.expanded = True
                self.hover_expand_at = 0.0
                self._compute_targets()
                self._start_anim()
            return
        if self.dragging_vol:
            user32.ReleaseCapture()
            self.dragging_vol = False

    def _on_drop_files(self, hdrop: int) -> None:
        count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
        added = 0
        for i in range(count):
            buf = ctypes.create_unicode_buffer(520)
            if shell32.DragQueryFileW(hdrop, i, buf, 520):
                fp = buf.value
                if any(it.full_path.lower() == fp.lower() for it in self.cfg.shelf_items):
                    continue
                if os.path.exists(fp):
                    is_dir = os.path.isdir(fp)
                    sz = 0 if is_dir else os.path.getsize(fp)
                    self.cfg.shelf_items.insert(0, ShelfItem(os.path.basename(fp) or fp, fp, is_dir, sz))
                    self.cfg.shelf_items = self.cfg.shelf_items[:12]
                    added += 1
        shell32.DragFinish(hdrop)
        if added > 0:
            save_config(self.cfg)
            self.tab = 2
            self.expanded = True
            self._compute_targets()
            self._start_anim()

    def _sort_and_save_clips(self, persist: bool = False) -> None:
        pinned = [c for c in self.clips if c.pinned][:5]
        unpinned = [c for c in self.clips if not c.pinned]
        self.clips = (pinned + unpinned)[:10]
        if persist:
            self.cfg.pinned_clips = [c.text for c in pinned]
            save_config(self.cfg)

    def _shelf_images_dir(self) -> str:
        d = os.path.join(get_data_dir(), "shelf_images")
        os.makedirs(d, exist_ok=True)
        return d

    def _cleanup_shelf_image_if_managed(self, fp: str) -> None:
        try:
            managed = os.path.normcase(os.path.abspath(self._shelf_images_dir()))
            target = os.path.normcase(os.path.abspath(fp))
            if target.startswith(managed + os.sep) and os.path.exists(fp):
                os.remove(fp)
            self._shelf_img_hashes = {h: p for h, p in self._shelf_img_hashes.items() if os.path.normcase(os.path.abspath(p)) != target}
        except OSError:
            pass

    def _add_image_path_to_shelf(self, fp: str, label: str = "") -> bool:
        if not fp or not os.path.exists(fp):
            return False
        low = fp.lower()
        existing = [it for it in self.cfg.shelf_items if it.full_path.lower() == low]
        if existing:
            self.cfg.shelf_items.remove(existing[0])
            self.cfg.shelf_items.insert(0, existing[0])
        else:
            sz = os.path.getsize(fp)
            self.cfg.shelf_items.insert(0, ShelfItem(label or os.path.basename(fp) or "Image", fp, False, sz))
            self.cfg.shelf_items = self.cfg.shelf_items[:12]
        save_config(self.cfg)
        return True

    def _copy_image_to_clipboard(self, img_path: str) -> bool:
        hbm = self.ui.load_image_as_hbitmap(img_path)
        if not hbm:
            return False
        if not user32.OpenClipboard(self.hwnd):
            gdi32.DeleteObject(ctypes.c_void_p(hbm))
            return False
        transferred = False
        try:
            self._ignore_next_clip = True
            user32.EmptyClipboard()
            if user32.SetClipboardData(2, hbm):  # CF_BITMAP
                transferred = True
        finally:
            user32.CloseClipboard()
            if not transferred:
                gdi32.DeleteObject(ctypes.c_void_p(hbm))
        return transferred

    def _on_clipboard_update(self) -> None:
        if self._ignore_next_clip:
            self._ignore_next_clip = False
            return

        img_exts = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
        has_hdrop = bool(user32.IsClipboardFormatAvailable(15))  # CF_HDROP
        has_png = bool(self._cf_png and user32.IsClipboardFormatAvailable(self._cf_png))
        has_bmp = bool(user32.IsClipboardFormatAvailable(2))     # CF_BITMAP
        has_txt = bool(user32.IsClipboardFormatAvailable(13))    # CF_UNICODETEXT

        if not (has_hdrop or has_png or has_bmp or has_txt):
            return
        if not user32.OpenClipboard(self.hwnd):
            return

        added_img = False
        clip_changed = False
        try:
            # 1. Copied image files from Explorer (CF_HDROP)
            if has_hdrop:
                hdrop = user32.GetClipboardData(15)
                if hdrop:
                    cnt = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    for i in range(min(cnt, 6)):
                        buf = ctypes.create_unicode_buffer(520)
                        if shell32.DragQueryFileW(hdrop, i, buf, 520):
                            fp = buf.value
                            if os.path.splitext(fp)[1].lower() in img_exts and os.path.exists(fp):
                                added_img = self._add_image_path_to_shelf(fp) or added_img

            # 2. Copied screenshot / image bytes (PNG registered format or CF_BITMAP)
            if not added_img and (has_png or has_bmp):
                img_dir = self._shelf_images_dir()
                tmp_path = os.path.join(img_dir, "_tmp_clip.png")
                saved_tmp = False
                if has_png:
                    hp = user32.GetClipboardData(self._cf_png)
                    if hp:
                        sz = int(kernel32.GlobalSize(hp) or 0)
                        ptr = kernel32.GlobalLock(hp) if sz > 0 else None
                        if ptr and sz > 64:
                            try:
                                raw = ctypes.string_at(ptr, sz)
                                with open(tmp_path, "wb") as f:
                                    f.write(raw)
                                saved_tmp = True
                            finally:
                                kernel32.GlobalUnlock(hp)
                if not saved_tmp and has_bmp:
                    hbm = user32.GetClipboardData(2)
                    if hbm:
                        saved_tmp = self.ui.save_hbitmap_to_png(int(hbm), tmp_path)

                if saved_tmp and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 64:
                    with open(tmp_path, "rb") as f:
                        digest = hashlib.sha256(f.read()).hexdigest()[:16]
                    # Populate hash cache lazily for existing managed images
                    if not self._shelf_img_hashes:
                        for fn in os.listdir(img_dir):
                            if fn.endswith(".png") and not fn.startswith("_tmp"):
                                p_ex = os.path.join(img_dir, fn)
                                try:
                                    with open(p_ex, "rb") as fe:
                                        self._shelf_img_hashes[hashlib.sha256(fe.read()).hexdigest()[:16]] = p_ex
                                except OSError:
                                    pass
                    if digest in self._shelf_img_hashes and os.path.exists(self._shelf_img_hashes[digest]):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
                        added_img = self._add_image_path_to_shelf(self._shelf_img_hashes[digest])
                    else:
                        now = datetime.datetime.now()
                        final_path = os.path.join(img_dir, f"clip_{now.strftime('%Y%m%d_%H%M%S')}_{digest[:4]}.png")
                        os.replace(tmp_path, final_path)
                        self._shelf_img_hashes[digest] = final_path
                        added_img = self._add_image_path_to_shelf(final_path, label=f"Image {now.strftime('%H:%M:%S')}")

            # 3. Text clipboard history (preserve pin state if text is already saved)
            if not added_img and has_txt:
                hdata = user32.GetClipboardData(13)
                if hdata:
                    ptr = kernel32.GlobalLock(hdata)
                    if ptr:
                        try:
                            s = ctypes.wstring_at(ptr)
                        finally:
                            kernel32.GlobalUnlock(hdata)
                        s = " ".join(s.split()).strip()
                        if s:
                            s = s[:180]
                            was_pinned = False
                            for c in list(self.clips):
                                if c.text == s:
                                    was_pinned = c.pinned
                                    self.clips.remove(c)
                                    break
                            self.clips.insert(0, ClipItem(s, pinned=was_pinned))
                            self._sort_and_save_clips(persist=False)
                            clip_changed = True
        finally:
            user32.CloseClipboard()

        if added_img:
            self._show_toast("shelf", "Image saved to Shelf", "Open Shelf to view", -1.0, get_theme(self.cfg.theme_index, self.cfg.light_mode).accent_strong, 2.2)
            if self.expanded and self.tab == 2:
                self._render_now()
        elif clip_changed and self.expanded and self.tab == 4:
            self._render_now()

    def _copy_to_clipboard(self, text: str) -> None:
        if not user32.OpenClipboard(self.hwnd):
            return
        try:
            self._ignore_next_clip = True
            user32.EmptyClipboard()
            raw = (text + "\0").encode("utf-16-le")
            hmem = kernel32.GlobalAlloc(0x0002, len(raw))  # GMEM_MOVEABLE
            if hmem:
                ptr = kernel32.GlobalLock(hmem)
                if ptr:
                    ctypes.memmove(ptr, raw, len(raw))
                    kernel32.GlobalUnlock(hmem)
                    user32.SetClipboardData(13, hmem)
        finally:
            user32.CloseClipboard()

    def _open_add_app_dialog(self) -> None:
        was_pinned = self.pinned
        self.pinned = True
        buf = ctypes.create_unicode_buffer(520)
        ofn = OPENFILENAMEW()
        ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
        ofn.hwndOwner = self.hwnd
        ofn.lpstrFilter = "Applications (*.exe;*.lnk)\0*.exe;*.lnk\0All Files (*.*)\0*.*\0"
        ofn.lpstrFile = ctypes.cast(buf, wt.LPWSTR)
        ofn.nMaxFile = 520
        ofn.lpstrTitle = "Pin App to Shefo Island"
        ofn.Flags = 0x00001000 | 0x00000800  # FILEMUSTEXIST | PATHMUSTEXIST
        if comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
            fp = buf.value
            if fp and len(self.cfg.pinned_apps) < 8:
                name = os.path.splitext(os.path.basename(fp))[0]
                self.cfg.pinned_apps.append(QuickApp(name, fp))
                save_config(self.cfg)
        self.pinned = was_pinned
        self._render_now()

    def _save_spotify_tokens(self) -> None:
        self.cfg.spotify_client_id = self.spotify.client_id
        self.cfg.spotify_access_token = self.spotify.access_token
        self.cfg.spotify_refresh_token = self.spotify.refresh_token
        self.cfg.spotify_expires_at = self.spotify.expires_at
        save_config(self.cfg)

    def _open_connect_spotify_dialog(self) -> None:
        was_pinned = self.pinned
        self.pinned = True
        self._sync_click_out_watcher()
        try:
            import tkinter as tk
            from tkinter import simpledialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            cid = simpledialog.askstring(
                "Connect Spotify to Shefo Island",
                "To save songs to Spotify Liked Songs from Brave/Chrome:\n"
                "1. Create a free app at developer.spotify.com/dashboard\n"
                f"2. Add Redirect URI: {REDIRECT_URI}\n"
                "3. Paste your Spotify Client ID below:",
                initialvalue=self.cfg.spotify_client_id,
                parent=root,
            )
            root.destroy()
            if cid and cid.strip():
                self._show_toast("clip", "Connecting Spotify…", "Approve in browser", -1.0, 0xFF1DB954, 4.0)

                def on_auth(ok: bool):
                    if ok:
                        self._save_spotify_tokens()
                    user32.PostMessageW(self.hwnd, WM_APP_LIKE_RESULT, 5 if ok else 3, 0)

                self.spotify.start_pkce_auth_async(cid.strip(), on_done=on_auth)
        except Exception:
            pass
        finally:
            self.pinned = was_pinned
            self._sync_click_out_watcher()
            self._render_now()

    def _open_set_city_dialog(self) -> None:
        was_pinned = self.pinned
        self.pinned = True
        self._sync_click_out_watcher()
        try:
            import tkinter as tk
            from tkinter import simpledialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            city = simpledialog.askstring(
                "Shefo Island — Weather Location",
                "Enter city name for precise weather (e.g. Cairo, Alexandria, London):\nLeave blank for Auto.",
                initialvalue=self.cfg.weather_city or (self.weather.city if self.weather.valid else ""),
                parent=root,
            )
            root.destroy()
            if city is not None:
                self.cfg.weather_city = city.strip()
                save_config(self.cfg)
                self.tel.refresh_weather_async(
                    self.cfg.weather_city,
                    on_ready=lambda: user32.PostMessageW(self.hwnd, WM_APP_WEATHER, 0, 0),
                )
                lbl = self.cfg.weather_city or "Auto (IP)"
                self._show_toast("clip", "Location Updated", lbl, -1.0, get_theme(self.cfg.theme_index, self.cfg.light_mode).accent_strong, 2.2)
        except Exception:
            pass
        finally:
            self.pinned = was_pinned
            self._sync_click_out_watcher()
            self._render_now()

    def _add_tray_icon(self) -> None:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = 0x0001 | 0x0002 | 0x0004  # NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_APP_TRAY
        nid.hIcon = self.hicon
        nid.szTip = "Shefo Island"
        self._tray_added = bool(shell32.Shell_NotifyIconW(0, ctypes.byref(nid)))  # NIM_ADD

    def _remove_tray_icon(self) -> None:
        if self._tray_added:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            shell32.Shell_NotifyIconW(2, ctypes.byref(nid))  # NIM_DELETE
            self._tray_added = False

    def _on_tray(self, lp: int) -> None:
        if lp == WM_LBUTTONUP:
            self.user_hidden = False
            self.expanded = not self.expanded
            self._compute_targets()
            self._start_anim()
        elif lp == 0x0205:  # WM_RBUTTONUP
            menu = user32.CreatePopupMenu()
            user32.AppendMenuW(menu, 0, IDM_EXPAND, "Collapse Shefo Island" if self.expanded else "Expand Shefo Island")
            user32.AppendMenuW(menu, 0, IDM_VISIBLE, "Show Island" if self.user_hidden else "Hide Island")
            pos_menu = user32.CreatePopupMenu()
            pos_list = VERTICAL_POSITIONS if self.cfg.orientation == "vertical" else POSITIONS
            for i, (pkey, plabel) in enumerate(pos_list):
                user32.AppendMenuW(pos_menu, 0x0008 if self.cfg.position == pkey else 0, IDM_POS_BASE + i, plabel)
            user32.AppendMenuW(menu, 0x0010, pos_menu, "Position")  # MF_POPUP
            user32.AppendMenuW(menu, 0x0800, 0, None)  # MF_SEPARATOR
            user32.AppendMenuW(menu, 0x0008 if self.cfg.launch_at_startup else 0, IDM_STARTUP, "Launch at Startup")
            user32.AppendMenuW(menu, 0x0800, 0, None)
            user32.AppendMenuW(menu, 0, IDM_EXIT, "Exit Shefo Island")
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)
            user32.TrackPopupMenu(menu, 0x0002, pt.x, pt.y, 0, self.hwnd, None)
            user32.DestroyMenu(menu)

    def _on_command(self, cmd: int) -> None:
        if cmd == IDM_EXPAND:
            self.user_hidden = False
            self.expanded = not self.expanded
            self._compute_targets()
            self._start_anim()
        elif cmd == IDM_VISIBLE:
            self.user_hidden = not self.user_hidden
            self._render_now()
        elif cmd == IDM_CENTER:
            self.cfg.offset_x = 0
            save_config(self.cfg)
            self._update_window_pos()
            self._render_now()
        elif IDM_POS_BASE <= cmd < IDM_POS_BASE + len(POSITIONS):
            pos_list = VERTICAL_POSITIONS if self.cfg.orientation == "vertical" else POSITIONS
            self.cfg.position = pos_list[cmd - IDM_POS_BASE][0]
            self.cfg.offset_x = 0
            self.cfg.offset_y = 0
            save_config(self.cfg)
            self._update_window_pos()
            self._render_now()
        elif cmd == IDM_STARTUP:
            self.cfg.launch_at_startup = not self.cfg.launch_at_startup
            set_startup_enabled(self.cfg.launch_at_startup)
            save_config(self.cfg)
        elif cmd == IDM_EXIT:
            user32.PostQuitMessage(0)

    def _wnd_proc(self, hwnd: int, msg: int, wp: int, lp: int) -> int:
        try:
            if msg == WM_TIMER:
                if wp == TIMER_POLL_1S:
                    self._tick_1s()
                elif wp == TIMER_FAST_250:
                    self._tick_fast_250()
                elif wp == TIMER_ANIM:
                    self._tick_anim()
                elif wp == TIMER_CLICK_OUT:
                    self._tick_click_out()
                return 0
            elif msg == WM_MOUSEMOVE:
                self._on_mouse_move(_signed_loword(lp), _signed_hiword(lp))
                return 0
            elif msg == WM_MOUSELEAVE:
                self._on_mouse_leave()
                return 0
            elif msg == WM_LBUTTONDOWN:
                self._on_mouse_down(_signed_loword(lp), _signed_hiword(lp))
                return 0
            elif msg == WM_LBUTTONUP:
                self._on_mouse_up()
                return 0
            elif msg == 0x0020:  # WM_SETCURSOR
                if (lp & 0xFFFF) == 1:  # HTCLIENT
                    self._apply_cursor()
                    return 1
            elif msg == WM_MOUSEWHEEL:
                delta = _signed_hiword(wp)
                if delta == 0:
                    return 0
                pt = wt.POINT(_signed_loword(lp), _signed_hiword(lp))
                user32.ScreenToClient(self.hwnd, ctypes.byref(pt))
                hit = self.ui.hit_test(pt.x / self.dpi_scale, pt.y / self.dpi_scale)
                hid = hit.hit_id if hit else self.hover_id
                if self.expanded and self.tab == 0 and hid in ("media_vol", "media_mute", "media_vol_pct"):
                    vol, muted = self.tel.get_volume()
                    step = 4.0 if delta > 0 else -4.0
                    if muted and delta > 0:
                        self.tel.toggle_mute()
                        muted = False
                    new_vol = max(0.0, min(100.0, round(vol + step)))
                    self.tel.set_volume(new_vol)
                    self._prev_vol, self._prev_muted = new_vol, muted
                    self._render_now()
                elif (self.expanded and self.tab == 0 and
                        hid in ("lyrics_box", "lyrics_back", "lyrics_fwd", "lyrics_reset") and
                        self.media.has_media and self.media.lyrics.found):
                    self.tel.nudge_lyrics_offset(1.5 if delta > 0 else -1.5)
                    self.media = self.tel.poll_media()
                    self._render_now()
                return 0
            elif msg == WM_DROPFILES:
                self._on_drop_files(wp)
                return 0
            elif msg == WM_CLIPBOARDUPDATE:
                self._on_clipboard_update()
                return 0
            elif msg == WM_HOTKEY and wp == HOTKEY_TOGGLE:
                self.user_hidden = False
                self.expanded = not self.expanded
                self._compute_targets()
                self._start_anim()
                return 0
            elif msg == WM_APP_TRAY:
                self._on_tray(lp)
                return 0
            elif msg == WM_APP_WEATHER:
                self.weather = self.tel.get_weather()
                if not self.anim_running:
                    self._render_now()
                return 0
            elif msg == WM_APP_WAKE:
                self.user_hidden = False
                self.fs_hidden = False
                self.expanded = True
                self._update_window_pos()
                self._compute_targets()
                self._start_anim()
                return 0
            elif msg == WM_APP_LIKE_RESULT:
                key = getattr(self, "_pending_like_key", "")
                title = getattr(self, "_pending_like_title", "")
                if wp == 1:
                    if key:
                        self._liked_keys.add(key)
                    self._show_toast("clip", "Saved to Liked Songs", title, -1.0, 0xFF1DB954, 2.0)
                elif wp == 2:
                    if key:
                        self._liked_keys.discard(key)
                    self._show_toast("clip", "Removed from Liked", title, -1.0, 0xFFA1A1AA, 1.8)
                elif wp == 4:
                    # Not connected to Spotify Web API yet & Spotify Desktop not found -> prompt 1-time Connect!
                    self._open_connect_spotify_dialog()
                elif wp == 5:
                    self._show_toast("clip", "Spotify Connected!", "Click heart to like", -1.0, 0xFF1DB954, 2.5)
                else:
                    self._show_toast("clip", "Spotify Like failed", "Reconnect in tray", -1.0, 0xFFF59E0B, 2.2)
                self._render_now()
                return 0
            elif msg == WM_COMMAND:
                self._on_command(wp & 0xFFFF)
                return 0
            elif msg in (WM_DISPLAYCHANGE, WM_DPICHANGED):
                if msg == WM_DPICHANGED:
                    self.dpi_scale = max(1.0, ((wp >> 16) & 0xFFFF) / 96.0)
                    self.ui.resize_for_dpi(self.dpi_scale)
                self._update_window_pos()
                self._render_now()
                return 0
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)
