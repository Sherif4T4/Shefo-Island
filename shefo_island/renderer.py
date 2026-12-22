from __future__ import annotations
import ctypes
import ctypes.wintypes as wt
import datetime
import math
import os
import shutil
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .config import AppConfig, ClipItem, POSITIONS, STYLES, THEMES, VERTICAL_POSITIONS, get_theme
from .telemetry import MediaState, SystemTelemetry, WeatherData, format_bytes, format_speed


# ---------- Native GDI+ & GDI32 bindings (100% signed Windows OS DLLs) ----------
gdiplus = ctypes.WinDLL("gdiplus")
gdi32 = ctypes.WinDLL("gdi32")
user32 = ctypes.WinDLL("user32")
shell32 = ctypes.WinDLL("shell32")


class SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", wt.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wt.DWORD),
        ("szDisplayName", ctypes.c_wchar * 260),
        ("szTypeName", ctypes.c_wchar * 80),
    ]


class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", ctypes.c_uint32),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", wt.BOOL),
        ("SuppressExternalCodecs", wt.BOOL),
    ]


class RectF(ctypes.Structure):
    _fields_ = [("X", ctypes.c_float), ("Y", ctypes.c_float), ("Width", ctypes.c_float), ("Height", ctypes.c_float)]


class PointF(ctypes.Structure):
    _fields_ = [("X", ctypes.c_float), ("Y", ctypes.c_float)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


# Explicit 64-bit safe prototypes
gdiplus.GdiplusStartup.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(GdiplusStartupInput), ctypes.c_void_p]
gdiplus.GdiplusShutdown.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateFromHDC.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteGraphics.argtypes = [ctypes.c_void_p]
gdiplus.GdipGraphicsClear.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
gdiplus.GdipSetSmoothingMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetTextRenderingHint.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetPixelOffsetMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
class ColorMatrix(ctypes.Structure):
    _fields_ = [("m", (ctypes.c_float * 5) * 5)]


gdiplus.GdipScaleWorldTransform.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_int]
gdiplus.GdipTranslateWorldTransform.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_int]
gdiplus.GdipSetTextContrast.argtypes = [ctypes.c_void_p, ctypes.c_uint]
gdiplus.GdipSetClipPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipResetClip.argtypes = [ctypes.c_void_p]

gdiplus.GdipCreateSolidFill.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipSetSolidFillColor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
gdiplus.GdipDeleteBrush.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateLineBrush.argtypes = [ctypes.POINTER(PointF), ctypes.POINTER(PointF), ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreatePen1.argtypes = [ctypes.c_uint32, ctypes.c_float, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreatePen2.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipSetPenStartCap.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetPenEndCap.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetPenLineJoin.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetPenDashStyle.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipDeletePen.argtypes = [ctypes.c_void_p]

gdiplus.GdipCreatePath.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeletePath.argtypes = [ctypes.c_void_p]
gdiplus.GdipAddPathArc.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipAddPathLine.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipClosePathFigure.argtypes = [ctypes.c_void_p]
gdiplus.GdipFillPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
gdiplus.GdipDrawPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]

gdiplus.GdipFillEllipse.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipDrawEllipse.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipDrawArc.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipDrawLine.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipFillRectangle.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]

gdiplus.GdipCreateFontFamilyFromName.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteFontFamily.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateFont.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteFont.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateStringFormat.argtypes = [ctypes.c_int, ctypes.c_uint16, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipStringFormatGetGenericTypographic.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCloneStringFormat.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteStringFormat.argtypes = [ctypes.c_void_p]
gdiplus.GdipSetStringFormatAlign.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetStringFormatLineAlign.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetStringFormatTrimming.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetStringFormatFlags.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipDrawString.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(RectF), ctypes.c_void_p, ctypes.c_void_p]
gdiplus.GdipMeasureString.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(RectF), ctypes.c_void_p, ctypes.POINTER(RectF), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
gdiplus.GdipSetClipRect.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int]
gdiplus.GdipCreateBitmapFromHICON.argtypes = [wt.HICON, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreateBitmapFromHBITMAP.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreateBitmapFromScan0.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreateHBITMAPFromBitmap.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32]
gdiplus.GdipLoadImageFromFile.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDisposeImage.argtypes = [ctypes.c_void_p]
gdiplus.GdipGetImageWidth.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
gdiplus.GdipGetImageHeight.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
gdiplus.GdipCreateImageAttributes.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDisposeImageAttributes.argtypes = [ctypes.c_void_p]
gdiplus.GdipSetImageAttributesColorMatrix.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.BOOL, ctypes.POINTER(ColorMatrix), ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipDrawImageRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipDrawImageRectRect.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
    ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
    ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
]
gdiplus.GdipSetInterpolationMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSaveGraphics.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
gdiplus.GdipRestoreGraphics.argtypes = [ctypes.c_void_p, ctypes.c_uint32]


class _GdipGUID(ctypes.Structure):
    _fields_ = [("D1", ctypes.c_uint32), ("D2", ctypes.c_uint16), ("D3", ctypes.c_uint16), ("D4", ctypes.c_ubyte * 8)]


_PNG_CLSID = _GdipGUID(0x557CF406, 0x1A04, 0x11D3, (ctypes.c_ubyte * 8)(0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E))
gdiplus.GdipSaveImageToFile.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.POINTER(_GdipGUID), ctypes.c_void_p]
_IMG_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".ico")

shell32.SHGetFileInfoW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.POINTER(SHFILEINFOW), wt.UINT, wt.UINT]
shell32.SHGetFileInfoW.restype = ctypes.c_size_t
shell32.ExtractIconExW.argtypes = [wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.HICON), ctypes.POINTER(wt.HICON), wt.UINT]
shell32.ExtractIconExW.restype = wt.UINT
user32.PrivateExtractIconsW.argtypes = [
    wt.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(wt.HICON), ctypes.POINTER(wt.UINT), wt.UINT, wt.UINT
]
user32.PrivateExtractIconsW.restype = wt.UINT
user32.DrawIconEx.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wt.HICON,
    ctypes.c_int, ctypes.c_int, wt.UINT, ctypes.c_void_p, wt.UINT
]
user32.DrawIconEx.restype = wt.BOOL
user32.DestroyIcon.argtypes = [wt.HICON]

gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wt.UINT, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, wt.DWORD]
gdi32.CreateDIBSection.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
user32.GetDC.argtypes = [ctypes.c_void_p]
user32.GetDC.restype = ctypes.c_void_p
user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.UpdateLayeredWindow.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
    ctypes.c_void_p, ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(BLENDFUNCTION), wt.DWORD
]
user32.UpdateLayeredWindow.restype = wt.BOOL


# ---------- Spring Physics ----------
class SpringVal:
    def __init__(self, initial: float = 0.0) -> None:
        self.cur = initial
        self.vel = 0.0
        self.target = initial

    def reset(self, v: float) -> None:
        self.cur = self.target = v
        self.vel = 0.0

    def step(self, dt: float, stiffness: float = 220.0, damping: float = 28.0) -> bool:
        # Sub-step integration for silky-smooth, unconditionally stable frame-rate independent motion
        sub = 2
        sdt = dt / sub
        for _ in range(sub):
            force = (self.target - self.cur) * stiffness - self.vel * damping
            self.vel += force * sdt
            self.cur += self.vel * sdt
        if abs(self.target - self.cur) < 0.08 and abs(self.vel) < 0.18:
            self.cur = self.target
            self.vel = 0.0
            return False
        return True


def _fmt_mmss(sec: float) -> str:
    s = max(0, int(sec))
    return f"{s // 60}:{s % 60:02d}"


# ---------- Render State & Hit Testing ----------
@dataclass
class HitRegion:
    x: float
    y: float
    w: float
    h: float
    hit_id: str
    index: int = 0


@dataclass
class ToastState:
    kind: str = ""          # volume | wifi_on | wifi_off | battery | lock | timer_done | clip | shelf
    title: str = ""
    value_text: str = ""
    progress: float = -1.0  # 0..1 when progress bar shown
    accent: int = 0xFF38BDF8


@dataclass
class TimerState:
    total_sec: int = 0
    remaining_sec: int = 0
    running: bool = False
    focus_mode: bool = False
    on_break: bool = False


@dataclass
class RenderState:
    mode: str = "idle"      # idle | compact | toast | peek | expanded
    tab: int = 0            # 0=Media 1=Apps 2=Shelf 3=Timer 4=System 5=Settings
    pinned: bool = False
    lyrics_pinned: bool = False
    media_liked: bool = False
    apps_edit: bool = False
    idle_slide: int = 0     # 0=clock/wx, 1=wifi activity, 2=cpu/ram
    anim_time: float = 0.0

    pill_w: float = 266.0
    pill_h: float = 34.0
    pill_r: float = 17.0
    pill_top: float = 6.0
    dock_to_top: bool = False
    position: str = "top_center"
    style: str = "pill"             # "pill" | "notch"
    orientation: str = "horizontal" # "horizontal" | "vertical"
    morph_t: float = 0.0            # 0.0 = collapsed, 1.0 = expanded (smooth fade/morph)

    hover_id: str = ""
    hover_index: int = -1
    resize_mode: bool = False
    resizing_edge: str = ""

    # Smooth micro-animation channels (negative sentinel => snap to state)
    tab_anim_pos: float = -1.0
    tab_enter: float = 1.0
    tab_dir: int = 0
    slide_enter: float = 1.0
    resize_anim: float = -1.0
    heart_scale: float = 1.0
    heart_ripple: float = 0.0
    play_scale: float = 1.0
    light_anim: float = -1.0
    ori_anim: float = -1.0
    toggle_anims: Tuple[float, ...] = ()
    app_lifts: Tuple[float, ...] = ()

    cfg: Optional[AppConfig] = None
    sys: Optional[SystemTelemetry] = None
    media: Optional[MediaState] = None
    weather: Optional[WeatherData] = None
    toast: Optional[ToastState] = None
    timer: Optional[TimerState] = None
    clips: List[ClipItem] = field(default_factory=list)
    volume_pct: float = 50.0
    muted: bool = False


def _with_alpha(argb: int, alpha_mul: float) -> int:
    a = int(((argb >> 24) & 0xFF) * max(0.0, min(1.0, alpha_mul)))
    return (a << 24) | (argb & 0x00FFFFFF)


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    inv = 1.0 - t
    return 1.0 - inv * inv * inv


def _lerp_argb(c1: int, c2: int, t: float) -> int:
    t = max(0.0, min(1.0, t))
    a1, r1, g1, b1 = (c1 >> 24) & 0xFF, (c1 >> 16) & 0xFF, (c1 >> 8) & 0xFF, c1 & 0xFF
    a2, r2, g2, b2 = (c2 >> 24) & 0xFF, (c2 >> 16) & 0xFF, (c2 >> 8) & 0xFF, c2 & 0xFF
    a = round(a1 + (a2 - a1) * t)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return (a << 24) | (r << 16) | (g << 8) | b


