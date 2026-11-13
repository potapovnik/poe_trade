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

class ItemHistoryMixin:

    def _enable_autocomplete(self,combo,var,values_getter):
        """Filter a dropdown as the user types; keep the original list on empty input."""
        combo._all_values=list(values_getter() or [])
        def refresh_values(*_):
            typed=var.get()
            if not typed:
                matches=combo._all_values
            else:
                needle=typed.casefold()
                matches=[v for v in combo._all_values if needle in str(v).casefold()]
            combo.configure(values=matches[:250])
            if matches and typed and combo.focus_get() is combo:
                try: combo.tk.call("ttk::combobox::Post", combo)
                except tk.TclError: pass
        def on_key(_event):
            self.after_idle(refresh_values)
        combo.bind("<KeyRelease>",on_key,add="+")
        combo.bind("<FocusIn>",lambda _e: combo.configure(values=combo._all_values),add="+")
        combo.bind("<<ComboboxSelected>>",lambda _e: combo.configure(values=combo._all_values),add="+")

    def _load_item_name_history(self):
        try:
            data=json.loads(self.item_name_history_path.read_text(encoding="utf-8"))
            if isinstance(data,list):
                self.item_name_history=list(dict.fromkeys(
                    str(x).strip() for x in data if isinstance(x,str) and x.strip()
                ))
        except (OSError,ValueError,TypeError):
            self.item_name_history=[]

    def _save_item_name_value(self):
        value=self.item_name.get().strip()
        if not value:
            return
        self.item_name_history=[x for x in self.item_name_history if x.casefold()!=value.casefold()]
        self.item_name_history.insert(0,value)
        self.item_name_history=self.item_name_history[:500]
        try:
            self.item_name_history_path.parent.mkdir(parents=True,exist_ok=True)
            self.item_name_history_path.write_text(
                json.dumps(self.item_name_history,ensure_ascii=False,indent=2),
                encoding="utf-8"
            )
        except OSError:
            pass
        self._refresh_item_name_suggestions(value)

    def _item_name_candidates(self):
        values=list(self.item_name_history)
        for _group,entries in getattr(self,"item_groups",[]):
            for label,base in entries:
                if label: values.append(label)
                if base: values.append(base)
        # Keep the most recently used names first, then official dictionary names.
        return list(dict.fromkeys(x for x in values if x))

    def _refresh_item_name_suggestions(self,typed):
        if not hasattr(self,"item_name_box"):
            return
        candidates=self._item_name_candidates()
        needle=(typed or "").strip().casefold()
        matches=[x for x in candidates if not needle or x.casefold().startswith(needle)]
        self.item_name_box.configure(values=matches[:100])
        self.item_name_box._all_values=candidates

    def _item_name_keyrelease(self,event=None):
        # Avoid opening a stale dropdown on navigation/editing keys.
        if event and event.keysym in ("Up","Down","Left","Right","Escape","Return","Tab","Shift_L","Shift_R"):
            return
        self.after_idle(lambda:self._refresh_item_name_suggestions(self.item_name.get()))

    def _restore_session(self):
        try:
            v=keyring.get_password(SERVICE,USERNAME)
            if v: self.session.set(v)
        except Exception: pass

    def _paste_session_hotkey(self, _event=None):
        """Paste clipboard text into POESESSID even if Tk's default Ctrl+V fails."""
        try:
            value = self.clipboard_get()
        except (tk.TclError, AttributeError):
            return "break"
        if not value:
            return "break"
        # Cookie values should be a single line; remove accidental surrounding whitespace.
        value = value.strip().replace("\r", "").replace("\n", "")
        try:
            self.session_entry.delete(0, tk.END)
            self.session_entry.insert(0, value)
            self.session_entry.icursor(tk.END)
            self.session_entry.focus_set()
        except tk.TclError:
            pass
        return "break"

    def save_session(self):
        try:
            if not self.session.get().strip(): return
            keyring.set_password(SERVICE,USERNAME,self.session.get().strip())
            messagebox.showinfo("Сохранение","Секрет сохранён в Windows Credential Manager.")
        except Exception as ex: messagebox.showerror("Ошибка",str(ex))
