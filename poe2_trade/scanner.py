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

class ScannerMixin:

    def stop_stash_scan(self):
        self.scan_running = False
        self.scan_cancel_event.set()
        self._scan_ui("Остановка…")

    def _scan_ui(self, message, done=False):
        def update():
            self.scan_progress.configure(text=message)
            if done:
                self.scan_running = False
        self.after(0, update)

    def _parse_stash_buyout(text):
        # Restrict currency to the same line so item text after the note is not captured.
        patterns = (
            r"(?:~\s*)?b\s*/\s*o\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*([^\r\n]+)",
            r"(?:~\s*)?price\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*([^\r\n]+)",
        )
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1).replace(",", ".")), match.group(2).strip().casefold()
        return None

    def _copy_hovered_stash_item(self):
        if not self.scan_running or self.scan_cancel_event.is_set():
            return None
        # Unique marker prevents the previous cell's clipboard text being reused.
        marker = f"__POE2_SCAN_{time.time_ns()}__"
        pyperclip.copy(marker)
        time.sleep(0.03)
        if not self.scan_running or self.scan_cancel_event.is_set():
            return None
        pydirectinput.keyDown("ctrl")
        try:
            pydirectinput.press("c")
        finally:
            pydirectinput.keyUp("ctrl")
        time.sleep(0.12)
        if not self.scan_running or self.scan_cancel_event.is_set():
            return None
        try:
            copied = pyperclip.paste()
        except Exception:
            return None
        if not isinstance(copied, str) or not copied.strip() or copied == marker:
            return None
        return copied

    def _stash_scan_worker(self, cfg, dry_run=False):
        """One-pass scan: copy each cell, validate name/price, then Ctrl+click immediately."""
        checked = 0
        click_count = 0
        total = 144
        limit = 60
        try:
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.02
            pydirectinput.PAUSE = 0.02
            self._scan_ui("Ожидание 10 секунд после перехода в игру…")
            for _ in range(100):
                if not self.scan_running or self.scan_cancel_event.is_set():
                    return
                time.sleep(0.1)

            stop_at_limit = False
            for row in range(12):
                for col in range(12):
                    if not self.scan_running or self.scan_cancel_event.is_set():
                        return

                    # The stored coordinates identify the upper-left grid origin.
                    # Move by half a cell in both axes so every operation targets
                    # the approximate centre of the corresponding 1x1 cell.
                    x = cfg["x"] + col * cfg["step_x"] + cfg["step_x"] / 2
                    y = cfg["y"] + row * cfg["step_y"] + cfg["step_y"] / 2
                    pyautogui.moveTo(x, y, duration=0.25)
                    time.sleep(0.08)
                    copied = self._copy_hovered_stash_item()
                    checked += 1

                    if copied:
                        name_ok = cfg["name"].casefold() in copied.casefold()
                        price = self._parse_stash_buyout(copied) if name_ok else None
                        if price:
                            amount, currency = price
                            currency = currency.split()[0].strip().casefold()
                            if currency == cfg["currency"] and amount <= cfg["max_price"]:
                                if click_count < limit and not dry_run:
                                    if not self.scan_running or self.scan_cancel_event.is_set():
                                        return
                                    pydirectinput.keyDown("ctrl")
                                    try:
                                        pydirectinput.click(x=int(round(x)), y=int(round(y)), button="left")
                                    finally:
                                        pydirectinput.keyUp("ctrl")
                                    click_count += 1
                                    self._scan_ui(
                                        f"Проверено {checked}/{total}; кликов: {click_count}/{limit}"
                                    )
                                    time.sleep(0.30)
                                    if click_count >= limit:
                                        stop_at_limit = True
                                        break

                    self._scan_ui(
                        f"Проверено {checked}/{total}; кликов: {click_count}/{limit}"
                    )

                if stop_at_limit:
                    break

            if not self.scan_running or self.scan_cancel_event.is_set():
                return

            if dry_run:
                final = f"Проверка завершена: {checked}/{total}; найдено совпадений без кликов."
            elif stop_at_limit:
                final = f"Достигнут лимит: {click_count}/{limit} кликов. Обход остановлен."
            else:
                final = f"Готово: проверено {checked}/{total}; выполнено кликов: {click_count}/{limit}."

            self._scan_ui(final, done=True)
            # Future automatic actions should be added below this point. They will
            # run only when the user enabled «Автоматически» and the scan was not
            # cancelled with F10.
        except pyautogui.FailSafeException:
            self._scan_ui(
                f"Аварийная остановка мышью. Проверено {checked}/{total}; кликов: {click_count}/{limit}.",
                done=True
            )
        except Exception as exc:
            self._scan_ui(f"Ошибка сканирования: {exc}", done=True)
        finally:
            for key in ("ctrl", "shift", "alt"):
                try:
                    pydirectinput.keyUp(key)
                except Exception:
                    pass
            if self.scan_running:
                self._scan_ui("Сканирование завершено или остановлено.", done=True)

    def _f10_monitor(self):
        """Global F10 listener: cancel automation but keep the GUI and search usable."""
        if __import__("sys").platform != "win32":
            return
        try:
            import ctypes
            user32 = ctypes.windll.user32
            was_down = False
            while True:
                is_down = bool(user32.GetAsyncKeyState(0x79) & 0x8000)  # VK_F10
                if is_down and not was_down:
                    self._emergency_stop_scan()
                was_down = is_down
                time.sleep(0.02)
        except Exception:
            # Do not crash the GUI if global hotkey monitoring is unavailable.
            return

    def _emergency_stop_scan(self):
        """Cancel scanning and all follow-up mouse/keyboard actions; do not exit app."""
        self.scan_cancel_event.set()
        self.scan_running = False
        for key in ("ctrl", "shift", "alt"):
            try:
                pydirectinput.keyUp(key)
            except Exception:
                pass
        try:
            self.after(0, lambda: self._scan_ui("Аварийно остановлено клавишей F10.", done=True))
        except tk.TclError:
            pass
