import tkinter as tk

from .core import CoreMixin
from .layout import LayoutMixin
from .scanner import ScannerMixin
from .presets import PresetsMixin
from .item_history import ItemHistoryMixin
from .dictionaries import DictionariesMixin
from .search import SearchMixin

class TradeApp(CoreMixin, LayoutMixin, ScannerMixin, PresetsMixin, ItemHistoryMixin, DictionariesMixin, SearchMixin, tk.Tk):
    pass
