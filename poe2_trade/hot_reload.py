"""Lightweight hot reload for the web UI. CSS is refreshed without losing state; HTML/JS reload the page."""
import threading
import time
from pathlib import Path

class WebHotReloader:
    def __init__(self, window, web_dir, interval=0.4):
        self.window = window
        self.web_dir = Path(web_dir)
        self.interval = float(interval)
        self._stop = threading.Event()
        self._thread = None
        self._files = (self.web_dir / "index.html", self.web_dir / "app.js", self.web_dir / "style.css")
        self._snapshot = self._take_snapshot()

    def _take_snapshot(self):
        out = {}
        for path in self._files:
            try:
                st = path.stat(); out[str(path)] = (st.st_mtime_ns, st.st_size)
            except OSError:
                out[str(path)] = None
        return out

    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._thread = threading.Thread(target=self._watch, daemon=True, name="PoE2WebHotReload")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _watch(self):
        pending = None
        pending_since = 0.0
        while not self._stop.wait(self.interval):
            current = self._take_snapshot()
            if current == self._snapshot:
                pending = None
                continue
            # Wait for two identical snapshots to avoid reloading mid-save.
            if pending != current:
                pending = current; pending_since = time.monotonic(); continue
            if time.monotonic() - pending_since < 0.45: continue
            changed = [Path(k).name for k in current if current.get(k) != self._snapshot.get(k)]
            self._snapshot = current; pending = None
            try:
                if changed and set(changed) == {"style.css"}:
                    self.window.evaluate_js("(() => { const l=document.querySelector('link[rel=\\\"stylesheet\\\"]'); if(l){const u=new URL(l.href);u.searchParams.set('hot',Date.now());l.href=u.href;} })()")
                else:
                    self.window.evaluate_js("window.location.reload()")
            except Exception:
                pass
