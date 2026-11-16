import sys
import traceback
import threading
import ctypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Use physical screen pixels consistently for screenshots and mouse coordinates.
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

import webview


def _write_startup_error(exc_type, exc, tb):
    try:
        with (ROOT / "startup_error.log").open("a", encoding="utf-8") as stream:
            stream.write("\n\n===== UNHANDLED PYTHON ERROR =====\n")
            stream.write("".join(traceback.format_exception(exc_type, exc, tb)))
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _write_startup_error
if hasattr(threading, "excepthook"):
    def _thread_error(args):
        _write_startup_error(args.exc_type, args.exc_value, args.exc_traceback)
    threading.excepthook = _thread_error


def _fit_borderless_to_screen():
    """Make the WebView borderless and exactly screen-sized, including over taskbar."""
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.SetWindowPos.restype = ctypes.c_bool
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        user32.GetWindowThreadProcessId.restype = ctypes.c_ulong
        screen_w = user32.GetSystemMetrics(0)
        screen_h = user32.GetSystemMetrics(1)
        current_pid = __import__("os").getpid()
        hwnd_found = []
        enum_callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def enum_callback(hwnd, _):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == current_pid and user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length:
                    title = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, title, length + 1)
                    if "PoE2 Trade Search" in title.value:
                        hwnd_found.append(hwnd)
                        return False
            return True

        user32.EnumWindows(enum_callback_type(enum_callback), 0)
        if not hwnd_found:
            return
        hwnd = hwnd_found[0]
        GWL_STYLE = -16
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        WS_CAPTION = 0x00C00000
        WS_THICKFRAME = 0x00040000
        WS_MINIMIZEBOX = 0x00020000
        WS_MAXIMIZEBOX = 0x00010000
        style &= ~(WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
        user32.SetWindowLongW(hwnd, GWL_STYLE, style)
        SWP_NOZORDER = 0x0004
        SWP_FRAMECHANGED = 0x0020
        SWP_SHOWWINDOW = 0x0040
        user32.SetWindowPos(
            hwnd, None, 0, 0, screen_w, screen_h,
            SWP_NOZORDER | SWP_FRAMECHANGED | SWP_SHOWWINDOW
        )
    except Exception:
        with (ROOT / "startup_error.log").open("a", encoding="utf-8") as stream:
            stream.write("\n===== WINDOW SIZE ERROR =====\n")
            stream.write(traceback.format_exc())


def main():
    bridge = None
    hot_reloader = None
    try:
        bridge = __import__("poe2_trade.app", fromlist=["DesktopBridge"]).DesktopBridge()
        if sys.platform == "win32":
            user32 = ctypes.windll.user32
            screen_w = user32.GetSystemMetrics(0)
            screen_h = user32.GetSystemMetrics(1)
        else:
            screen_w, screen_h = 1500, 950

        window = webview.create_window(
            "PoE2 Trade Search",
            str(ROOT / "web" / "index.html"),
            js_api=bridge,
            width=screen_w,
            height=screen_h,
            x=0,
            y=0,
            min_size=(1100, 700),
            resizable=True,
            fullscreen=False,
        )
        bridge.set_window(window)

        def after_loaded():
            nonlocal hot_reloader
            _fit_borderless_to_screen()
            try:
                from poe2_trade.hot_reload import WebHotReloader
                hot_reloader = WebHotReloader(window, ROOT / "web")
                hot_reloader.start()
            except Exception:
                with (ROOT / "startup_error.log").open("a", encoding="utf-8") as stream:
                    stream.write("\n===== HOT RELOAD START ERROR =====\n")
                    stream.write(traceback.format_exc())

        webview.start(func=after_loaded, debug=False, private_mode=False)
    except BaseException:
        _write_startup_error(*sys.exc_info())
        raise


if __name__ == "__main__":
    main()
