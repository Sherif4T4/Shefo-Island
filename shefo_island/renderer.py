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
gdiplus.GdipScaleWorldTransform.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_int]
gdiplus.GdipSetClipPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipResetClip.argtypes = [ctypes.c_void_p]

gdiplus.GdipCreateSolidFill.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipSetSolidFillColor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
gdiplus.GdipDeleteBrush.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateLineBrush.argtypes = [ctypes.POINTER(PointF), ctypes.POINTER(PointF), ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreatePen1.argtypes = [ctypes.c_uint32, ctypes.c_float, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipSetPenStartCap.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetPenEndCap.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetPenLineJoin.argtypes = [ctypes.c_void_p, ctypes.c_int]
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
gdiplus.GdipCreateHBITMAPFromBitmap.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32]
gdiplus.GdipLoadImageFromFile.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDisposeImage.argtypes = [ctypes.c_void_p]
gdiplus.GdipDrawImageRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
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


class UiRenderer:
    CANVAS_W = 640.0
    CANVAS_H = 304.0

    def __init__(self) -> None:
        self._token = ctypes.c_void_p()
        self._mem_dc = ctypes.c_void_p()
        self._dib = ctypes.c_void_p()
        self._old_bmp = ctypes.c_void_p()
        self._surf_w = 0
        self._surf_h = 0
        self._dpi_scale = 1.0

        self._family = ctypes.c_void_p()
        self._fonts: Dict[str, ctypes.c_void_p] = {}
        self._fmts: Dict[str, ctypes.c_void_p] = {}
        self._solid_brush = ctypes.c_void_p()

        self._hits: List[HitRegion] = []
        self._last_pill = (0.0, 0.0, 0.0, 0.0)
        self._last_vol_bar: Tuple[float, float] = (0.0, 0.0)
        self._icon_cache: Dict[str, Optional[ctypes.c_void_p]] = {}
        self._thumb_cache: Dict[str, Optional[ctypes.c_void_p]] = {}
        self._marquee: Dict[str, Tuple[str, float]] = {}
        self._art_img = ctypes.c_void_p()
        self._art_ver = -1

    def init(self, dpi_scale: float) -> bool:
        self._dpi_scale = max(1.0, dpi_scale)
        si = GdiplusStartupInput(1, None, False, False)
        if gdiplus.GdiplusStartup(ctypes.byref(self._token), ctypes.byref(si), None) != 0:
            return False

        # Font family: Segoe UI Variable Text -> fallback Segoe UI
        if gdiplus.GdipCreateFontFamilyFromName("Segoe UI Variable Text", None, ctypes.byref(self._family)) != 0 or not self._family.value:
            gdiplus.GdipCreateFontFamilyFromName("Segoe UI", None, ctypes.byref(self._family))

        # UnitPixel = 2; styles: 0=Regular, 1=Bold
        font_specs = {
            "title":    (14.5, 1),
            "lyric":    (13.6, 1),
            "lyric_sm": (11.6, 1),
            "bold":     (12.2, 1),
            "sub":      (11.6, 0),
            "small":    (10.8, 0),
            "small_sm": (9.6, 0),
            "smallb":   (10.8, 1),
            "tiny":     (9.6, 1),
            "huge":     (23.5, 1),
        }
        for k, (sz, style) in font_specs.items():
            f = ctypes.c_void_p()
            gdiplus.GdipCreateFont(self._family, ctypes.c_float(sz), style, 2, ctypes.byref(f))
            self._fonts[k] = f

        # StringFormats: left, center, right (all vertically centered, no-wrap, ellipsis trimming)
        for name, align in (("left", 0), ("center", 1), ("right", 2)):
            sf = ctypes.c_void_p()
            gdiplus.GdipCreateStringFormat(0, 0, ctypes.byref(sf))
            gdiplus.GdipSetStringFormatAlign(sf, align)
            gdiplus.GdipSetStringFormatLineAlign(sf, 1)  # vertical center
            gdiplus.GdipSetStringFormatFlags(sf, 0x00001000)  # StringFormatFlagsNoWrap
            gdiplus.GdipSetStringFormatTrimming(sf, 3)  # StringTrimmingEllipsisCharacter
            self._fmts[name] = sf

        sf_raw = ctypes.c_void_p()
        gdiplus.GdipCreateStringFormat(0, 0, ctypes.byref(sf_raw))
        gdiplus.GdipSetStringFormatAlign(sf_raw, 0)
        gdiplus.GdipSetStringFormatLineAlign(sf_raw, 1)
        gdiplus.GdipSetStringFormatFlags(sf_raw, 0x00001000)  # StringFormatFlagsNoWrap
        gdiplus.GdipSetStringFormatTrimming(sf_raw, 0)  # StringTrimmingNone (for exact measure & marquee)
        self._fmts["left_raw"] = sf_raw

        gdiplus.GdipCreateSolidFill(0xFFFFFFFF, ctypes.byref(self._solid_brush))
        return self._create_surface(int(math.ceil(self.CANVAS_W * self._dpi_scale)),
                                    int(math.ceil(self.CANVAS_H * self._dpi_scale)))

    def shutdown(self) -> None:
        self._release_surface()
        for bmp in self._icon_cache.values():
            if bmp and bmp.value:
                gdiplus.GdipDisposeImage(bmp)
        self._icon_cache.clear()
        for tb in self._thumb_cache.values():
            if tb and tb.value:
                gdiplus.GdipDisposeImage(tb)
        self._thumb_cache.clear()
        if self._art_img.value:
            gdiplus.GdipDisposeImage(self._art_img)
            self._art_img = ctypes.c_void_p()
            self._art_ver = -1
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
        if self._family.value:
            gdiplus.GdipDeleteFontFamily(self._family)
            self._family = ctypes.c_void_p()
        if self._token.value:
            gdiplus.GdiplusShutdown(self._token)
            self._token = ctypes.c_void_p()

    def resize_for_dpi(self, dpi_scale: float) -> None:
        if abs(dpi_scale - self._dpi_scale) < 0.01:
            return
        self._dpi_scale = max(1.0, dpi_scale)
        self._create_surface(int(math.ceil(self.CANVAS_W * self._dpi_scale)),
                             int(math.ceil(self.CANVAS_H * self._dpi_scale)))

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
    def _brush(self, argb: int) -> ctypes.c_void_p:
        gdiplus.GdipSetSolidFillColor(self._solid_brush, argb)
        return self._solid_brush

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
        gdiplus.GdipCreatePen1(argb, ctypes.c_float(width), 2, ctypes.byref(pen))
        gdiplus.GdipDrawPath(g, pen, p)
        gdiplus.GdipDeletePen(pen)
        gdiplus.GdipDeletePath(p)

    def _fill_circle(self, g, cx: float, cy: float, r: float, argb: int) -> None:
        gdiplus.GdipFillEllipse(g, self._brush(argb), cx - r, cy - r, r * 2.0, r * 2.0)

    def _stroke_circle(self, g, cx: float, cy: float, r: float, argb: int, width: float = 1.5) -> None:
        pen = ctypes.c_void_p()
        gdiplus.GdipCreatePen1(argb, ctypes.c_float(width), 2, ctypes.byref(pen))
        gdiplus.GdipDrawEllipse(g, pen, cx - r, cy - r, r * 2.0, r * 2.0)
        gdiplus.GdipDeletePen(pen)

    def _line(self, g, x1: float, y1: float, x2: float, y2: float, argb: int, width: float = 1.5) -> None:
        pen = ctypes.c_void_p()
        gdiplus.GdipCreatePen1(argb, ctypes.c_float(width), 2, ctypes.byref(pen))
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
        return float(bound.Width) + 6.0

    def _draw_lyric_text(self, g, slot: str, text: str, x: float, y: float, w: float, h: float,
                         color: int, anim_time: float, is_playing: bool,
                         primary_font: str = "lyric", fallback_font: str = "lyric_sm",
                         allow_marquee: bool = True) -> None:
        if not text or w <= 4.0:
            return
        tw = self._measure_text_w(g, text, primary_font)
        if tw <= w - 4.0:
            self._text(g, text, x, y, w, h, primary_font, color, "left")
            return
        tw2 = self._measure_text_w(g, text, fallback_font)
        if tw2 <= w - 4.0 or not allow_marquee:
            self._text(g, text, x, y, w, h, fallback_font, color, "left")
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
        rf = RectF(x - off, y, tw2 + 24.0, h)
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
            gdiplus.GdipCreatePen1(col, ctypes.c_float(max(1.4, size * 0.115)), 2, ctypes.byref(pen))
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
        amp = min(1.0, max(0.35, peak * 2.4)) if animated else 0.25
        for i in range(bars):
            if animated:
                wave = 0.5 + 0.5 * math.sin(t * (5.4 + i * 1.35) + i * 1.5)
                bh = max(3.5, max_h * (0.22 + 0.78 * wave * amp))
            else:
                bh = 4.0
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
            gdiplus.GdipCreatePen1(color, ctypes.c_float(1.6), 2, ctypes.byref(pen))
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

    # ---------- Shell & Glass ----------
    def _draw_shell(self, g, st: RenderState, x: float, y: float, w: float, h: float, r: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        flat = self._resolve_flat_edge(st)
        sty = st.style or "pill"
        is_hard_dark = (th.name == "Dark")
        sec_accent = th.accent2 if th.accent2 else th.accent

        # Outer shadow / Neon bloom
        if sty == "neon":
            for i, a_bl in ((3, 0.07), (2, 0.13), (1, 0.22)):
                ex = i * 2.8
                self._fill_rrect(g, x - ex, y - ex * 0.6, w + ex * 2.0, h + ex * 1.4, r + ex * 0.65,
                                 _with_alpha(th.accent, a_bl), flat)
        elif sty == "minimal":
            for i in range(2, 0, -1):
                ex = i * 1.5
                yo = i * 1.4
                self._fill_rrect(g, x - ex, y + yo - ex * 0.2, w + ex * 2.0, h + ex * 0.8, r + ex * 0.4, 0x16000000, flat)
        else:
            for i in range(4, 0, -1):
                ex = i * 2.6
                yo = i * 2.0
                self._fill_rrect(g, x - ex, y + yo - ex * 0.3, w + ex * 2.0, h + ex * 1.2, r + ex * 0.55, 0x16000000, flat)

        clip_path = self._make_rrect_path(x, y, w, h, r, flat)
        gdiplus.GdipSetClipPath(g, clip_path, 0)

        # Vertical gradient fill (frosted translucent for Glass, matte for Minimal, rich for Pill/Notch/Neon)
        if sty == "glass":
            bg_t = _with_alpha(th.bg_top, 0.72)
            bg_b = _with_alpha(th.bg_bottom, 0.78)
        elif sty == "minimal":
            bg_t = _with_alpha(th.bg_top, 0.96)
            bg_b = _with_alpha(th.bg_bottom, 0.98)
        else:
            bg_t, bg_b = th.bg_top, th.bg_bottom

        lb = ctypes.c_void_p()
        p1, p2 = PointF(x, y), PointF(x, y + h + 1.0)
        gdiplus.GdipCreateLineBrush(ctypes.byref(p1), ctypes.byref(p2), bg_t, bg_b, 3, ctypes.byref(lb))
        gdiplus.GdipFillRectangle(g, lb, x, y, w, h)
        gdiplus.GdipDeleteBrush(lb)

        # Diagonal ambient accent glow (dual-tone when accent2 is configured!)
        if sty != "minimal":
            glow_a = 0.02 if is_hard_dark else (0.22 if sty == "neon" else (0.18 if st.mode in ("expanded", "peek") else 0.13))
            c1 = _with_alpha(th.accent, glow_a)
            c2 = _with_alpha(sec_accent, glow_a * 0.85 if th.accent2 else 0.0)
            gl = ctypes.c_void_p()
            gp1, gp2 = PointF(x, y + h), PointF(x + w, y)
            gdiplus.GdipCreateLineBrush(ctypes.byref(gp1), ctypes.byref(gp2), c1, c2, 3, ctypes.byref(gl))
            gdiplus.GdipFillRectangle(g, gl, x, y, w, h)
            gdiplus.GdipDeleteBrush(gl)

        # Specular glass sheen
        if sty == "glass":
            sh = ctypes.c_void_p()
            sp1, sp2 = PointF(x, y), PointF(x, y + h * 0.48 + 1.0)
            gdiplus.GdipCreateLineBrush(ctypes.byref(sp1), ctypes.byref(sp2), 0x2EFFFFFF, 0x04FFFFFF, 3, ctypes.byref(sh))
            gdiplus.GdipFillRectangle(g, sh, x, y, w, h * 0.48)
            gdiplus.GdipDeleteBrush(sh)
            # Bottom frosted caustic edge sheen
            cs = ctypes.c_void_p()
            cp1, cp2 = PointF(x, y + h), PointF(x, y + h * 0.78)
            gdiplus.GdipCreateLineBrush(ctypes.byref(cp1), ctypes.byref(cp2), 0x10FFFFFF, 0x00FFFFFF, 3, ctypes.byref(cs))
            gdiplus.GdipFillRectangle(g, cs, x, y + h * 0.78, w, h * 0.22)
            gdiplus.GdipDeleteBrush(cs)
        elif sty != "minimal":
            sh = ctypes.c_void_p()
            sp1, sp2 = PointF(x, y), PointF(x, y + h * 0.42 + 1.0)
            gdiplus.GdipCreateLineBrush(ctypes.byref(sp1), ctypes.byref(sp2),
                                        0x06FFFFFF if is_hard_dark else 0x16FFFFFF, 0x00FFFFFF, 3, ctypes.byref(sh))
            gdiplus.GdipFillRectangle(g, sh, x, y, w, h * 0.42)
            gdiplus.GdipDeleteBrush(sh)

        gdiplus.GdipResetClip(g)
        gdiplus.GdipDeletePath(clip_path)

        # Inner border tailored per style (network alerts still override to red/green)
        if sty == "neon":
            border_col = _with_alpha(th.accent, 0.88)
            border_w = 1.6
        elif sty == "glass":
            border_col = 0x52FFFFFF
            border_w = 1.2
        elif sty == "minimal":
            border_col = _with_alpha(th.border, 0.75) if th.name != "Dark" else 0x22FFFFFF
            border_w = 0.9
        else:
            border_col = th.border
            border_w = 1.0
        if st.mode == "toast" and st.toast and st.toast.kind in ("wifi_off", "wifi_on"):
            border_col = _with_alpha(st.toast.accent, 0.85)
            border_w = 1.5
        self._stroke_rrect(g, x + 0.5, y + 0.5, w - 1.0, h - 1.0, max(1.0, r - 0.5), border_col, border_w, flat)
        if sty == "glass" and h >= 28.0:
            self._stroke_rrect(g, x + 1.6, y + 1.6, w - 3.2, h - 3.2, max(1.0, r - 1.6), 0x1CFFFFFF, 0.8, flat)
        elif sty == "neon" and th.accent2 and h >= 28.0:
            self._stroke_rrect(g, x + 1.8, y + 1.8, w - 3.6, h - 3.6, max(1.0, r - 1.8), _with_alpha(th.accent2, 0.34), 0.9, flat)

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
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        cy = y + h * 0.5
        pad = 13.0

        if st.idle_slide == 1 and st.sys:
            # SLIDE 1: LIVE WI-FI ACTIVITY!
            net = st.sys.net
            conn = net.link_type != "none"
            wcol = 0xFFFF453A if not conn else (th.accent if net.internet_connected else 0xFFF59E0B)
            self._draw_wifi_icon(g, x + pad + 7.0, cy, 13.0, net.signal_quality, conn, wcol)
            label = "Offline" if not conn else (net.ssid or ("Wi-Fi" if net.link_type == "wifi" else "Ethernet"))
            self._text(g, label, x + pad + 18.0, y, 96.0, h, "bold", 0xFFFFFFFF, "left")

            active = (net.rx_bps + net.tx_bps) > 1536.0
            rx_s = "\u2193 " + format_speed(net.rx_bps)
            tx_s = "\u2191 " + format_speed(net.tx_bps)
            self._text(g, rx_s, x + 124.0, y, 74.0, h, "smallb", 0xFF38BDF8 if active else 0xD8FFFFFF, "right")
            self._text(g, tx_s, x + w - pad - 72.0, y, 72.0, h, "small", 0xFF34D399 if active else 0xA0FFFFFF, "right")
            return

        if st.idle_slide == 2 and st.sys:
            # SLIDE 2: CPU & RAM
            mid = x + w * 0.5
            for x0, lbl, pct in ((x + pad, "CPU", st.sys.cpu_pct), (mid + 4.0, "RAM", st.sys.ram_pct)):
                self._text(g, lbl, x0, y, 28.0, h, "tiny", 0xA8EBEBF5, "left")
                bx, bw = x0 + 28.0, 38.0
                self._fill_rrect(g, bx, cy - 2.5, bw, 5.0, 2.5, 0x28FFFFFF)
                bc = 0xFFFF453A if pct >= 85 else (0xFFFF9F0A if pct >= 60 else 0xFF30D158)
                fw = max(3.0, bw * max(0, min(100, pct)) / 100.0)
                self._fill_rrect(g, bx, cy - 2.5, fw, 5.0, 2.5, bc)
                self._text(g, f"{pct}%", bx + bw + 5.0, y, 38.0, h, "bold", 0xFFFFFFFF, "left")
            return

        # SLIDE 0: CLOCK + DATE + WEATHER (+ Shefo live dot; red when offline)
        now = datetime.datetime.now()
        t_str = now.strftime("%H:%M")
        d_str = now.strftime("%a, %b %d")
        is_offline = bool(st.sys and (st.sys.net.link_type == "none" or not st.sys.net.internet_connected))
        self._fill_circle(g, x + pad + 3.0, cy, 3.2, 0xFFFF453A if is_offline else th.accent)
        self._text(g, t_str, x + pad + 11.0, y, 48.0, h, "bold", 0xFFFFFFFF, "left")
        self._text(g, "Offline" if is_offline else d_str, x + 68.0, y, w - 134.0, h, "sub",
                   0xFFFF6B6B if is_offline else 0xACEBEBF5, "left")

        if st.cfg and st.cfg.show_weather and st.weather and st.weather.valid:
            self._draw_weather_icon(g, x + w - pad - 38.0, cy, 13.0, st.weather.weather_code, st.weather.is_day)
            self._text(g, f"{round(st.weather.temp_c)}\u00b0", x + w - pad - 30.0, y, 30.0, h, "bold", 0xFFFFFFFF, "right")
        elif st.sys:
            conn = st.sys.net.link_type != "none"
            self._draw_wifi_icon(g, x + w - pad - 8.0, cy, 13.0, st.sys.net.signal_quality, conn, th.accent if conn else 0xFFFF453A)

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
        gdiplus.GdipDrawImageRect(g, img, x, y, sz, sz)
        gdiplus.GdipDeletePath(cp)
        gdiplus.GdipRestoreGraphics(g, state)
        self._stroke_rrect(g, x, y, sz, sz, rad, _with_alpha(accent, 0.35), 1.0)
        return True

    def _draw_compact(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        cy = y + h * 0.5
        pad = 10.0

        if st.media and st.media.has_media and st.media.is_playing:
            media_accent = 0xFF1DB954 if st.media.is_spotify else th.accent
            show_lyr = bool(st.cfg and st.cfg.show_lyrics and st.media.lyrics.found and st.media.lyrics.current_line)
            art_sz = 28.0 if h >= 40.0 else 22.0
            ax = x + pad
            ay = cy - art_sz * 0.5
            if not self._draw_rounded_art(g, st.media, ax, ay, art_sz, 7.0, media_accent):
                self._fill_rrect(g, ax, ay, art_sz, art_sz, 7.0, _with_alpha(media_accent, 0.22))
                self._draw_music_icon(g, ax + art_sz * 0.5, cy, art_sz * 0.27, media_accent)

            tx = ax + art_sz + 9.0
            # Right side: Pin button (sticks lyrics in notch) + live equalizer
            pin_x = x + w - 28.0
            pin_y = cy - 11.0
            self._add_hit(pin_x, pin_y, 22.0, 22.0, "lyrics_pin")
            hov_lp = (st.hover_id == "lyrics_pin")
            pin_col = (0xFF30D158 if th.name == "Dark" else media_accent) if st.lyrics_pinned else (0xFFFFFFFF if hov_lp else 0x88FFFFFF)
            if st.lyrics_pinned or hov_lp:
                self._fill_rrect(g, pin_x, pin_y, 22.0, 22.0, 8.0,
                                 _with_alpha(pin_col, 0.22) if st.lyrics_pinned else 0x1AFFFFFF)
            self._draw_pin_icon(g, pin_x + 11.0, cy, 4.8, st.lyrics_pinned, pin_col)

            eq_x = pin_x - 24.0
            tw = (eq_x - 8.0) - tx
            if h >= 40.0 and show_lyr:
                # Apple Music / DynamicLake style: compact song title on top, BOLD bright lyric line below!
                self._text(g, st.media.title, tx, y + 3.0, tw, 15.0, "small", 0xA8EBEBF5, "left")
                self._draw_lyric_text(g, "cmp_cur", f"\u266a {st.media.lyrics.current_line}", tx, y + 18.0, tw, 21.0,
                                      0xFFFFFFFF, st.anim_time, st.media.is_playing, "lyric", "lyric_sm", allow_marquee=True)
            elif show_lyr:
                self._draw_lyric_text(g, "cmp_cur", f"\u266a {st.media.lyrics.current_line}", tx, y, tw, h,
                                      0xFFFFFFFF, st.anim_time, st.media.is_playing, "lyric", "lyric_sm", allow_marquee=True)
            else:
                sub_title = f"{st.media.title} \u00b7 {st.media.artist}" if st.media.artist else st.media.title
                self._text(g, sub_title, tx, y, tw, h, "bold", 0xFFFFFFFF, "left")
            self._draw_equalizer(g, eq_x, cy, 15.0, 4, True, st.media.audio_peak, st.anim_time, media_accent)
            # Subtle bottom progress hairline when track duration is known
            if st.media.duration_sec > 1.0:
                frac = max(0.0, min(1.0, st.media.position_sec / st.media.duration_sec))
                pb_x, pb_w, pb_y = x + 14.0, max(12.0, w - 28.0), y + h - 3.0
                self._fill_rrect(g, pb_x, pb_y, pb_w, 2.0, 1.0, 0x1EFFFFFF)
                fw = pb_w * frac
                if fw > 2.0:
                    self._fill_rrect(g, pb_x, pb_y, fw, 2.0, 1.0, _with_alpha(media_accent, 0.78))
        elif st.timer and st.timer.running:
            self._draw_clock_icon(g, x + pad + 8.0, cy, 6.8, 0xFFFF9F0A)
            lbl = ("Break" if st.timer.on_break else "Focus") if st.timer.focus_mode else "Timer"
            self._text(g, lbl, x + pad + 22.0, y, w - 100.0, h, "sub", 0xCCFFFFFF, "left")
            t_str = f"{st.timer.remaining_sec // 60:02d}:{st.timer.remaining_sec % 60:02d}"
            self._text(g, t_str, x + w - 72.0, y, 58.0, h, "bold", 0xFFFF9F0A, "right")

    def _draw_vertical_collapsed(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        cx = x + w * 0.5

        if st.mode == "compact" and st.media and st.media.has_media and st.media.is_playing:
            if not self._draw_rounded_art(g, st.media, cx - 15.0, y + 12.0, 30.0, 9.0, th.accent):
                self._fill_rrect(g, cx - 15.0, y + 12.0, 30.0, 30.0, 9.0, th.accent_soft)
                self._draw_music_icon(g, cx, y + 27.0, 7.5, th.accent)
            self._draw_equalizer(g, cx - 10.0, y + 72.0, 22.0, 4, True, st.media.audio_peak, st.anim_time, th.accent)
            self._text(g, st.media.title[:6], x + 2.0, y + h - 30.0, w - 4.0, 18.0, "tiny", 0xB8FFFFFF, "center")
            return

        if st.mode == "compact" and st.timer and st.timer.running:
            self._draw_clock_icon(g, cx, y + 24.0, 8.0, 0xFFFF9F0A)
            t_str = f"{st.timer.remaining_sec // 60:02d}:{st.timer.remaining_sec % 60:02d}"
            self._text(g, t_str, x + 2.0, y + 48.0, w - 4.0, 20.0, "smallb", 0xFFFF9F0A, "center")
            return

        # Vertical Idle Sidebar: Clock, Weather, Live Wi-Fi, CPU/RAM
        now = datetime.datetime.now()
        self._fill_circle(g, cx, y + 12.0, 3.0, th.accent)
        self._text(g, now.strftime("%H"), x, y + 18.0, w, 17.0, "bold", 0xFFFFFFFF, "center")
        self._text(g, now.strftime("%M"), x, y + 33.0, w, 17.0, "bold", 0xCCEBEBF5, "center")
        self._line(g, x + 12.0, y + 54.0, x + w - 12.0, y + 54.0, 0x20FFFFFF, 1.0)

        # Weather
        if st.weather and st.weather.valid:
            self._draw_weather_icon(g, cx, y + 70.0, 13.0, st.weather.weather_code, st.weather.is_day)
            self._text(g, f"{round(st.weather.temp_c)}\u00b0", x, y + 81.0, w, 16.0, "smallb", 0xFFFFFFFF, "center")
        else:
            self._text(g, now.strftime("%a"), x, y + 68.0, w, 18.0, "tiny", 0xA8EBEBF5, "center")

        self._line(g, x + 12.0, y + 102.0, x + w - 12.0, y + 102.0, 0x20FFFFFF, 1.0)

        # Wi-Fi signal + compact speed
        if st.sys:
            net = st.sys.net
            conn = net.link_type != "none"
            wcol = 0xFFFF453A if not conn else (th.accent if net.internet_connected else 0xFFF59E0B)
            self._draw_wifi_icon(g, cx, y + 118.0, 13.0, net.signal_quality, conn, wcol)
            spd = format_speed(net.rx_bps).replace(" B/s", "B").replace(" KB/s", "K").replace(" MB/s", "M")
            self._text(g, spd, x + 2.0, y + 129.0, w - 4.0, 15.0, "tiny", 0xCCFFFFFF, "center")

            self._line(g, x + 12.0, y + 148.0, x + w - 12.0, y + 148.0, 0x20FFFFFF, 1.0)
            self._text(g, "CPU", x, y + 153.0, w, 13.0, "tiny", 0x8CEBEBF5, "center")
            self._text(g, f"{st.sys.cpu_pct}%", x, y + 165.0, w, 15.0, "smallb", 0xFF30D158 if st.sys.cpu_pct < 65 else 0xFFFF9F0A, "center")
            self._text(g, "RAM", x, y + 184.0, w, 13.0, "tiny", 0x8CEBEBF5, "center")
            self._text(g, f"{st.sys.ram_pct}%", x, y + 196.0, w, 15.0, "smallb", 0xFF38BDF8 if st.sys.ram_pct < 80 else 0xFFFF9F0A, "center")

    def _draw_toast(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.toast:
            return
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
            self._draw_clock_icon(g, ix, cy, 7.0, 0xFFFF9F0A)
        else:
            self._fill_circle(g, ix, cy, 4.5, ac)

        if st.toast.progress >= 0.0:
            self._text(g, st.toast.title, x + pad + 24.0, y, 86.0, h, "bold", 0xFFFFFFFF, "left")
            bx = x + 116.0
            bw = w - 116.0 - 54.0
            self._fill_rrect(g, bx, cy - 3.5, bw, 7.0, 3.5, 0x26FFFFFF)
            fw = max(0.0, bw * max(0.0, min(1.0, st.toast.progress)))
            if fw > 1.0:
                self._fill_rrect(g, bx, cy - 3.5, fw, 7.0, 3.5, ac)
            self._text(g, st.toast.value_text, x + w - 52.0, y, 38.0, h, "bold", 0xE6FFFFFF, "right")
        else:
            self._text(g, st.toast.title, x + pad + 24.0, y, w - 140.0, h, "bold", 0xFFFFFFFF, "left")
            self._text(g, st.toast.value_text, x + w - 116.0, y, 102.0, h, "sub", 0xBCEBEBF5, "right")

    def _draw_peek(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.media:
            return
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        media_accent = 0xFF1DB954 if st.media.is_spotify else th.accent
        pad = 14.0
        cy = y + h * 0.5
        if not self._draw_rounded_art(g, st.media, x + pad, cy - 26.0, 52.0, 14.0, media_accent):
            self._fill_rrect(g, x + pad, cy - 26.0, 52.0, 52.0, 14.0, _with_alpha(media_accent, 0.22))
            self._stroke_rrect(g, x + pad, cy - 26.0, 52.0, 52.0, 14.0, _with_alpha(media_accent, 0.55), 1.0)
            self._draw_music_icon(g, x + pad + 26.0, cy, 13.0, media_accent)

        tx = x + pad + 64.0
        tw = w - (pad + 64.0) - 48.0
        src_label = "SPOTIFY" if st.media.is_spotify else st.media.app_name
        self._text(g, f"NOW PLAYING \u00b7 {src_label}", tx, y + 12.0, tw, 15.0, "tiny", media_accent, "left")
        self._text(g, st.media.title, tx, y + 28.0, tw, 22.0, "title", 0xFFFFFFFF, "left")
        sub = f"{st.media.artist} \u00b7 {st.media.album}" if (st.media.album and st.media.album.lower() != st.media.title.lower()) else st.media.artist
        self._text(g, sub, tx, y + 50.0, tw, 18.0, "sub", 0xA8EBEBF5, "left")
        self._draw_equalizer(g, x + w - 40.0, cy, 22.0, 5, st.media.is_playing, st.media.audio_peak, st.anim_time, media_accent)

    # ---------- Expanded Panel ----------
    def _draw_expanded(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        pad = 16.0
        top_y = y + 10.0
        hdr_h = 28.0
        cy = top_y + hdr_h * 0.5

        # Brand chip: "Shefo Island" (or active media / live network alert)
        has_net_alert = bool(st.toast and st.toast.kind in ("wifi_off", "wifi_on"))
        self._fill_rrect(g, x + pad, top_y + 2.0, 114.0, hdr_h - 4.0, 12.0,
                         _with_alpha(st.toast.accent, 0.22) if has_net_alert else 0x16FFFFFF)
        live_m = bool(st.media and st.media.has_media and st.media.is_playing)
        is_sp = bool(live_m and st.media and st.media.is_spotify)
        dot_col = st.toast.accent if has_net_alert else (0xFF1DB954 if is_sp else (0xFF30D158 if live_m else th.accent))
        self._fill_circle(g, x + pad + 10.0, cy, 3.3, dot_col)
        chip_txt = st.toast.title if has_net_alert else ("Spotify" if is_sp else (st.media.app_name if live_m else "Shefo Island"))
        self._text(g, chip_txt, x + pad + 18.0, top_y, 92.0, hdr_h, "smallb", 0xF2FFFFFF, "left")

        # Center segmented tabs
        tabs = ("Media", "Apps", "Shelf", "Timer", "System")
        seg_w = 285.0
        seg_x = x + w * 0.5 - seg_w * 0.5 + 6.0
        self._fill_rrect(g, seg_x, top_y + 1.0, seg_w, hdr_h - 2.0, 13.0, 0x12FFFFFF)
        tab_w = seg_w / 5.0
        for i, name in enumerate(tabs):
            tx = seg_x + i * tab_w + 2.0
            ty = top_y + 3.0
            tw = tab_w - 4.0
            th_h = hdr_h - 6.0
            self._add_hit(tx, ty, tw, th_h, "tab", i)
            active = (st.tab == i)
            hov = (st.hover_id == "tab" and st.hover_index == i)
            if active:
                self._fill_rrect(g, tx, ty, tw, th_h, 11.0, 0x2AFFFFFF)
                self._stroke_rrect(g, tx, ty, tw, th_h, 11.0, _with_alpha(th.accent, 0.50), 0.9)
            elif hov:
                self._fill_rrect(g, tx, ty, tw, th_h, 11.0, 0x15FFFFFF)
            self._text(g, name, tx, ty, tw, th_h, "smallb", 0xFFFFFFFF if active else 0xA8EBEBF5, "center")
            if i == 2 and st.cfg and st.cfg.shelf_items:
                self._fill_circle(g, tx + tw - 6.0, ty + 5.0, 2.4, th.accent)

        # Pin, Settings, Live Clock
        pin_x = x + w - pad - 102.0
        self._add_hit(pin_x, top_y + 2.0, 24.0, hdr_h - 4.0, "pin")
        if st.pinned or st.hover_id == "pin":
            self._fill_rrect(g, pin_x, top_y + 2.0, 24.0, hdr_h - 4.0, 10.0, th.accent_soft if st.pinned else 0x18FFFFFF)
        self._draw_pin_icon(g, pin_x + 12.0, cy, 5.5, st.pinned, th.accent if st.pinned else 0xBCFFFFFF)

        gear_x = x + w - pad - 74.0
        self._add_hit(gear_x, top_y + 2.0, 24.0, hdr_h - 4.0, "settings")
        in_set = (st.tab == 5)
        if in_set or st.hover_id == "settings":
            self._fill_rrect(g, gear_x, top_y + 2.0, 24.0, hdr_h - 4.0, 10.0, th.accent_soft if in_set else 0x18FFFFFF)
        self._draw_gear_icon(g, gear_x + 12.0, cy, 5.8, th.accent if in_set else 0xBCFFFFFF)

        self._text(g, datetime.datetime.now().strftime("%H:%M"), x + w - pad - 48.0, top_y, 48.0, hdr_h, "bold", 0xF0FFFFFF, "right")

        # Divider
        div_y = top_y + hdr_h + 6.0
        self._line(g, x + pad, div_y, x + w - pad, div_y, 0x18FFFFFF, 1.0)

        bx, by = x + pad, div_y + 8.0
        bw, bh = w - pad * 2.0, (y + h - 14.0) - by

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

    def _draw_media_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        has = bool(st.media and st.media.has_media)
        is_sp = bool(has and st.media and st.media.is_spotify)
        media_accent = 0xFF1DB954 if is_sp else th.accent
        cy = y + h * 0.5

        # Left artwork / visualizer tile (real rounded song cover image when available!)
        art_sz = 108.0
        ax, ay = x + 4.0, cy - art_sz * 0.5 - 2.0
        self._fill_rrect(g, ax - 4.0, ay - 4.0, art_sz + 8.0, art_sz + 8.0, 20.0, _with_alpha(media_accent, 0.20 if has else 0.08))
        if not (has and self._draw_rounded_art(g, st.media, ax, ay, art_sz, 16.0, media_accent)):
            self._fill_rrect(g, ax, ay, art_sz, art_sz, 16.0, th.card_bg)
            self._stroke_rrect(g, ax, ay, art_sz, art_sz, 16.0, _with_alpha(media_accent, 0.45 if has else 0.14), 1.0)
            if has and st.media and st.media.is_playing:
                self._draw_equalizer(g, ax + 28.0, ay + art_sz * 0.5, 44.0, 6, True, st.media.audio_peak, st.anim_time, media_accent)
            else:
                self._draw_music_icon(g, ax + art_sz * 0.5, ay + art_sz * 0.5, 20.0, media_accent if has else 0x80FFFFFF)

        rx = ax + art_sz + 18.0
        rw = (x + w) - rx

        if has and st.media:
            if is_sp:
                self._fill_circle(g, rx + 3.5, y + 9.0, 3.0, 0xFF1DB954)
                self._text(g, "SPOTIFY", rx + 11.0, y + 2.0, rw - 119.0, 14.0, "tiny", 0xFF1DB954, "left")
            else:
                self._text(g, st.media.app_name.upper(), rx, y + 2.0, rw - 108.0, 14.0, "tiny", media_accent, "left")
            self._text(g, st.media.title, rx, y + 16.0, rw - 108.0, 22.0, "title", 0xFFFFFFFF, "left")
            sub = f"{st.media.artist} \u00b7 {st.media.album}" if (st.media.album and st.media.album.lower() != st.media.title.lower()) else (st.media.artist or "Playing")
            self._text(g, sub, rx, y + 38.0, rw - 108.0, 16.0, "sub", 0xB0EBEBF5, "left")

            # Media Tab Quick Actions: Like (Spotify Liked Songs) + Notch Pin (sticks media notch!) + Equalizer
            like_x, act_y = x + w - 98.0, y + 12.0
            self._add_hit(like_x, act_y, 26.0, 26.0, "media_like")
            hov_lk = (st.hover_id == "media_like")
            lk_col = 0xFF1DB954 if st.media_liked else (0xFFFFFFFF if hov_lk else 0xA8FFFFFF)
            if st.media_liked or hov_lk:
                self._fill_rrect(g, like_x, act_y, 26.0, 26.0, 9.0,
                                 0x281DB954 if st.media_liked else 0x1AFFFFFF)
            self._draw_heart_icon(g, like_x + 13.0, act_y + 13.0, 12.5, st.media_liked, lk_col)

            mpin_x = x + w - 68.0
            self._add_hit(mpin_x, act_y, 26.0, 26.0, "lyrics_pin")
            hov_mp = (st.hover_id == "lyrics_pin")
            mp_col = (0xFF30D158 if (th.name == "Dark" and not is_sp) else media_accent) if st.lyrics_pinned else (0xFFFFFFFF if hov_mp else 0xA8FFFFFF)
            if st.lyrics_pinned or hov_mp:
                self._fill_rrect(g, mpin_x, act_y, 26.0, 26.0, 9.0,
                                 _with_alpha(mp_col, 0.24) if st.lyrics_pinned else 0x1AFFFFFF)
            self._draw_pin_icon(g, mpin_x + 13.0, act_y + 13.0, 5.2, st.lyrics_pinned, mp_col)

            self._draw_equalizer(g, x + w - 34.0, act_y + 13.0, 20.0, 5, st.media.is_playing, st.media.audio_peak, st.anim_time, media_accent)

            # Apple Music / Karaoke-style Bold Synced & Scraped Lyrics Spotlight
            if st.cfg and st.cfg.show_lyrics:
                ly_box_y = y + 57.0
                self._fill_rrect(g, rx, ly_box_y, rw, 44.0, 11.0, 0x14FFFFFF)
                self._stroke_rrect(g, rx, ly_box_y, rw, 44.0, 11.0, 0x1AFFFFFF, 1.0)
                bar_col = 0xFF1DB954 if is_sp else (0xFF30D158 if th.name == "Dark" else media_accent)
                self._fill_rrect(g, rx + 5.0, ly_box_y + 7.0, 3.0, 30.0, 1.5, bar_col)
                lyr = st.media.lyrics
                if lyr.found and lyr.current_line:
                    # Top-right compact sync nudge pill group: ‹ [AUTO/+1.5s] ›
                    has_off = (abs(lyr.sync_offset) >= 0.1)
                    badge = (f"{lyr.sync_offset:+.1f}s".replace(".0s", "s")) if has_off else ("SYNC" if lyr.synced else "AUTO")
                    grp_w, grp_h = 76.0, 16.0
                    gx = rx + rw - grp_w - 6.0
                    gy = ly_box_y + 5.0
                    self._fill_rrect(g, gx, gy, grp_w, grp_h, 6.0, 0x16FFFFFF)
                    if has_off:
                        self._stroke_rrect(g, gx, gy, grp_w, grp_h, 6.0, _with_alpha(media_accent, 0.50), 0.8)
                    # Register small buttons BEFORE lyrics_box so hit_test matches them first!
                    self._add_hit(gx, gy - 2.0, 17.0, grp_h + 4.0, "lyrics_back")
                    self._add_hit(gx + 17.0, gy - 2.0, 42.0, grp_h + 4.0, "lyrics_reset")
                    self._add_hit(gx + 59.0, gy - 2.0, 17.0, grp_h + 4.0, "lyrics_fwd")
                    self._add_hit(rx, ly_box_y, rw, 44.0, "lyrics_box")
                    if st.hover_id == "lyrics_back":
                        self._fill_rrect(g, gx + 1.0, gy + 1.0, 15.0, grp_h - 2.0, 5.0, 0x26FFFFFF)
                    elif st.hover_id == "lyrics_fwd":
                        self._fill_rrect(g, gx + 60.0, gy + 1.0, 15.0, grp_h - 2.0, 5.0, 0x26FFFFFF)
                    elif st.hover_id == "lyrics_reset" and has_off:
                        self._fill_rrect(g, gx + 17.0, gy + 1.0, 42.0, grp_h - 2.0, 5.0, _with_alpha(media_accent, 0.18))
                    self._text(g, "\u2039", gx, gy - 0.5, 17.0, grp_h, "smallb",
                               0xFFFFFFFF if st.hover_id == "lyrics_back" else 0xA8EBEBF5, "center")
                    self._text(g, badge, gx + 17.0, gy, 42.0, grp_h, "tiny",
                               media_accent if has_off else (0xFFFFFFFF if st.hover_id == "lyrics_reset" else 0x90EBEBF5), "center")
                    self._text(g, "\u203a", gx + 59.0, gy - 0.5, 17.0, grp_h, "smallb",
                               0xFFFFFFFF if st.hover_id == "lyrics_fwd" else 0xA8EBEBF5, "center")
                    self._draw_lyric_text(g, "exp_cur", lyr.current_line, rx + 15.0, ly_box_y + 3.0, rw - 102.0, 21.0,
                                          0xFFFFFFFF, st.anim_time, st.media.is_playing, "lyric", "lyric_sm", allow_marquee=True)
                    nxt = lyr.next_line or lyr.prev_line
                    if nxt:
                        self._draw_lyric_text(g, "exp_nxt", nxt, rx + 15.0, ly_box_y + 23.0, rw - 24.0, 16.0,
                                              0x80EBEBF5, st.anim_time, st.media.is_playing, "small", "small_sm", allow_marquee=False)
                elif lyr.loading:
                    self._text(g, "\u266a  Finding lyrics\u2026", rx + 15.0, ly_box_y, rw - 24.0, 44.0, "bold", 0x8CEBEBF5, "left")
                else:
                    self._text(g, "\u266a  No lyrics available", rx + 15.0, ly_box_y, rw - 24.0, 44.0, "bold", 0x62EBEBF5, "left")

            # Live Track Progress Bar & MM:SS Timestamps
            prog_y = y + 109.0
            pb_x = rx + 36.0
            pb_w = max(40.0, rw - 72.0)
            pb_cy = prog_y + 8.0
            dur = st.media.duration_sec
            pos = max(0.0, min(dur, st.media.position_sec)) if dur > 1.0 else max(0.0, st.media.position_sec)
            self._text(g, _fmt_mmss(pos), rx, prog_y, 34.0, 16.0, "tiny", 0x9CEBEBF5, "left")
            self._text(g, _fmt_mmss(dur) if dur > 1.0 else "--:--", rx + rw - 34.0, prog_y, 34.0, 16.0, "tiny", 0x9CEBEBF5, "right")
            self._fill_rrect(g, pb_x, pb_cy - 2.0, pb_w, 4.0, 2.0, 0x20FFFFFF)
            if dur > 1.0:
                pfw = pb_w * max(0.0, min(1.0, pos / dur))
                if pfw > 2.0:
                    self._fill_rrect(g, pb_x, pb_cy - 2.0, pfw, 4.0, 2.0, media_accent)
                if st.media.is_playing:
                    self._fill_circle(g, pb_x + pfw, pb_cy, 3.3, 0xFFFFFFFF)
        else:
            self._text(g, "MEDIA CONTROLS", rx, y + 8.0, rw, 14.0, "tiny", 0x88EBEBF5, "left")
            self._text(g, "Nothing playing right now", rx, y + 24.0, rw, 24.0, "title", 0xFFFFFFFF, "left")
            self._text(g, "Play Spotify, YouTube, or VLC \u2014 controls, equalizer & lyrics work live.", rx, y + 48.0, rw, 18.0, "sub", 0x98EBEBF5, "left")

        # Transport controls + Volume slider
        ctl_y = y + 150.0

        def circle_btn(cx: float, rad: float, hid: str, primary: bool):
            self._add_hit(cx - rad, ctl_y - rad, rad * 2.0, rad * 2.0, hid)
            hov = (st.hover_id == hid)
            bg = (0xFFFFFFFF if hov else 0xF0FFFFFF) if primary else (0x28FFFFFF if hov else 0x14FFFFFF)
            self._fill_circle(g, cx, ctl_y, rad, bg)

        # Prev
        px = rx + 18.0
        circle_btn(px, 16.0, "media_prev", False)
        self._fill_rrect(g, px - 6.0, ctl_y - 5.5, 2.2, 11.0, 1.0, 0xFFFFFFFF)
        p = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p))
        gdiplus.GdipAddPathLine(p, px - 2.5, ctl_y, px + 6.0, ctl_y - 5.8)
        gdiplus.GdipAddPathLine(p, px + 6.0, ctl_y - 5.8, px + 6.0, ctl_y + 5.8)
        gdiplus.GdipClosePathFigure(p)
        gdiplus.GdipFillPath(g, self._brush(0xFFFFFFFF), p)
        gdiplus.GdipDeletePath(p)

        # Play / Pause
        plx = rx + 62.0
        circle_btn(plx, 20.0, "media_toggle", True)
        if has and st.media and st.media.is_playing:
            self._fill_rrect(g, plx - 5.5, ctl_y - 6.8, 3.8, 13.6, 1.3, 0xFF0A0D14)
            self._fill_rrect(g, plx + 1.7, ctl_y - 6.8, 3.8, 13.6, 1.3, 0xFF0A0D14)
        else:
            p2 = ctypes.c_void_p()
            gdiplus.GdipCreatePath(0, ctypes.byref(p2))
            gdiplus.GdipAddPathLine(p2, plx - 4.5, ctl_y - 6.8, plx + 7.2, ctl_y)
            gdiplus.GdipAddPathLine(p2, plx + 7.2, ctl_y, plx - 4.5, ctl_y + 6.8)
            gdiplus.GdipClosePathFigure(p2)
            gdiplus.GdipFillPath(g, self._brush(0xFF0A0D14), p2)
            gdiplus.GdipDeletePath(p2)

        # Next
        nx = rx + 106.0
        circle_btn(nx, 16.0, "media_next", False)
        self._fill_rrect(g, nx + 4.0, ctl_y - 5.5, 2.2, 11.0, 1.0, 0xFFFFFFFF)
        p3 = ctypes.c_void_p()
        gdiplus.GdipCreatePath(0, ctypes.byref(p3))
        gdiplus.GdipAddPathLine(p3, nx + 2.5, ctl_y, nx - 6.0, ctl_y - 5.8)
        gdiplus.GdipAddPathLine(p3, nx - 6.0, ctl_y - 5.8, nx - 6.0, ctl_y + 5.8)
        gdiplus.GdipClosePathFigure(p3)
        gdiplus.GdipFillPath(g, self._brush(0xFFFFFFFF), p3)
        gdiplus.GdipDeletePath(p3)

        # Volume mute + interactive slider
        vx = nx + 34.0
        self._add_hit(vx - 4.0, ctl_y - 14.0, 26.0, 28.0, "media_mute")
        self._draw_speaker_icon(g, vx + 9.0, ctl_y, 14.5, st.muted, 0xEAFFFFFF)

        bar_x = vx + 26.0
        bar_w = (x + w - 38.0) - bar_x
        self._last_vol_bar = (bar_x, bar_x + bar_w)
        self._add_hit(bar_x - 4.0, ctl_y - 12.0, bar_w + 8.0, 24.0, "media_vol")
        self._fill_rrect(g, bar_x, ctl_y - 3.0, bar_w, 6.0, 3.0, 0x26FFFFFF)
        pct = 0.0 if st.muted else max(0.0, min(100.0, st.volume_pct))
        vw = bar_w * pct / 100.0
        if vw > 1.0:
            self._fill_rrect(g, bar_x, ctl_y - 3.0, vw, 6.0, 3.0, media_accent)
        self._fill_circle(g, bar_x + vw, ctl_y, 5.0, 0xFFFFFFFF)
        self._add_hit(x + w - 38.0, ctl_y - 12.0, 38.0, 24.0, "media_vol_pct")
        self._text(g, f"{round(pct)}%", x + w - 36.0, ctl_y - 10.0, 36.0, 20.0, "smallb", 0xC8FFFFFF, "right")

    def _get_app_icon_bitmap(self, app_path: str) -> Optional[ctypes.c_void_p]:
        if app_path in self._icon_cache:
            return self._icon_cache[app_path]

        hicon = wt.HICON(0)
        try:
            lo = app_path.lower()
            if lo.startswith("ms-settings"):
                # Official Windows Settings icon from SystemSettings.exe or shell32.dll
                sys_set = os.path.expandvars(r"%SystemRoot%\ImmersiveControlPanel\SystemSettings.exe")
                if os.path.exists(sys_set):
                    shell32.ExtractIconExW(sys_set, 0, ctypes.byref(hicon), None, 1)
                if not hicon.value:
                    shell32.ExtractIconExW(r"C:\Windows\System32\shell32.dll", 316, ctypes.byref(hicon), None, 1)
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
                    sfi = SHFILEINFOW()
                    # SHGFI_ICON (0x100) | SHGFI_LARGEICON (0x0)
                    if shell32.SHGetFileInfoW(resolved, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x100) and sfi.hIcon:
                        hicon = wt.HICON(sfi.hIcon)
                    if not hicon.value:
                        shell32.ExtractIconExW(resolved, 0, ctypes.byref(hicon), None, 1)

            if hicon.value:
                bmp = ctypes.c_void_p()
                if gdiplus.GdipCreateBitmapFromHICON(hicon, ctypes.byref(bmp)) == 0 and bmp.value:
                    self._icon_cache[app_path] = bmp
                    user32.DestroyIcon(hicon)
                    return bmp
                user32.DestroyIcon(hicon)
        except Exception:
            if hicon.value:
                user32.DestroyIcon(hicon)

        self._icon_cache[app_path] = None
        return None

    def _draw_apps_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        self._text(g, "Click \u00d7 to remove an app" if st.apps_edit else "Click any app to launch",
                   x, y, w - 130.0, 22.0, "sub", 0xA8EBEBF5, "left")

        self._add_hit(x + w - 122.0, y, 58.0, 22.0, "app_add")
        self._fill_rrect(g, x + w - 122.0, y, 58.0, 22.0, 10.0, 0x2AFFFFFF if st.hover_id == "app_add" else 0x16FFFFFF)
        self._text(g, "+ Add", x + w - 122.0, y, 58.0, 22.0, "smallb", 0xFFFFFFFF, "center")

        self._add_hit(x + w - 56.0, y, 56.0, 22.0, "app_edit")
        self._fill_rrect(g, x + w - 56.0, y, 56.0, 22.0, 10.0,
                         th.accent_soft if st.apps_edit else (0x2AFFFFFF if st.hover_id == "app_edit" else 0x16FFFFFF))
        self._text(g, "Done" if st.apps_edit else "Edit", x + w - 56.0, y, 56.0, 22.0, "smallb",
                   th.accent if st.apps_edit else 0xFFFFFFFF, "center")

        if not st.cfg:
            return
        badges = (0xFF38BDF8, 0xFF34D399, 0xFFA78BFA, 0xFFF59E0B, 0xFFFB7185, 0xFF60A5FA, 0xFF2DD4BF, 0xFFF97316)
        cols, gap = 4, 10.0
        gt = y + 30.0
        tw = (w - gap * (cols - 1)) / cols
        th_h = (h - 30.0 - gap) * 0.5
        for i, app in enumerate(st.cfg.pinned_apps[:8]):
            r, c = divmod(i, cols)
            tx, ty = x + c * (tw + gap), gt + r * (th_h + gap)
            hov = (st.hover_id == "app_tile" and st.hover_index == i)
            self._fill_rrect(g, tx, ty, tw, th_h, 14.0, 0x20FFFFFF if hov else th.card_bg)
            self._stroke_rrect(g, tx, ty, tw, th_h, 14.0, _with_alpha(th.accent, 0.55) if hov else th.card_border, 1.0)

            bc = badges[i % len(badges)]
            by = ty + th_h * 0.5 - 14.0
            icon_bmp = self._get_app_icon_bitmap(app.path)
            if icon_bmp and icon_bmp.value:
                self._fill_rrect(g, tx + 9.0, by - 1.0, 30.0, 30.0, 8.0, 0x10FFFFFF)
                gdiplus.GdipSetInterpolationMode(g, 7)  # HighQualityBicubic
                gdiplus.GdipDrawImageRect(g, icon_bmp, tx + 11.0, by + 1.0, 26.0, 26.0)
            else:
                self._fill_rrect(g, tx + 10.0, by, 28.0, 28.0, 8.0, _with_alpha(bc, 0.24))
                self._stroke_rrect(g, tx + 10.0, by, 28.0, 28.0, 8.0, _with_alpha(bc, 0.65), 1.0)
                self._text(g, app.name[:1].upper(), tx + 10.0, by, 28.0, 28.0, "bold", bc, "center")
            self._text(g, app.name, tx + 46.0, ty, tw - 54.0, th_h, "bold", 0xF2FFFFFF, "left")

            if st.apps_edit:
                self._add_hit(tx + tw - 22.0, ty + 4.0, 18.0, 18.0, "app_remove", i)
                self._fill_circle(g, tx + tw - 13.0, ty + 13.0, 8.0, 0xFFE11D48)
                self._text(g, "\u00d7", tx + tw - 22.0, ty + 4.0, 18.0, 18.0, "smallb", 0xFFFFFFFF, "center")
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

    def _draw_copy_icon(self, g, cx: float, cy: float, color: int) -> None:
        self._stroke_rrect(g, cx - 2.2, cy - 4.8, 6.2, 7.0, 1.4, color, 1.2)
        self._fill_rrect(g, cx - 4.5, cy - 2.2, 6.2, 7.0, 1.4, 0xFF141822)
        self._stroke_rrect(g, cx - 4.5, cy - 2.2, 6.2, 7.0, 1.4, color, 1.2)

    def _draw_shelf_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        items = st.cfg.shelf_items if st.cfg else []
        if not items:
            self._fill_rrect(g, x, y + 6.0, w, h - 12.0, 18.0, th.card_bg)
            self._stroke_rrect(g, x, y + 6.0, w, h - 12.0, 18.0, 0x35FFFFFF, 1.2)
            cy = y + h * 0.5
            self._text(g, "Drop files or copy images", x, cy - 22.0, w, 22.0, "title", 0xFFFFFFFF, "center")
            self._text(g, "Drag files here or copy any screenshot/image \u00b7 Click to open",
                       x + 16.0, cy + 2.0, w - 32.0, 20.0, "small", 0x98EBEBF5, "center")
            return

        n = len(items)
        self._text(g, f"{n} item{'s' if n != 1 else ''} on shelf \u00b7 Click to open", x, y, w - 80.0, 22.0, "sub", 0xA8EBEBF5, "left")
        self._add_hit(x + w - 64.0, y, 64.0, 22.0, "shelf_clear")
        self._fill_rrect(g, x + w - 64.0, y, 64.0, 22.0, 10.0, 0x35EF4444 if st.hover_id == "shelf_clear" else 0x16FFFFFF)
        self._text(g, "Clear", x + w - 64.0, y, 64.0, 22.0, "smallb", 0xFFFFFFFF, "center")

        cols, gap = 2, 7.0
        top = y + 28.0
        tw = (w - gap) * 0.5
        th_h = 44.0
        for i, it in enumerate(items[:6]):
            r, c = divmod(i, cols)
            tx, ty = x + c * (tw + gap), top + r * (th_h + gap)
            is_img = (not it.is_dir) and (os.path.splitext(it.full_path)[1].lower() in _IMG_EXTS)
            hov = (st.hover_id == "shelf_item" and st.hover_index == i)
            self._fill_rrect(g, tx, ty, tw, th_h, 12.0, 0x20FFFFFF if hov else th.card_bg)
            self._stroke_rrect(g, tx, ty, tw, th_h, 12.0, th.card_border, 1.0)
            # Register action buttons BEFORE shelf_item so hit_test matches buttons first!
            if is_img:
                self._add_hit(tx + tw - 48.0, ty + 10.0, 22.0, 24.0, "shelf_copy", i)
            self._add_hit(tx + tw - 24.0, ty + 10.0, 20.0, 24.0, "shelf_remove", i)
            self._add_hit(tx, ty, tw - (48.0 if is_img else 26.0), th_h, "shelf_item", i)

            if is_img:
                thumb = self._get_image_thumb(it.full_path)
                if thumb and thumb.value:
                    state = ctypes.c_uint32(0)
                    gdiplus.GdipSaveGraphics(g, ctypes.byref(state))
                    cp = self._make_rrect_path(tx + 6.0, ty + 6.0, 32.0, 32.0, 7.0)
                    gdiplus.GdipSetClipPath(g, cp, 1)
                    gdiplus.GdipSetInterpolationMode(g, 7)
                    gdiplus.GdipDrawImageRect(g, thumb, tx + 6.0, ty + 6.0, 32.0, 32.0)
                    gdiplus.GdipDeletePath(cp)
                    gdiplus.GdipRestoreGraphics(g, state)
                    self._stroke_rrect(g, tx + 6.0, ty + 6.0, 32.0, 32.0, 7.0, _with_alpha(th.accent, 0.35), 0.9)
                else:
                    self._fill_rrect(g, tx + 6.0, ty + 6.0, 32.0, 32.0, 7.0, th.accent_soft)
                    self._text(g, "IMG", tx + 6.0, ty + 6.0, 32.0, 32.0, "tiny", th.accent, "center")
                txt_x, txt_w = tx + 44.0, tw - 94.0
                meta = "Image \u00b7 " + format_bytes(it.size_bytes)
                cp_hov = (st.hover_id == "shelf_copy" and st.hover_index == i)
                if cp_hov:
                    self._fill_rrect(g, tx + tw - 48.0, ty + 11.0, 22.0, 22.0, 6.0, _with_alpha(th.accent, 0.22))
                self._draw_copy_icon(g, tx + tw - 37.0, ty + 22.0, th.accent if cp_hov else 0xB8FFFFFF)
            else:
                self._fill_rrect(g, tx + 8.0, ty + 9.0, 26.0, 26.0, 7.0, 0x33F59E0B if it.is_dir else th.accent_soft)
                self._text(g, "D" if it.is_dir else "F", tx + 8.0, ty + 9.0, 26.0, 26.0, "smallb",
                           0xFFF59E0B if it.is_dir else th.accent, "center")
                txt_x, txt_w = tx + 40.0, tw - 68.0
                meta = "Folder" if it.is_dir else format_bytes(it.size_bytes)

            self._text(g, it.name, txt_x, ty + 5.0, txt_w, 18.0, "bold", 0xFFFFFFFF, "left")
            self._text(g, meta, txt_x, ty + 23.0, txt_w, 16.0, "tiny", 0x8CEBEBF5, "left")
            rm_col = 0xFFFF453A if (st.hover_id == "shelf_remove" and st.hover_index == i) else 0x88FFFFFF
            self._text(g, "\u00d7", tx + tw - 24.0, ty + 10.0, 20.0, 24.0, "bold", rm_col, "center")

    def _draw_timer_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.timer:
            return
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        cx, cy, rad = x + 90.0, y + h * 0.5, 58.0
        self._stroke_circle(g, cx, cy, rad, 0x1EFFFFFF, 7.0)

        frac = (st.timer.remaining_sec / st.timer.total_sec) if st.timer.total_sec > 0 else 0.0
        ring_col = 0xFF30D158 if st.timer.on_break else (0xFFFF9F0A if st.timer.focus_mode else th.accent)
        if frac > 0.005:
            pen = ctypes.c_void_p()
            gdiplus.GdipCreatePen1(ring_col, ctypes.c_float(7.0), 2, ctypes.byref(pen))
            gdiplus.GdipSetPenStartCap(pen, 2)
            gdiplus.GdipSetPenEndCap(pen, 2)
            gdiplus.GdipDrawArc(g, pen, cx - rad, cy - rad, rad * 2.0, rad * 2.0, -90.0, 360.0 * min(1.0, frac))
            gdiplus.GdipDeletePen(pen)

        t_str = f"{st.timer.remaining_sec // 60:02d}:{st.timer.remaining_sec % 60:02d}"
        self._text(g, t_str, cx - 54.0, cy - 22.0, 108.0, 32.0, "huge", 0xFFFFFFFF, "center")
        lbl = (("Break time" if st.timer.on_break else "Focus mode") if st.timer.focus_mode else "Running") if st.timer.running else (
            "Paused" if st.timer.remaining_sec > 0 else "Pick a time")
        self._text(g, lbl, cx - 50.0, cy + 12.0, 100.0, 18.0, "small", 0xA8EBEBF5, "center")

        rx = x + 186.0
        self._text(g, "QUICK PRESETS", rx, y + 12.0, w - 190.0, 16.0, "tiny", 0x8CEBEBF5, "left")
        px, py = rx, y + 34.0
        for i, pl in enumerate(("1m", "5m", "10m", "25m", "Focus 25/5")):
            pw = 96.0 if i == 4 else 52.0
            self._add_hit(px, py, pw, 34.0, "timer_preset", i)
            hov = (st.hover_id == "timer_preset" and st.hover_index == i)
            is_f = (i == 4 and st.timer.focus_mode)
            self._fill_rrect(g, px, py, pw, 34.0, 12.0, 0x33FF9F0A if is_f else (0x26FFFFFF if hov else 0x15FFFFFF))
            self._stroke_rrect(g, px, py, pw, 34.0, 12.0, 0xFFFF9F0A if is_f else 0x1EFFFFFF, 1.0)
            self._text(g, pl, px, py, pw, 34.0, "smallb", 0xFFFF9F0A if is_f else 0xFFFFFFFF, "center")
            px += pw + 8.0

        ay = y + 94.0
        self._add_hit(rx, ay, 96.0, 38.0, "timer_reset")
        self._fill_rrect(g, rx, ay, 96.0, 38.0, 14.0, 0x28FFFFFF if st.hover_id == "timer_reset" else 0x15FFFFFF)
        self._text(g, "Reset", rx, ay, 96.0, 38.0, "bold", 0xE8FFFFFF, "center")

        go_w = (x + w - 8.0) - (rx + 108.0)
        self._add_hit(rx + 108.0, ay, go_w, 38.0, "timer_start")
        go_col = 0xFFFF9F0A if st.timer.running else th.accent
        self._fill_rrect(g, rx + 108.0, ay, go_w, 38.0, 14.0, _with_alpha(go_col, 1.0 if st.hover_id == "timer_start" else 0.90))
        self._text(g, "Pause" if st.timer.running else "Start Timer", rx + 108.0, ay, go_w, 38.0, "bold", 0xFF0A0D14, "center")

    def _draw_system_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        th = get_theme(st.cfg.theme_index if st.cfg else 0)
        gap = 10.0
        tw = w - gap * 2.0
        c1w, c2w, c3w = tw * 0.40, tw * 0.27, tw * 0.33
        c1x, c2x, c3x = x, x + c1w + gap, x + c1w + gap + c2w + gap

        for cx, cw in ((c1x, c1w), (c2x, c2w), (c3x, c3w)):
            self._fill_rrect(g, cx, y, cw, h, 16.0, th.card_bg)
            self._stroke_rrect(g, cx, y, cw, h, 16.0, th.card_border, 1.0)

        # === CARD 1: LIVE WI-FI ACTIVITY + WEATHER ===
        if st.sys:
            net = st.sys.net
            conn = net.link_type != "none"
            wcol = 0xFFFF453A if not conn else (th.accent if net.internet_connected else 0xFFF59E0B)
            self._draw_wifi_icon(g, c1x + 20.0, y + 20.0, 14.0, net.signal_quality, conn, wcol)
            ntitle = "Disconnected" if not conn else (net.ssid or ("Wi-Fi" if net.link_type == "wifi" else "Ethernet"))
            self._text(g, ntitle, c1x + 34.0, y + 9.0, c1w - 86.0, 20.0, "bold", 0xFFFFFFFF, "left")

            sig_str = "Offline" if not conn else (f"{net.signal_quality}%" if net.link_type == "wifi" else "LAN")
            self._text(g, sig_str, c1x + c1w - 54.0, y + 9.0, 42.0, 20.0, "bold", wcol, "right")

            # Live Download & Upload speeds
            self._text(g, "\u2193 " + format_speed(net.rx_bps), c1x + 12.0, y + 32.0, c1w * 0.50, 18.0, "bold", 0xFF38BDF8, "left")
            self._text(g, "\u2191 " + format_speed(net.tx_bps), c1x + c1w * 0.46, y + 32.0, c1w * 0.54 - 12.0, 18.0, "bold", 0xFF34D399, "right")

            # Live 28-sample Wi-Fi Activity Sparkline!
            spx, spy, spw, sph = c1x + 12.0, y + 52.0, c1w - 24.0, 40.0
            self._fill_rrect(g, spx, spy, spw, sph, 8.0, 0x1C000000)
            self._stroke_rrect(g, spx, spy, spw, sph, 8.0, 0x16FFFFFF, 0.8)

            hist = net.history
            n_pts = len(hist)
            max_v = max(24.0, max(hist) if hist else 24.0)
            sx0, sw = spx + 4.0, spw - 8.0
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
                gdiplus.GdipFillPath(g, self._brush(_with_alpha(wcol, 0.24)), fp)

                pen = ctypes.c_void_p()
                gdiplus.GdipCreatePen1(_with_alpha(wcol, 0.95), ctypes.c_float(1.6), 2, ctypes.byref(pen))
                gdiplus.GdipSetPenLineJoin(pen, 2)
                gdiplus.GdipDrawPath(g, pen, lp)
                gdiplus.GdipDeletePen(pen)
                gdiplus.GdipDeletePath(fp)
                gdiplus.GdipDeletePath(lp)

            # Real Internet Speed (Mbps, click to re-test!) & Live ICMP Ping
            spd_x, spd_y, spd_w, spd_h = c1x + 12.0, y + 94.0, c1w - 78.0, 18.0
            self._add_hit(spd_x, spd_y, spd_w, spd_h, "speed_test")
            hov_sp = (st.hover_id == "speed_test")
            if net.speed_testing:
                spd_lbl = "Testing speed\u2026"
                spd_col = th.accent
            elif conn and net.speed_mbps > 0:
                spd_lbl = f"\u26a1 {net.speed_mbps:.1f} Mbps \u00b7 Retest"
                spd_col = 0xFFFFFFFF if hov_sp else 0xD8EBEBF5
            else:
                spd_lbl = f"{net.wifi_gen} \u00b7 Click to test" if conn else "No network"
                spd_col = th.accent if hov_sp else 0x90EBEBF5
            if hov_sp:
                self._fill_rrect(g, spd_x - 4.0, spd_y, spd_w + 4.0, spd_h, 6.0, 0x18FFFFFF)
            self._text(g, spd_lbl, spd_x, spd_y, spd_w, spd_h, "tiny", spd_col, "left")

            if conn and net.ping_ms >= 0:
                p_col = 0xFF30D158 if net.ping_ms < 50 else (0xFFFF9F0A if net.ping_ms < 120 else 0xFFFF453A)
                self._text(g, f"{net.ping_ms} ms", c1x + c1w - 66.0, y + 95.0, 54.0, 16.0, "tiny", p_col, "right")
            else:
                self._text(g, "-- ms", c1x + c1w - 66.0, y + 95.0, 54.0, 16.0, "tiny", 0x60EBEBF5, "right")

            # Current IP Location & Public IP
            if net.ip_location or net.public_ip:
                ip_line = f"{net.ip_location} \u00b7 {net.public_ip}" if (net.ip_location and net.public_ip) else (net.ip_location or net.public_ip)
            else:
                ip_line = "Detecting IP location\u2026"
            self._text(g, ip_line, c1x + 12.0, y + 114.0, c1w - 24.0, 15.0, "tiny", 0xA8EBEBF5, "left")

            # Compact Weather footer
            self._line(g, c1x + 10.0, y + h - 34.0, c1x + c1w - 10.0, y + h - 34.0, 0x16FFFFFF, 1.0)
            if st.weather and st.weather.valid:
                self._draw_weather_icon(g, c1x + 22.0, y + h - 17.0, 13.0, st.weather.weather_code, st.weather.is_day)
                wtxt = f"{round(st.weather.temp_c)}\u00b0 \u00b7 {st.weather.condition} \u00b7 {st.weather.city}"
                self._text(g, wtxt, c1x + 36.0, y + h - 28.0, c1w - 46.0, 22.0, "small", 0xDCEBEBF5, "left")
            else:
                self._text(g, "Weather updating\u2026", c1x + 12.0, y + h - 26.0, c1w - 24.0, 18.0, "tiny", 0x70EBEBF5, "left")

        # === CARD 2: CPU / RAM / BATTERY / PRIVACY ===
        if st.sys:
            def draw_meter(my: float, lbl: str, val_s: str, pct: int, force_col: int = 0):
                self._text(g, lbl, c2x + 12.0, my, 64.0, 16.0, "small", 0xB8EBEBF5, "left")
                self._text(g, val_s, c2x + 62.0, my, c2w - 74.0, 16.0, "smallb", 0xFFFFFFFF, "right")
                bw = c2w - 24.0
                self._fill_rrect(g, c2x + 12.0, my + 20.0, bw, 5.0, 2.5, 0x22FFFFFF)
                col = force_col if force_col else (0xFFFF453A if pct >= 85 else (0xFFFF9F0A if pct >= 60 else 0xFF30D158))
                fw = max(3.0, bw * max(0, min(100, pct)) / 100.0)
                self._fill_rrect(g, c2x + 12.0, my + 20.0, fw, 5.0, 2.5, col)

            draw_meter(y + 12.0, "CPU", f"{st.sys.cpu_pct}%", st.sys.cpu_pct)
            draw_meter(y + 52.0, "Memory", f"{st.sys.ram_used_gb:.1f}/{st.sys.ram_total_gb:.0f} GB", st.sys.ram_pct)
            if st.sys.has_battery:
                bcol = 0xFF30D158 if st.sys.battery_charging else (0xFFFF453A if st.sys.battery_pct <= 20 else th.accent)
                bstr = f"{st.sys.battery_pct}%{' \u26a1' if st.sys.battery_charging else ''}"
                draw_meter(y + 92.0, "Battery", bstr, st.sys.battery_pct, bcol)
            else:
                draw_meter(y + 92.0, "Power", "AC Plugged", 100, th.accent)

            pv = st.sys.mic_in_use or st.sys.cam_in_use
            pv_col = 0xFF30D158 if st.sys.cam_in_use else (0xFFFF9F0A if st.sys.mic_in_use else 0x70EBEBF5)
            self._fill_circle(g, c2x + 16.0, y + h - 17.0, 3.5, pv_col)
            pv_txt = "Mic & Cam idle" if not pv else f"{'Cam' if st.sys.cam_in_use else 'Mic'}: {st.sys.privacy_app or 'In use'}"
            self._text(g, pv_txt, c2x + 25.0, y + h - 26.0, c2w - 35.0, 18.0, "tiny", 0xFFFFFFFF if pv else 0x82EBEBF5, "left")

        # === CARD 3: CLIPBOARD HISTORY ===
        self._text(g, "Clipboard", c3x + 12.0, y + 9.0, c3w - 36.0, 18.0, "bold", 0xFFFFFFFF, "left")
        self._add_hit(c3x + c3w - 28.0, y + 8.0, 20.0, 20.0, "clip_clear")
        self._text(g, "\u00d7", c3x + c3w - 28.0, y + 8.0, 20.0, 20.0, "bold",
                   0xFFFF453A if st.hover_id == "clip_clear" else 0x88FFFFFF, "center")

        if not st.clips:
            self._text(g, "Copy text to save it", c3x + 8.0, y + 66.0, c3w - 16.0, 22.0, "small", 0x6CEBEBF5, "center")
        else:
            pin_accent = 0xFF30D158 if th.name == "Dark" else th.accent
            cy_c = y + 32.0
            rx_c = c3x + 7.0
            rw_c = c3w - 14.0
            for i, item in enumerate(st.clips[:5]):
                # Register action buttons BEFORE clip_item so hit_test matches Pin/Delete first!
                self._add_hit(rx_c + rw_c - 18.0, cy_c + 2.0, 17.0, 20.0, "clip_delete", i)
                self._add_hit(rx_c + rw_c - 36.0, cy_c + 2.0, 18.0, 20.0, "clip_pin", i)
                self._add_hit(rx_c, cy_c, rw_c - 37.0, 24.0, "clip_item", i)
                hov_row = (st.hover_id == "clip_item" and st.hover_index == i)
                hov_pin = (st.hover_id == "clip_pin" and st.hover_index == i)
                hov_del = (st.hover_id == "clip_delete" and st.hover_index == i)
                bg = _with_alpha(pin_accent, 0.14) if item.pinned else (0x24FFFFFF if hov_row else 0x0FFFFFFF)
                self._fill_rrect(g, rx_c, cy_c, rw_c, 24.0, 7.0, bg)
                if item.pinned:
                    self._stroke_rrect(g, rx_c, cy_c, rw_c, 24.0, 7.0, _with_alpha(pin_accent, 0.38), 0.85)
                self._text(g, item.text, rx_c + 6.0, cy_c, rw_c - 44.0, 24.0, "small", 0xF0FFFFFF if item.pinned else 0xE6FFFFFF, "left")
                if hov_pin:
                    self._fill_rrect(g, rx_c + rw_c - 36.0, cy_c + 3.0, 18.0, 18.0, 5.0, 0x20FFFFFF)
                pcol = pin_accent if item.pinned else (0xFFFFFFFF if hov_pin else 0x72FFFFFF)
                self._draw_pin_icon(g, rx_c + rw_c - 27.0, cy_c + 12.0, 3.6, item.pinned, pcol)
                if hov_del:
                    self._fill_rrect(g, rx_c + rw_c - 18.0, cy_c + 3.0, 17.0, 18.0, 5.0, 0x28FF453A)
                dcol = 0xFFFF453A if hov_del else 0x6CFFFFFF
                self._text(g, "\u00d7", rx_c + rw_c - 18.0, cy_c + 1.0, 17.0, 22.0, "bold", dcol, "center")
                cy_c += 27.0

    def _draw_settings_tab(self, g, st: RenderState, x: float, y: float, w: float, h: float) -> None:
        if not st.cfg:
            return
        th = get_theme(st.cfg.theme_index)
        tx = x + 56.0
        rw = w - 56.0

        # Row 1 (2 sub-rows x 6 swatches = 12 themes)
        self._text(g, "THEME", x, y, 54.0, 39.0, "tiny", 0x8CEBEBF5, "left")
        cols = 6
        sw_w = (rw - (cols - 1) * 4.0) / cols
        for i, t in enumerate(THEMES[:12]):
            tr, tc = divmod(i, cols)
            sx = tx + tc * (sw_w + 4.0)
            sy = y + tr * 21.0
            self._add_hit(sx, sy, sw_w, 18.0, "theme", i)
            sel = (st.cfg.theme_index == i)
            hov = (st.hover_id == "theme" and st.hover_index == i)
            self._fill_rrect(g, sx, sy, sw_w, 18.0, 6.5, 0x2AFFFFFF if sel else (0x1DFFFFFF if hov else 0x11FFFFFF))
            self._stroke_rrect(g, sx, sy, sw_w, 18.0, 6.5, t.accent if sel else 0x18FFFFFF, 1.25 if sel else 0.9)
            if t.accent2:
                self._fill_circle(g, sx + 7.5, sy + 9.0, 2.8, t.accent)
                self._fill_circle(g, sx + 11.2, sy + 9.0, 2.3, t.accent2)
                lbl_x = sx + 15.5
            else:
                self._fill_circle(g, sx + 8.0, sy + 9.0, 2.9, t.accent)
                lbl_x = sx + 13.5
            self._text(g, t.name, lbl_x, sy, (sx + sw_w) - lbl_x - 2.0, 18.0, "tiny", 0xFFFFFFFF if sel else 0xD6FFFFFF, "left")

        # Row 2: 5 Island Styles (Pill / Notch / Glass / Neon / Minimal)
        py_sty = y + 44.0
        self._text(g, "STYLE", x, py_sty, 54.0, 20.0, "tiny", 0x8CEBEBF5, "left")
        st_w = (rw - (len(STYLES) - 1) * 5.0) / len(STYLES)
        for i, (skey, slabel) in enumerate(STYLES):
            sx = tx + i * (st_w + 5.0)
            self._add_hit(sx, py_sty, st_w, 20.0, "style", i)
            sel_s = (st.cfg.style == skey)
            hov_s = (st.hover_id == "style" and st.hover_index == i)
            self._fill_rrect(g, sx, py_sty, st_w, 20.0, 7.0,
                             th.accent_soft if sel_s else (0x22FFFFFF if hov_s else 0x12FFFFFF))
            self._stroke_rrect(g, sx, py_sty, st_w, 20.0, 7.0,
                               th.accent if sel_s else 0x1AFFFFFF, 1.2 if sel_s else 1.0)
            self._text(g, slabel, sx, py_sty, st_w, 20.0, "smallb",
                       th.accent if sel_s else 0xE6FFFFFF, "center")

        # Row 3: Layout Orientation (Horiz / Vert) + Weather Location (City / Auto)
        py_lay = y + 69.0
        self._text(g, "LAYOUT", x, py_lay, 54.0, 20.0, "tiny", 0x8CEBEBF5, "left")
        half = (112.0 - 4.0) * 0.5
        for idx_p, lbl_p in enumerate(("Horiz", "Vert")):
            bx = tx + idx_p * (half + 4.0)
            self._add_hit(bx, py_lay, half, 20.0, "orientation", idx_p)
            sel_p = ((1 if st.cfg.orientation == "vertical" else 0) == idx_p)
            hov_p = (st.hover_id == "orientation" and st.hover_index == idx_p)
            self._fill_rrect(g, bx, py_lay, half, 20.0, 7.0,
                             th.accent_soft if sel_p else (0x22FFFFFF if hov_p else 0x12FFFFFF))
            self._stroke_rrect(g, bx, py_lay, half, 20.0, 7.0,
                               th.accent if sel_p else 0x1AFFFFFF, 1.2 if sel_p else 1.0)
            self._text(g, lbl_p, bx, py_lay, half, 20.0, "smallb",
                       th.accent if sel_p else 0xE2FFFFFF, "center")

        loc_x = tx + 122.0
        loc_w = (x + w) - loc_x
        cur_city = st.cfg.weather_city if st.cfg.weather_city else (
            st.weather.city if (st.weather and st.weather.valid and st.weather.city) else "Auto"
        )
        city_pill_w = max(80.0, loc_w - 104.0)
        self._fill_rrect(g, loc_x, py_lay, city_pill_w, 20.0, 7.0, 0x0FFFFFFF)
        self._text(g, f"\u2600 {cur_city}", loc_x + 7.0, py_lay, city_pill_w - 10.0, 20.0, "small", 0xECFFFFFF, "left")

        set_x = loc_x + city_pill_w + 5.0
        self._add_hit(set_x, py_lay, 54.0, 20.0, "set_city")
        self._fill_rrect(g, set_x, py_lay, 54.0, 20.0, 7.0, th.accent_soft if st.hover_id == "set_city" else 0x18FFFFFF)
        self._stroke_rrect(g, set_x, py_lay, 54.0, 20.0, 7.0, _with_alpha(th.accent, 0.55), 1.0)
        self._text(g, "City", set_x, py_lay, 54.0, 20.0, "smallb", th.accent, "center")

        auto_x = set_x + 59.0
        self._add_hit(auto_x, py_lay, 40.0, 20.0, "auto_city")
        is_auto = not bool(st.cfg.weather_city)
        self._fill_rrect(g, auto_x, py_lay, 40.0, 20.0, 7.0, 0x24FFFFFF if st.hover_id == "auto_city" else 0x12FFFFFF)
        self._text(g, "Auto", auto_x, py_lay, 40.0, 20.0, "tiny", 0xFFFFFFFF if is_auto else 0x9CEBEBF5, "center")

        # Row 4: 6 Dynamic Position Presets (Horizontal or Vertical)
        py_pos = y + 94.0
        self._text(g, "POSITION", x, py_pos, 54.0, 20.0, "tiny", 0x8CEBEBF5, "left")
        pos_list = VERTICAL_POSITIONS if st.cfg.orientation == "vertical" else POSITIONS
        pw_pos = (rw - (len(pos_list) - 1) * 5.0) / len(pos_list)
        for i, (pkey, plabel) in enumerate(pos_list):
            px = tx + i * (pw_pos + 5.0)
            self._add_hit(px, py_pos, pw_pos, 20.0, "position", i)
            sel = (st.cfg.position == pkey)
            hov = (st.hover_id == "position" and st.hover_index == i)
            self._fill_rrect(g, px, py_pos, pw_pos, 20.0, 7.0,
                             th.accent_soft if sel else (0x22FFFFFF if hov else 0x12FFFFFF))
            self._stroke_rrect(g, px, py_pos, pw_pos, 20.0, 7.0,
                               th.accent if sel else 0x1AFFFFFF, 1.2 if sel else 1.0)
            self._text(g, plabel, px, py_pos, pw_pos, 20.0, "smallb",
                       th.accent if sel else 0xE6FFFFFF, "center")

        # Rows 5..7: 5 Toggles + VS Code Mode selector (Thin Line / Hide / Normal)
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
        ry0 = y + 120.0
        for i, (lbl, val) in enumerate(toggles):
            r, c = divmod(i, 2)
            rx, ry = x + c * (col_w + 12.0), ry0 + r * 23.0
            self._add_hit(rx, ry, col_w, 20.0, "toggle", i)
            hov = (st.hover_id == "toggle" and st.hover_index == i)
            self._fill_rrect(g, rx, ry, col_w, 20.0, 7.0, 0x1CFFFFFF if hov else 0x0EFFFFFF)

            if val is None:
                self._text(g, lbl, rx + 10.0, ry, col_w - 84.0, 20.0, "small", 0xEAFFFFFF, "left")
                cur_vs = vs_labels.get(st.cfg.vscode_mode, "Thin Line")
                badge_col = (0xFF30D158 if th.name == "Dark" else th.accent) if st.cfg.vscode_mode != "normal" else 0xB8EBEBF5
                bx = rx + col_w - 72.0
                self._fill_rrect(g, bx, ry + 2.0, 66.0, 16.0, 6.0, _with_alpha(badge_col, 0.22))
                self._stroke_rrect(g, bx, ry + 2.0, 66.0, 16.0, 6.0, _with_alpha(badge_col, 0.55), 0.9)
                self._text(g, cur_vs, bx, ry + 2.0, 66.0, 16.0, "tiny", badge_col, "center")
            else:
                self._text(g, lbl, rx + 10.0, ry, col_w - 46.0, 20.0, "small", 0xEAFFFFFF, "left")
                sw_x, sw_cy = rx + col_w - 35.0, ry + 10.0
                is_mono_accent = th.name in ("Dark", "Carbon")
                track_on = 0xFF30D158 if th.name == "Dark" else th.accent
                track_off = 0x24FFFFFF if is_mono_accent else 0x2EFFFFFF
                self._fill_rrect(g, sw_x, sw_cy - 6.5, 28.0, 13.0, 6.5, track_on if val else track_off)
                if not val:
                    self._stroke_rrect(g, sw_x, sw_cy - 6.5, 28.0, 13.0, 6.5, 0x34FFFFFF, 1.0)
                kx = (sw_x + 21.0) if val else (sw_x + 7.0)
                knob_col = 0xFF09090B if (val and th.name == "Carbon") else 0xFFFFFFFF
                self._fill_circle(g, kx, sw_cy, 4.8, knob_col)

    # ---------- Master Render & Present ----------
    def render_and_present(self, hwnd: int, win_x: int, win_y: int, st: RenderState) -> bool:
        if not self._mem_dc.value or not self._dib.value:
            return False
        self._hits.clear()

        g = ctypes.c_void_p()
        if gdiplus.GdipCreateFromHDC(self._mem_dc, ctypes.byref(g)) != 0 or not g.value:
            return False
        try:
            gdiplus.GdipGraphicsClear(g, 0x00000000)  # Alpha=0 outside pill => click-through!
            gdiplus.GdipSetSmoothingMode(g, 4)        # SmoothingModeAntiAlias
            gdiplus.GdipSetTextRenderingHint(g, 4)    # TextRenderingHintAntiAliasGridFit
            gdiplus.GdipSetPixelOffsetMode(g, 4)      # PixelOffsetModeHalf
            gdiplus.GdipScaleWorldTransform(g, ctypes.c_float(self._dpi_scale), ctypes.c_float(self._dpi_scale), 0)

            pos = st.position or "top_center"
            pw, ph, pr = st.pill_w, st.pill_h, st.pill_r
            flat_edge = self._resolve_flat_edge(st)
            is_vert = (st.orientation == "vertical")

            if is_vert:
                if pos.startswith("right_"):
                    px = (self.CANVAS_W - pw) if flat_edge == "right" else (self.CANVAS_W - pw - 10.0)
                else:
                    px = 0.0 if flat_edge == "left" else 10.0
                if pos.endswith("_top"):
                    py = 14.0
                elif pos.endswith("_bottom"):
                    py = self.CANVAS_H - ph - 14.0
                else:
                    py = (self.CANVAS_H - ph) * 0.5
            else:
                if pos.endswith("_left"):
                    px = 18.0
                elif pos.endswith("_right"):
                    px = self.CANVAS_W - pw - 18.0
                else:
                    px = (self.CANVAS_W - pw) * 0.5

                if pos.startswith("bottom_"):
                    py = (self.CANVAS_H - ph) if flat_edge == "bottom" else (self.CANVAS_H - ph - 12.0)
                else:
                    py = 0.0 if flat_edge == "top" else st.pill_top

            self._last_pill = (px, py, pw, ph)
            self._draw_shell(g, st, px, py, pw, ph, pr)

            # Clip contents cleanly to pill/notch capsule with smooth morph gating
            cp = self._make_rrect_path(px, py, pw, ph, pr, flat_edge)
            gdiplus.GdipSetClipPath(g, cp, 0)
            if st.mode == "thin":
                # Ultra-sleek thin handle line in VS Code (hover or click to expand!)
                th = get_theme(st.cfg.theme_index if st.cfg else 0)
                line_col = 0xCCFFFFFF if th.name in ("Dark", "Carbon") else _with_alpha(th.accent, 0.85)
                self._fill_rrect(g, px, py, pw, ph, ph * 0.5, 0xCC0A0C12)
                self._fill_rrect(g, px + 14.0, py + 1.5, max(12.0, pw - 28.0), max(2.0, ph - 3.0), (ph - 3.0) * 0.5, line_col)
                gdiplus.GdipResetClip(g)
                gdiplus.GdipDeletePath(cp)
                self._add_hit(px - 8.0, max(0.0, py - 4.0), pw + 16.0, ph + 14.0, "pill_body")
            else:
                if st.mode == "expanded":
                    # Wait until capsule is >52% open before drawing expanded content (zero squished text!)
                    if st.morph_t >= 0.52 and pw >= 420.0 and ph >= 150.0:
                        self._draw_expanded(g, st, px, py, pw, ph)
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
                gdiplus.GdipResetClip(g)
                gdiplus.GdipDeletePath(cp)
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
