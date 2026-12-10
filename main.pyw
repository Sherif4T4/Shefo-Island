import ctypes
import os
import sys
import traceback

kernel32 = ctypes.WinDLL("kernel32")
user32 = ctypes.WinDLL("user32")
ole32 = ctypes.WinDLL("ole32")

WM_APP_WAKE = 0x8000 + 22


def _log_error(text: str) -> None:
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "ShefoIsland")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "error.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


def main() -> int:
    # Single-instance check: if already running on this desktop, wake & expand it!
    existing = user32.FindWindowW("ShefoIslandWindowClass", None)
    if existing:
        user32.PostMessageW(existing, WM_APP_WAKE, 0, 0)
        return 0

    # Per-Monitor DPI Awareness v2
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass

    ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED

    code = 0
    try:
        from shefo_island.app import IslandApp

        app = IslandApp()
        try:
            if app.init():
                code = app.run()
        finally:
            app.shutdown()
    except Exception:
        _log_error(traceback.format_exc())
        code = 1
    finally:
        ole32.CoUninitialize()
    return code


if __name__ == "__main__":
    sys.exit(main())