class UiRenderer:
    CANVAS_W = 696.0
    CANVAS_H = 338.0

    def __init__(self) -> None:
        self._token = ctypes.c_void_p()
        self._mem_dc = ctypes.c_void_p()
        self._dib = ctypes.c_void_p()
        self._old_bmp = ctypes.c_void_p()
        self._surf_w = 0
        self._surf_h = 0
        self._dpi_scale = 1.0
        self.canvas_w = self.CANVAS_W
        self.canvas_h = self.CANVAS_H

        self._families: Dict[str, ctypes.c_void_p] = {}
        self._fonts: Dict[str, ctypes.c_void_p] = {}
        self._fmts: Dict[str, ctypes.c_void_p] = {}
        self._solid_brush = ctypes.c_void_p()
        self._img_attr = ctypes.c_void_p()
        self._alpha_mul: float = 1.0

        self._hits: List[HitRegion] = []
        self._last_pill = (0.0, 0.0, 0.0, 0.0)
        self._last_vol_bar: Tuple[float, float] = (0.0, 0.0)
        self._icon_cache: Dict[str, Optional[ctypes.c_void_p]] = {}
        self._icon_bufs: Dict[str, object] = {}
        self._thumb_cache: Dict[str, Optional[ctypes.c_void_p]] = {}
        self._marquee: Dict[str, Tuple[str, float]] = {}
        self._lyric_enter: Dict[str, Tuple[str, float]] = {}
        self._eq_levels: List[float] = [0.25] * 6
        self._art_img = ctypes.c_void_p()
        self._art_ver = -1

    def init(self, dpi_scale: float) -> bool:
        self._dpi_scale = max(1.0, dpi_scale)
        si = GdiplusStartupInput(1, None, False, False)
        if gdiplus.GdiplusStartup(ctypes.byref(self._token), ctypes.byref(si), None) != 0:
            return False

        def load_fam(candidates: Tuple[str, ...]) -> Tuple[ctypes.c_void_p, str]:
            for cname in candidates:
                fam = ctypes.c_void_p()
                if gdiplus.GdipCreateFontFamilyFromName(cname, None, ctypes.byref(fam)) == 0 and fam.value:
                    return fam, cname
            return ctypes.c_void_p(), ""

        fam_disp, _ = load_fam(("Segoe UI Variable Display", "Segoe UI Variable Text", "Segoe UI"))
        fam_semi, semi_name = load_fam(("Segoe UI Semibold", "Segoe UI Variable Text", "Segoe UI"))
        fam_text, _ = load_fam(("Segoe UI Variable Text", "Segoe UI"))
        fam_small, _ = load_fam(("Segoe UI Variable Small", "Segoe UI Variable Text", "Segoe UI"))
        self._families = {"display": fam_disp, "semibold": fam_semi, "text": fam_text, "small": fam_small}
        semi_style = 0 if semi_name == "Segoe UI Semibold" else 1

        # Optical & weight-matched typography scale (UnitPixel = 2)
        font_specs = {
            "big_title": ("display",  19.5, 1),
            "ring_time": ("display",  30.0, 1),
            "huge":      ("display",  24.5, 1),
            "title":     ("display",  15.0, 1),
            "lyric":     ("display",  14.0, 1),
            "lyric_sm":  ("semibold", 12.0, semi_style),
            "bold":      ("semibold", 12.4, semi_style),
            "sub":       ("text",     11.6, 0),
            "small":     ("text",     11.0, 0),
            "small_sm":  ("small",     9.8, 0),
            "smallb":    ("semibold", 11.0, semi_style),
            "tiny":      ("semibold",  9.8, semi_style),
        }
        for k, (fkey, sz, style) in font_specs.items():
            f = ctypes.c_void_p()
            fam_ptr = self._families[fkey]
            gdiplus.GdipCreateFont(fam_ptr, ctypes.c_float(sz), style, 2, ctypes.byref(f))
            self._fonts[k] = f

        # Typographic StringFormat clones (crisp kerning, no extra GDI+ side-bearings!)
        gen_typo = ctypes.c_void_p()
        gdiplus.GdipStringFormatGetGenericTypographic(ctypes.byref(gen_typo))
        for name, align in (("left", 0), ("center", 1), ("right", 2)):
            sf = ctypes.c_void_p()
            if gen_typo.value:
                gdiplus.GdipCloneStringFormat(gen_typo, ctypes.byref(sf))
            else:
                gdiplus.GdipCreateStringFormat(0, 0, ctypes.byref(sf))
            gdiplus.GdipSetStringFormatAlign(sf, align)
            gdiplus.GdipSetStringFormatLineAlign(sf, 1)  # vertical center
            gdiplus.GdipSetStringFormatFlags(sf, 0x00001000)  # StringFormatFlagsNoWrap
            gdiplus.GdipSetStringFormatTrimming(sf, 3)  # StringTrimmingEllipsisCharacter
            self._fmts[name] = sf

        sf_raw = ctypes.c_void_p()
        if gen_typo.value:
            gdiplus.GdipCloneStringFormat(gen_typo, ctypes.byref(sf_raw))
        else:
            gdiplus.GdipCreateStringFormat(0, 0, ctypes.byref(sf_raw))
        gdiplus.GdipSetStringFormatAlign(sf_raw, 0)
        gdiplus.GdipSetStringFormatLineAlign(sf_raw, 1)
        gdiplus.GdipSetStringFormatFlags(sf_raw, 0x00001000)  # StringFormatFlagsNoWrap
        gdiplus.GdipSetStringFormatTrimming(sf_raw, 0)  # StringTrimmingNone
        self._fmts["left_raw"] = sf_raw

        gdiplus.GdipCreateSolidFill(0xFFFFFFFF, ctypes.byref(self._solid_brush))
        gdiplus.GdipCreateImageAttributes(ctypes.byref(self._img_attr))
        return self._create_surface(int(math.ceil(self.canvas_w * self._dpi_scale)),
                                    int(math.ceil(self.canvas_h * self._dpi_scale)))

    def ensure_canvas(self, exp_w: float, exp_h: float, shrink_ok: bool = False) -> bool:
        req_w = max(self.CANVAS_W, math.ceil(exp_w) + 56.0)
        req_h = max(self.CANVAS_H, math.ceil(exp_h) + 56.0)
        grow = (req_w > self.canvas_w or req_h > self.canvas_h)
        shrink = shrink_ok and (self.canvas_w - req_w > 72.0 or self.canvas_h - req_h > 72.0)
        if not grow and not shrink:
            return False
        if grow:
            new_w = max(self.canvas_w, math.ceil(req_w / 64.0) * 64.0)
            new_h = max(self.canvas_h, math.ceil(req_h / 64.0) * 64.0)
        else:
            new_w, new_h = req_w, req_h
        self.canvas_w = float(new_w)
        self.canvas_h = float(new_h)
        if self._token.value:
            self._create_surface(int(math.ceil(self.canvas_w * self._dpi_scale)),
                                 int(math.ceil(self.canvas_h * self._dpi_scale)))
        return True

    def shutdown(self) -> None:
        self._release_surface()
        for bmp in self._icon_cache.values():
            if bmp and bmp.value:
                gdiplus.GdipDisposeImage(bmp)
        self._icon_cache.clear()
        self._icon_bufs.clear()
        for tb in self._thumb_cache.values():
            if tb and tb.value:
                gdiplus.GdipDisposeImage(tb)
        self._thumb_cache.clear()
        if self._art_img.value:
            gdiplus.GdipDisposeImage(self._art_img)
            self._art_img = ctypes.c_void_p()
            self._art_ver = -1
        if self._img_attr.value:
            gdiplus.GdipDisposeImageAttributes(self._img_attr)
            self._img_attr = ctypes.c_void_p()
        if self._solid_brush.value:
            gdiplus.GdipDeleteBrush(self._solid_brush)
            self._solid_brush = ctypes.c_void_p()
        for f in self._fonts.values():
            if f.value:
                gdiplus.GdipDeleteFont(f)
        self._fonts.clear()
        for sf in self._fmts.values():
            if sf.value:
                gdiplus.GdipDeleteStringFormat(sf)
        self._fmts.clear()
        for fam in self._families.values():
            if fam.value:
                gdiplus.GdipDeleteFontFamily(fam)
        self._families.clear()
        if self._token.value:
            gdiplus.GdiplusShutdown(self._token)
            self._token = ctypes.c_void_p()

    def resize_for_dpi(self, dpi_scale: float) -> None:
        if abs(dpi_scale - self._dpi_scale) < 0.01:
            return
        self._dpi_scale = max(1.0, dpi_scale)
        self._create_surface(int(math.ceil(self.canvas_w * self._dpi_scale)),
                             int(math.ceil(self.canvas_h * self._dpi_scale)))

    def _create_surface(self, px_w: int, px_h: int) -> bool:
        self._release_surface()
        sdc = user32.GetDC(None)
        self._mem_dc = ctypes.c_void_p(gdi32.CreateCompatibleDC(sdc))
        user32.ReleaseDC(None, sdc)
        if not self._mem_dc.value:
            return False

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = px_w
        bmi.bmiHeader.biHeight = -px_h  # top-down 32bpp
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        bits = ctypes.c_void_p()
        self._dib = ctypes.c_void_p(gdi32.CreateDIBSection(self._mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0))
        if not self._dib.value:
            self._release_surface()
            return False
        self._old_bmp = ctypes.c_void_p(gdi32.SelectObject(self._mem_dc, self._dib))
        self._surf_w = px_w
        self._surf_h = px_h
        return True

    def _release_surface(self) -> None:
        if self._mem_dc.value and self._old_bmp.value:
            gdi32.SelectObject(self._mem_dc, self._old_bmp)
        if self._dib.value:
            gdi32.DeleteObject(self._dib)
            self._dib = ctypes.c_void_p()
        if self._mem_dc.value:
            gdi32.DeleteDC(self._mem_dc)
            self._mem_dc = ctypes.c_void_p()
        self._old_bmp = ctypes.c_void_p()
        self._surf_w = self._surf_h = 0

    def get_last_pill(self) -> Tuple[float, float, float, float]:
        return self._last_pill

    def get_last_vol_bar(self) -> Tuple[float, float]:
        return self._last_vol_bar

    def hit_test(self, dx: float, dy: float) -> Optional[HitRegion]:
        for h in self._hits:
            if h.x <= dx <= h.x + h.w and h.y <= dy <= h.y + h.h:
                return h
        return None

    def _add_hit(self, x: float, y: float, w: float, h: float, hit_id: str, idx: int = 0) -> None:
        self._hits.append(HitRegion(x, y, w, h, hit_id, idx))

    # ---------- Drawing Primitives ----------
    def _col(self, argb: int) -> int:
        return argb if self._alpha_mul >= 0.999 else _with_alpha(argb, self._alpha_mul)

    def _brush(self, argb: int) -> ctypes.c_void_p:
        gdiplus.GdipSetSolidFillColor(self._solid_brush, self._col(argb))
        return self._solid_brush

    def _draw_image_rect(self, g, img, x: float, y: float, w: float, h: float) -> None:
        if not img or not img.value:
            return
        if self._alpha_mul >= 0.995 or not self._img_attr.value:
            gdiplus.GdipDrawImageRect(g, img, x, y, w, h)
            return
        iw = ctypes.c_uint(0)
        ih = ctypes.c_uint(0)
        gdiplus.GdipGetImageWidth(img, ctypes.byref(iw))
        gdiplus.GdipGetImageHeight(img, ctypes.byref(ih))
        if iw.value == 0 or ih.value == 0:
            return
        cm = ColorMatrix()
        cm.m[0][0] = cm.m[1][1] = cm.m[2][2] = cm.m[4][4] = 1.0
        cm.m[3][3] = max(0.0, min(1.0, self._alpha_mul))
        gdiplus.GdipSetImageAttributesColorMatrix(self._img_attr, 0, True, ctypes.byref(cm), None, 0)
        gdiplus.GdipDrawImageRectRect(
            g, img, x, y, w, h, 0.0, 0.0, float(iw.value), float(ih.value),
            2, self._img_attr, None, None,
        )

    def _make_rrect_path(self, x: float, y: float, w: float, h: float, r: float, flat_edge: str = "none") -> ctypes.c_void_p:
        r = max(0.5, min(r, w * 0.5, h * 0.5))
        d = r * 2.0
        p = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p))
        if flat_edge == "top":
            gdiplus.GdipAddPathLine(p, x, y, x + w, y)
            gdiplus.GdipAddPathLine(p, x + w, y, x + w, y + h - r)
            gdiplus.GdipAddPathArc(p, x + w - d, y + h - d, d, d, 0.0, 90.0)
            gdiplus.GdipAddPathArc(p, x, y + h - d, d, d, 90.0, 90.0)
            gdiplus.GdipAddPathLine(p, x, y + h - r, x, y)
        elif flat_edge == "bottom":
            gdiplus.GdipAddPathArc(p, x, y, d, d, 180.0, 90.0)
            gdiplus.GdipAddPathArc(p, x + w - d, y, d, d, 270.0, 90.0)
            gdiplus.GdipAddPathLine(p, x + w, y + r, x + w, y + h)
            gdiplus.GdipAddPathLine(p, x + w, y + h, x, y + h)
            gdiplus.GdipAddPathLine(p, x, y + h, x, y + r)
        elif flat_edge == "left":
            gdiplus.GdipAddPathLine(p, x, y, x + w - r, y)
            gdiplus.GdipAddPathArc(p, x + w - d, y, d, d, 270.0, 90.0)
            gdiplus.GdipAddPathArc(p, x + w - d, y + h - d, d, d, 0.0, 90.0)
            gdiplus.GdipAddPathLine(p, x + w - r, y + h, x, y + h)
            gdiplus.GdipAddPathLine(p, x, y + h, x, y)
        elif flat_edge == "right":
            gdiplus.GdipAddPathArc(p, x, y, d, d, 180.0, 90.0)
            gdiplus.GdipAddPathLine(p, x + r, y, x + w, y)
            gdiplus.GdipAddPathLine(p, x + w, y, x + w, y + h)
            gdiplus.GdipAddPathLine(p, x + w, y + h, x + r, y + h)
            gdiplus.GdipAddPathArc(p, x, y + h - d, d, d, 90.0, 90.0)
        else:
            gdiplus.GdipAddPathArc(p, x, y, d, d, 180.0, 90.0)
            gdiplus.GdipAddPathArc(p, x + w - d, y, d, d, 270.0, 90.0)
            gdiplus.GdipAddPathArc(p, x + w - d, y + h - d, d, d, 0.0, 90.0)
            gdiplus.GdipAddPathArc(p, x, y + h - d, d, d, 90.0, 90.0)
        gdiplus.GdipClosePathFigure(p)
        return p

    def _fill_rrect(self, g, x: float, y: float, w: float, h: float, r: float, argb: int, flat_edge: str = "none") -> None:
        if w <= 0.5 or h <= 0.5:
            return
        p = self._make_rrect_path(x, y, w, h, r, flat_edge)
        gdiplus.GdipFillPath(g, self._brush(argb), p)
        gdiplus.GdipDeletePath(p)

    def _stroke_rrect(self, g, x: float, y: float, w: float, h: float, r: float, argb: int, width: float = 1.0, flat_edge: str = "none") -> None:
        p = self._make_rrect_path(x, y, w, h, r, flat_edge)
        pen = ctypes.c_void_p()
        gdiplus.GdipCreatePen1(self._col(argb), ctypes.c_float(width), 2, ctypes.byref(pen))
        gdiplus.GdipDrawPath(g, pen, p)
        gdiplus.GdipDeletePen(pen)
        gdiplus.GdipDeletePath(p)

    def _fill_circle(self, g, cx: float, cy: float, r: float, argb: int) -> None:
        gdiplus.GdipFillEllipse(g, self._brush(argb), cx - r, cy - r, r * 2.0, r * 2.0)

    def _stroke_circle(self, g, cx: float, cy: float, r: float, argb: int, width: float = 1.5) -> None:
        pen = ctypes.c_void_p()
        gdiplus.GdipCreatePen1(self._col(argb), ctypes.c_float(width), 2, ctypes.byref(pen))
        gdiplus.GdipDrawEllipse(g, pen, cx - r, cy - r, r * 2.0, r * 2.0)
        gdiplus.GdipDeletePen(pen)

    def _line(self, g, x1: float, y1: float, x2: float, y2: float, argb: int, width: float = 1.5) -> None:
        pen = ctypes.c_void_p()
        gdiplus.GdipCreatePen1(self._col(argb), ctypes.c_float(width), 2, ctypes.byref(pen))
        gdiplus.GdipSetPenStartCap(pen, 2)  # Round
        gdiplus.GdipSetPenEndCap(pen, 2)
        gdiplus.GdipDrawLine(g, pen, x1, y1, x2, y2)
        gdiplus.GdipDeletePen(pen)

    def _text(self, g, text: str, x: float, y: float, w: float, h: float, font_key: str, argb: int, align: str = "left") -> None:
        if not text or w <= 1.0:
            return
        rf = RectF(x, y, w, h)
        gdiplus.GdipDrawString(g, text, -1, self._fonts[font_key], ctypes.byref(rf), self._fmts[align], self._brush(argb))

    def _measure_text_w(self, g, text: str, font_key: str) -> float:
        if not text:
            return 0.0
        layout = RectF(0.0, 0.0, 4096.0, 128.0)
        bound = RectF()
        chars_fit = ctypes.c_int(0)
        lines_fit = ctypes.c_int(0)
        gdiplus.GdipMeasureString(
            g, text, -1, self._fonts[font_key], ctypes.byref(layout),
            self._fmts["left_raw"], ctypes.byref(bound), ctypes.byref(chars_fit), ctypes.byref(lines_fit),
        )
        return float(bound.Width) + 4.0

    def _draw_lyric_text(self, g, slot: str, text: str, x: float, y: float, w: float, h: float,
                         color: int, anim_time: float, is_playing: bool,
                         primary_font: str = "lyric", fallback_font: str = "lyric_sm",
                         allow_marquee: bool = True) -> None:
        if not text or w <= 4.0:
            return
        # Smooth float-up + fade-in whenever the lyric line advances (first appearance renders crisp at 100%)
        prev_e, start_e = self._lyric_enter.get(slot, ("", -10.0))
        if prev_e != text:
            start_e = anim_time if prev_e else -10.0
            self._lyric_enter[slot] = (text, start_e)
        el_e = anim_time - start_e
        if is_playing and start_e >= 0.0 and 0.0 <= el_e < 0.24:
            et = _ease_out_cubic(el_e / 0.24)
            y_off = (1.0 - et) * 6.5
            color = _with_alpha(color, 0.20 + 0.80 * et)
        else:
            y_off = 0.0

        tw = self._measure_text_w(g, text, primary_font)
        if tw <= w - 4.0:
            self._text(g, text, x, y + y_off, w, h, primary_font, color, "left")
            return
        tw2 = self._measure_text_w(g, text, fallback_font)
        if tw2 <= w - 4.0 or not allow_marquee:
            self._text(g, text, x, y + y_off, w, h, fallback_font, color, "left")
            return

        # Smooth marquee scroll when even the stepped-down font exceeds dedicated space
        prev_txt, start_t = self._marquee.get(slot, ("", anim_time))
        if prev_txt != text:
            start_t = anim_time
            self._marquee[slot] = (text, start_t)
        elapsed = max(0.0, anim_time - start_t) if is_playing else 0.0
        overflow = (tw2 - w) + 16.0
        pause_start, pause_end = 0.55, 0.90
        speed = max(44.0, min(88.0, overflow / 2.5))
        scroll_dur = overflow / speed
        cycle = pause_start + scroll_dur + pause_end
        t_c = (elapsed % cycle) if cycle > 0.1 else 0.0
        if t_c <= pause_start:
            off = 0.0
        elif t_c < pause_start + scroll_dur:
            off = overflow * ((t_c - pause_start) / scroll_dur)
        else:
            off = overflow

        state = ctypes.c_uint32(0)
        gdiplus.GdipSaveGraphics(g, ctypes.byref(state))
        gdiplus.GdipSetClipRect(g, x, y, w, h, 1)  # CombineModeIntersect (preserves outer capsule clip!)
        rf = RectF(x - off, y + y_off, tw2 + 24.0, h)
        gdiplus.GdipDrawString(g, text, -1, self._fonts[fallback_font], ctypes.byref(rf), self._fmts["left_raw"], self._brush(color))
        gdiplus.GdipRestoreGraphics(g, state)

    # ---------- Vector Icons ----------
    def _draw_wifi_icon(self, g, cx: float, cy: float, size: float, quality: int, connected: bool, color: int) -> None:
        s = size * 0.5
        dot_y = cy + s * 0.55
        lit = (3 if quality >= 70 else 2 if quality >= 40 else 1) if connected else 0
        self._fill_circle(g, cx, dot_y, max(1.3, s * 0.16), color if connected else 0xFFEF4444)

        for i, rad in enumerate((s * 0.48, s * 0.84, s * 1.20)):
            col = (color if i < lit else 0x45FFFFFF) if connected else 0x55EF4444
            pen = ctypes.c_void_p()
            gdiplus.GdipCreatePen1(self._col(col), ctypes.c_float(max(1.4, size * 0.115)), 2, ctypes.byref(pen))
            gdiplus.GdipSetPenStartCap(pen, 2)
            gdiplus.GdipSetPenEndCap(pen, 2)
            gdiplus.GdipDrawArc(g, pen, cx - rad, dot_y - rad, rad * 2.0, rad * 2.0, 226.0, 88.0)
            gdiplus.GdipDeletePen(pen)

        if not connected:
            self._line(g, cx - s * 0.75, cy - s * 0.65, cx + s * 0.75, cy + s * 0.75, 0xFFEF4444, 1.8)

    def _draw_speaker_icon(self, g, cx: float, cy: float, size: float, muted: bool, color: int) -> None:
        s = size * 0.45
        p = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p))
        pts = [
            (cx - s * 0.9, cy - s * 0.35), (cx - s * 0.38, cy - s * 0.35),
            (cx + s * 0.18, cy - s * 0.88), (cx + s * 0.18, cy + s * 0.88),
            (cx - s * 0.38, cy + s * 0.35), (cx - s * 0.9, cy + s * 0.35),
        ]
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            gdiplus.GdipAddPathLine(p, x1, y1, x2, y2)
        gdiplus.GdipClosePathFigure(p)
        gdiplus.GdipFillPath(g, self._brush(color), p)
        gdiplus.GdipDeletePath(p)

        if muted:
            self._line(g, cx + s * 0.45, cy - s * 0.38, cx + s * 1.05, cy + s * 0.38, 0xFFFF453A, 1.7)
            self._line(g, cx + s * 1.05, cy - s * 0.38, cx + s * 0.45, cy + s * 0.38, 0xFFFF453A, 1.7)
        else:
            self._line(g, cx + s * 0.55, cy - s * 0.35, cx + s * 0.55, cy + s * 0.35, _with_alpha(color, 0.85), 1.6)
            self._line(g, cx + s * 0.92, cy - s * 0.62, cx + s * 0.92, cy + s * 0.62, _with_alpha(color, 0.65), 1.6)

    def _draw_equalizer(self, g, x: float, cy: float, max_h: float, bars: int, animated: bool, peak: float, t: float, color: int) -> None:
        bw = 2.8
        gap = 2.4
        amp = min(1.0, max(0.36, peak * 2.5)) if animated else 0.22
        for i in range(bars):
            if animated:
                w1 = 0.5 + 0.5 * math.sin(t * (5.0 + i * 1.25) + i * 1.4)
                w2 = 0.5 + 0.5 * math.sin(t * (9.2 + i * 0.8) + i * 2.6)
                target = max(0.18, (0.20 + 0.80 * (0.68 * w1 + 0.32 * w2) * amp))
            else:
                target = 0.20
            cur = self._eq_levels[i] if i < len(self._eq_levels) else target
            # Fast rise, organic softer fall (Apple Music feel)
            rate = 0.46 if target > cur else 0.24
            lvl = cur + (target - cur) * rate
            if i < len(self._eq_levels):
                self._eq_levels[i] = lvl
            bh = max(3.5, max_h * lvl)
            self._fill_rrect(g, x + i * (bw + gap), cy - bh * 0.5, bw, bh, 1.4, color)

    def _draw_weather_icon(self, g, cx: float, cy: float, size: float, code: int, is_day: bool) -> None:
        r = size * 0.30
        if code <= 1:
            if is_day:
                self._fill_circle(g, cx, cy, r, 0xFFFACC15)
                for i in range(8):
                    a = i * math.pi * 0.25
                    self._line(g, cx + math.cos(a) * r * 1.35, cy + math.sin(a) * r * 1.35,
                               cx + math.cos(a) * r * 1.78, cy + math.sin(a) * r * 1.78, 0xFFFDE047, 1.35)
            else:
                self._fill_circle(g, cx, cy, r * 1.05, 0xFF93C5FD)
        else:
            self._fill_circle(g, cx - r * 0.55, cy + r * 0.20, r * 0.70, 0xFFE2E8F0)
            self._fill_circle(g, cx + r * 0.08, cy - r * 0.14, r * 0.84, 0xFFF8FAFC)
            self._fill_circle(g, cx + r * 0.74, cy + r * 0.22, r * 0.60, 0xFFE2E8F0)
            if code >= 51:
                for i in (-1, 0, 1):
                    self._line(g, cx + i * r * 0.55, cy + r * 0.95, cx + i * r * 0.55 - 1.4, cy + r * 1.45, 0xFF38BDF8, 1.45)

    def _draw_battery_icon(self, g, x: float, y: float, w: float, h: float, pct: int, charging: bool, color: int) -> None:
        self._stroke_rrect(g, x, y, w - 2.5, h, 2.5, 0x90FFFFFF, 1.2)
        self._fill_rrect(g, x + w - 2.0, y + h * 0.28, 2.0, h * 0.44, 1.0, 0x90FFFFFF)
        fw = max(0.0, (w - 6.5) * max(0, min(100, pct)) / 100.0)
        fc = 0xFF30D158 if charging else (0xFFFF453A if pct <= 20 else color)
        if fw > 1.0:
            self._fill_rrect(g, x + 2.0, y + 2.0, fw, h - 4.0, 1.2, fc)

    def _draw_gear_icon(self, g, cx: float, cy: float, r: float, color: int) -> None:
        # Crisp 3-slider Settings/Preferences icon (instantly recognizable, never looks like a sun!)
        hw = r * 1.15
        rows = (
            (cy - r * 0.68, cx - hw * 0.30),
            (cy,            cx + hw * 0.34),
            (cy + r * 0.68, cx - hw * 0.16),
        )
        for ry, kx in rows:
            self._line(g, cx - hw, ry, cx + hw, ry, _with_alpha(color, 0.72), 1.45)
            self._fill_circle(g, kx, ry, 2.05, color)

    def _draw_pin_icon(self, g, cx: float, cy: float, r: float, pinned: bool, color: int) -> None:
        if pinned:
            self._fill_circle(g, cx, cy - r * 0.15, r * 0.52, color)
        else:
            self._stroke_circle(g, cx, cy - r * 0.15, r * 0.50, color, 1.6)
        self._line(g, cx, cy + r * 0.35, cx, cy + r * 1.05, color, 1.7)

    def _draw_heart_icon(self, g, cx: float, cy: float, size: float, filled: bool, color: int) -> None:
        s = size * 0.5
        p = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p))
        # Crisp symmetrical vector heart
        pts = [
            (cx, cy + s * 0.88),
            (cx - s * 0.92, cy + s * 0.08),
            (cx - s * 0.95, cy - s * 0.45),
            (cx - s * 0.48, cy - s * 0.85),
            (cx, cy - s * 0.38),
            (cx + s * 0.48, cy - s * 0.85),
            (cx + s * 0.95, cy - s * 0.45),
            (cx + s * 0.92, cy + s * 0.08),
        ]
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            gdiplus.GdipAddPathLine(p, x1, y1, x2, y2)
        gdiplus.GdipClosePathFigure(p)
        if filled:
            gdiplus.GdipFillPath(g, self._brush(color), p)
        else:
            pen = ctypes.c_void_p()
            gdiplus.GdipCreatePen1(self._col(color), ctypes.c_float(1.6), 2, ctypes.byref(pen))
            gdiplus.GdipSetPenLineJoin(pen, 2)
            gdiplus.GdipDrawPath(g, pen, p)
            gdiplus.GdipDeletePen(pen)
        gdiplus.GdipDeletePath(p)

    def _draw_clock_icon(self, g, cx: float, cy: float, r: float, color: int) -> None:
        self._stroke_circle(g, cx, cy, r, color, 1.6)
        self._line(g, cx, cy, cx, cy - r * 0.58, color, 1.6)
        self._line(g, cx, cy, cx + r * 0.46, cy + r * 0.24, color, 1.6)

    def _draw_music_icon(self, g, cx: float, cy: float, r: float, color: int) -> None:
        self._fill_circle(g, cx - r * 0.40, cy + r * 0.50, r * 0.28, color)
        self._fill_circle(g, cx + r * 0.40, cy + r * 0.34, r * 0.28, color)
        self._line(g, cx - r * 0.14, cy + r * 0.45, cx - r * 0.14, cy - r * 0.65, color, 1.7)
        self._line(g, cx + r * 0.66, cy + r * 0.30, cx + r * 0.66, cy - r * 0.80, color, 1.7)
        self._line(g, cx - r * 0.14, cy - r * 0.65, cx + r * 0.66, cy - r * 0.80, color, 2.2)

    @staticmethod
    def _resolve_flat_edge(st: RenderState) -> str:
        if st.style != "notch" and not st.dock_to_top:
            return "none"
        pos = st.position or "top_center"
        if st.orientation == "vertical":
            return "right" if pos.startswith("right_") else "left"
        return "bottom" if pos.startswith("bottom_") else "top"

    @staticmethod
    def _get_th(st: RenderState):
        idx = st.cfg.theme_index if st.cfg else 0
        light = bool(st.cfg and st.cfg.light_mode)
        return get_theme(idx, light)

    def _draw_soft_card(self, g, x: float, y: float, w: float, h: float, r: float, th) -> None:
        cp = self._make_rrect_path(x, y, w, h, r)
        lb = ctypes.c_void_p()
        p1, p2 = PointF(x, y), PointF(x + w, y + h)
        gdiplus.GdipCreateLineBrush(ctypes.byref(p1), ctypes.byref(p2), self._col(th.card_bg2), self._col(th.card_bg), 3, ctypes.byref(lb))
        gdiplus.GdipFillPath(g, lb, cp)
        gdiplus.GdipDeleteBrush(lb)
        gdiplus.GdipDeletePath(cp)
        self._stroke_rrect(g, x + 0.5, y + 0.5, w - 1.0, h - 1.0, max(1.0, r - 0.5), th.card_border, 1.0)

    def _draw_moon_icon(self, g, cx: float, cy: float, r: float, color: int, bg_fill: int) -> None:
        self._fill_circle(g, cx, cy, r, color)
        self._fill_circle(g, cx + r * 0.45, cy - r * 0.35, r * 0.80, bg_fill)

    def _draw_sun_icon(self, g, cx: float, cy: float, r: float, color: int) -> None:
        self._stroke_circle(g, cx, cy, r * 0.48, color, 1.35)
        for i in range(8):
            a = i * math.pi * 0.25
            self._line(g, cx + math.cos(a) * r * 0.78, cy + math.sin(a) * r * 0.78,
                       cx + math.cos(a) * r * 1.12, cy + math.sin(a) * r * 1.12, color, 1.25)

    def _draw_tab_icon(self, g, idx: int, cx: float, cy: float, color: int) -> None:
        if idx == 0:  # Media note
            self._draw_music_icon(g, cx, cy, 4.8, color)
        elif idx == 1:  # Apps 2x2 grid
            for dx, dy in ((-2.8, -2.8), (2.8, -2.8), (-2.8, 2.8), (2.8, 2.8)):
                self._stroke_rrect(g, cx + dx - 1.9, cy + dy - 1.9, 3.8, 3.8, 1.0, color, 1.2)
        elif idx == 2:  # Shelf stacked layers
            self._line(g, cx - 4.8, cy - 1.6, cx, cy - 4.2, color, 1.25)
            self._line(g, cx, cy - 4.2, cx + 4.8, cy - 1.6, color, 1.25)
            self._line(g, cx + 4.8, cy - 1.6, cx, cy + 1.0, color, 1.25)
            self._line(g, cx, cy + 1.0, cx - 4.8, cy - 1.6, color, 1.25)
            self._line(g, cx - 4.8, cy + 2.0, cx, cy + 4.4, color, 1.25)
            self._line(g, cx, cy + 4.4, cx + 4.8, cy + 2.0, color, 1.25)
        elif idx == 3:  # Timer clock
            self._draw_clock_icon(g, cx, cy, 4.9, color)
        else:  # System pulse
            pts = ((cx - 5.2, cy), (cx - 2.6, cy), (cx - 1.0, cy - 3.8), (cx + 1.0, cy + 3.8), (cx + 2.6, cy), (cx + 5.2, cy))
            for i in range(len(pts) - 1):
                self._line(g, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], color, 1.3)

    def _draw_drop_icon(self, g, cx: float, cy: float, r: float, color: int) -> None:
        self._line(g, cx, cy - r * 0.72, cx, cy + r * 0.25, color, 2.1)
        self._line(g, cx - r * 0.48, cy - r * 0.14, cx, cy + r * 0.34, color, 2.1)
        self._line(g, cx + r * 0.48, cy - r * 0.14, cx, cy + r * 0.34, color, 2.1)
        self._line(g, cx - r * 0.68, cy + r * 0.72, cx + r * 0.68, cy + r * 0.72, color, 2.1)

    def _draw_clip_icon(self, g, cx: float, cy: float, color: int) -> None:
        self._stroke_rrect(g, cx - 4.2, cy - 4.5, 8.4, 10.2, 1.8, color, 1.3)
        self._fill_rrect(g, cx - 2.0, cy - 5.8, 4.0, 2.5, 1.0, color)
        self._line(g, cx - 2.0, cy - 0.5, cx + 2.0, cy - 0.5, color, 1.1)
        self._line(g, cx - 2.0, cy + 2.4, cx + 2.0, cy + 2.4, color, 1.1)

    def _draw_dashed_rrect(self, g, x: float, y: float, w: float, h: float, r: float, argb: int, width: float = 1.6) -> None:
        p = self._make_rrect_path(x, y, w, h, r)
        pen = ctypes.c_void_p()
        gdiplus.GdipCreatePen1(self._col(argb), ctypes.c_float(width), 2, ctypes.byref(pen))
        gdiplus.GdipSetPenDashStyle(pen, 1)  # DashStyleDash
        gdiplus.GdipDrawPath(g, pen, p)
        gdiplus.GdipDeletePen(pen)
        gdiplus.GdipDeletePath(p)

    # ---------- Shell & Glass ----------
    def _draw_shell(self, g, st: RenderState, x: float, y: float, w: float, h: float, r: float) -> None:
        th = self._get_th(st)
        flat = self._resolve_flat_edge(st)
        sty = st.style or "pill"
        is_oled = (th.name == "OLED" and not th.is_light)

        # Outer shadow / Neon bloom / Aura halo
        if sty == "aura":
            for i, a_bl in ((4, 0.06), (3, 0.10), (2, 0.16), (1, 0.24)):
                ex = i * 2.6
                self._fill_rrect(g, x - ex, y - ex * 0.45, w + ex * 1.85, h + ex * 1.15, r + ex * 0.65,
                                 _with_alpha(th.accent_strong if th.is_light else th.accent, a_bl), flat)
                self._fill_rrect(g, x - ex * 0.55, y + ex * 0.2, w + ex * 1.7, h + ex * 1.05, r + ex * 0.65,
                                 _with_alpha(th.accent2_strong if th.is_light else th.accent2, a_bl), flat)
        elif sty == "neon":
            for i, a_bl in ((3, 0.08), (2, 0.14), (1, 0.24)):
                ex = i * 2.8
                self._fill_rrect(g, x - ex, y - ex * 0.5, w + ex * 2.0, h + ex * 1.4, r + ex * 0.65,
                                 _with_alpha(th.accent_strong if th.is_light else th.accent, a_bl), flat)
        elif sty == "dot" and st.mode == "dot":
            self._fill_rrect(g, x - 3.5, y - 2.0, w + 7.0, h + 7.0, r + 3.5,
                             _with_alpha(th.accent_strong if th.is_light else th.accent, 0.14), flat)
            self._fill_rrect(g, x - 1.5, y + 1.0, w + 3.0, h + 3.0, r + 1.5,
                             0x14302418 if th.is_light else 0x26000000, flat)
        elif sty == "minimal":
            sh_base = 0x302418 if th.is_light else 0x000000
            yo_step = 0.55 if h <= 60.0 else 0.9
            for i in range(3, 0, -1):
                ex = i * 1.2
                yo = i * yo_step
                a_sh = (0x04 if th.is_light else 0x09) + (4 - i) * 2
                self._fill_rrect(g, x - ex, y + yo - ex * 0.25, w + ex * 2.0, h + ex * 0.75, r + ex * 0.45,
                                 (a_sh << 24) | sh_base, flat)
        else:
            sh_base = 0x302418 if th.is_light else 0x000000
            is_cmp = (h <= 60.0)
            yo_step = 0.65 if is_cmp else 1.15
            ex_step = 1.45 if is_cmp else 1.95
            for i in range(6, 0, -1):
                ex = i * ex_step
                yo = i * yo_step
                # Soft exponential-like alpha falloff avoids visible concentric banding
                a_sh = (2 + (6 - i) * 2) if th.is_light else (4 + (6 - i) * 4)
                self._fill_rrect(g, x - ex, y + yo - ex * 0.35, w + ex * 2.0, h + ex * 1.05, r + ex * 0.58,
                                 (a_sh << 24) | sh_base, flat)

        clip_path = self._make_rrect_path(x, y, w, h, r, flat)
        gdiplus.GdipSetClipPath(g, clip_path, 0)

        # Diagonal Soft Modern background gradient
        if sty == "glass":
            bg_t = _with_alpha(th.bg_top, 0.72)
            bg_b = _with_alpha(th.bg_bottom, 0.78)
        elif sty == "minimal":
            bg_t = _with_alpha(th.bg_top, 0.97)
            bg_b = _with_alpha(th.bg_bottom, 0.99)
        else:
            bg_t, bg_b = th.bg_top, th.bg_bottom

        lb = ctypes.c_void_p()
        p1, p2 = PointF(x, y), PointF(x + w * 0.65, y + h)
        gdiplus.GdipCreateLineBrush(ctypes.byref(p1), ctypes.byref(p2), bg_t, bg_b, 3, ctypes.byref(lb))
        gdiplus.GdipFillRectangle(g, lb, x, y, w, h)
        gdiplus.GdipDeleteBrush(lb)

        # Soft corner blooms matching Soft Modern UI radial glows
        if sty != "minimal" and (not is_oled or sty == "aura"):
            if sty == "aura":
                g1_a = 0.85 if st.mode in ("expanded", "peek") else 0.72
            else:
                g1_a = 0.55 if st.mode in ("expanded", "peek") else 0.42
            g1 = ctypes.c_void_p()
            gp1, gp2 = PointF(x, y), PointF(x + w * 0.65, y + h * 0.75)
            gdiplus.GdipCreateLineBrush(ctypes.byref(gp1), ctypes.byref(gp2),
                                        _with_alpha(th.glow1, g1_a), 0x00000000, 3, ctypes.byref(g1))
            gdiplus.GdipFillRectangle(g, g1, x, y, w, h)
            gdiplus.GdipDeleteBrush(g1)

            g2 = ctypes.c_void_p()
            gp3, gp4 = PointF(x + w, y + h), PointF(x + w * 0.35, y + h * 0.25)
            gdiplus.GdipCreateLineBrush(ctypes.byref(gp3), ctypes.byref(gp4),
                                        _with_alpha(th.glow2, g1_a), 0x00000000, 3, ctypes.byref(g2))
            gdiplus.GdipFillRectangle(g, g2, x, y, w, h)
            gdiplus.GdipDeleteBrush(g2)

        # Specular glass sheen for Glass style
        if sty == "glass":
            sh = ctypes.c_void_p()
            sp1, sp2 = PointF(x, y), PointF(x, y + h * 0.45 + 1.0)
            gdiplus.GdipCreateLineBrush(ctypes.byref(sp1), ctypes.byref(sp2),
                                        0x38FFFFFF if th.is_light else 0x26FFFFFF, 0x02FFFFFF, 3, ctypes.byref(sh))
            gdiplus.GdipFillRectangle(g, sh, x, y, w, h * 0.45)
            gdiplus.GdipDeleteBrush(sh)

        gdiplus.GdipResetClip(g)
        gdiplus.GdipDeletePath(clip_path)

        # Crisp border tailored per style
        if sty == "aura":
            bp = self._make_rrect_path(x + 0.9, y + 0.9, max(1.0, w - 1.8), max(1.0, h - 1.8), max(1.0, r - 0.9), flat)
            gb = ctypes.c_void_p()
            gp1, gp2 = PointF(x, y), PointF(x + w, y + h)
            c_a1 = th.accent_strong if th.is_light else th.accent
            c_a2 = th.accent2_strong if th.is_light else th.accent2
            if c_a1 == c_a2 or th.name == "Dark":
                c_a2 = 0xFF8EC5FF if not th.is_light else 0xFF64748B
            gdiplus.GdipCreateLineBrush(ctypes.byref(gp1), ctypes.byref(gp2),
                                        _with_alpha(c_a1, 0.95), _with_alpha(c_a2, 0.95), 3, ctypes.byref(gb))
            pen_a = ctypes.c_void_p()
            gdiplus.GdipCreatePen2(gb, ctypes.c_float(1.9), 2, ctypes.byref(pen_a))
            gdiplus.GdipDrawPath(g, pen_a, bp)
            gdiplus.GdipDeletePen(pen_a)
            gdiplus.GdipDeleteBrush(gb)
            gdiplus.GdipDeletePath(bp)
            if h >= 28.0:
                self._stroke_rrect(g, x + 2.2, y + 2.2, max(1.0, w - 4.4), max(1.0, h - 4.4),
                                   max(1.0, r - 2.2), _with_alpha(0xFFFFFFFF, 0.16 if not th.is_light else 0.35), 0.8, flat)
        else:
            if sty == "neon":
                border_col = _with_alpha(th.accent_strong if th.is_light else th.accent, 0.90)
                border_w = 1.7
            elif sty == "glass":
                border_col = 0x80FFFFFF if th.is_light else 0x4CFFFFFF
                border_w = 1.2
            elif sty == "minimal":
                border_col = th.border
                border_w = 0.9
            else:
                border_col = th.border
                border_w = 1.0
            if st.mode == "toast" and st.toast and st.toast.kind in ("wifi_off", "wifi_on"):
                border_col = _with_alpha(st.toast.accent, 0.85)
                border_w = 1.5
            self._stroke_rrect(g, x + 0.5, y + 0.5, w - 1.0, h - 1.0, max(1.0, r - 0.5), border_col, border_w, flat)
            if sty == "neon" and h >= 28.0:
                self._stroke_rrect(g, x + 1.9, y + 1.9, w - 3.8, h - 3.8, max(1.0, r - 1.9),
                                   _with_alpha(th.accent2_strong if th.is_light else th.accent2, 0.36), 0.9, flat)

        if sty == "thin_line" and h >= 120.0:
            self._fill_rrect(g, x + (w - 42.0) * 0.5, y + 4.5, 42.0, 2.8, 1.4, _with_alpha(th.accent_strong, 0.55))

        # Privacy dots (orange=mic, green=camera)
        if st.sys and (st.sys.mic_in_use or st.sys.cam_in_use):
            px = x + w - 10.0
            py = y + 8.0
            if st.sys.cam_in_use:
                self._fill_circle(g, px, py, 3.0, 0xFF30D158)
                px -= 8.0
            if st.sys.mic_in_use:
                self._fill_circle(g, px, py, 3.0, 0xFFFF9F0A)

    # ---------- Layers ----------
    def _draw_idle(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        prev_a = self._alpha_mul
        sv = ctypes.c_uint32(0)
        has_sv = False
        if st.slide_enter < 0.995:
            et = _ease_out_cubic(st.slide_enter)
            gdiplus.GdipSaveGraphics(g, ctypes.byref(sv))
            gdiplus.GdipTranslateWorldTransform(g, ctypes.c_float(0.0), ctypes.c_float((1.0 - et) * 8.0), 0)
            self._alpha_mul = prev_a * _smoothstep(st.slide_enter)
            has_sv = True
        try:
            self._draw_idle_inner(g, st, th, x, y, w, h)
        finally:
            self._alpha_mul = prev_a
            if has_sv:
                gdiplus.GdipRestoreGraphics(g, sv)

    def _draw_idle_inner(self, g, st: RenderState, th, x: float, y: float, w: float, h: float) -> None:
        cy = y + h * 0.5
        pad = 13.0

        if st.idle_slide == 1 and st.sys:
            net = st.sys.net
            conn = net.link_type != "none"
            wcol = 0xFFFF453A if not conn else (th.accent_strong if net.internet_connected else 0xFFF59E0B)
            self._draw_wifi_icon(g, x + pad + 7.0, cy, 13.0, net.signal_quality, conn, wcol)
            label = "Offline" if not conn else (net.ssid or ("Wi-Fi" if net.link_type == "wifi" else "Ethernet"))
            self._text(g, label, x + pad + 18.0, y, 96.0, h, "bold", th.text, "left")

            active = (net.rx_bps + net.tx_bps) > 1536.0
            rx_col = (th.accent_strong if th.is_light else th.accent) if active else th.muted
            tx_col = (th.accent2_strong if th.is_light else th.accent2) if active else th.muted
            self._text(g, "\u2193 " + format_speed(net.rx_bps), x + 124.0, y, 74.0, h, "smallb", rx_col, "right")
            self._text(g, "\u2191 " + format_speed(net.tx_bps), x + w - pad - 72.0, y, 72.0, h, "small", tx_col, "right")
            return

        if st.idle_slide == 2 and st.sys:
            mid = x + w * 0.5
            for x0, lbl, pct, col in (
                (x + pad, "CPU", st.sys.cpu_pct, th.accent_strong),
                (mid + 4.0, "RAM", st.sys.ram_pct, th.accent2_strong),
            ):
                self._text(g, lbl, x0, y, 28.0, h, "tiny", th.faint, "left")
                bx, bw = x0 + 28.0, 38.0
                self._fill_rrect(g, bx, cy - 2.5, bw, 5.0, 2.5, th.panel)
                fw = max(3.0, bw * max(0, min(100, pct)) / 100.0)
                self._fill_rrect(g, bx, cy - 2.5, fw, 5.0, 2.5, 0xFFFF453A if pct >= 88 else col)
                self._text(g, f"{pct}%", bx + bw + 5.0, y, 38.0, h, "bold", th.text, "left")
            return

        now = datetime.datetime.now()
        is_offline = bool(st.sys and (st.sys.net.link_type == "none" or not st.sys.net.internet_connected))
        dot_c = 0xFFFF453A if is_offline else th.accent_strong
        self._fill_circle(g, x + pad + 3.0, cy, 5.2, _with_alpha(dot_c, 0.24))
        self._fill_circle(g, x + pad + 3.0, cy, 3.0, dot_c)
        self._text(g, now.strftime("%H:%M"), x + pad + 12.0, y, 48.0, h, "bold", th.text, "left")
        self._text(g, "Offline" if is_offline else now.strftime("%a, %b %d"), x + 69.0, y, w - 135.0, h, "sub",
                   0xFFFF453A if is_offline else th.muted, "left")

        if st.cfg and st.cfg.show_weather and st.weather and st.weather.valid:
            self._draw_weather_icon(g, x + w - pad - 38.0, cy, 13.0, st.weather.weather_code, st.weather.is_day)
            self._text(g, f"{round(st.weather.temp_c)}\u00b0", x + w - pad - 30.0, y, 30.0, h, "bold", th.text, "right")
        elif st.sys:
            conn = st.sys.net.link_type != "none"
            self._draw_wifi_icon(g, x + w - pad - 8.0, cy, 13.0, st.sys.net.signal_quality, conn,
                                 th.accent_strong if conn else 0xFFFF453A)

    def _ensure_art_image(self, media: Optional[MediaState]) -> Optional[ctypes.c_void_p]:
        if not media or not media.art_path or not os.path.exists(media.art_path):
            if self._art_img.value:
                gdiplus.GdipDisposeImage(self._art_img)
                self._art_img = ctypes.c_void_p()
                self._art_ver = -1
            return None
        if media.art_ver == self._art_ver and self._art_img.value:
            return self._art_img
        if self._art_img.value:
            gdiplus.GdipDisposeImage(self._art_img)
            self._art_img = ctypes.c_void_p()
        img = ctypes.c_void_p()
        if gdiplus.GdipLoadImageFromFile(media.art_path, ctypes.byref(img)) == 0 and img.value:
            self._art_img = img
            self._art_ver = media.art_ver
            return self._art_img
        self._art_ver = media.art_ver
        return None

    def _draw_rounded_art(self, g, media: Optional[MediaState], x: float, y: float, sz: float, rad: float, accent: int) -> bool:
        img = self._ensure_art_image(media)
        if not img or not img.value:
            return False
        state = ctypes.c_uint32(0)
        gdiplus.GdipSaveGraphics(g, ctypes.byref(state))
        cp = self._make_rrect_path(x, y, sz, sz, rad)
        gdiplus.GdipSetClipPath(g, cp, 1)  # CombineModeIntersect (preserves outer pill clip!)
        gdiplus.GdipSetInterpolationMode(g, 7)  # HighQualityBicubic
        self._draw_image_rect(g, img, x, y, sz, sz)
        gdiplus.GdipDeletePath(cp)
        gdiplus.GdipRestoreGraphics(g, state)
        self._stroke_rrect(g, x, y, sz, sz, rad, _with_alpha(accent, 0.35), 1.0)
        return True

    def _draw_compact(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        cy = y + h * 0.5
        pad = 10.0

        if st.media and st.media.has_media and st.media.is_playing:
            media_accent = 0xFF1DB954 if st.media.is_spotify else th.accent_strong
            show_lyr = bool(st.cfg and st.cfg.show_lyrics and st.media.lyrics.found and st.media.lyrics.current_line)
            art_sz = 28.0 if h >= 40.0 else 22.0
            ax = x + pad
            ay = cy - art_sz * 0.5
            if not self._draw_rounded_art(g, st.media, ax, ay, art_sz, 7.0, media_accent):
                self._fill_rrect(g, ax, ay, art_sz, art_sz, 7.0, th.accent_soft)
                self._draw_music_icon(g, ax + art_sz * 0.5, cy, art_sz * 0.27, media_accent)

            tx = ax + art_sz + 9.0
            pin_x = x + w - 28.0
            pin_y = cy - 11.0
            self._add_hit(pin_x, pin_y, 22.0, 22.0, "lyrics_pin")
            hov_lp = (st.hover_id == "lyrics_pin")
            pin_col = media_accent if st.lyrics_pinned else (th.text if hov_lp else th.faint)
            if st.lyrics_pinned or hov_lp:
                self._fill_rrect(g, pin_x, pin_y, 22.0, 22.0, 8.0,
                                 _with_alpha(media_accent, 0.22) if st.lyrics_pinned else th.card_bg)
            self._draw_pin_icon(g, pin_x + 11.0, cy, 4.8, st.lyrics_pinned, pin_col)

            eq_x = pin_x - 24.0
            tw = (eq_x - 8.0) - tx
            if h >= 40.0 and show_lyr:
                self._text(g, st.media.title, tx, y + 3.0, tw, 15.0, "small", th.muted, "left")
                self._draw_lyric_text(g, "cmp_cur", f"\u266a {st.media.lyrics.current_line}", tx, y + 18.0, tw, 21.0,
                                      th.text, st.anim_time, st.media.is_playing, "lyric", "lyric_sm", allow_marquee=True)
            elif show_lyr:
                self._draw_lyric_text(g, "cmp_cur", f"\u266a {st.media.lyrics.current_line}", tx, y, tw, h,
                                      th.text, st.anim_time, st.media.is_playing, "lyric", "lyric_sm", allow_marquee=True)
            else:
                sub_title = f"{st.media.title} \u00b7 {st.media.artist}" if st.media.artist else st.media.title
                self._text(g, sub_title, tx, y, tw, h, "bold", th.text, "left")
            self._draw_equalizer(g, eq_x, cy, 15.0, 4, True, st.media.audio_peak, st.anim_time, media_accent)
            if st.media.duration_sec > 1.0:
                frac = max(0.0, min(1.0, st.media.position_sec / st.media.duration_sec))
                pb_x, pb_w, pb_y = x + 14.0, max(12.0, w - 28.0), y + h - 3.0
                self._fill_rrect(g, pb_x, pb_y, pb_w, 2.0, 1.0, th.panel)
                fw = pb_w * frac
                if fw > 2.0:
                    self._fill_rrect(g, pb_x, pb_y, fw, 2.0, 1.0, _with_alpha(media_accent, 0.85))
        elif st.timer and st.timer.running:
            self._draw_clock_icon(g, x + pad + 8.0, cy, 6.8, th.accent2_strong)
            lbl = ("Break" if st.timer.on_break else "Focus") if st.timer.focus_mode else "Timer"
            self._text(g, lbl, x + pad + 22.0, y, w - 100.0, h, "sub", th.muted, "left")
            t_str = f"{st.timer.remaining_sec // 60:02d}:{st.timer.remaining_sec % 60:02d}"
            self._text(g, t_str, x + w - 72.0, y, 58.0, h, "bold", th.accent2_strong, "right")

    def _draw_vertical_collapsed(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        cx = x + w * 0.5

        if st.mode == "compact" and st.media and st.media.has_media and st.media.is_playing:
            if not self._draw_rounded_art(g, st.media, cx - 15.0, y + 12.0, 30.0, 9.0, th.accent_strong):
                self._fill_rrect(g, cx - 15.0, y + 12.0, 30.0, 30.0, 9.0, th.accent_soft)
                self._draw_music_icon(g, cx, y + 27.0, 7.5, th.accent_strong)
            self._draw_equalizer(g, cx - 10.0, y + 72.0, 22.0, 4, True, st.media.audio_peak, st.anim_time, th.accent_strong)
            self._text(g, st.media.title[:6], x + 2.0, y + h - 30.0, w - 4.0, 18.0, "tiny", th.muted, "center")
            return

        if st.mode == "compact" and st.timer and st.timer.running:
            self._draw_clock_icon(g, cx, y + 24.0, 8.0, th.accent2_strong)
            t_str = f"{st.timer.remaining_sec // 60:02d}:{st.timer.remaining_sec % 60:02d}"
            self._text(g, t_str, x + 2.0, y + 48.0, w - 4.0, 20.0, "smallb", th.accent2_strong, "center")
            return

        now = datetime.datetime.now()
        self._fill_circle(g, cx, y + 12.0, 3.0, th.accent_strong)
        self._text(g, now.strftime("%H"), x, y + 18.0, w, 17.0, "bold", th.text, "center")
        self._text(g, now.strftime("%M"), x, y + 33.0, w, 17.0, "bold", th.muted, "center")
        self._line(g, x + 12.0, y + 54.0, x + w - 12.0, y + 54.0, th.border, 1.0)

        if st.weather and st.weather.valid:
            self._draw_weather_icon(g, cx, y + 70.0, 13.0, st.weather.weather_code, st.weather.is_day)
            self._text(g, f"{round(st.weather.temp_c)}\u00b0", x, y + 81.0, w, 16.0, "smallb", th.text, "center")
        else:
            self._text(g, now.strftime("%a"), x, y + 68.0, w, 18.0, "tiny", th.muted, "center")

        self._line(g, x + 12.0, y + 102.0, x + w - 12.0, y + 102.0, th.border, 1.0)

        if st.sys:
            net = st.sys.net
            conn = net.link_type != "none"
            wcol = 0xFFFF453A if not conn else (th.accent_strong if net.internet_connected else 0xFFF59E0B)
            self._draw_wifi_icon(g, cx, y + 118.0, 13.0, net.signal_quality, conn, wcol)
            spd = format_speed(net.rx_bps).replace(" B/s", "B").replace(" KB/s", "K").replace(" MB/s", "M")
            self._text(g, spd, x + 2.0, y + 129.0, w - 4.0, 15.0, "tiny", th.text, "center")

            self._line(g, x + 12.0, y + 148.0, x + w - 12.0, y + 148.0, th.border, 1.0)
            self._text(g, "CPU", x, y + 153.0, w, 13.0, "tiny", th.faint, "center")
            self._text(g, f"{st.sys.cpu_pct}%", x, y + 165.0, w, 15.0, "smallb", th.accent_strong, "center")
            self._text(g, "RAM", x, y + 184.0, w, 13.0, "tiny", th.faint, "center")
            self._text(g, f"{st.sys.ram_pct}%", x, y + 196.0, w, 15.0, "smallb", th.accent2_strong, "center")

    def _draw_toast(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.toast:
            return
        th = self._get_th(st)
        cy = y + h * 0.5
        pad = 14.0
        ac = st.toast.accent
        ix = x + pad + 7.0

        k = st.toast.kind
        if k == "volume":
            self._draw_speaker_icon(g, ix, cy, 14.0, st.muted, ac)
        elif k == "wifi_on":
            self._draw_wifi_icon(g, ix, cy, 14.0, st.sys.net.signal_quality if st.sys else 90, True, 0xFF30D158)
        elif k == "wifi_off":
            self._draw_wifi_icon(g, ix, cy, 14.0, 0, False, 0xFFFF453A)
        elif k == "battery":
            self._draw_battery_icon(g, x + pad, cy - 5.5, 18.0, 11.0,
                                    st.sys.battery_pct if st.sys else 100, bool(st.sys and st.sys.battery_charging), ac)
        elif k == "timer_done":
            self._draw_clock_icon(g, ix, cy, 7.0, th.accent2_strong)
        else:
            self._fill_circle(g, ix, cy, 4.5, ac)

        if st.toast.progress >= 0.0:
            self._text(g, st.toast.title, x + pad + 24.0, y, 86.0, h, "bold", th.text, "left")
            bx = x + 116.0
            bw = w - 116.0 - 54.0
            self._fill_rrect(g, bx, cy - 3.5, bw, 7.0, 3.5, th.panel)
            fw = max(0.0, bw * max(0.0, min(1.0, st.toast.progress)))
            if fw > 1.0:
                self._fill_rrect(g, bx, cy - 3.5, fw, 7.0, 3.5, ac)
            self._text(g, st.toast.value_text, x + w - 52.0, y, 38.0, h, "bold", th.text, "right")
        else:
            self._text(g, st.toast.title, x + pad + 24.0, y, w - 140.0, h, "bold", th.text, "left")
            self._text(g, st.toast.value_text, x + w - 116.0, y, 102.0, h, "sub", th.muted, "right")

    def _draw_peek(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.media:
            return
        th = self._get_th(st)
        media_accent = 0xFF1DB954 if st.media.is_spotify else th.accent_strong
        pad = 14.0
        cy = y + h * 0.5
        if not self._draw_rounded_art(g, st.media, x + pad, cy - 26.0, 52.0, 14.0, media_accent):
            self._fill_rrect(g, x + pad, cy - 26.0, 52.0, 52.0, 14.0, th.accent_soft)
            self._stroke_rrect(g, x + pad, cy - 26.0, 52.0, 52.0, 14.0, _with_alpha(media_accent, 0.55), 1.0)
            self._draw_music_icon(g, x + pad + 26.0, cy, 13.0, media_accent)

        tx = x + pad + 64.0
        tw = w - (pad + 64.0) - 48.0
        src_label = "SPOTIFY" if st.media.is_spotify else st.media.app_name
        self._text(g, f"NOW PLAYING \u00b7 {src_label}", tx, y + 12.0, tw, 15.0, "tiny", media_accent, "left")
        self._text(g, st.media.title, tx, y + 28.0, tw, 22.0, "title", th.text, "left")
        sub = f"{st.media.artist} \u00b7 {st.media.album}" if (st.media.album and st.media.album.lower() != st.media.title.lower()) else st.media.artist
        self._text(g, sub, tx, y + 50.0, tw, 18.0, "sub", th.muted, "left")
        self._draw_equalizer(g, x + w - 40.0, cy, 22.0, 5, st.media.is_playing, st.media.audio_peak, st.anim_time, media_accent)

    # ---------- Expanded Panel (Soft Modern UI) ----------
    def _draw_expanded(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        pad = 18.0
        top_y = y + 12.0
        hdr_h = 32.0
        cy = top_y + hdr_h * 0.5

        # Left Brand Pill
        has_net_alert = bool(st.toast and st.toast.kind in ("wifi_off", "wifi_on"))
        brand_w = max(86.0, min(110.0, w * 0.16))
        self._fill_rrect(g, x + pad, top_y, brand_w, hdr_h, 16.0,
                         _with_alpha(st.toast.accent, 0.22) if has_net_alert else th.card_bg)
        self._stroke_rrect(g, x + pad, top_y, brand_w, hdr_h, 16.0,
                           _with_alpha(st.toast.accent, 0.55) if has_net_alert else th.border, 1.0)
        live_m = bool(st.media and st.media.has_media and st.media.is_playing)
        is_sp = bool(live_m and st.media and st.media.is_spotify)
        dot_col = st.toast.accent if has_net_alert else (0xFF1DB954 if is_sp else th.accent_strong)
        pulse = (0.5 + 0.5 * math.sin(st.anim_time * 2.4)) if (live_m or has_net_alert) else 0.0
        self._fill_circle(g, x + pad + 13.0, cy, 6.0 + 1.35 * pulse, _with_alpha(dot_col, 0.20 + 0.12 * pulse))
        self._fill_circle(g, x + pad + 13.0, cy, 3.6, dot_col)
        chip_txt = st.toast.title if has_net_alert else ("Spotify" if is_sp else (st.media.app_name if live_m else "Shefo Island"))
        self._text(g, chip_txt, x + pad + 24.0, top_y, brand_w - 30.0, hdr_h, "smallb", th.text, "left")

        # Right Utility Cluster: Dark/Light toggle pill, Resize, Pin, Settings, Live Clock
        clk_w = 38.0
        clk_x = x + w - pad - clk_w
        self._text(g, datetime.datetime.now().strftime("%H:%M"), clk_x, top_y, clk_w, hdr_h, "bold", th.text, "right")

        gear_x = clk_x - 26.0
        self._add_hit(gear_x, top_y + 3.0, 24.0, hdr_h - 6.0, "settings")
        in_set = (st.tab == 5)
        if in_set or st.hover_id == "settings":
            self._fill_rrect(g, gear_x, top_y + 3.0, 24.0, hdr_h - 6.0, 11.0, th.accent if in_set else th.card_bg)
        self._draw_gear_icon(g, gear_x + 12.0, cy, 5.2, th.on_accent if in_set else th.muted)

        pin_x = gear_x - 26.0
        self._add_hit(pin_x, top_y + 3.0, 24.0, hdr_h - 6.0, "pin")
        if st.pinned or st.hover_id == "pin":
            self._fill_rrect(g, pin_x, top_y + 3.0, 24.0, hdr_h - 6.0, 11.0, th.accent if st.pinned else th.card_bg)
        self._draw_pin_icon(g, pin_x + 12.0, cy, 5.0, st.pinned, th.on_accent if st.pinned else th.muted)

        rsz_x = pin_x - 26.0
        self._add_hit(rsz_x, top_y + 3.0, 24.0, hdr_h - 6.0, "resize_mode")
        if st.resize_mode or st.hover_id == "resize_mode":
            self._fill_rrect(g, rsz_x, top_y + 3.0, 24.0, hdr_h - 6.0, 11.0, th.accent if st.resize_mode else th.card_bg)
        self._draw_resize_icon(g, rsz_x + 12.0, cy, 5.0, th.on_accent if st.resize_mode else th.muted)

        lm_x = rsz_x - 28.0
        self._add_hit(lm_x, top_y + 3.0, 25.0, hdr_h - 6.0, "toggle_light")
        is_lt = th.is_light
        hov_lm = (st.hover_id == "toggle_light")
        lm_bg = th.accent2 if (is_lt or hov_lm) else th.card_bg
        self._fill_rrect(g, lm_x, top_y + 3.0, 25.0, hdr_h - 6.0, 12.5, lm_bg)
        self._stroke_rrect(g, lm_x, top_y + 3.0, 25.0, hdr_h - 6.0, 12.5, th.border, 1.0)
        if is_lt:
            self._draw_sun_icon(g, lm_x + 12.5, cy, 5.4, th.on_accent2)
        else:
            self._draw_moon_icon(g, lm_x + 12.5, cy, 5.2, th.on_accent2 if hov_lm else th.muted, lm_bg)

        # Center Soft Modern Nav Pill with Vector Icons (centered between Brand & Right Cluster!)
        tabs = ("Media", "Apps", "Shelf", "Timer", "System")
        nav_left = x + pad + brand_w + 8.0
        nav_right = lm_x - 8.0
        avail_nav = max(250.0, nav_right - nav_left)
        seg_w = min(346.0, avail_nav)
        seg_x = nav_left + (avail_nav - seg_w) * 0.5
        self._fill_rrect(g, seg_x, top_y, seg_w, hdr_h, 16.0, th.card_bg)
        self._stroke_rrect(g, seg_x, top_y, seg_w, hdr_h, 16.0, th.border, 1.0)
        tab_w = (seg_w - 8.0) / 5.0
        compact_nav = (tab_w < 61.0)
        tpos = float(st.tab) if st.tab_anim_pos < 0.0 else max(0.0, min(4.0, st.tab_anim_pos))
        if st.tab <= 4:
            ind_x = seg_x + 4.0 + tpos * tab_w
            self._fill_rrect(g, ind_x, top_y + 3.0, tab_w - 2.0, hdr_h - 6.0, 13.0, th.accent)
        for i, name in enumerate(tabs):
            tx = seg_x + 4.0 + i * tab_w
            ty = top_y + 3.0
            tw = tab_w - 2.0
            th_h = hdr_h - 6.0
            self._add_hit(tx, ty, tw, th_h, "tab", i)
            active = (st.tab == i)
            hov = (st.hover_id == "tab" and st.hover_index == i)
            if hov and not active:
                self._fill_rrect(g, tx, ty, tw, th_h, 13.0, th.panel)
            base_fg = th.text if hov else th.muted
            prox = max(0.0, 1.0 - abs(i - tpos)) if st.tab <= 4 else 0.0
            fg = _lerp_argb(base_fg, th.on_accent, prox)
            icon_cx = tx + (11.0 if compact_nav else 13.0)
            self._draw_tab_icon(g, i, icon_cx, cy, fg)
            txt_x = tx + (18.5 if compact_nav else 21.0)
            self._text(g, name, txt_x, ty, tw - (txt_x - tx) - 2.0, th_h, "tiny" if compact_nav else "smallb", fg, "left")
            if i == 2 and st.cfg and st.cfg.shelf_items:
                self._fill_circle(g, tx + tw - 8.5, ty + 8.0, 2.1, _lerp_argb(th.accent2_strong, th.on_accent, prox))

        # Hairline divider
        div_y = top_y + hdr_h + 10.0
        self._line(g, x + pad, div_y, x + w - pad, div_y, th.border, 1.0)

        bx, by = x + pad, div_y + 12.0
        bw, bh = w - pad * 2.0, (y + h - 16.0) - by

        prev_a = self._alpha_mul
        sv_tab = ctypes.c_uint32(0)
        has_sv_tab = False
        if st.tab_enter < 0.995:
            te = _ease_out_cubic(st.tab_enter)
            dx_slide = st.tab_dir * (1.0 - te) * 16.0
            gdiplus.GdipSaveGraphics(g, ctypes.byref(sv_tab))
            gdiplus.GdipTranslateWorldTransform(g, ctypes.c_float(dx_slide), ctypes.c_float(0.0), 0)
            self._alpha_mul = prev_a * _smoothstep(st.tab_enter)
            has_sv_tab = True
        try:
            if st.tab == 0:
                self._draw_media_tab(g, st, bx, by, bw, bh)
            elif st.tab == 1:
                self._draw_apps_tab(g, st, bx, by, bw, bh)
            elif st.tab == 2:
                self._draw_shelf_tab(g, st, bx, by, bw, bh)
            elif st.tab == 3:
                self._draw_timer_tab(g, st, bx, by, bw, bh)
            elif st.tab == 4:
                self._draw_system_tab(g, st, bx, by, bw, bh)
            elif st.tab == 5:
                self._draw_settings_tab(g, st, bx, by, bw, bh)
        finally:
            self._alpha_mul = prev_a
            if has_sv_tab:
                gdiplus.GdipRestoreGraphics(g, sv_tab)

    def _draw_media_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        has = bool(st.media and st.media.has_media)
        is_sp = bool(has and st.media and st.media.is_spotify)
        media_accent = 0xFF1DB954 if is_sp else th.accent_strong
        cy = y + h * 0.5

        # Left large Soft Modern artwork tile (responsive)
        art_sz = max(116.0, min(176.0, h - 72.0))
        ax, ay = x + 2.0, cy - art_sz * 0.5
        self._fill_rrect(g, ax - 3.0, ay + 6.0, art_sz + 6.0, art_sz + 2.0, 24.0, 0x14302418 if th.is_light else 0x38000000)
        if not (has and self._draw_rounded_art(g, st.media, ax, ay, art_sz, 22.0, media_accent)):
            # Soft Modern layered landscape gradient placeholder!
            cp = self._make_rrect_path(ax, ay, art_sz, art_sz, 22.0)
            gdiplus.GdipSaveGraphics(g, ctypes.byref(st_sv := ctypes.c_uint32(0)))
            gdiplus.GdipSetClipPath(g, cp, 1)
            lb = ctypes.c_void_p()
            p1, p2 = PointF(ax, ay), PointF(ax + art_sz * 0.4, ay + art_sz)
            gdiplus.GdipCreateLineBrush(ctypes.byref(p1), ctypes.byref(p2), self._col(th.accent2), self._col(th.accent), 3, ctypes.byref(lb))
            gdiplus.GdipFillRectangle(g, lb, ax, ay, art_sz, art_sz)
            gdiplus.GdipDeleteBrush(lb)
            self._fill_circle(g, ax + art_sz * 0.72, ay + art_sz * 0.28, 17.0, 0xEBFFF3D6)
            self._fill_circle(g, ax + art_sz * 0.26, ay + art_sz * 0.94, 58.0, _with_alpha(th.card_bg, 0.58))
            self._fill_circle(g, ax + art_sz * 0.80, ay + art_sz * 0.96, 62.0, _with_alpha(th.bg_bottom, 0.72))
            gdiplus.GdipDeletePath(cp)
            gdiplus.GdipRestoreGraphics(g, st_sv)
            if has and st.media and st.media.is_playing:
                self._draw_equalizer(g, ax + 44.0, ay + art_sz * 0.56, 38.0, 5, True, st.media.audio_peak, st.anim_time, 0xFFFFFFFF)
            else:
                self._draw_music_icon(g, ax + art_sz * 0.5, ay + art_sz * 0.5, 18.0, th.on_accent)
            self._stroke_rrect(g, ax + 0.5, ay + 0.5, art_sz - 1.0, art_sz - 1.0, 21.5, th.border, 1.0)

        rx = ax + art_sz + 22.0
        rw = (x + w) - rx

        ctl_y = max(y + 158.0, y + h - 34.0)
        prog_y = ctl_y - 51.0
        if has and st.media:
            eyebrow = "NOW PLAYING \u00b7 SPOTIFY" if is_sp else f"NOW PLAYING \u00b7 {st.media.app_name.upper()}"
            self._text(g, eyebrow, rx, y + 2.0, rw - 114.0, 14.0, "tiny", 0xFF1DB954 if is_sp else th.faint, "left")
            self._text(g, st.media.title, rx, y + 16.0, rw - 114.0, 25.0, "big_title", th.text, "left")
            sub = f"{st.media.artist} \u00b7 {st.media.album}" if (st.media.album and st.media.album.lower() != st.media.title.lower()) else (st.media.artist or "Playing")
            self._text(g, sub, rx, y + 41.0, rw - 114.0, 16.0, "sub", th.muted, "left")

            # Circular Heart (elastic pop + expanding ripple!) + Notch Pin + Equalizer
            act_y = y + 10.0
            like_x = x + w - 104.0
            self._add_hit(like_x, act_y, 32.0, 32.0, "media_like")
            hov_lk = (st.hover_id == "media_like")
            lk_bg = th.accent2 if st.media_liked else (th.panel if hov_lk else th.card_bg)
            if st.heart_ripple > 0.01:
                rr = 14.0 + st.heart_ripple * 11.5
                ra = (1.0 - st.heart_ripple) * 0.65
                self._stroke_circle(g, like_x + 16.0, act_y + 16.0, rr, _with_alpha(0xFFE86A5E, ra), 1.8)
            self._fill_circle(g, like_x + 16.0, act_y + 16.0, 16.0, lk_bg)
            self._stroke_circle(g, like_x + 16.0, act_y + 16.0, 15.5, th.border, 1.0)
            lk_col = 0xFFE86A5E if st.media_liked else (th.text if hov_lk else th.faint)
            self._draw_heart_icon(g, like_x + 16.0, act_y + 16.0, 12.5 * max(0.7, min(1.5, st.heart_scale)), st.media_liked, lk_col)

            mpin_x = x + w - 66.0
            self._add_hit(mpin_x, act_y + 2.0, 28.0, 28.0, "lyrics_pin")
            hov_mp = (st.hover_id == "lyrics_pin")
            if st.lyrics_pinned or hov_mp:
                self._fill_circle(g, mpin_x + 14.0, act_y + 16.0, 14.0, th.accent_soft if st.lyrics_pinned else th.panel)
            mp_col = media_accent if st.lyrics_pinned else (th.text if hov_mp else th.faint)
            self._draw_pin_icon(g, mpin_x + 14.0, act_y + 16.0, 5.0, st.lyrics_pinned, mp_col)

            self._draw_equalizer(g, x + w - 32.0, act_y + 16.0, 19.0, 5, st.media.is_playing, st.media.audio_peak, st.anim_time, media_accent)

            # Soft Modern Lyric Card with left gradient accent bar (accent2 -> accent)
            if st.cfg and st.cfg.show_lyrics:
                ly_box_y = y + 63.0
                ly_h = max(48.0, prog_y - ly_box_y - 12.0)
                self._fill_rrect(g, rx, ly_box_y, rw, ly_h, 15.0, th.card_bg)
                self._stroke_rrect(g, rx, ly_box_y, rw, ly_h, 15.0, th.card_border, 1.0)
                cp_bar = self._make_rrect_path(rx + 0.5, ly_box_y + 2.0, 4.5, ly_h - 4.0, 2.2)
                blb = ctypes.c_void_p()
                bp1, bp2 = PointF(rx, ly_box_y), PointF(rx, ly_box_y + ly_h)
                gdiplus.GdipCreateLineBrush(ctypes.byref(bp1), ctypes.byref(bp2), self._col(th.accent2), self._col(th.accent), 3, ctypes.byref(blb))
                gdiplus.GdipFillPath(g, blb, cp_bar)
                gdiplus.GdipDeleteBrush(blb)
                gdiplus.GdipDeletePath(cp_bar)

                lyr = st.media.lyrics
                if lyr.found and lyr.current_line:
                    has_off = (abs(lyr.sync_offset) >= 0.1)
                    badge = (f"{lyr.sync_offset:+.1f}s".replace(".0s", "s")) if has_off else ("SYNC" if lyr.synced else "AUTO")
                    grp_w, grp_h = 76.0, 17.0
                    gx = rx + rw - grp_w - 8.0
                    ly_inner_top = ly_box_y + max(0.0, (ly_h - 48.0) * 0.5)
                    gy = ly_inner_top + 6.0
                    self._fill_rrect(g, gx, gy, grp_w, grp_h, 8.0, th.panel)
                    if has_off:
                        self._stroke_rrect(g, gx, gy, grp_w, grp_h, 8.0, _with_alpha(media_accent, 0.55), 0.9)
                    self._add_hit(gx, gy - 2.0, 17.0, grp_h + 4.0, "lyrics_back")
                    self._add_hit(gx + 17.0, gy - 2.0, 42.0, grp_h + 4.0, "lyrics_reset")
                    self._add_hit(gx + 59.0, gy - 2.0, 17.0, grp_h + 4.0, "lyrics_fwd")
                    self._add_hit(rx, ly_box_y, rw, ly_h, "lyrics_box")
                    if st.hover_id == "lyrics_back":
                        self._fill_rrect(g, gx + 1.0, gy + 1.0, 15.0, grp_h - 2.0, 6.0, th.card_bg2)
                    elif st.hover_id == "lyrics_fwd":
                        self._fill_rrect(g, gx + 60.0, gy + 1.0, 15.0, grp_h - 2.0, 6.0, th.card_bg2)
                    self._text(g, "\u2039", gx, gy - 0.5, 17.0, grp_h, "smallb",
                               th.text if st.hover_id == "lyrics_back" else th.muted, "center")
                    self._text(g, badge, gx + 17.0, gy, 42.0, grp_h, "tiny",
                               media_accent if has_off else th.muted, "center")
                    self._text(g, "\u203a", gx + 59.0, gy - 0.5, 17.0, grp_h, "smallb",
                               th.text if st.hover_id == "lyrics_fwd" else th.muted, "center")
                    self._draw_lyric_text(g, "exp_cur", lyr.current_line, rx + 15.0, ly_inner_top + 4.0, rw - 106.0, 22.0,
                                          th.text, st.anim_time, st.media.is_playing, "lyric", "lyric_sm", allow_marquee=True)
                    nxt = lyr.next_line or lyr.prev_line
                    if nxt:
                        self._draw_lyric_text(g, "exp_nxt", nxt, rx + 15.0, ly_inner_top + 25.0, rw - 26.0, 17.0,
                                              th.muted, st.anim_time, st.media.is_playing, "small", "small_sm", allow_marquee=False)
                elif lyr.loading:
                    self._text(g, "\u266a  Finding lyrics\u2026", rx + 15.0, ly_box_y, rw - 24.0, ly_h, "bold", th.muted, "left")
                else:
                    self._text(g, "\u266a  No lyrics available", rx + 15.0, ly_box_y, rw - 24.0, ly_h, "bold", th.faint, "left")

            # Full-width Soft Modern Seek / Progress Bar + MM:SS below
            dur = st.media.duration_sec
            pos = max(0.0, min(dur, st.media.position_sec)) if dur > 1.0 else max(0.0, st.media.position_sec)
            self._fill_rrect(g, rx, prog_y, rw, 5.0, 2.5, th.panel)
            if dur > 1.0:
                pfw = rw * max(0.0, min(1.0, pos / dur))
                if pfw > 2.0:
                    self._fill_rrect(g, rx, prog_y, pfw, 5.0, 2.5, media_accent)
                self._fill_circle(g, rx + pfw, prog_y + 2.5, 5.0, media_accent)
            self._text(g, _fmt_mmss(pos), rx, prog_y + 8.0, 40.0, 14.0, "tiny", th.muted, "left")
            self._text(g, _fmt_mmss(dur) if dur > 1.0 else "--:--", rx + rw - 40.0, prog_y + 8.0, 40.0, 14.0, "tiny", th.muted, "right")
        else:
            self._text(g, "MEDIA CONTROLS", rx, y + 16.0, rw, 14.0, "tiny", th.faint, "left")
            self._text(g, "Nothing playing right now", rx, y + 32.0, rw, 26.0, "big_title", th.text, "left")
            self._text(g, "Play Spotify, YouTube, or VLC \u2014 controls, equalizer & lyrics work live.", rx, y + 60.0, rw, 18.0, "sub", th.muted, "left")

        # Transport Controls + Scrollable Volume Slider

        def circle_btn(cx: float, rad: float, hid: str, primary: bool):
            self._add_hit(cx - rad, ctl_y - rad, rad * 2.0, rad * 2.0, hid)
            hov = (st.hover_id == hid)
            if primary:
                self._fill_circle(g, cx, ctl_y + 3.0, rad, 0x20000000 if th.is_light else 0x38000000)
                self._fill_circle(g, cx, ctl_y, rad, _with_alpha(th.accent, 0.92) if hov else th.accent)
            elif hov:
                self._fill_circle(g, cx, ctl_y, rad, th.card_bg)

        px = rx + 18.0
        circle_btn(px, 16.0, "media_prev", False)
        self._fill_rrect(g, px - 6.0, ctl_y - 5.5, 2.4, 11.0, 1.0, th.text)
        p = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p))
        gdiplus.GdipAddPathLine(p, px - 2.2, ctl_y, px + 6.0, ctl_y - 5.8)
        gdiplus.GdipAddPathLine(p, px + 6.0, ctl_y - 5.8, px + 6.0, ctl_y + 5.8)
        gdiplus.GdipClosePathFigure(p)
        gdiplus.GdipFillPath(g, self._brush(th.text), p)
        gdiplus.GdipDeletePath(p)

        plx = rx + 64.0
        circle_btn(plx, 22.0 * max(0.82, min(1.18, st.play_scale)), "media_toggle", True)
        if has and st.media and st.media.is_playing:
            self._fill_rrect(g, plx - 5.5, ctl_y - 7.0, 3.8, 14.0, 1.3, th.on_accent)
            self._fill_rrect(g, plx + 1.7, ctl_y - 7.0, 3.8, 14.0, 1.3, th.on_accent)
        else:
            p2 = ctypes.c_void_p()
            gdiplus.GdipCreatePath(0, ctypes.byref(p2))
            gdiplus.GdipAddPathLine(p2, plx - 4.5, ctl_y - 7.2, plx + 7.6, ctl_y)
            gdiplus.GdipAddPathLine(p2, plx + 7.6, ctl_y, plx - 4.5, ctl_y + 7.2)
            gdiplus.GdipClosePathFigure(p2)
            gdiplus.GdipFillPath(g, self._brush(th.on_accent), p2)
            gdiplus.GdipDeletePath(p2)

        nx = rx + 110.0
        circle_btn(nx, 16.0, "media_next", False)
        self._fill_rrect(g, nx + 3.8, ctl_y - 5.5, 2.4, 11.0, 1.0, th.text)
        p3 = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p3))
        gdiplus.GdipAddPathLine(p3, nx + 2.2, ctl_y, nx - 6.0, ctl_y - 5.8)
        gdiplus.GdipAddPathLine(p3, nx - 6.0, ctl_y - 5.8, nx - 6.0, ctl_y + 5.8)
        gdiplus.GdipClosePathFigure(p3)
        gdiplus.GdipFillPath(g, self._brush(th.text), p3)
        gdiplus.GdipDeletePath(p3)

        vx = nx + 38.0
        self._add_hit(vx - 4.0, ctl_y - 14.0, 26.0, 28.0, "media_mute")
        self._draw_speaker_icon(g, vx + 9.0, ctl_y, 14.5, st.muted, th.muted)

        bar_x = vx + 28.0
        bar_w = (x + w - 40.0) - bar_x
        self._last_vol_bar = (bar_x, bar_x + bar_w)
        self._add_hit(bar_x - 4.0, ctl_y - 12.0, bar_w + 8.0, 24.0, "media_vol")
        self._fill_rrect(g, bar_x, ctl_y - 3.0, bar_w, 6.0, 3.0, th.panel)
        pct = 0.0 if st.muted else max(0.0, min(100.0, st.volume_pct))
        vw = bar_w * pct / 100.0
        if vw > 1.0:
            self._fill_rrect(g, bar_x, ctl_y - 3.0, vw, 6.0, 3.0, th.accent_strong)
        self._fill_circle(g, bar_x + vw, ctl_y, 5.2, th.accent_strong)
        self._add_hit(x + w - 38.0, ctl_y - 12.0, 38.0, 24.0, "media_vol_pct")
        self._text(g, f"{round(pct)}%", x + w - 36.0, ctl_y - 10.0, 36.0, 20.0, "smallb", th.muted, "right")

    def _hicon_to_pargb_bitmap(self, hicon: wt.HICON, size: int = 48):
        """Reconstruct exact premultiplied alpha from any Windows HICON via dual black/white DrawIconEx."""
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = size
        bmi.bmiHeader.biHeight = -size
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0

        sdc = user32.GetDC(None)
        dc0 = ctypes.c_void_p(gdi32.CreateCompatibleDC(sdc))
        dc1 = ctypes.c_void_p(gdi32.CreateCompatibleDC(sdc))
        user32.ReleaseDC(None, sdc)
        bits0 = ctypes.c_void_p()
        bits1 = ctypes.c_void_p()
        hbmp0 = ctypes.c_void_p(gdi32.CreateDIBSection(dc0, ctypes.byref(bmi), 0, ctypes.byref(bits0), None, 0))
        hbmp1 = ctypes.c_void_p(gdi32.CreateDIBSection(dc1, ctypes.byref(bmi), 0, ctypes.byref(bits1), None, 0))
        if not (dc0.value and dc1.value and hbmp0.value and hbmp1.value and bits0.value and bits1.value):
            for hbm in (hbmp0, hbmp1):
                if hbm.value:
                    gdi32.DeleteObject(hbm)
            for dc in (dc0, dc1):
                if dc.value:
                    gdi32.DeleteDC(dc)
            return None, None

        old0 = ctypes.c_void_p(gdi32.SelectObject(dc0, hbmp0))
        old1 = ctypes.c_void_p(gdi32.SelectObject(dc1, hbmp1))
        nbytes = size * size * 4
        ctypes.memset(bits0.value, 0x00, nbytes)
        ctypes.memset(bits1.value, 0xFF, nbytes)
        user32.DrawIconEx(dc0, 0, 0, hicon, size, size, 0, None, 3)  # DI_NORMAL
        user32.DrawIconEx(dc1, 0, 0, hicon, size, size, 0, None, 3)  # DI_NORMAL

        raw0 = ctypes.string_at(bits0.value, nbytes)
        raw1 = ctypes.string_at(bits1.value, nbytes)
        out = (ctypes.c_ubyte * nbytes)()
        for i in range(0, nbytes, 4):
            b0, g0, r0 = raw0[i], raw0[i + 1], raw0[i + 2]
            b1, g1, r1 = raw1[i], raw1[i + 1], raw1[i + 2]
            diff = ((r1 - r0) + (g1 - g0) + (b1 - b0)) // 3
            if diff < 0:
                diff = 0
            elif diff > 255:
                diff = 255
            a = 255 - diff
            if a == 0:
                out[i] = out[i + 1] = out[i + 2] = out[i + 3] = 0
            else:
                out[i] = b0 if b0 < a else a
                out[i + 1] = g0 if g0 < a else a
                out[i + 2] = r0 if r0 < a else a
                out[i + 3] = a

        gdi32.SelectObject(dc0, old0)
        gdi32.SelectObject(dc1, old1)
        gdi32.DeleteObject(hbmp0)
        gdi32.DeleteObject(hbmp1)
        gdi32.DeleteDC(dc0)
        gdi32.DeleteDC(dc1)

        bmp = ctypes.c_void_p()
        # PixelFormat32bppPARGB = 0x000E200B
        if gdiplus.GdipCreateBitmapFromScan0(size, size, size * 4, 0x000E200B, out, ctypes.byref(bmp)) == 0 and bmp.value:
            return bmp, out
        return None, None

    def _get_app_icon_bitmap(self, app_path: str) -> Optional[ctypes.c_void_p]:
        if app_path in self._icon_cache:
            return self._icon_cache[app_path]

        hicon = wt.HICON(0)
        try:
            lo = app_path.lower()
            if lo.startswith("ms-settings"):
                sys_set = os.path.expandvars(r"%SystemRoot%\ImmersiveControlPanel\SystemSettings.exe")
                if os.path.exists(sys_set):
                    user32.PrivateExtractIconsW(sys_set, 0, 48, 48, ctypes.byref(hicon), None, 1, 0)
                if not hicon.value:
                    user32.PrivateExtractIconsW(r"C:\Windows\System32\shell32.dll", 316, 48, 48, ctypes.byref(hicon), None, 1, 0)
            else:
                resolved = os.path.expandvars(app_path)
                if not os.path.exists(resolved):
                    found = shutil.which(resolved)
                    if found:
                        resolved = found
                    elif os.path.exists(os.path.join(r"C:\Windows", resolved)):
                        resolved = os.path.join(r"C:\Windows", resolved)
                    elif os.path.exists(os.path.join(r"C:\Windows\System32", resolved)):
                        resolved = os.path.join(r"C:\Windows\System32", resolved)
                if os.path.exists(resolved):
                    user32.PrivateExtractIconsW(resolved, 0, 48, 48, ctypes.byref(hicon), None, 1, 0)
                    if not hicon.value:
                        sfi = SHFILEINFOW()
                        if shell32.SHGetFileInfoW(resolved, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x100) and sfi.hIcon:
                            hicon = wt.HICON(sfi.hIcon)
                    if not hicon.value:
                        shell32.ExtractIconExW(resolved, 0, ctypes.byref(hicon), None, 1)

            if hicon.value:
                bmp, buf = self._hicon_to_pargb_bitmap(hicon, 48)
                user32.DestroyIcon(hicon)
                if bmp and bmp.value:
                    self._icon_cache[app_path] = bmp
                    self._icon_bufs[app_path] = buf
                    return bmp
        except Exception:
            if hicon.value:
                user32.DestroyIcon(hicon)

        self._icon_cache[app_path] = None
        return None

    def _draw_apps_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        self._text(g, "Click \u00d7 to remove an app" if st.apps_edit else "Click any app to launch",
                   x, y, w - 150.0, 26.0, "sub", th.muted, "left")

        self._add_hit(x + w - 134.0, y, 66.0, 26.0, "app_add")
        self._fill_rrect(g, x + w - 134.0, y, 66.0, 26.0, 13.0, _with_alpha(th.accent2, 0.90) if st.hover_id == "app_add" else th.accent2)
        self._text(g, "+ Add", x + w - 134.0, y, 66.0, 26.0, "smallb", th.on_accent2, "center")

        self._add_hit(x + w - 60.0, y, 60.0, 26.0, "app_edit")
        ed_bg = th.accent if st.apps_edit else (th.panel if st.hover_id == "app_edit" else th.card_bg)
        self._fill_rrect(g, x + w - 60.0, y, 60.0, 26.0, 13.0, ed_bg)
        self._stroke_rrect(g, x + w - 60.0, y, 60.0, 26.0, 13.0, th.border, 1.0)
        self._text(g, "Done" if st.apps_edit else "Edit", x + w - 60.0, y, 60.0, 26.0, "smallb",
                   th.on_accent if st.apps_edit else th.text, "center")

        if not st.cfg:
            return
        tile_bgs = (th.accent, th.accent2, 0xFFFFF1DC)
        tile_fgs = (th.on_accent, th.on_accent2, 0xFF8A6A3B)
        cols, gap = 4, 11.0
        gt = y + 36.0
        tw = (w - gap * (cols - 1)) / cols
        th_h = (h - 36.0 - gap) * 0.5
        for i, app in enumerate(st.cfg.pinned_apps[:8]):
            r, c = divmod(i, cols)
            tx, ty = x + c * (tw + gap), gt + r * (th_h + gap)
            hov = (st.hover_id == "app_tile" and st.hover_index == i)
            lift = st.app_lifts[i] if i < len(st.app_lifts) else (1.0 if hov else 0.0)
            lift_y = 3.0 * lift
            self._draw_soft_card(g, tx, ty - lift_y, tw, th_h, 18.0, th)
            if lift > 0.02:
                self._stroke_rrect(g, tx + 0.5, ty - lift_y + 0.5, tw - 1.0, th_h - 1.0, 17.5,
                                   _with_alpha(th.accent_strong, 0.90 * lift), 1.4)

            tbg = tile_bgs[i % 3]
            tfg = tile_fgs[i % 3]
            box_sz = 38.0
            base_ico = 28.0 if th_h >= 84.0 else 26.0
            ico_sz = base_ico * (1.0 + 0.08 * lift)
            by = ty + th_h * 0.5 - box_sz * 0.5 - lift_y
            icon_bmp = self._get_app_icon_bitmap(app.path)
            if icon_bmp and icon_bmp.value:
                tint_bg = _with_alpha(tbg, 0.42 if th.is_light else 0.20)
                self._fill_rrect(g, tx + 11.0, by, box_sz, box_sz, 12.0, tint_bg)
                self._stroke_rrect(g, tx + 11.0, by, box_sz, box_sz, 12.0, th.border, 0.9)
                pad_i = (box_sz - ico_sz) * 0.5
                gdiplus.GdipSetInterpolationMode(g, 7)
                self._draw_image_rect(g, icon_bmp, tx + 11.0 + pad_i, by + pad_i, ico_sz, ico_sz)
            else:
                self._fill_rrect(g, tx + 11.0, by, box_sz, box_sz, 12.0, tbg)
                self._text(g, app.name[:1].upper(), tx + 11.0, by, box_sz, box_sz, "bold", tfg, "center")
            self._text(g, app.name, tx + 57.0, ty - lift_y, tw - 65.0, th_h, "bold", th.text, "left")

            if st.apps_edit:
                self._add_hit(tx + tw - 22.0, ty + 5.0, 18.0, 18.0, "app_remove", i)
                self._fill_circle(g, tx + tw - 13.0, ty + 14.0, 8.0, 0xFFE11D48)
                self._text(g, "\u00d7", tx + tw - 22.0, ty + 5.0, 18.0, 18.0, "smallb", 0xFFFFFFFF, "center")
            else:
                self._add_hit(tx, ty, tw, th_h, "app_tile", i)

    def save_hbitmap_to_png(self, hbm: int, out_path: str) -> bool:
        if not hbm:
            return False
        bmp = ctypes.c_void_p()
        if gdiplus.GdipCreateBitmapFromHBITMAP(ctypes.c_void_p(hbm), None, ctypes.byref(bmp)) != 0 or not bmp.value:
            return False
        try:
            return gdiplus.GdipSaveImageToFile(bmp, out_path, ctypes.byref(_PNG_CLSID), None) == 0
        finally:
            gdiplus.GdipDisposeImage(bmp)

    def load_image_as_hbitmap(self, img_path: str) -> int:
        if not img_path or not os.path.exists(img_path):
            return 0
        bmp = ctypes.c_void_p()
        if gdiplus.GdipLoadImageFromFile(img_path, ctypes.byref(bmp)) != 0 or not bmp.value:
            return 0
        try:
            hbm = ctypes.c_void_p()
            if gdiplus.GdipCreateHBITMAPFromBitmap(bmp, ctypes.byref(hbm), 0xFF000000) == 0 and hbm.value:
                return int(hbm.value)
            return 0
        finally:
            gdiplus.GdipDisposeImage(bmp)

    def _get_image_thumb(self, path: str) -> Optional[ctypes.c_void_p]:
        if not path or not os.path.exists(path):
            return None
        if os.path.splitext(path)[1].lower() not in _IMG_EXTS:
            return None
        if path in self._thumb_cache:
            return self._thumb_cache[path]
        if len(self._thumb_cache) >= 16:
            old_k = next(iter(self._thumb_cache))
            old_img = self._thumb_cache.pop(old_k)
            if old_img and old_img.value:
                gdiplus.GdipDisposeImage(old_img)
        img = ctypes.c_void_p()
        if gdiplus.GdipLoadImageFromFile(path, ctypes.byref(img)) == 0 and img.value:
            self._thumb_cache[path] = img
            return img
        self._thumb_cache[path] = None
        return None

    def _draw_copy_icon(self, g, cx: float, cy: float, color: int, bg_fill: int = 0xFF141822) -> None:
        self._stroke_rrect(g, cx - 2.2, cy - 4.8, 6.2, 7.0, 1.4, color, 1.2)
        self._fill_rrect(g, cx - 4.5, cy - 2.2, 6.2, 7.0, 1.4, bg_fill)
        self._stroke_rrect(g, cx - 4.5, cy - 2.2, 6.2, 7.0, 1.4, color, 1.2)

    def _draw_shelf_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        items = st.cfg.shelf_items if st.cfg else []
        if not items:
            self._fill_rrect(g, x, y + 4.0, w, h - 8.0, 22.0, _with_alpha(th.card_bg, 0.55 if th.is_light else 0.14))
            self._draw_dashed_rrect(g, x + 1.0, y + 5.0, w - 2.0, h - 10.0, 21.0, _with_alpha(th.faint, 0.72), 1.6)
            cy = y + h * 0.5
            cx = x + w * 0.5
            self._fill_rrect(g, cx - 24.0, cy - 52.0, 48.0, 48.0, 16.0, th.accent2)
            self._draw_drop_icon(g, cx, cy - 28.0, 12.0, th.on_accent2)
            self._text(g, "Drop files or copy images", x, cy + 8.0, w, 24.0, "big_title", th.text, "center")
            self._text(g, "Drag any file or paste a screenshot \u00b7 Click saved items to open",
                       x + 20.0, cy + 34.0, w - 40.0, 20.0, "small", th.muted, "center")
            return

        n = len(items)
        self._text(g, f"{n} item{'s' if n != 1 else ''} on shelf \u00b7 Click to open", x, y, w - 80.0, 24.0, "sub", th.muted, "left")
        self._add_hit(x + w - 66.0, y, 66.0, 24.0, "shelf_clear")
        self._fill_rrect(g, x + w - 66.0, y, 66.0, 24.0, 12.0,
                         0x35EF4444 if st.hover_id == "shelf_clear" else th.card_bg)
        self._stroke_rrect(g, x + w - 66.0, y, 66.0, 24.0, 12.0, th.border, 1.0)
        self._text(g, "Clear", x + w - 66.0, y, 66.0, 24.0, "smallb",
                   0xFFFF453A if st.hover_id == "shelf_clear" else th.text, "center")

        cols, gap = 2, 10.0
        top = y + 32.0
        tw = (w - gap) * 0.5
        th_h = 48.0
        max_rows = max(3, int((h - 34.0) // 56.0))
        for i, it in enumerate(items[:max_rows * 2]):
            r, c = divmod(i, cols)
            tx, ty = x + c * (tw + gap), top + r * (th_h + gap)
            is_img = (not it.is_dir) and (os.path.splitext(it.full_path)[1].lower() in _IMG_EXTS)
            hov = (st.hover_id == "shelf_item" and st.hover_index == i)
            self._draw_soft_card(g, tx, ty, tw, th_h, 16.0, th)
            if hov:
                self._stroke_rrect(g, tx + 0.5, ty + 0.5, tw - 1.0, th_h - 1.0, 15.5, th.accent_strong, 1.3)
            if is_img:
                self._add_hit(tx + tw - 50.0, ty + 11.0, 22.0, 26.0, "shelf_copy", i)
            self._add_hit(tx + tw - 25.0, ty + 11.0, 20.0, 26.0, "shelf_remove", i)
            self._add_hit(tx, ty, tw - (50.0 if is_img else 26.0), th_h, "shelf_item", i)

            if is_img:
                thumb = self._get_image_thumb(it.full_path)
                if thumb and thumb.value:
                    state = ctypes.c_uint32(0)
                    gdiplus.GdipSaveGraphics(g, ctypes.byref(state))
                    cp = self._make_rrect_path(tx + 7.0, ty + 7.0, 34.0, 34.0, 9.0)
                    gdiplus.GdipSetClipPath(g, cp, 1)
                    gdiplus.GdipSetInterpolationMode(g, 7)
                    self._draw_image_rect(g, thumb, tx + 7.0, ty + 7.0, 34.0, 34.0)
                    gdiplus.GdipDeletePath(cp)
                    gdiplus.GdipRestoreGraphics(g, state)
                    self._stroke_rrect(g, tx + 7.0, ty + 7.0, 34.0, 34.0, 9.0, th.border, 0.9)
                else:
                    self._fill_rrect(g, tx + 7.0, ty + 7.0, 34.0, 34.0, 9.0, th.accent_soft)
                    self._text(g, "IMG", tx + 7.0, ty + 7.0, 34.0, 34.0, "tiny", th.accent_strong, "center")
                txt_x, txt_w = tx + 48.0, tw - 98.0
                meta = "Image \u00b7 " + format_bytes(it.size_bytes)
                cp_hov = (st.hover_id == "shelf_copy" and st.hover_index == i)
                if cp_hov:
                    self._fill_rrect(g, tx + tw - 50.0, ty + 13.0, 22.0, 22.0, 7.0, th.accent_soft)
                self._draw_copy_icon(g, tx + tw - 39.0, ty + 24.0, th.accent_strong if cp_hov else th.muted, th.card_bg)
            else:
                tbg = th.accent2 if it.is_dir else th.accent
                tfg = th.on_accent2 if it.is_dir else th.on_accent
                self._fill_rrect(g, tx + 8.0, ty + 9.0, 30.0, 30.0, 10.0, tbg)
                self._text(g, "D" if it.is_dir else "F", tx + 8.0, ty + 9.0, 30.0, 30.0, "smallb", tfg, "center")
                txt_x, txt_w = tx + 46.0, tw - 74.0
                meta = "Folder" if it.is_dir else format_bytes(it.size_bytes)

            self._text(g, it.name, txt_x, ty + 7.0, txt_w, 18.0, "bold", th.text, "left")
            self._text(g, meta, txt_x, ty + 25.0, txt_w, 16.0, "tiny", th.muted, "left")
            rm_col = 0xFFFF453A if (st.hover_id == "shelf_remove" and st.hover_index == i) else th.faint
            self._text(g, "\u00d7", tx + tw - 25.0, ty + 11.0, 20.0, 26.0, "bold", rm_col, "center")

    def _draw_timer_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.timer:
            return
        th = self._get_th(st)
        cx, cy, rad = x + max(100.0, min(140.0, w * 0.18)), y + h * 0.5, max(58.0, min(92.0, h * 0.34))
        self._stroke_circle(g, cx, cy, rad, th.card_bg, 10.0)
        self._stroke_circle(g, cx, cy, rad, th.border, 1.0)

        frac = (st.timer.remaining_sec / st.timer.total_sec) if st.timer.total_sec > 0 else 0.0
        ring_col = th.accent2_strong if st.timer.focus_mode and not st.timer.on_break else th.accent_strong
        if frac > 0.005:
            pen = ctypes.c_void_p()
            gdiplus.GdipCreatePen1(self._col(ring_col), ctypes.c_float(10.0), 2, ctypes.byref(pen))
            gdiplus.GdipSetPenStartCap(pen, 2)
            gdiplus.GdipSetPenEndCap(pen, 2)
            gdiplus.GdipDrawArc(g, pen, cx - rad, cy - rad, rad * 2.0, rad * 2.0, -90.0, 360.0 * min(1.0, frac))
            gdiplus.GdipDeletePen(pen)

        t_str = f"{st.timer.remaining_sec // 60:02d}:{st.timer.remaining_sec % 60:02d}"
        self._text(g, t_str, cx - 60.0, cy - 26.0, 120.0, 36.0, "ring_time", th.text, "center")
        lbl = (("Break time" if st.timer.on_break else "Focus mode") if st.timer.focus_mode else "Focusing\u2026") if st.timer.running else (
            "Paused" if st.timer.remaining_sec > 0 else "Pick a time")
        self._text(g, lbl, cx - 54.0, cy + 14.0, 108.0, 18.0, "smallb", th.muted, "center")

        rx = cx + rad + 38.0
        right_w = (x + w - 4.0) - rx
        top_blk = cy - 64.0
        self._text(g, "QUICK PRESETS", rx, top_blk, right_w, 16.0, "tiny", th.faint, "left")
        px, py = rx, top_blk + 24.0
        pgap = 9.0
        unit_w = max(44.0, (right_w - pgap * 4.0) / 5.8)
        for i, pl in enumerate(("1m", "5m", "10m", "25m", "Focus 25/5")):
            pw = (right_w - (px - rx)) if i == 4 else unit_w
            self._add_hit(px, py, pw, 40.0, "timer_preset", i)
            hov = (st.hover_id == "timer_preset" and st.hover_index == i)
            is_sel = ((i == 4 and st.timer.focus_mode) or
                      (i < 4 and not st.timer.focus_mode and st.timer.total_sec == (60, 300, 600, 1500)[i]))
            bg = th.accent2 if is_sel else (th.panel if hov else th.card_bg)
            self._fill_rrect(g, px, py, pw, 40.0, 14.0, bg)
            if not is_sel:
                self._stroke_rrect(g, px, py, pw, 40.0, 14.0, th.border, 1.0)
            self._text(g, pl, px, py, pw, 40.0, "smallb", th.on_accent2 if is_sel else th.text, "center")
            px += pw + pgap

        ay = py + 62.0
        self._add_hit(rx, ay, 104.0, 44.0, "timer_reset")
        self._fill_rrect(g, rx, ay, 104.0, 44.0, 22.0, th.panel if st.hover_id == "timer_reset" else th.card_bg)
        self._stroke_rrect(g, rx, ay, 104.0, 44.0, 22.0, th.border, 1.0)
        self._text(g, "Reset", rx, ay, 104.0, 44.0, "bold", th.text, "center")

        go_w = (x + w - 4.0) - (rx + 116.0)
        self._add_hit(rx + 116.0, ay, go_w, 44.0, "timer_start")
        go_col = th.accent2 if st.timer.running else th.accent
        go_fg = th.on_accent2 if st.timer.running else th.on_accent
        self._fill_rrect(g, rx + 116.0, ay, go_w, 44.0, 22.0,
                         _with_alpha(go_col, 0.92) if st.hover_id == "timer_start" else go_col)
        self._text(g, "Pause" if st.timer.running else "Start Timer", rx + 116.0, ay, go_w, 44.0, "bold", go_fg, "center")

    def _draw_system_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        gap = 12.0
        tw = w - gap * 2.0
        c1w, c2w, c3w = tw * 0.40, tw * 0.27, tw * 0.33
        c1x, c2x, c3x = x, x + c1w + gap, x + c1w + gap + c2w + gap

        for cx, cw in ((c1x, c1w), (c2x, c2w), (c3x, c3w)):
            self._draw_soft_card(g, cx, y, cw, h, 20.0, th)

        # === CARD 1: LIVE WI-FI ACTIVITY + WEATHER ===
        if st.sys:
            net = st.sys.net
            conn = net.link_type != "none"
            wcol = 0xFFFF453A if not conn else (th.accent_strong if net.internet_connected else 0xFFF59E0B)
            self._draw_wifi_icon(g, c1x + 22.0, y + 23.0, 14.0, net.signal_quality, conn, wcol)
            ntitle = "Disconnected" if not conn else (net.ssid or ("Wi-Fi" if net.link_type == "wifi" else "Ethernet"))
            self._text(g, ntitle, c1x + 36.0, y + 12.0, c1w - 92.0, 22.0, "bold", th.text, "left")

            sig_str = "Offline" if not conn else (f"{net.signal_quality}%" if net.link_type == "wifi" else "LAN")
            self._text(g, sig_str, c1x + c1w - 56.0, y + 12.0, 42.0, 22.0, "bold", th.text, "right")

            rx_col = th.accent_strong if th.is_light else th.accent
            tx_col = th.accent2_strong if (th.is_light or th.name == "Dark") else th.accent2
            self._text(g, "\u2193 " + format_speed(net.rx_bps), c1x + 14.0, y + 38.0, c1w * 0.50, 18.0, "bold", rx_col, "left")
            self._text(g, "\u2191 " + format_speed(net.tx_bps), c1x + c1w * 0.45, y + 38.0, c1w * 0.55 - 14.0, 18.0, "bold", tx_col, "right")

            # Live 28-sample Wi-Fi Sparkline (responsive height)
            spx, spy, spw, sph = c1x + 14.0, y + 60.0, c1w - 28.0, max(44.0, h - 160.0)
            hist = net.history
            n_pts = len(hist)
            max_v = max(24.0, max(hist) if hist else 24.0)
            sx0, sw = spx + 2.0, spw - 4.0
            sy_bot, sh = spy + sph - 4.0, sph - 10.0

            pts = []
            for i in range(n_pts):
                v = hist[(net.history_head + i) % n_pts]
                norm = max(0.0, min(1.0, v / max_v))
                pts.append((sx0 + sw * (i / max(1, n_pts - 1)), sy_bot - norm * sh))

            if len(pts) >= 2:
                fp = ctypes.c_void_p()
                lp = ctypes.c_void_p()
                gdiplus.GdipCreatePath(0, ctypes.byref(fp))
                gdiplus.GdipCreatePath(0, ctypes.byref(lp))
                gdiplus.GdipAddPathLine(fp, pts[0][0], sy_bot, pts[0][0], pts[0][1])
                for i in range(len(pts) - 1):
                    gdiplus.GdipAddPathLine(lp, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
                    gdiplus.GdipAddPathLine(fp, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
                gdiplus.GdipAddPathLine(fp, pts[-1][0], pts[-1][1], pts[-1][0], sy_bot)
                gdiplus.GdipClosePathFigure(fp)
                gdiplus.GdipFillPath(g, self._brush(_with_alpha(th.accent, 0.24)), fp)

                pen = ctypes.c_void_p()
                gdiplus.GdipCreatePen1(self._col(wcol), ctypes.c_float(2.1), 2, ctypes.byref(pen))
                gdiplus.GdipSetPenLineJoin(pen, 2)
                gdiplus.GdipDrawPath(g, pen, lp)
                gdiplus.GdipDeletePen(pen)
                gdiplus.GdipDeletePath(fp)
                gdiplus.GdipDeletePath(lp)

            # Speed test + Ping (anchored cleanly above Weather footer)
            spd_row_y = y + h - 86.0
            spd_x, spd_y, spd_w, spd_h = c1x + 14.0, spd_row_y, c1w - 82.0, 18.0
            self._add_hit(spd_x, spd_y, spd_w, spd_h, "speed_test")
            hov_sp = (st.hover_id == "speed_test")
            if net.speed_testing:
                spd_lbl = "Testing speed\u2026"
                spd_col = th.accent_strong
            elif conn and net.speed_mbps > 0:
                spd_lbl = f"\u26a1 {net.speed_mbps:.1f} Mbps \u00b7 Retest"
                spd_col = th.text if hov_sp else th.muted
            else:
                spd_lbl = f"{net.wifi_gen} \u00b7 Click to test" if conn else "No network"
                spd_col = th.accent_strong if hov_sp else th.muted
            if hov_sp:
                self._fill_rrect(g, spd_x - 4.0, spd_y, spd_w + 4.0, spd_h, 6.0, th.panel)
            self._text(g, spd_lbl, spd_x, spd_y, spd_w, spd_h, "small", spd_col, "left")

            ping_txt = f"{net.ping_ms} ms" if (conn and net.ping_ms >= 0) else "-- ms"
            self._text(g, ping_txt, c1x + c1w - 68.0, spd_row_y, 54.0, 18.0, "smallb",
                       th.accent2_strong if (conn and net.ping_ms >= 0) else th.faint, "right")

            ip_line = f"{net.ip_location} \u00b7 {net.public_ip}" if (net.ip_location and net.public_ip) else (
                net.ip_location or net.public_ip or "Detecting IP location\u2026")
            self._text(g, ip_line, c1x + 14.0, spd_row_y + 21.0, c1w - 28.0, 16.0, "tiny", th.muted, "left")

            self._line(g, c1x + 14.0, y + h - 40.0, c1x + c1w - 14.0, y + h - 40.0, th.border, 1.0)
            if st.weather and st.weather.valid:
                self._draw_weather_icon(g, c1x + 24.0, y + h - 20.0, 13.0, st.weather.weather_code, st.weather.is_day)
                wtxt = f"{round(st.weather.temp_c)}\u00b0 \u00b7 {st.weather.condition} \u00b7 {st.weather.city}"
                self._text(g, wtxt, c1x + 38.0, y + h - 32.0, c1w - 50.0, 24.0, "smallb", th.text, "left")
            else:
                self._text(g, "Weather updating\u2026", c1x + 14.0, y + h - 30.0, c1w - 28.0, 20.0, "tiny", th.faint, "left")

        # === CARD 2: CPU / MEMORY / BATTERY / PRIVACY ===
        if st.sys:
            def draw_meter(my: float, lbl: str, val_s: str, pct: int, bar_col: int):
                self._text(g, lbl, c2x + 14.0, my, 64.0, 17.0, "small", th.muted, "left")
                self._text(g, val_s, c2x + 62.0, my, c2w - 76.0, 17.0, "smallb", th.text, "right")
                bw = c2w - 28.0
                self._fill_rrect(g, c2x + 14.0, my + 22.0, bw, 7.0, 3.5, th.panel)
                fw = max(4.0, bw * max(0, min(100, pct)) / 100.0)
                self._fill_rrect(g, c2x + 14.0, my + 22.0, fw, 7.0, 3.5, bar_col)

            m_gap = max(44.0, (h - 54.0) / 3.0)
            draw_meter(y + 18.0, "CPU", f"{st.sys.cpu_pct}%", st.sys.cpu_pct, th.accent_strong)
            draw_meter(y + 18.0 + m_gap, "Memory", f"{st.sys.ram_used_gb:.1f}/{st.sys.ram_total_gb:.0f} GB", st.sys.ram_pct, th.accent2_strong)
            if st.sys.has_battery:
                bstr = f"{st.sys.battery_pct}%{' \u26a1' if st.sys.battery_charging else ''}"
                draw_meter(y + 18.0 + m_gap * 2.0, "Battery", bstr, st.sys.battery_pct,
                           0xFFFF453A if (not st.sys.battery_charging and st.sys.battery_pct <= 20) else th.accent_strong)
            else:
                draw_meter(y + 18.0 + m_gap * 2.0, "Power", "AC Plugged", 100, th.accent_strong)

            pv = st.sys.mic_in_use or st.sys.cam_in_use
            pv_col = th.accent_strong if st.sys.cam_in_use else (th.accent2_strong if st.sys.mic_in_use else th.faint)
            self._fill_circle(g, c2x + 18.0, y + h - 20.0, 3.8, pv_col)
            pv_txt = "Mic & Cam idle" if not pv else f"{'Cam' if st.sys.cam_in_use else 'Mic'}: {st.sys.privacy_app or 'In use'}"
            self._text(g, pv_txt, c2x + 28.0, y + h - 30.0, c2w - 40.0, 20.0, "small", th.text if pv else th.muted, "left")

        # === CARD 3: CLIPBOARD HISTORY (per-item Pin & Delete!) ===
        self._draw_clip_icon(g, c3x + 20.0, y + 21.0, th.text)
        self._text(g, "Clipboard", c3x + 32.0, y + 11.0, c3w - 62.0, 20.0, "bold", th.text, "left")
        self._add_hit(c3x + c3w - 28.0, y + 11.0, 20.0, 20.0, "clip_clear")
        self._text(g, "\u00d7", c3x + c3w - 28.0, y + 10.0, 20.0, 20.0, "bold",
                   0xFFFF453A if st.hover_id == "clip_clear" else th.faint, "center")

        if not st.clips:
            self._text(g, "Copy text to save it here.\nIt stays one click away.", c3x + 10.0, y + 84.0, c3w - 20.0, 36.0, "small", th.faint, "center")
        else:
            cy_c = y + 38.0
            rx_c = c3x + 9.0
            rw_c = c3w - 18.0
            max_clips = max(5, int((h - 48.0) // 31.0))
            for i, item in enumerate(st.clips[:max_clips]):
                self._add_hit(rx_c + rw_c - 18.0, cy_c + 2.0, 17.0, 22.0, "clip_delete", i)
                self._add_hit(rx_c + rw_c - 36.0, cy_c + 2.0, 18.0, 22.0, "clip_pin", i)
                self._add_hit(rx_c, cy_c, rw_c - 37.0, 26.0, "clip_item", i)
                hov_row = (st.hover_id == "clip_item" and st.hover_index == i)
                hov_pin = (st.hover_id == "clip_pin" and st.hover_index == i)
                hov_del = (st.hover_id == "clip_delete" and st.hover_index == i)
                bg = th.accent_soft if item.pinned else (th.card_bg2 if hov_row else th.panel)
                self._fill_rrect(g, rx_c, cy_c, rw_c, 26.0, 9.0, bg)
                self._stroke_rrect(g, rx_c, cy_c, rw_c, 26.0, 9.0,
                                   _with_alpha(th.accent_strong, 0.55) if item.pinned else th.border, 0.9)
                self._text(g, item.text, rx_c + 8.0, cy_c, rw_c - 46.0, 26.0, "small", th.text, "left")
                if hov_pin:
                    self._fill_rrect(g, rx_c + rw_c - 36.0, cy_c + 4.0, 18.0, 18.0, 6.0, th.card_bg)
                pcol = th.accent_strong if item.pinned else (th.text if hov_pin else th.faint)
                self._draw_pin_icon(g, rx_c + rw_c - 27.0, cy_c + 13.0, 3.8, item.pinned, pcol)
                if hov_del:
                    self._fill_rrect(g, rx_c + rw_c - 18.0, cy_c + 4.0, 17.0, 18.0, 6.0, 0x28FF453A)
                dcol = 0xFFFF453A if hov_del else th.faint
                self._text(g, "\u00d7", rx_c + rw_c - 18.0, cy_c + 2.0, 17.0, 22.0, "bold", dcol, "center")
                cy_c += 31.0

    def _draw_settings_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.cfg:
            return
        th = self._get_th(st)
        y = y + max(0.0, (h - 214.0) * 0.5)
        tx = x + 62.0
        rw = w - 62.0

        # Row 1: 10 Soft Modern dual-circle palette buttons (2 rows x 5)
        self._text(g, "COLORS", x, y, 58.0, 44.0, "tiny", th.faint, "left")
        cols = 5
        sw_w = (rw - (cols - 1) * 6.0) / cols
        pal_font = "tiny" if sw_w < 96.0 else "smallb"
        for i, t in enumerate(THEMES[:10]):
            tr, tc = divmod(i, cols)
            sx = tx + tc * (sw_w + 6.0)
            sy = y + tr * 24.0
            self._add_hit(sx, sy, sw_w, 20.0, "theme", i)
            sel = (st.cfg.theme_index == i)
            hov = (st.hover_id == "theme" and st.hover_index == i)
            self._fill_rrect(g, sx, sy, sw_w, 20.0, 10.0, th.card_bg2 if (sel or hov) else th.card_bg)
            self._stroke_rrect(g, sx, sy, sw_w, 20.0, 10.0, th.accent_strong if sel else th.border, 1.5 if sel else 0.9)
            # Overlapping dual-color Soft Modern swatch!
            self._fill_circle(g, sx + 9.5, sy + 10.0, 4.8, t.swatch1)
            self._fill_circle(g, sx + 15.0, sy + 10.0, 4.8, t.swatch2)
            self._stroke_circle(g, sx + 15.0, sy + 10.0, 4.8, th.card_bg, 1.1)
            self._text(g, t.name, sx + 23.0, sy, sw_w - 26.0, 20.0, pal_font, th.text if sel else th.muted, "left")

        # Row 2: 8 Island Styles (Pill / Notch / Thin Line / Dot / Glass / Aura / Neon / Minimal)
        py_sty = y + 51.0
        self._text(g, "STYLE", x, py_sty, 58.0, 22.0, "tiny", th.faint, "left")
        st_gap = 5.0
        st_w = (rw - (len(STYLES) - 1) * st_gap) / len(STYLES)
        st_font = "tiny" if st_w < 74.0 else "smallb"
        for i, (skey, slabel) in enumerate(STYLES):
            sx = tx + i * (st_w + st_gap)
            self._add_hit(sx, py_sty, st_w, 22.0, "style", i)
            sel_s = (st.cfg.style == skey)
            hov_s = (st.hover_id == "style" and st.hover_index == i)
            self._fill_rrect(g, sx, py_sty, st_w, 22.0, 11.0, th.accent if sel_s else (th.panel if hov_s else th.card_bg))
            if not sel_s:
                self._stroke_rrect(g, sx, py_sty, st_w, 22.0, 11.0, th.border, 1.0)
            self._text(g, slabel, sx, py_sty, st_w, 22.0, st_font, th.on_accent if sel_s else th.text, "center")

        # Row 3: Mode (Dark/Light) + Orientation (Horiz/Vert) + Weather City
        py_lay = y + 79.0
        self._text(g, "LAYOUT", x, py_lay, 58.0, 22.0, "tiny", th.faint, "left")
        # Dark / Light segmented pair (smooth gliding thumb)
        lm_w = 104.0
        self._fill_rrect(g, tx, py_lay, lm_w, 22.0, 11.0, th.card_bg)
        self._stroke_rrect(g, tx, py_lay, lm_w, 22.0, 11.0, th.border, 1.0)
        la = (1.0 if th.is_light else 0.0) if st.light_anim < 0.0 else max(0.0, min(1.0, st.light_anim))
        lw_seg = lm_w * 0.5 - 2.0
        self._fill_rrect(g, tx + 2.0 + la * lw_seg, py_lay + 2.0, lw_seg, 18.0, 9.0, th.accent2)
        for li, llbl in enumerate(("Dark", "Light")):
            lx = tx + 2.0 + li * lw_seg
            self._add_hit(lx, py_lay + 2.0, lw_seg, 18.0, "light_mode", li)
            prox_l = max(0.0, 1.0 - abs(li - la))
            self._text(g, llbl, lx, py_lay + 2.0, lw_seg, 18.0, "tiny", _lerp_argb(th.muted, th.on_accent2, prox_l), "center")

        # Horiz / Vert pair (smooth gliding thumb)
        ox = tx + lm_w + 8.0
        ow = 104.0
        self._fill_rrect(g, ox, py_lay, ow, 22.0, 11.0, th.card_bg)
        self._stroke_rrect(g, ox, py_lay, ow, 22.0, 11.0, th.border, 1.0)
        oa = (1.0 if st.orientation == "vertical" else 0.0) if st.ori_anim < 0.0 else max(0.0, min(1.0, st.ori_anim))
        bw_o = ow * 0.5 - 2.0
        self._fill_rrect(g, ox + 2.0 + oa * bw_o, py_lay + 2.0, bw_o, 18.0, 9.0, th.accent)
        for oi, olbl in enumerate(("Horiz", "Vert")):
            bx = ox + 2.0 + oi * bw_o
            self._add_hit(bx, py_lay + 2.0, bw_o, 18.0, "orientation", oi)
            prox_o = max(0.0, 1.0 - abs(oi - oa))
            self._text(g, olbl, bx, py_lay + 2.0, bw_o, 18.0, "tiny", _lerp_argb(th.muted, th.on_accent, prox_o), "center")

        # Weather city pill + City (accent2) + Auto
        loc_x = ox + ow + 8.0
        loc_w = (x + w) - loc_x
        cur_city = st.cfg.weather_city if st.cfg.weather_city else (
            st.weather.city if (st.weather and st.weather.valid and st.weather.city) else "Auto"
        )
        city_pill_w = max(80.0, loc_w - 104.0)
        self._fill_rrect(g, loc_x, py_lay, city_pill_w, 22.0, 11.0, th.panel)
        self._text(g, f"\u2600 {cur_city}", loc_x + 9.0, py_lay, city_pill_w - 14.0, 22.0, "small", th.text, "left")

        set_x = loc_x + city_pill_w + 5.0
        self._add_hit(set_x, py_lay, 54.0, 22.0, "set_city")
        self._fill_rrect(g, set_x, py_lay, 54.0, 22.0, 11.0, th.accent2)
        self._text(g, "City", set_x, py_lay, 54.0, 22.0, "smallb", th.on_accent2, "center")

        auto_x = set_x + 59.0
        self._add_hit(auto_x, py_lay, 40.0, 22.0, "auto_city")
        is_auto = not bool(st.cfg.weather_city)
        self._fill_rrect(g, auto_x, py_lay, 40.0, 22.0, 11.0, th.card_bg2 if is_auto else th.card_bg)
        self._stroke_rrect(g, auto_x, py_lay, 40.0, 22.0, 11.0, th.border, 1.0)
        self._text(g, "Auto", auto_x, py_lay, 40.0, 22.0, "tiny", th.text if is_auto else th.muted, "center")

        # Row 4: 6 Position Presets
        py_pos = y + 107.0
        self._text(g, "POSITION", x, py_pos, 58.0, 22.0, "tiny", th.faint, "left")
        pos_list = VERTICAL_POSITIONS if st.cfg.orientation == "vertical" else POSITIONS
        pw_pos = (rw - (len(pos_list) - 1) * 5.0) / len(pos_list)
        for i, (pkey, plabel) in enumerate(pos_list):
            px = tx + i * (pw_pos + 5.0)
            self._add_hit(px, py_pos, pw_pos, 22.0, "position", i)
            sel = (st.cfg.position == pkey)
            hov = (st.hover_id == "position" and st.hover_index == i)
            self._fill_rrect(g, px, py_pos, pw_pos, 22.0, 11.0, th.accent if sel else (th.panel if hov else th.card_bg))
            if not sel:
                self._stroke_rrect(g, px, py_pos, pw_pos, 22.0, 11.0, th.border, 1.0)
            self._text(g, plabel, px, py_pos, pw_pos, 22.0, "smallb", th.on_accent if sel else th.text, "center")

        # Rows 5..7: 6 Toggles + VS Code Mode
        toggles = (
            ("Launch at Startup", st.cfg.launch_at_startup),
            ("Spotify / Media Lyrics", st.cfg.show_lyrics),
            ("Browser Address Bar", st.cfg.smart_app_offset),
            ("Hide in Fullscreen Apps", st.cfg.hide_in_fullscreen),
            ("VS Code Mode", None),
            ("Wi-Fi & Hardware HUDs", st.cfg.net_toasts and st.cfg.hud_toasts),
        )
        vs_labels = {"thin": "Thin Line", "hide": "Hide", "normal": "Normal"}
        col_w = (w - 12.0) * 0.5
        ry0 = y + 136.0
        for i, (lbl, val) in enumerate(toggles):
            r, c = divmod(i, 2)
            rx, ry = x + c * (col_w + 12.0), ry0 + r * 26.0
            self._add_hit(rx, ry, col_w, 22.0, "toggle", i)
            hov = (st.hover_id == "toggle" and st.hover_index == i)
            self._fill_rrect(g, rx, ry, col_w, 22.0, 10.0, th.card_bg2 if hov else th.card_bg)
            self._stroke_rrect(g, rx, ry, col_w, 22.0, 10.0, th.border, 0.9)

            if val is None:
                self._text(g, lbl, rx + 11.0, ry, col_w - 86.0, 22.0, "small", th.text, "left")
                cur_vs = vs_labels.get(st.cfg.vscode_mode, "Thin Line")
                bx = rx + col_w - 73.0
                active_vs = (st.cfg.vscode_mode != "normal")
                self._fill_rrect(g, bx, ry + 3.0, 66.0, 16.0, 8.0, th.accent2 if active_vs else th.panel)
                self._text(g, cur_vs, bx, ry + 3.0, 66.0, 16.0, "tiny", th.on_accent2 if active_vs else th.muted, "center")
            else:
                self._text(g, lbl, rx + 11.0, ry, col_w - 48.0, 22.0, "small", th.text, "left")
                sw_x, sw_cy = rx + col_w - 37.0, ry + 11.0
                tv = st.toggle_anims[i] if i < len(st.toggle_anims) else (1.0 if val else 0.0)
                tv = max(0.0, min(1.0, tv))
                self._fill_rrect(g, sw_x, sw_cy - 6.5, 29.0, 13.0, 6.5, _lerp_argb(th.panel, th.accent_strong, tv))
                kx = sw_x + 7.0 + tv * 15.0
                knob_col = 0xFFFFFFFF if not th.is_light else _lerp_argb(th.faint, 0xFFFFFFFF, tv)
                self._fill_circle(g, kx, sw_cy, 4.9, knob_col)

    def _draw_resize_icon(self, g, cx: float, cy: float, r: float, color: int) -> None:
        self._line(g, cx - r * 0.78, cy + r * 0.78, cx + r * 0.78, cy - r * 0.78, color, 1.3)
        # Top-right arrow head
        self._line(g, cx + r * 0.16, cy - r * 0.78, cx + r * 0.78, cy - r * 0.78, color, 1.3)
        self._line(g, cx + r * 0.78, cy - r * 0.78, cx + r * 0.78, cy - r * 0.16, color, 1.3)
        # Bottom-left arrow head
        self._line(g, cx - r * 0.78, cy + r * 0.16, cx - r * 0.78, cy + r * 0.78, color, 1.3)
        self._line(g, cx - r * 0.78, cy + r * 0.78, cx - r * 0.16, cy + r * 0.78, color, 1.3)

    def _draw_resize_controls(self, g, st: RenderState, px: float, py: float, pw: float, ph: float, pr: float) -> None:
        th = self._get_th(st)
        flat = self._resolve_flat_edge(st)
        accent_line = th.accent_strong if th.is_light else th.accent
        self._draw_dashed_rrect(g, px - 1.5, py - 1.5, pw + 3.0, ph + 3.0, pr + 1.5, _with_alpha(accent_line, 0.85), 1.5)

        def edge_col(hid: str, ek: str) -> int:
            return th.accent2 if (st.resizing_edge == ek or st.hover_id == hid) else th.accent

        def edge_fg(hid: str, ek: str) -> int:
            return th.on_accent2 if (st.resizing_edge == ek or st.hover_id == hid) else th.on_accent

        # Left vertical edge handle
        mid_y = py + ph * 0.5
        lx = max(6.0, px)
        self._add_hit(lx - 9.0, mid_y - 36.0, 18.0, 72.0, "resize_left")
        c_l, f_l = edge_col("resize_left", "left"), edge_fg("resize_left", "left")
        self._fill_rrect(g, lx - 5.0, mid_y - 26.0, 10.0, 52.0, 5.0, c_l)
        self._stroke_rrect(g, lx - 5.0, mid_y - 26.0, 10.0, 52.0, 5.0, th.bg_bottom, 1.0)
        self._line(g, lx - 1.6, mid_y - 10.0, lx - 1.6, mid_y + 10.0, f_l, 1.2)
        self._line(g, lx + 1.6, mid_y - 10.0, lx + 1.6, mid_y + 10.0, f_l, 1.2)

        # Right vertical edge handle
        rx = min(self.canvas_w - 6.0, px + pw)
        self._add_hit(rx - 9.0, mid_y - 36.0, 18.0, 72.0, "resize_right")
        c_r, f_r = edge_col("resize_right", "right"), edge_fg("resize_right", "right")
        self._fill_rrect(g, rx - 5.0, mid_y - 26.0, 10.0, 52.0, 5.0, c_r)
        self._stroke_rrect(g, rx - 5.0, mid_y - 26.0, 10.0, 52.0, 5.0, th.bg_bottom, 1.0)
        self._line(g, rx - 1.6, mid_y - 10.0, rx - 1.6, mid_y + 10.0, f_r, 1.2)
        self._line(g, rx + 1.6, mid_y - 10.0, rx + 1.6, mid_y + 10.0, f_r, 1.2)

        # Top horizontal edge handle
        mid_x = px + pw * 0.5
        ty = max(5.5, py)
        self._add_hit(mid_x - 38.0, ty - 9.0, 76.0, 18.0, "resize_top")
        c_t, f_t = edge_col("resize_top", "top"), edge_fg("resize_top", "top")
        self._fill_rrect(g, mid_x - 28.0, ty - 5.0, 56.0, 10.0, 5.0, c_t)
        self._stroke_rrect(g, mid_x - 28.0, ty - 5.0, 56.0, 10.0, 5.0, th.bg_bottom, 1.0)
        self._line(g, mid_x - 10.0, ty - 1.6, mid_x + 10.0, ty - 1.6, f_t, 1.2)
        self._line(g, mid_x - 10.0, ty + 1.6, mid_x + 10.0, ty + 1.6, f_t, 1.2)

        # Bottom horizontal edge handle
        by = min(self.canvas_h - 5.5, py + ph)
        self._add_hit(mid_x - 38.0, by - 9.0, 76.0, 18.0, "resize_bottom")
        c_b, f_b = edge_col("resize_bottom", "bottom"), edge_fg("resize_bottom", "bottom")
        self._fill_rrect(g, mid_x - 28.0, by - 5.0, 56.0, 10.0, 5.0, c_b)
        self._stroke_rrect(g, mid_x - 28.0, by - 5.0, 56.0, 10.0, 5.0, th.bg_bottom, 1.0)
        self._line(g, mid_x - 10.0, by - 1.6, mid_x + 10.0, by - 1.6, f_b, 1.2)
        self._line(g, mid_x - 10.0, by + 1.6, mid_x + 10.0, by + 1.6, f_b, 1.2)

        # Bottom-right corner grip
        brx = min(self.canvas_w - 8.0, px + pw - 2.0)
        bry = min(self.canvas_h - 8.0, py + ph - 2.0)
        self._add_hit(brx - 10.0, bry - 10.0, 20.0, 20.0, "resize_br")
        c_br, f_br = edge_col("resize_br", "br"), edge_fg("resize_br", "br")
        self._fill_circle(g, brx, bry, 7.5, c_br)
        self._stroke_circle(g, brx, bry, 7.5, th.bg_bottom, 1.0)
        self._line(g, brx - 2.6, bry + 2.6, brx + 2.6, bry - 2.6, f_br, 1.25)
        self._line(g, brx + 0.6, bry + 2.6, brx + 2.6, bry + 0.6, f_br, 1.25)

        # Floating Size Badge + Reset + Done Pill
        bar_w, bar_h = 166.0, 24.0
        pos = st.position or "top_center"
        if pos.startswith("bottom_") or flat == "bottom":
            if py >= bar_h + 10.0:
                bar_y = py - bar_h - 8.0
            else:
                bar_y = py + 52.0
        elif (self.canvas_h - (py + ph)) >= bar_h + 10.0:
            bar_y = py + ph + 8.0
        else:
            bar_y = py + ph - bar_h - 10.0
        bar_x = mid_x - bar_w * 0.5
        self._fill_rrect(g, bar_x, bar_y, bar_w, bar_h, 12.0, th.bg_bottom)
        self._stroke_rrect(g, bar_x, bar_y, bar_w, bar_h, 12.0, accent_line, 1.1)
        self._text(g, f"{round(pw)} \u00d7 {round(ph)}", bar_x + 10.0, bar_y, 68.0, bar_h, "tiny", th.text, "left")

        rs_x = bar_x + 76.0
        self._add_hit(rs_x, bar_y + 3.0, 42.0, bar_h - 6.0, "resize_reset")
        self._fill_rrect(g, rs_x, bar_y + 3.0, 42.0, bar_h - 6.0, 9.0,
                         th.card_bg2 if st.hover_id == "resize_reset" else th.card_bg)
        self._text(g, "Reset", rs_x, bar_y + 3.0, 42.0, bar_h - 6.0, "tiny", th.text, "center")

        dn_x = rs_x + 45.0
        self._add_hit(dn_x, bar_y + 3.0, 40.0, bar_h - 6.0, "resize_mode")
        self._fill_rrect(g, dn_x, bar_y + 3.0, 40.0, bar_h - 6.0, 9.0,
                         _with_alpha(th.accent, 0.88) if st.hover_id == "resize_mode" else th.accent)
        self._text(g, "Done", dn_x, bar_y + 3.0, 40.0, bar_h - 6.0, "tiny", th.on_accent, "center")

    def _draw_thin(self, g, st: RenderState, px: float, py: float, pw: float, ph: float) -> None:
        th = self._get_th(st)
        is_sp = bool(st.media and st.media.has_media and st.media.is_playing and st.media.is_spotify)
        is_off = bool(st.sys and (st.sys.net.link_type == "none" or not st.sys.net.internet_connected))
        line_col = 0xFFFF453A if is_off else (0xFF1DB954 if is_sp else th.accent_strong)
        prog = -1.0
        if st.media and st.media.has_media and st.media.is_playing and st.media.duration_sec > 1.0:
            prog = max(0.08, min(1.0, st.media.position_sec / st.media.duration_sec))
        elif st.timer and st.timer.running and st.timer.total_sec > 0:
            prog = max(0.08, min(1.0, st.timer.remaining_sec / st.timer.total_sec))

        self._fill_rrect(g, px, py, pw, ph, min(pw, ph) * 0.5, _with_alpha(th.bg_bottom, 0.88))
        if pw >= ph:
            ix, iy = px + 10.0, py + 1.5
            iw, ih = max(12.0, pw - 20.0), max(2.2, ph - 3.0)
            if prog >= 0.0:
                self._fill_rrect(g, ix, iy, iw, ih, ih * 0.5, _with_alpha(line_col, 0.28))
                self._fill_rrect(g, ix, iy, max(ih, iw * prog), ih, ih * 0.5, _with_alpha(line_col, 0.95))
            else:
                self._fill_rrect(g, ix, iy, iw, ih, ih * 0.5, _with_alpha(line_col, 0.92))
        else:
            ix, iy = px + 1.5, py + 10.0
            iw, ih = max(2.2, pw - 3.0), max(12.0, ph - 20.0)
            if prog >= 0.0:
                self._fill_rrect(g, ix, iy, iw, ih, iw * 0.5, _with_alpha(line_col, 0.28))
                fh = max(iw, ih * prog)
                self._fill_rrect(g, ix, iy + (ih - fh), iw, fh, iw * 0.5, _with_alpha(line_col, 0.95))
            else:
                self._fill_rrect(g, ix, iy, iw, ih, iw * 0.5, _with_alpha(line_col, 0.92))

    def _draw_dot(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = self._get_th(st)
        cx, cy = x + w * 0.5, y + h * 0.5
        if st.media and st.media.has_media and st.media.is_playing:
            ac = 0xFF1DB954 if st.media.is_spotify else th.accent_strong
            rad = min(w, h) * 0.5 - 3.0
            self._stroke_circle(g, cx, cy, rad, _with_alpha(ac, 0.24), 2.2)
            if st.media.duration_sec > 1.0:
                frac = max(0.02, min(1.0, st.media.position_sec / st.media.duration_sec))
                pen = ctypes.c_void_p()
                gdiplus.GdipCreatePen1(self._col(ac), ctypes.c_float(2.2), 2, ctypes.byref(pen))
                gdiplus.GdipSetPenStartCap(pen, 2)
                gdiplus.GdipSetPenEndCap(pen, 2)
                gdiplus.GdipDrawArc(g, pen, cx - rad, cy - rad, rad * 2.0, rad * 2.0, -90.0, 360.0 * frac)
                gdiplus.GdipDeletePen(pen)
            art_sz = max(14.0, min(w, h) - 12.0)
            if not self._draw_rounded_art(g, st.media, cx - art_sz * 0.5, cy - art_sz * 0.5, art_sz, art_sz * 0.5, ac):
                self._fill_circle(g, cx, cy, art_sz * 0.5, th.accent_soft)
                self._draw_music_icon(g, cx, cy, art_sz * 0.26, ac)
            return

        if st.timer and st.timer.running and st.timer.total_sec > 0:
            ac = th.accent2_strong if (st.timer.focus_mode and not st.timer.on_break) else th.accent_strong
            rad = min(w, h) * 0.5 - 3.5
            self._stroke_circle(g, cx, cy, rad, _with_alpha(ac, 0.22), 2.4)
            frac = max(0.02, min(1.0, st.timer.remaining_sec / st.timer.total_sec))
            pen = ctypes.c_void_p()
            gdiplus.GdipCreatePen1(self._col(ac), ctypes.c_float(2.4), 2, ctypes.byref(pen))
            gdiplus.GdipSetPenStartCap(pen, 2)
            gdiplus.GdipSetPenEndCap(pen, 2)
            gdiplus.GdipDrawArc(g, pen, cx - rad, cy - rad, rad * 2.0, rad * 2.0, -90.0, 360.0 * frac)
            gdiplus.GdipDeletePen(pen)
            rem = st.timer.remaining_sec
            lbl = f"{max(1, (rem + 59) // 60)}m" if rem >= 60 else f"{rem}"
            self._text(g, lbl, x, y, w, h, "tiny", th.text, "center")
            return

        is_off = bool(st.sys and (st.sys.net.link_type == "none" or not st.sys.net.internet_connected))
        dot_col = 0xFFFF453A if is_off else th.accent_strong
        pulse = 0.5 + 0.5 * math.sin(st.anim_time * 2.4)
        self._fill_circle(g, cx, cy, 8.2 + 1.8 * pulse, _with_alpha(dot_col, 0.22 + 0.12 * pulse))
        self._fill_circle(g, cx, cy, 4.6, dot_col)

    # ---------- Master Render & Present ----------
    def render_and_present(self, hwnd: int, win_x: int, win_y: int, st: RenderState) -> bool:
        if not self._mem_dc.value or not self._dib.value:
            return False
        self._hits.clear()

        g = ctypes.c_void_p()
        if gdiplus.GdipCreateFromHDC(self._mem_dc, ctypes.byref(g)) != 0 or not g.value:
            return False
        try:
            th = self._get_th(st)
            self._alpha_mul = 1.0
            gdiplus.GdipGraphicsClear(g, 0x00000000)  # Alpha=0 outside pill => click-through!
            gdiplus.GdipSetSmoothingMode(g, 4)        # SmoothingModeAntiAlias
            gdiplus.GdipSetTextRenderingHint(g, 3)    # TextRenderingHintAntiAlias (silky kerning & zero shimmer)
            gdiplus.GdipSetTextContrast(g, 6 if th.is_light else 3)
            gdiplus.GdipSetPixelOffsetMode(g, 4)      # PixelOffsetModeHalf
            gdiplus.GdipScaleWorldTransform(g, ctypes.c_float(self._dpi_scale), ctypes.c_float(self._dpi_scale), 0)

            pos = st.position or "top_center"
            pw, ph, pr = st.pill_w, st.pill_h, st.pill_r
            flat_edge = self._resolve_flat_edge(st)
            is_vert = (st.orientation == "vertical")

            if is_vert:
                if pos.startswith("right_"):
                    px = (self.canvas_w - pw) if flat_edge == "right" else (self.canvas_w - pw - 10.0)
                else:
                    px = 0.0 if flat_edge == "left" else 10.0
                if pos.endswith("_top"):
                    py = 14.0
                elif pos.endswith("_bottom"):
                    py = self.canvas_h - ph - 14.0
                else:
                    py = (self.canvas_h - ph) * 0.5
            else:
                if pos.endswith("_left"):
                    px = 28.0 if st.mode == "expanded" else 18.0
                elif pos.endswith("_right"):
                    px = self.canvas_w - pw - (28.0 if st.mode == "expanded" else 18.0)
                else:
                    px = (self.canvas_w - pw) * 0.5

                if pos.startswith("bottom_"):
                    py = (self.canvas_h - ph) if flat_edge == "bottom" else (self.canvas_h - ph - 16.0)
                else:
                    py = 0.0 if flat_edge == "top" else st.pill_top

            self._last_pill = (px, py, pw, ph)
            self._draw_shell(g, st, px, py, pw, ph, pr)

            # Clip contents cleanly to pill/notch capsule with smooth morph gating
            cp = self._make_rrect_path(px, py, pw, ph, pr, flat_edge)
            gdiplus.GdipSetClipPath(g, cp, 0)
            if st.mode == "thin":
                self._draw_thin(g, st, px, py, pw, ph)
                gdiplus.GdipResetClip(g)
                gdiplus.GdipDeletePath(cp)
                self._add_hit(px - 10.0, max(0.0, py - 6.0), pw + 20.0, ph + 16.0, "pill_body")
            else:
                cx_p, cy_p = px + pw * 0.5, py + ph * 0.5
                if st.morph_t > 0.26 and pw >= 390.0 and ph >= 130.0:
                    exp_a = _smoothstep((st.morph_t - 0.26) / 0.60)
                    if exp_a > 0.01:
                        sv_e = ctypes.c_uint32(0)
                        if exp_a < 0.999:
                            sc_e = 0.965 + 0.035 * exp_a
                            gdiplus.GdipSaveGraphics(g, ctypes.byref(sv_e))
                            gdiplus.GdipTranslateWorldTransform(g, ctypes.c_float(cx_p), ctypes.c_float(cy_p + (1.0 - exp_a) * 8.0), 0)
                            gdiplus.GdipScaleWorldTransform(g, ctypes.c_float(sc_e), ctypes.c_float(sc_e), 0)
                            gdiplus.GdipTranslateWorldTransform(g, ctypes.c_float(-cx_p), ctypes.c_float(-cy_p), 0)
                        self._alpha_mul = exp_a
                        self._draw_expanded(g, st, px, py, pw, ph)
                        self._alpha_mul = 1.0
                        if exp_a < 0.999:
                            gdiplus.GdipRestoreGraphics(g, sv_e)
                if st.morph_t < 0.34 and st.mode != "expanded":
                    cmp_a = _smoothstep(1.0 - st.morph_t / 0.34)
                    if cmp_a > 0.01:
                        sv_c = ctypes.c_uint32(0)
                        if cmp_a < 0.999:
                            sc_c = 0.95 + 0.05 * cmp_a
                            gdiplus.GdipSaveGraphics(g, ctypes.byref(sv_c))
                            gdiplus.GdipTranslateWorldTransform(g, ctypes.c_float(cx_p), ctypes.c_float(cy_p), 0)
                            gdiplus.GdipScaleWorldTransform(g, ctypes.c_float(sc_c), ctypes.c_float(sc_c), 0)
                            gdiplus.GdipTranslateWorldTransform(g, ctypes.c_float(-cx_p), ctypes.c_float(-cy_p), 0)
                        self._alpha_mul = cmp_a
                        if st.mode == "dot" and max(pw, ph) <= 64.0:
                            self._draw_dot(g, st, px, py, pw, ph)
                        elif is_vert and st.mode in ("idle", "compact") and pw <= 90.0:
                            self._draw_vertical_collapsed(g, st, px, py, pw, ph)
                        elif st.mode == "idle" and ph <= 64.0:
                            self._draw_idle(g, st, px, py, pw, ph)
                        elif st.mode == "compact" and ph <= 64.0:
                            self._draw_compact(g, st, px, py, pw, ph)
                        elif st.mode == "toast":
                            self._draw_toast(g, st, px, py, pw, ph)
                        elif st.mode == "peek":
                            self._draw_peek(g, st, px, py, pw, ph)
                        self._alpha_mul = 1.0
                        if cmp_a < 0.999:
                            gdiplus.GdipRestoreGraphics(g, sv_c)
                gdiplus.GdipResetClip(g)
                gdiplus.GdipDeletePath(cp)
                rz_a = (1.0 if st.resize_mode else 0.0) if st.resize_anim < 0.0 else st.resize_anim
                if st.mode == "expanded" and rz_a > 0.02 and st.morph_t >= 0.72:
                    ins = (1.0 - _ease_out_cubic(rz_a)) * 6.0
                    self._alpha_mul = _smoothstep(rz_a)
                    self._draw_resize_controls(g, st, px + ins, py + ins * 0.6, max(40.0, pw - ins * 2.0), max(40.0, ph - ins * 1.2), pr)
                    self._alpha_mul = 1.0
                self._add_hit(px, py, pw, ph, "pill_body")
        finally:
            gdiplus.GdipDeleteGraphics(g)

        pt_src = wt.POINT(0, 0)
        pt_dst = wt.POINT(win_x, win_y)
        sz_wnd = wt.SIZE(self._surf_w, self._surf_h)
        bf = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, AC_SRC_ALPHA
        return bool(user32.UpdateLayeredWindow(
            ctypes.c_void_p(hwnd), None, ctypes.byref(pt_dst), ctypes.byref(sz_wnd),
            self._mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(bf), 2))  # ULW_ALPHA=2
