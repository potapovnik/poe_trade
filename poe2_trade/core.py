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
        self.configure(bg="#f3f4f6")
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
