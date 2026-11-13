import json
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import re
import pyautogui
import pydirectinput
import pyperclip
import keyring
from pathlib import Path

from .data_api import TradeData, DataAPIError
from .dictionary import league_names, item_groups, category_options, stat_entries
from .api import TradeAPI, TradeAPIError
from .query_builder import build_query
from .config import SERVICE, USERNAME
from .common import find_hideout_token

class CoreMixin:


    def _setup_wallpaper(self):
        """Load optional assets/background.jpg and keep it behind the Tk widgets."""
        try:
            from PIL import Image, ImageTk
        except ImportError:
            self._wallpaper_error = "Pillow не установлен"
            return

        self._wallpaper_path = self.project_dir / "assets" / "background.jpg"
        if not self._wallpaper_path.is_file():
            self._wallpaper_error = "Фоновое изображение не найдено"
            return

        try:
            self._wallpaper_original = Image.open(self._wallpaper_path).convert("RGB")
            self._wallpaper_label = tk.Label(self, bd=0, highlightthickness=0, bg="#11151b")
            self._wallpaper_label.place(x=0, y=0, relwidth=1, relheight=1)
            self._wallpaper_label.lower()
            self._render_wallpaper()
        except Exception as exc:
            self._wallpaper_error = str(exc)
            self._wallpaper_label = None

    def _queue_wallpaper_resize(self, event=None):
        # Ignore child-widget configure events; only resize for the root window.
        if event is not None and event.widget is not self:
            return
        if getattr(self, "_wallpaper_label", None) is None:
            return
        try:
            if self._wallpaper_resize_job is not None:
                self.after_cancel(self._wallpaper_resize_job)
            self._wallpaper_resize_job = self.after(100, self._render_wallpaper)
        except tk.TclError:
            pass

    def _render_wallpaper(self):
        if getattr(self, "_wallpaper_label", None) is None:
            return
        try:
            from PIL import ImageOps, ImageTk
            width = max(1, self.winfo_width())
            height = max(1, self.winfo_height())
            fitted = ImageOps.fit(
                self._wallpaper_original, (width, height),
                method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)
            )
            # Slight darkening keeps the wallpaper subdued behind the interface.
            overlay = Image.new("RGB", fitted.size, "#10151d")
            fitted = __import__("PIL.Image", fromlist=["Image"]).blend(fitted, overlay, 0.38)
            self._wallpaper_image = ImageTk.PhotoImage(fitted)
            self._wallpaper_label.configure(image=self._wallpaper_image)
            self._wallpaper_label.lower()
            self._wallpaper_resize_job = None
        except Exception:
            self._wallpaper_resize_job = None

    def __init__(self):
        super().__init__()
        self.title("PoE2 Trade Search")
        self.update_idletasks()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        window_w = int(screen_w * 0.80)
        # 15% shorter than the screen, centered vertically.
        window_h = max(600, int(screen_h * 0.85))
        self.geometry(
            f"{window_w}x{window_h}+{(screen_w-window_w)//2}+{(screen_h-window_h)//2}"
        )
        self.minsize(1100, 650)
        self.configure(bg="#11151b")
        self.project_dir = Path(__file__).resolve().parent.parent
        self._wallpaper_image = None
        self._wallpaper_label = None
        self._wallpaper_resize_job = None
        self._setup_wallpaper()
        self.bind("<Configure>", self._queue_wallpaper_resize, add="+")
        self.categories = []
        self.item_groups = []
        self.stats_catalog = []
        self.stat_rows = []
        self.item_name_history = []
        self.item_name_history_path = Path.home() / ".poe2_trade_client" / "item_name_history.json"
        self.presets_path = Path.home() / ".poe2_trade_client" / "presets.json"
        self.presets = {}
        self._load_item_name_history()
        self._load_presets()
        self._style()
        self._build()
        self._restore_session()
        self.scan_cancel_event = threading.Event()
        self._f10_monitor_thread = threading.Thread(
            target=self._f10_monitor, daemon=True, name="F10EmergencyStop"
        )
        self._f10_monitor_thread.start()
        self.after(300, self.refresh_dictionaries)
