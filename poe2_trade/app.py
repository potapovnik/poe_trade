import json
import threading
import math
import ctypes
from pathlib import Path

import webview

from .api import TradeAPI, TradeAPIError
from .query_builder import build_query
from .common import find_hideout_token
from .data_api import TradeData
from .dictionary import league_names, item_groups, category_options, stat_entries
from .automation import PostTravelAutomation
from .config import (
    SERVICE, USERNAME, LOAD_MARKER_PATH, LOAD_MARKER_REGION,
    LOAD_MARKER_THRESHOLD, LOAD_MARKER_TIMEOUT, LOAD_MARKER_POLL,
    LOAD_MARKER_CONFIRM, STASH_GRID_X, STASH_GRID_Y,
    STASH_GRID_STEP_X, STASH_GRID_STEP_Y, STASH_GRID_ROWS,
    STASH_GRID_COLUMNS, SCAN_MOVE_DURATION, SCAN_HOVER_DELAY,
    SCAN_AFTER_CLICK_DELAY, CLICK_LIMIT
)


class DesktopBridge:
    def __init__(self):
        self.project_dir = Path(__file__).resolve().parent.parent
        self.session_id = ""
        self.league = "Forbidden Rites"
        self.tokens = {}
        self.last_rows = []
        self.last_total = 0
        self.last_search_id = None
        self.last_sellers = []
        self._search_lock = threading.Lock()
        self._search_job = {"running": False, "done": True, "lots": [], "sellers": [], "error": "", "status": ""}
        self.dictionaries = {"leagues": [], "item_groups": [], "categories": [], "stats": []}
        self.known_item_types = {}
        self.automation = PostTravelAutomation(
            self._automation_status,
            project_dir=self.project_dir,
            focus_game_callback=self._focus_game,
            travel_callback=self._automation_travel,
        )
        self.window = None
        self._hotkey_thread = threading.Thread(target=self._hotkey_monitor, daemon=True)
        self._hotkey_thread.start()

    def set_window(self, window):
        self.window = window

    def _emit(self, event, payload):
        if not self.window:
            return
        try:
            self.window.evaluate_js(
                f"window.appEvents && window.appEvents({json.dumps(event)}, {json.dumps(payload, ensure_ascii=False)})"
            )
        except Exception:
            pass

    def _automation_status(self, message, done=False):
        self._emit("automation_status", {"message": message, "done": bool(done)})

    def get_dictionaries(self):
        """Load official trade dictionaries used by the original Tkinter client."""
        try:
            data = TradeData(self.session_id).load_all()
            groups = item_groups(data["items"])
            categories = category_options(data["filters"])
            stats = stat_entries(data["stats"])
            known = {}
            for _group, entries in groups:
                for label, base in entries:
                    if label: known[label.casefold()] = base
                    if base: known[base.casefold()] = base
            self.dictionaries = {
                "leagues": league_names(data["leagues"]),
                "item_groups": [{"label": label, "entries": [{"label": text, "base": base} for text, base in entries]} for label, entries in groups],
                "categories": [{"label": label, "value": code} for label, code in categories],
                "stats": [{"label": label, "id": sid, "category": cat} for label, sid, cat in stats],
            }
            self.known_item_types = known
            return {"ok": True, **self.dictionaries}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_saved_session(self):
        try:
            import keyring
            return {"ok": True, "value": keyring.get_password(SERVICE, USERNAME) or ""}
        except Exception as exc:
            return {"ok": False, "value": "", "error": str(exc)}

    def save_session(self, value):
        value = str(value or "").strip()
        if not value:
            return {"ok": False, "error": "Поле POESESSID пустое."}
        try:
            import keyring
            keyring.set_password(SERVICE, USERNAME, value)
            self.session_id = value
            return {"ok": True, "message": "POESESSID сохранён в Windows Credential Manager."}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def read_clipboard(self):
        try:
            import pyperclip
            return {"ok": True, "text": pyperclip.paste()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _search_state(self, form):
        self.session_id = str(form.get("poesessid", "")).strip()
        self.league = str(form.get("league") or "Forbidden Rites")
        return {
            "item_name": str(form.get("item_name", "")).strip(),
            "item_type": str(form.get("item_type", "")).strip(),
            "known_item_types": self.known_item_types,
            "category": str(form.get("category", "")).strip(),
            "rarity": str(form.get("rarity", "")).strip(),
            "status": str(form.get("status", "any")),
            "purchase_mode": str(form.get("purchase_mode", "securable")),
            "sort": str(form.get("sort", "asc")),
            "ilvl_min": form.get("ilvl_min", ""), "ilvl_max": form.get("ilvl_max", ""),
            "quality_min": form.get("quality_min", ""), "quality_max": form.get("quality_max", ""),
            "level_min": form.get("level_min", ""), "level_max": form.get("level_max", ""),
            "price_min": form.get("price_min", ""), "price_max": form.get("price_max", ""),
            "price_currency": str(form.get("price_currency", "")),
            "stats": form.get("stats", []) if isinstance(form.get("stats", []), list) else [],
        }

    def start_search(self, form):
        with self._search_lock:
            if self._search_job.get("running"):
                return {"ok": False, "error": "Поиск уже выполняется."}
            try:
                requested = max(10, int(float(form.get("result_limit", 100) or 100)))
            except (TypeError, ValueError):
                requested = 100
            requested = int(math.ceil(requested / 10.0) * 10)
            self._search_job = {"running": True, "done": False, "lots": [], "sellers": [],
                                "error": "", "status": "Отправка Search API…",
                                "total": 0, "received_ids": 0, "loaded": 0, "requested": requested,
                                "tokens": 0, "search_id": "", "warning": ""}
        threading.Thread(target=self._search_worker, args=(form, requested), daemon=True).start()
        return {"ok": True, "requested": requested}

    def get_search_progress(self):
        with self._search_lock:
            return dict(self._search_job)

    def _search_worker(self, form, requested):
        try:
            state = self._search_state(form)
            payload = build_query(state)
            api = TradeAPI(self.session_id)
            sid, ids, total = api.search(self.league, payload)
            ids = api.collect_search_ids(self.league, sid, ids, total, requested)
            selected_ids = ids[:requested]
            with self._search_lock:
                self._search_job.update({"status": f"Search API вернул {len(ids)} ID; загружаем до {len(selected_ids)}…",
                                         "total": total, "received_ids": len(ids), "search_id": sid})
            accumulated = []

            def publish(batch_rows, completed_batches, total_batches, fetched_count):
                accumulated.extend(batch_rows)
                filtered = self._filter_price(accumulated, state)
                self.tokens = {}
                lots, sellers = self._present(filtered)
                token_count = sum(1 for seller in sellers if seller.get("token_available"))
                status = (f"Загружено пакетов: {completed_batches}/{total_batches}. "
                          f"Лотов: {len(filtered)}. Токенов: {token_count}/{len(sellers)}.")
                with self._search_lock:
                    self._search_job.update({"lots": lots, "sellers": sellers, "loaded": len(filtered),
                                             "tokens": token_count, "status": status})

            rows = api.fetch_parallel(sid, selected_ids, max_workers=3, progress_callback=publish)
            filtered = self._filter_price(rows, state)
            self.tokens = {}
            lots, sellers = self._present(filtered)
            token_count = sum(1 for seller in sellers if seller.get("token_available"))
            self.last_rows, self.last_total, self.last_search_id = rows, total, sid
            warning = getattr(api, "last_fetch_warning", "")
            with self._search_lock:
                self._search_job.update({"running": False, "done": True, "lots": lots, "sellers": sellers,
                    "loaded": len(filtered), "tokens": token_count, "total": total,
                    "received_ids": len(ids), "search_id": sid, "warning": " ".join(x for x in [warning, getattr(api, "last_search_page_warning", "")] if x),
                    "status": (f"Готово. Лотов: {len(filtered)}. Продавцов: {len(sellers)}. "
                               f"ID Search API: {len(ids)} из {total}. Запрошено: {requested}. "
                               f"Загружено: {len(selected_ids)}.")})
        except Exception as exc:
            with self._search_lock:
                self._search_job.update({"running": False, "done": True, "error": str(exc),
                                         "status": "Ошибка поиска"})

    def search(self, form):
        """Backward-compatible synchronous entry point."""
        started = self.start_search(form)
        if not started.get("ok"):
            return started
        import time
        while True:
            result = self.get_search_progress()
            if result.get("done"):
                if result.get("error"):
                    return {"ok": False, "error": result["error"]}
                return {"ok": True, **result}
            time.sleep(0.05)

    @staticmethod
    def _filter_price(rows, state):
        currency = str(state.get("price_currency") or "").strip().casefold()
        low = state.get("price_min")
        high = state.get("price_max")
        try: low = float(low) if low not in ("", None) else None
        except (TypeError, ValueError): low = None
        try: high = float(high) if high not in ("", None) else None
        except (TypeError, ValueError): high = None
        result = []
        for row in rows:
            price = ((row.get("listing") or {}).get("price") or {})
            row_currency = str(price.get("currency") or "").strip().casefold()
            if currency and row_currency != currency:
                continue
            try: amount = float(price.get("amount"))
            except (TypeError, ValueError): continue
            if low is not None and amount < low: continue
            if high is not None and amount > high: continue
            result.append(row)
        return result

    def _present(self, rows):
        lots, sellers = [], {}
        for row in rows:
            item = row.get("item") or {}
            listing = row.get("listing") or {}
            account = listing.get("account") or {}
            seller = account.get("name", "?")
            price = listing.get("price") or {}
            lots.append({
                "name": item.get("name") or item.get("typeLine") or item.get("baseType") or "?",
                "ilvl": item.get("ilvl", ""),
                "price": f'{price.get("amount", "")} {price.get("currency", "")}'.strip(),
                "seller": seller,
            })
            entry = sellers.setdefault(seller, {"name": seller, "count": 0, "token": "", "prices": {}})
            entry["count"] += 1
            if not entry["token"]:
                entry["token"] = find_hideout_token(row)
            currency = str(price.get("currency") or "").strip()
            try:
                amount = float(price.get("amount"))
                if currency and amount >= 0:
                    entry["prices"][currency] = min(amount, entry["prices"].get(currency, amount))
            except (TypeError, ValueError):
                pass
        self.tokens = {name: entry["token"] for name, entry in sellers.items()}
        token_sellers = sum(1 for entry in sellers.values() if entry["token"])
        token_rows = sum(1 for row in rows if find_hideout_token(row))
        import logging
        logging.getLogger("poe2_trade_client.network").info(
            "TOKEN SUMMARY rows=%s rows_with_token=%s sellers=%s sellers_with_token=%s",
            len(rows), token_rows, len(sellers), token_sellers
        )
        output = []
        for entry in sorted(sellers.values(), key=lambda x: x["count"], reverse=True):
            prices = entry["prices"]
            if len(prices) == 0: minimum = "—"
            elif len(prices) == 1:
                cur, amount = next(iter(prices.items()))
                minimum = f"{amount:g} {cur}"
            else:
                minimum = " / ".join(f"{v:g} {k}" for k, v in sorted(prices.items()))
            output.append({"name": entry["name"], "count": entry["count"],
                           "min_price": minimum, "token_available": bool(entry["token"])})
        self.last_sellers = output
        return lots, output

    def travel(self, seller, config=None):
        token = self.tokens.get(seller, "")
        if not token:
            return {"ok": False, "error": "Для продавца не найден hideout_token. Обновите поиск."}
        if not self.session_id:
            return {"ok": False, "error": "Сначала укажите POESESSID."}
        try:
            api = TradeAPI(self.session_id)
            api.travel_to_hideout(token)
            self._focus_game()
            return {"ok": True, "message": "Запрос Travel to Hideout отправлен."}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _automation_travel(self, token):
        """Call the same working official Travel to Hideout endpoint without a GUI-button click."""
        api = TradeAPI(self.session_id)
        return api.travel_to_hideout(token)

    @staticmethod
    def _focus_game():
        """Activate the running game window. No game executable path is assumed."""
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.FindWindowW(None, "Path of Exile 2")
            if hwnd:
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return True
        except Exception:
            pass
        return False

    def start_automation(self, form):
        if not self.session_id:
            self.session_id = str(form.get("poesessid", "")).strip()
        else:
            self.session_id = str(form.get("poesessid", self.session_id)).strip()
        if not self.session_id:
            return {"ok": False, "error": "Сначала укажите POESESSID."}
        if self._search_job.get("running"):
            return {"ok": False, "error": "Дождитесь завершения поиска продавцов."}
        if not self.last_sellers:
            return {"ok": False, "error": "Сначала выполните поиск и получите список продавцов."}

        name = str(form.get("scan_name", "")).strip()
        if not name:
            return {"ok": False, "error": "Укажите название предмета для проверки."}
        try:
            max_price = float(str(form.get("scan_price", "10")).replace(",", "."))
            if max_price < 0:
                raise ValueError
        except (TypeError, ValueError):
            return {"ok": False, "error": "Максимальная цена должна быть числом не меньше нуля."}
        currency = str(form.get("scan_currency", "chaos")).strip().casefold()
        if not currency:
            return {"ok": False, "error": "Укажите валюту для проверки."}

        sellers = [
            {"name": item["name"], "token": self.tokens.get(item["name"], "")}
            for item in self.last_sellers
        ]
        config = {
            "name": name,
            "max_price": max_price,
            "currency": currency,
            "x": STASH_GRID_X, "y": STASH_GRID_Y,
            "step_x": STASH_GRID_STEP_X, "step_y": STASH_GRID_STEP_Y,
            "rows": STASH_GRID_ROWS, "columns": STASH_GRID_COLUMNS,
            "move_duration": SCAN_MOVE_DURATION,
            "hover_delay": SCAN_HOVER_DELAY,
            "after_click_delay": SCAN_AFTER_CLICK_DELAY,
            "click_limit": CLICK_LIMIT,
            "load_timeout": LOAD_MARKER_TIMEOUT,
            "marker_poll": LOAD_MARKER_POLL,
            "marker_confirm": LOAD_MARKER_CONFIRM,
            "marker_threshold": LOAD_MARKER_THRESHOLD,
            "marker_region": LOAD_MARKER_REGION,
            "marker_path": LOAD_MARKER_PATH,
        }
        if not self.automation.start(config, sellers):
            return {"ok": False, "error": "Автоматизация уже выполняется."}
        return {"ok": True, "message": "Автоматизация запущена."}

    def stop_automation(self):
        stopped = self.automation.request_stop()
        return {"ok": stopped, "message": "Остановка запрошена." if stopped else "Автоматизация не запущена."}

    def emergency_stop_automation(self):
        stopped = self.automation.emergency_stop()
        return {"ok": stopped}

    def _hotkey_monitor(self):
        """Global F6 = graceful stop; F10 = emergency stop."""
        try:
            user32 = ctypes.windll.user32
            was_f6 = was_f10 = False
            while True:
                f6 = bool(user32.GetAsyncKeyState(0x75) & 0x8000)   # VK_F6
                f10 = bool(user32.GetAsyncKeyState(0x79) & 0x8000)  # VK_F10
                if f6 and not was_f6:
                    self.automation.request_stop()
                if f10 and not was_f10:
                    self.automation.emergency_stop()
                was_f6, was_f10 = f6, f10
                import time
                time.sleep(0.02)
        except Exception:
            return

    def save_preset(self, name, form):
        name = str(name or "").strip()
        if not name:
            return {"ok": False, "error": "Укажите название пресета."}
        path = Path.home() / ".poe2_trade_client" / "presets.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            safe_form = dict(form)
            safe_form.pop("poesessid", None)  # Never place session cookies inside presets.
            data[name] = safe_form
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def delete_preset(self, name):
        name = str(name or "").strip()
        if not name:
            return {"ok": False, "error": "Сначала выберите пресет."}
        path = Path.home() / ".poe2_trade_client" / "presets.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            if name not in data:
                return {"ok": False, "error": "Пресет не найден."}
            del data[name]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def load_presets(self):
        path = Path.home() / ".poe2_trade_client" / "presets.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            return {"ok": True, "presets": data}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
