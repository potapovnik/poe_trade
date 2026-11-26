"""
Full seller-to-seller automation for the PoE2 Trade client.

Workflow:
  Travel API -> detect loaded game marker -> inspect 12x12 stash grid ->
  Ctrl+click matching listings -> next seller, until 60 clicks or exhaustion.
"""
import threading
import time
import re
import traceback
from datetime import datetime
from pathlib import Path


class PostTravelAutomation:
    def __init__(self, status_callback=None, project_dir=None,
                 focus_game_callback=None, travel_callback=None):
        self.status_callback = status_callback or (lambda message, done=False: None)
        self.project_dir = Path(project_dir or Path.cwd())
        self.focus_game_callback = focus_game_callback or (lambda: False)
        self.travel_callback = travel_callback or (lambda token: None)
        self.cancel_event = threading.Event()
        self.running = False
        self.thread = None
        self._state_lock = threading.Lock()
        self._emergency = False
        self.log_path = self.project_dir / "automation.log"
        self._log_lock = threading.Lock()

    def _log(self, message):
        """Append a timestamped diagnostic line to automation.log."""
        stamp = datetime.now().astimezone().isoformat(timespec="milliseconds")
        line = f"[{stamp}] {message}\n"
        try:
            self.project_dir.mkdir(parents=True, exist_ok=True)
            with self._log_lock:
                with self.log_path.open("a", encoding="utf-8") as stream:
                    stream.write(line)
                    stream.flush()
        except Exception:
            pass

    def _status(self, message, done=False):
        self._log(("DONE: " if done else "INFO: ") + str(message))
        try:
            self.status_callback(message, done)
        except Exception:
            pass

    def _release_keys(self):
        try:
            import pydirectinput
            for key in ("ctrl", "shift", "alt"):
                try:
                    pydirectinput.keyUp(key)
                except Exception:
                    pass
        except Exception:
            pass

    def request_stop(self):
        """Graceful stop (F6): stop at the next safe checkpoint."""
        if not self.running:
            return False
        self.cancel_event.set()
        self._status("Запрошена обычная остановка (F6)…")
        return True

    def emergency_stop(self):
        """Emergency stop (F10): cancel and release held modifiers immediately."""
        if not self.running:
            return False
        self._emergency = True
        self.cancel_event.set()
        self._release_keys()
        self._status("Аварийная остановка F10 — прекращаю действия…")
        return True

    def start(self, config, sellers):
        with self._state_lock:
            if self.running:
                return False
            self.cancel_event.clear()
            self._emergency = False
            self.running = True
            self.thread = threading.Thread(
                target=self._run, args=(dict(config), list(sellers)),
                daemon=True, name="PoE2SellerAutomation"
            )
            self._log(f"START: automation started; sellers={len(sellers)}; config={config}")
            self.thread.start()
            return True

    @staticmethod
    def _parse_buyout(text):
        patterns = (
            r"(?:~\s*)?b\s*/\s*o\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*([^\r\n]+)",
            r"(?:~\s*)?price\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*([^\r\n]+)",
        )
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1).replace(",", ".")), match.group(2).strip().casefold()
        return None

    def _copy_hovered_item(self):
        import pyperclip
        import pydirectinput
        if self.cancel_event.is_set():
            return None
        marker = f"__POE2_SCAN_{time.time_ns()}__"
        pyperclip.copy(marker)
        time.sleep(0.03)
        if self.cancel_event.is_set():
            return None
        pydirectinput.keyDown("ctrl")
        try:
            pydirectinput.press("c")
        finally:
            pydirectinput.keyUp("ctrl")
        time.sleep(0.12)
        if self.cancel_event.is_set():
            return None
        try:
            copied = pyperclip.paste()
        except Exception:
            return None
        if not isinstance(copied, str) or not copied.strip() or copied == marker:
            return None
        return copied

    def _find_loaded_marker(self, timeout_seconds, poll_seconds, confirm_seconds,
                            threshold, marker_region, marker_path):
        """Look only in the configured screen rectangle for the saved trade-header image."""
        import cv2
        import numpy as np
        import pyautogui

        path = Path(marker_path)
        if not path.is_absolute():
            path = self.project_dir / path
        if not path.is_file():
            raise RuntimeError(f"Не найден файл маркера загрузки: {path}")

        template = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if template is None:
            raise RuntimeError("Не удалось прочитать изображение маркера загрузки.")
        height, width = template.shape[:2]
        left, top, region_width, region_height = [int(v) for v in marker_region]
        self._log(
            f"MARKER: path={path}; template={width}x{height}; region="
            f"{left},{top},{region_width},{region_height}; screen={pyautogui.size()}; "
            f"threshold={threshold}; timeout={timeout_seconds}; poll={poll_seconds}; "
            f"confirm={confirm_seconds}"
        )

        # A screenshot can be rescaled by Windows DPI / game UI scale. Try a small
        # range of template sizes while still searching only the configured region.
        scales = (0.80, 0.90, 1.00, 1.10, 1.20, 1.30)
        templates = []
        for scale in scales:
            tw = max(8, int(round(width * scale)))
            th = max(8, int(round(height * scale)))
            if tw <= region_width and th <= region_height:
                resized = cv2.resize(template, (tw, th), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
                templates.append((scale, resized))
        if not templates:
            raise RuntimeError(
                f"Область поиска {region_width}x{region_height} меньше маркера "
                f"{width}x{height}. Проверьте LOAD_MARKER_REGION."
            )

        started = time.monotonic()
        last_score = 0.0
        last_scale = 1.0

        def check_once():
            nonlocal last_scale
            screenshot = pyautogui.screenshot(
                region=(left, top, region_width, region_height)
            )
            frame = cv2.cvtColor(np.asarray(screenshot), cv2.COLOR_RGB2GRAY)
            best_score = -1.0
            best_scale = 1.0
            for scale, candidate in templates:
                result = cv2.matchTemplate(frame, candidate, cv2.TM_CCOEFF_NORMED)
                _min_val, max_val, _min_loc, _max_loc = cv2.minMaxLoc(result)
                if float(max_val) > best_score:
                    best_score = float(max_val)
                    best_scale = scale
            last_scale = best_scale
            return best_score

        while not self.cancel_event.is_set():
            last_score = check_once()
            self._log(f"MARKER_CHECK: score={last_score:.4f}, scale={last_scale:.2f}, threshold={threshold:.4f}")
            if last_score >= threshold:
                self._status(
                    f"Маркер загрузки найден ({last_score:.2f}); подтверждение через "
                    f"{confirm_seconds:.1f} сек."
                )
                if self._wait(confirm_seconds):
                    return False
                last_score = check_once()
                if last_score >= threshold:
                    self._status(f"Загрузка подтверждена (совпадение {last_score:.2f}).")
                    return True
                self._status("Маркер исчез при повторной проверке; продолжаю ожидание.")
            elapsed = time.monotonic() - started
            if elapsed >= timeout_seconds:
                debug_dir = self.project_dir / "automation_debug"
                debug_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                debug_path = debug_dir / f"marker_timeout_{stamp}.png"
                try:
                    pyautogui.screenshot().save(debug_path)
                    self._log(f"MARKER_TIMEOUT_SCREENSHOT: {debug_path}")
                except Exception as screenshot_error:
                    self._log(f"MARKER_TIMEOUT_SCREENSHOT_ERROR: {screenshot_error}")
                raise TimeoutError(
                    f"За {timeout_seconds} секунд не найден маркер «Торговля». "
                    f"Последнее совпадение: {last_score:.2f}, порог: {threshold:.2f}. "
                    f"Скриншот диагностики: {debug_path}"
                )
            if self._wait(min(poll_seconds, max(0.01, timeout_seconds - elapsed))):
                return False
        return False

    def _wait(self, seconds):
        """Wait in short slices so F6/F10 are responsive."""
        end = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < end:
            if self.cancel_event.is_set():
                return True
            time.sleep(min(0.05, end - time.monotonic()))
        return self.cancel_event.is_set()

    def _scan_seller_grid(self, cfg, current_clicks, click_limit):
        import pyautogui
        import pydirectinput

        checked = 0
        total_cells = int(cfg["rows"]) * int(cfg["columns"])
        name_needle = cfg["name"].casefold()
        self._status(
            f"{cfg.get('current_seller', 'Продавец')}: начинаю обход сетки "
            f"{cfg['rows']}×{cfg['columns']} ({total_cells} ячеек)."
        )
        self._log(
            f"GRID_START: seller={cfg.get('current_seller')}; origin=({cfg['x']},{cfg['y']}); "
            f"step=({cfg['step_x']},{cfg['step_y']}); size={cfg['columns']}x{cfg['rows']}; "
            f"name={cfg['name']!r}; max_price={cfg['max_price']}; currency={cfg['currency']}"
        )
        for row in range(int(cfg["rows"])):
            for col in range(int(cfg["columns"])):
                if self.cancel_event.is_set():
                    return checked, current_clicks, False

                x = float(cfg["x"]) + col * float(cfg["step_x"]) + float(cfg["step_x"]) / 2
                y = float(cfg["y"]) + row * float(cfg["step_y"]) + float(cfg["step_y"]) / 2
                pyautogui.moveTo(x, y, duration=float(cfg["move_duration"]))
                if self._wait(float(cfg["hover_delay"])):
                    return checked, current_clicks, False

                copied = self._copy_hovered_item()
                checked += 1
                if copied:
                    self._log(f"CELL {checked}/{total_cells} ({row+1},{col+1}) at ({x:.1f},{y:.1f}): clipboard={copied[:500]!r}")
                else:
                    self._log(f"CELL {checked}/{total_cells} ({row+1},{col+1}) at ({x:.1f},{y:.1f}): clipboard empty/not copied")
                if copied and name_needle in copied.casefold():
                    self._log(f"MATCH_NAME: cell={checked}; copied item contains {cfg['name']!r}")
                    parsed = self._parse_buyout(copied)
                    if parsed:
                        amount, currency_text = parsed
                        currency = currency_text.split()[0].strip().casefold()
                        self._log(f"PRICE_CHECK: cell={checked}; amount={amount}; currency={currency}; target_currency={cfg['currency']}; max={cfg['max_price']}")
                        if currency == cfg["currency"] and amount <= cfg["max_price"]:
                            if self.cancel_event.is_set():
                                return checked, current_clicks, False
                            pydirectinput.keyDown("ctrl")
                            try:
                                pydirectinput.click(
                                    x=int(round(x)), y=int(round(y)), button="left"
                                )
                            finally:
                                pydirectinput.keyUp("ctrl")
                            current_clicks += 1
                            self._log(f"CTRL_CLICK: seller={cfg.get('current_seller')}; cell={checked}; position=({x:.1f},{y:.1f}); total={current_clicks}/{click_limit}")
                            self._status(
                                f"{cfg.get('current_seller', 'Продавец')}: "
                                f"проверено {checked}/{total_cells}; "
                                f"кликов всего {current_clicks}/{click_limit}."
                            )
                            if current_clicks >= click_limit:
                                return checked, current_clicks, True
                            if self._wait(float(cfg["after_click_delay"])):
                                return checked, current_clicks, False

                self._status(
                    f"{cfg.get('current_seller', 'Продавец')}: "
                    f"проверено {checked}/{total_cells}; "
                    f"кликов всего {current_clicks}/{click_limit}."
                )
        return checked, current_clicks, False

    def _run(self, cfg, sellers):
        import pyautogui
        import pydirectinput

        click_limit = int(cfg.get("click_limit", 60))
        clicks = 0
        sellers_processed = 0
        skipped = 0
        try:
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.02
            pydirectinput.PAUSE = 0.02

            self._status("Переключение на Path of Exile 2…")
            focus_ok = self.focus_game_callback()
            self._log(f"FOCUS_GAME: result={focus_ok}")
            if not focus_ok:
                raise RuntimeError(
                    "Окно Path of Exile 2 не найдено или не удалось активировать. "
                    "Откройте игру и повторите запуск."
                )

            usable = [s for s in sellers if s.get("token")]
            missing = len(sellers) - len(usable)
            skipped += missing
            self._status(
                f"Продавцов в списке: {len(sellers)}; с токенами: {len(usable)}; "
                f"без токена пропущено: {missing}."
            )

            for index, seller in enumerate(sellers, start=1):
                if self.cancel_event.is_set():
                    break
                name = str(seller.get("name") or "?")
                token = str(seller.get("token") or "").strip()
                if not token:
                    continue

                self._status(
                    f"Продавец {index}/{len(sellers)}: {name}. Отправка Travel to Hideout…"
                )
                try:
                    travel_result = self.travel_callback(token)
                    self._log(f"TRAVEL_API: seller={name}; result={travel_result!r}")
                except Exception as exc:
                    skipped += 1
                    self._status(
                        f"{name}: переход не выполнен ({str(exc)[:180]}). "
                        "Пропускаю продавца."
                    )
                    if self._wait(0.5):
                        break
                    continue

                if self.cancel_event.is_set():
                    break
                focus_after_travel = self.focus_game_callback()
                self._log(f"FOCUS_AFTER_TRAVEL: seller={name}; result={focus_after_travel}")
                self._status(
                    f"{name}: ожидание загрузки (до {cfg['load_timeout']} секунд)…"
                )
                try:
                    loaded = self._find_loaded_marker(
                        timeout_seconds=cfg["load_timeout"],
                        poll_seconds=cfg["marker_poll"],
                        confirm_seconds=cfg["marker_confirm"],
                        threshold=cfg["marker_threshold"],
                        marker_region=cfg["marker_region"],
                        marker_path=cfg["marker_path"],
                    )
                except TimeoutError as exc:
                    skipped += 1
                    self._status(f"{name}: маркер загрузки не найден ({exc}). Пропускаю продавца.")
                    if self._wait(0.5):
                        break
                    continue
                if self.cancel_event.is_set() or not loaded:
                    break

                cfg["current_seller"] = name
                checked, clicks, reached_limit = self._scan_seller_grid(
                    cfg, clicks, click_limit
                )
                sellers_processed += 1
                if self.cancel_event.is_set():
                    break

                if reached_limit:
                    pydirectinput.press("f5")
                    self._status(
                        f"Достигнуто {clicks}/{click_limit} предметов. "
                        "Нажата F5, автоматизация завершена.",
                        True,
                    )
                    return

                self._status(
                    f"{name}: обход завершён ({checked}/"
                    f"{cfg['rows'] * cfg['columns']}); собрано {clicks}/{click_limit}. "
                    "Перехожу к следующему продавцу."
                )

            if self.cancel_event.is_set():
                if self._emergency:
                    self._status(
                        f"Аварийная остановка. Собрано {clicks}/{click_limit}; "
                        f"обработано продавцов: {sellers_processed}.", True
                    )
                else:
                    self._status(
                        f"Остановлено клавишей F6. Собрано {clicks}/{click_limit}; "
                        f"обработано продавцов: {sellers_processed}.", True
                    )
            else:
                self._status(
                    f"Список продавцов исчерпан. Собрано {clicks}/{click_limit}; "
                    f"продавцов обработано: {sellers_processed}; пропущено: {skipped}. "
                    "Цель 60 не достигнута.", True
                )
        except pyautogui.FailSafeException:
            self._status(
                f"Аварийная остановка мышью. Собрано {clicks}/{click_limit}.", True
            )
        except TimeoutError as exc:
            self._status(f"Автоматизация остановлена: {exc}", True)
        except Exception as exc:
            self._log("UNHANDLED AUTOMATION ERROR:\n" + traceback.format_exc())
            self._status(f"Ошибка автоматизации: {exc}. Подробности: {self.log_path.name}", True)
        finally:
            self._release_keys()
            with self._state_lock:
                self.running = False
            self._log(f"END: clicks={clicks}/{click_limit}; sellers_processed={sellers_processed}; skipped={skipped}")
