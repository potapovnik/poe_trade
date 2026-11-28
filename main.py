import sys
import traceback
import threading
import ctypes
import os
import time
import platform
import faulthandler
import hashlib
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOG_PATH = ROOT / "startup_debug.log"
_LOG_LOCK = threading.Lock()
_LOG_FILE = None

class _Tee:
    def __init__(self, *streams):
        self.streams = streams
    def write(self, value):
        for stream in self.streams:
            try:
                stream.write(value)
                stream.flush()
            except Exception:
                pass
        return len(value)
    def flush(self):
        for stream in self.streams:
            try: stream.flush()
            except Exception: pass


def log(message):
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {message}\n"
    with _LOG_LOCK:
        try:
            if _LOG_FILE:
                _LOG_FILE.write(line)
                _LOG_FILE.flush()
        except Exception:
            pass
    try:
        print(line, end="")
    except Exception:
        pass


def _write_startup_error(exc_type, exc, tb):
    log("UNHANDLED PYTHON ERROR: " + "".join(traceback.format_exception(exc_type, exc, tb)))
    try:
        sys.__excepthook__(exc_type, exc, tb)
    except Exception:
        pass



def main():
    global _LOG_FILE
    try:
        _LOG_FILE = LOG_PATH.open("a", encoding="utf-8", buffering=1)
        sys.stdout = _Tee(sys.__stdout__, _LOG_FILE)
        sys.stderr = _Tee(sys.__stderr__, _LOG_FILE)
        faulthandler.enable(file=_LOG_FILE, all_threads=True)
        sys.excepthook = _write_startup_error
        if hasattr(threading, "excepthook"):
            def _thread_error(args):
                _write_startup_error(args.exc_type, args.exc_value, args.exc_traceback)
                log(f"THREAD CRASH: {args.thread.name if args.thread else 'unknown'}")
            threading.excepthook = _thread_error

        log("=== APP START ===")
        log(f"Python: {sys.version}")
        log(f"Platform: {platform.platform()}")
        log(f"Executable: {sys.executable}")
        log(f"Frozen: {getattr(sys, 'frozen', False)}")
        log(f"Root: {ROOT}")
        log(f"MEIPASS: {getattr(sys, '_MEIPASS', None)}")
        log(f"Web folder exists: {(ROOT / 'web').exists()}")
        log(f"HTML exists: {(ROOT / 'web' / 'index.html').exists()}")
        for ui_file in ("index.html", "app.js", "style.css"):
            path = ROOT / "web" / ui_file
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
                log(f"UI asset {ui_file}: {path} sha256={digest}")
            except OSError as exc:
                log(f"UI asset unavailable {ui_file}: {type(exc).__name__}: {exc}")
        source_background = ROOT / "assets" / "background.jpg"
        served_background = ROOT / "web" / "assets" / "background.jpg"
        if source_background.is_file():
            try:
                served_background.parent.mkdir(parents=True, exist_ok=True)
                if (not served_background.exists()
                        or source_background.stat().st_mtime_ns > served_background.stat().st_mtime_ns
                        or source_background.stat().st_size != served_background.stat().st_size):
                    import shutil
                    shutil.copy2(source_background, served_background)
                log(f"Background image ready for WebView: {served_background}")
            except OSError as exc:
                log(f"BACKGROUND IMAGE ERROR: {type(exc).__name__}: {exc}")
        else:
            log(f"Background image not found: {source_background}")
        ui_hash = hashlib.sha256()
        for ui_file in ("index.html", "app.js", "style.css"):
            ui_hash.update((ROOT / "web" / ui_file).read_bytes())
        ui_url = str(ROOT / "web" / "index.html") + "#ui=" + ui_hash.hexdigest()[:16]
        log(f"Opening UI URL with cache-busting revision {ui_hash.hexdigest()[:16]}")
        log(f"WebView debug enabled: {os.environ.get('POE2_WEBVIEW_DEBUG', '0')}")
        import webview
        log(f"pywebview version: {getattr(webview, '__version__', 'unknown')}")
        log("Importing DesktopBridge...")
        bridge = __import__("poe2_trade.app", fromlist=["DesktopBridge"]).DesktopBridge()
        log("DesktopBridge initialized")

        if sys.platform == "win32":
            user32 = ctypes.windll.user32
            screen_w = user32.GetSystemMetrics(0)
            screen_h = user32.GetSystemMetrics(1)
        else:
            screen_w, screen_h = 1500, 950
        # Start in a normal window for diagnosis; avoid native fullscreen transition during startup.
        win_w = max(1100, min(screen_w - 80, 1600))
        win_h = max(700, min(screen_h - 80, 1000))
        log(f"Creating window: {win_w}x{win_h}, fullscreen=False")
        window = webview.create_window(
            "PoE2 Trade Search",
            ui_url,
            js_api=bridge,
            width=win_w,
            height=win_h,
            x=40,
            y=40,
            min_size=(1100, 700),
            resizable=True,
            fullscreen=False,
        )
        bridge._set_window(window)
        # Keep the native window reference private: pywebview recursively inspects
        # public JS API attributes and can overflow in WebView2 Accessibility objects.
        log("Window object created; native window reference kept private from JS API")

        def after_loaded():
            log("webview.start callback entered (after_loaded)")
            if os.environ.get("POE2_WEBVIEW_DEBUG", "0") == "1":
                log("WebView debug mode requested via environment; DevTools may open")
            try:
                if not getattr(sys, "frozen", False):
                    from poe2_trade.hot_reload import WebHotReloader
                    hot_reloader = WebHotReloader(window, ROOT / "web")
                    hot_reloader.start()
                    log("Hot reload started (development mode)")
                else:
                    log("Hot reload skipped (frozen build)")
            except Exception:
                log("HOT RELOAD ERROR: " + traceback.format_exc())

        log("Calling webview.start")
        webview.start(func=after_loaded, debug=os.environ.get("POE2_WEBVIEW_DEBUG", "0") == "1", private_mode=False)
        log("webview.start returned; app closing")
    except BaseException:
        log("FATAL STARTUP ERROR: " + traceback.format_exc())
        raise
    finally:
        log("=== APP EXIT ===")
        try:
            if _LOG_FILE:
                _LOG_FILE.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
