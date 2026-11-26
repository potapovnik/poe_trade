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
from .license import device_fingerprint, get_license_status, activate as activate_license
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
        self._project_dir = Path(__file__).resolve().parent.parent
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
        self._automation = PostTravelAutomation(
            self._automation_status,
            project_dir=self._project_dir,
            focus_game_callback=self._focus_game,
            travel_callback=self._automation_travel,
        )
        self._window = None
        self._hotkey_thread = threading.Thread(target=self._hotkey_monitor, daemon=True)
        self._hotkey_thread.start()

    def _set_window(self, window):
        self._window = window

    @staticmethod
    def _get_poe_session_cookie(cookie):
        if isinstance(cookie, dict):
            name, value = cookie.get("name"), cookie.get("value")
            if name == "POESESSID" and value:
                return str(value)
            value = cookie.get("POESESSID")
            if value:
                return str(getattr(value, "value", value))
            return None

        if hasattr(cookie, "items"):
            for name, morsel in cookie.items():
                if name == "POESESSID":
                    value = getattr(morsel, "value", morsel)
                    return str(value) if value else None
            return None

        name = getattr(cookie, "name", None)
        value = getattr(cookie, "value", None)
        return str(value) if name == "POESESSID" and value else None

    def open_poe_login(self):
        """Open the official PoE login page and save POESESSID when available."""
        try:
            import webview
            login_window = webview.create_window(
                "Вход в Path of Exile",
                "https://www.pathofexile.com/login",
                width=920, height=720, resizable=True,
            )
            login_window.show()

            def monitor_login():
                import time
                self.debug_log("PoE login window opened; monitoring cookie names only")
                started = time.monotonic()
                while time.monotonic() - started < 600:
                    try:
                        cookies = login_window.get_cookies()
                        for cookie in cookies or []:
                            value = self._get_poe_session_cookie(cookie)
                            if value:
                                saved = self.save_session(value)
                                if saved.get("ok"):
                                    self.debug_log("POESESSID captured and saved (value not logged)")
                                    try:
                                        if self._window:
                                            import json
                                            self._window.evaluate_js("document.getElementById('poesessid').value = " + json.dumps(value))
                                            self._emit("session_captured", {})
                                    except Exception:
                                        self.debug_log("Main window UI update after login failed")
                                    try:
                                        login_window.destroy()
                                    except Exception:
                                        pass
                                    return
                    except Exception as exc:
                        self.debug_log("PoE cookie check error: " + type(exc).__name__)
                    time.sleep(2)
                self.debug_log("PoE login cookie monitoring timed out (10 minutes)")
            threading.Thread(target=monitor_login, daemon=True, name="poe-login-cookie-monitor").start()
            return {"ok": True}
        except Exception as exc:
            self.debug_log("open_poe_login failed: " + type(exc).__name__)
            return {"ok": False, "error": str(exc)}

    def debug_log(self, message):
        """Accept non-sensitive frontend diagnostics; never log form/session values."""
        try:
            root = self._project_dir
            with (root / "startup_debug.log").open("a", encoding="utf-8") as stream:
                import time
                stream.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] FRONTEND: {str(message)[:1000]}\n")
        except Exception:
            pass
        return {"ok": True}

    def _emit(self, event, payload):
        if not self._window:
            return
        try:
            self._window.evaluate_js(
                f"window.appEvents && window.appEvents({json.dumps(event)}, {json.dumps(payload, ensure_ascii=False)})"
            )
        except Exception:
            pass

    def _automation_status(self, message, done=False):
        self._emit("automation_status", {"message": message, "done": bool(done)})

    def get_license_info(self):
        import time
        started = time.perf_counter()
        self.debug_log("get_license_info: begin")
        status = get_license_status()
        fingerprint = device_fingerprint()
        self.debug_log(f"get_license_info: finished in {time.perf_counter()-started:.3f}s")
        return {"fingerprint": fingerprint, **status}

    def activate_license(self, blob):
        import time
        started = time.perf_counter()
        self.debug_log("activate_license: begin (key omitted)")
        result = activate_license(str(blob or "").strip())
        self.debug_log(f"activate_license: finished in {time.perf_counter()-started:.3f}s; ok={bool(result.get('ok'))}")
        return result

    def copy_text(self, value):
        try:
            import pyperclip
            pyperclip.copy(str(value or ""))
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _license_gate(self):
        status = get_license_status()
        if not status.get("licensed"):
            return {"ok": False, "error": "Требуется активация лицензии. Введите ключ в разделе «Лицензия»."}
        return None

    def get_dictionaries(self):
        """Load official trade dictionaries used by the original Tkinter client."""
        try:
            import time
            started = time.perf_counter()
            self.debug_log("get_dictionaries: begin")
            data = TradeData(self.session_id).load_all()
            self.debug_log(f"get_dictionaries: network/data load finished in {time.perf_counter()-started:.3f}s")
            self.debug_log("get_dictionaries: TradeData.load_all completed")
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
            self.debug_log("get_dictionaries: frontend dictionaries prepared")
            return {"ok": True, **self.dictionaries}
        except Exception as exc:
            self.debug_log("get_dictionaries ERROR: " + type(exc).__name__ + ": " + str(exc))
            return {"ok": False, "error": str(exc)}

    def get_saved_session(self):
        try:
            import keyring
            value = keyring.get_password(SERVICE, USERNAME) or ""
            if value:
                self.session_id = value
            return {"ok": True, "value": value}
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
        submitted_session = str(form.get("poesessid", "")).strip()
        if submitted_session:
            self.session_id = submitted_session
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
            "req_lvl_min": form.get("req_lvl_min", ""),
            "req_lvl_max": form.get("req_lvl_max", ""),
            "req_str_min": form.get("req_str_min", ""),
            "req_str_max": form.get("req_str_max", ""),
            "req_dex_min": form.get("req_dex_min", ""),
            "req_dex_max": form.get("req_dex_max", ""),
            "req_int_min": form.get("req_int_min", ""),
            "req_int_max": form.get("req_int_max", ""),
            "map_tier_min": form.get("map_tier_min", ""),
            "map_tier_max": form.get("map_tier_max", ""),
            "map_packsize_min": form.get("map_packsize_min", ""),
            "map_packsize_max": form.get("map_packsize_max", ""),
            "map_magic_monsters_min": form.get("map_magic_monsters_min", ""),
            "map_magic_monsters_max": form.get("map_magic_monsters_max", ""),
            "map_iir_min": form.get("map_iir_min", ""),
            "map_iir_max": form.get("map_iir_max", ""),
            "map_rare_monsters_min": form.get("map_rare_monsters_min", ""),
            "map_rare_monsters_max": form.get("map_rare_monsters_max", ""),
            "map_revives_min": form.get("map_revives_min", ""),
            "map_revives_max": form.get("map_revives_max", ""),
            "map_bonus_min": form.get("map_bonus_min", ""),
            "map_bonus_max": form.get("map_bonus_max", ""),
            "map_gold_min": form.get("map_gold_min", ""),
            "map_gold_max": form.get("map_gold_max", ""),
            "map_experience_min": form.get("map_experience_min", ""),
            "map_experience_max": form.get("map_experience_max", ""),
            "ultimatum_hint": form.get("ultimatum_hint", ""),
            "gem_level_min": form.get("gem_level_min", ""),
            "gem_level_max": form.get("gem_level_max", ""),
            "gem_sockets_min": form.get("gem_sockets_min", ""),
            "gem_sockets_max": form.get("gem_sockets_max", ""),
            "area_level_min": form.get("area_level_min", ""),
            "area_level_max": form.get("area_level_max", ""),
            "stack_size_min": form.get("stack_size_min", ""),
            "stack_size_max": form.get("stack_size_max", ""),
            "sanctum_gold_min": form.get("sanctum_gold_min", ""),
            "sanctum_gold_max": form.get("sanctum_gold_max", ""),
            "unidentified_tier_min": form.get("unidentified_tier_min", ""),
            "unidentified_tier_max": form.get("unidentified_tier_max", ""),
            "identified": form.get("identified", ""),
            "fractured_item": form.get("fractured_item", ""),
            "corrupted": form.get("corrupted", ""),
            "sanctified": form.get("sanctified", ""),
            "twice_corrupted": form.get("twice_corrupted", ""),
            "mutated": form.get("mutated", ""),
            "veiled": form.get("veiled", ""),
            "desecrated": form.get("desecrated", ""),
            "crafted": form.get("crafted", ""),
            "foreseeing": form.get("foreseeing", ""),
            "mirrored": form.get("mirrored", ""),
        }

    def start_search(self, form):
        gate = self._license_gate()
        if gate: return gate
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
            def compact_values(value):
                if isinstance(value, list):
                    out = []
                    for part in value:
                        if isinstance(part, dict):
                            label = part.get("name") or part.get("text") or ""
                            vals = part.get("values") or []
                            values_text = " ".join(
                                str(v[0]) if isinstance(v, (list, tuple)) and v else str(v)
                                for v in vals
                            )
                            text = " ".join(x for x in (str(label), values_text) if x).strip()
                            if not text:
                                text = part.get("value")
                            if text is not None:
                                out.append(str(text))
                        elif part is not None:
                            out.append(str(part))
                    return out
                return []
            details = {
                "base_type": item.get("baseType", ""),
                "type_line": item.get("typeLine", ""),
                "description": item.get("description", ""),
                "rarity": item.get("rarity", ""),
                "properties": compact_values(item.get("properties")),
                "requirements": compact_values(item.get("requirements")),
                "implicit_mods": compact_values(item.get("implicitMods")),
                "explicit_mods": compact_values(item.get("explicitMods")),
                "enchantments": compact_values(item.get("enchantments")),
                "crafted_mods": compact_values(item.get("craftedMods")),
                "fractured_mods": compact_values(item.get("fracturedMods")),
                "corrupted": item.get("corrupted", False),
                "mirrored": item.get("mirrored", False),
            }
            lots.append({
                "name": item.get("name") or item.get("typeLine") or item.get("baseType") or "?",
                "display_name": item.get("name") or item.get("typeLine") or item.get("baseType") or "?",
                "ilvl": item.get("ilvl", ""),
                "price": f'{price.get("amount", "")} {price.get("currency", "")}'.strip(),
                "seller": seller,
                "item_details": details,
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
        gate = self._license_gate()
        if gate: return gate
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
        gate = self._license_gate()
        if gate: return gate
        submitted_session = str(form.get("poesessid", "")).strip()
        if submitted_session:
            self.session_id = submitted_session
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
        if not self._automation.start(config, sellers):
            return {"ok": False, "error": "Автоматизация уже выполняется."}
        return {"ok": True, "message": "Автоматизация запущена."}

    def stop_automation(self):
        stopped = self._automation.request_stop()
        return {"ok": stopped, "message": "Остановка запрошена." if stopped else "Автоматизация не запущена."}

    def emergency_stop_automation(self):
        stopped = self._automation.emergency_stop()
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
                    self._automation.request_stop()
                if f10 and not was_f10:
                    self._automation.emergency_stop()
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
