
import requests
from urllib.parse import quote, urlparse, unquote
import json
import time
import gzip
import base64
import re
import logging
import hashlib
from pathlib import Path
from logging.handlers import RotatingFileHandler
from concurrent.futures import ThreadPoolExecutor, as_completed
from .config import BASE, REALM, TIMEOUT, BATCH_SIZE, ACCEPT_LANGUAGE

LOG_DIR = Path(__file__).resolve().parent.parent
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOGGER = logging.getLogger("poe2_trade_client.network")
if not LOGGER.handlers:
    _handler = RotatingFileHandler(LOG_DIR / "network_debug.txt", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    LOGGER.addHandler(_handler)
    LOGGER.setLevel(logging.INFO)

def _safe_log_response(label, response):
    """Log response structure without logging listing values or secrets."""
    try:
        data = response.json()
    except Exception:
        LOGGER.info(
            "%s response status=%s content_type=%s bytes=%s body=<omitted>",
            label, response.status_code,
            response.headers.get("Content-Type", ""),
            len(response.content or b"")
        )
        return

    def describe_shape(obj, path="$", depth=0, max_depth=5):
        """Describe JSON keys/types/list lengths; never include scalar values."""
        if depth > max_depth:
            return {"type": type(obj).__name__, "truncated": True}
        if isinstance(obj, dict):
            result = {}
            for key, value in obj.items():
                key_text = str(key)
                # Values are never logged. Keep field names so schema can be inspected.
                result[key_text] = describe_shape(value, f"{path}.{key_text}", depth + 1, max_depth)
            return result
        if isinstance(obj, list):
            sample = obj[:2]
            return {
                "type": "list", "length": len(obj),
                "sample_shapes": [describe_shape(v, f"{path}[{i}]", depth + 1, max_depth)
                                  for i, v in enumerate(sample)]
            }
        return {"type": type(obj).__name__}

    if isinstance(data, dict) and label == "FETCH":
        results = data.get("result") or []
        token_paths = []
        def scan(obj, path="$", depth=0):
            if depth > 12:
                return
            if isinstance(obj, dict):
                for key, value in obj.items():
                    key_norm = re.sub(r"[^a-z]", "", str(key).casefold())
                    child_path = f"{path}.{key}"
                    if "token" in key_norm:
                        token_paths.append({
                            "path": child_path,
                            "value_type": type(value).__name__,
                            "value_length": len(value) if isinstance(value, (str, list, dict)) else None,
                            "nonempty": bool(value),
                        })
                    scan(value, child_path, depth + 1)
            elif isinstance(obj, list):
                for index, value in enumerate(obj[:30]):
                    scan(value, f"{path}[{index}]", depth + 1)

        scan(results)
        sample_shapes = [describe_shape(item, f"$.result[{i}]") for i, item in enumerate(results[:2])]
        LOGGER.info(
            "FETCH response status=%s result_count=%s top_keys=%s token_field_paths=%s "
            "sample_structure=%s",
            response.status_code, len(results), list(data.keys()),
            json.dumps(token_paths[:100], ensure_ascii=False),
            json.dumps(sample_shapes, ensure_ascii=False)[:12000]
        )
    elif isinstance(data, dict):
        LOGGER.info(
            "%s response status=%s structure=%s",
            label, response.status_code,
            json.dumps(describe_shape(data), ensure_ascii=False)[:5000]
        )
    else:
        LOGGER.info("%s response status=%s structure=%s", label, response.status_code,
                    json.dumps(describe_shape(data), ensure_ascii=False))

class TradeAPIError(RuntimeError):
    pass

class TradeAPI:
    def __init__(self, session_id=""):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": "P2C Trade Client/2.1",
            "Accept": "application/json",
            "Accept-Language": ACCEPT_LANGUAGE,
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        })
        if session_id.strip():
            self.s.cookies.set("POESESSID", session_id.strip(),
                               domain="ru.pathofexile.com", path="/")

    def _check(self, response, label):
        if response.status_code == 403:
            raise TradeAPIError(f"{label}: HTTP 403 — сайт отклонил запрос. Попробуйте позже или используйте официальный сайт.")
        if not response.ok:
            raise TradeAPIError(f"{label}: HTTP {response.status_code}: {response.text[:500]}")
        try:
            data = response.json()
        except ValueError:
            raise TradeAPIError(f"{label}: сервер вернул не JSON: {response.text[:300]}")
        if data.get("error"):
            err = data["error"]
            message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise TradeAPIError(f"{label}: {message}")
        return data

    def search(self, league, payload):
        # PoE2 endpoint includes the poe2 realm segment.
        url = f"{BASE}/api/trade2/search/{quote(league, safe='')}"
        LOGGER.info("SEARCH request method=POST url=%s league=%s payload=%s", url, league, json.dumps(payload, ensure_ascii=False)[:4000])
        response = self.s.post(url, json=payload, timeout=TIMEOUT)
        _safe_log_response("SEARCH", response)
        data = self._check(response, "Search API")
        # Official Trade2 Fetch expects the original search body compressed
        # as gzip + URL-safe Base64 in its `query` parameter.
        raw_query = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        self.last_fetch_query = base64.urlsafe_b64encode(
            gzip.compress(raw_query, mtime=0)
        ).decode("ascii").rstrip("=")
        if not data.get("id"):
            raise TradeAPIError(f"В ответе поиска отсутствует search ID: {str(data)[:400]}")
        return data["id"], data.get("result") or [], data.get("total", 0)

    def import_search(self, pasted):
        """Accept either a complete official trade URL or a raw JSON search body."""
        text = pasted.strip()
        if not text:
            raise TradeAPIError("Вставьте ссылку поиска или JSON запроса.")

        if text.startswith("{"):
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as exc:
                raise TradeAPIError(f"Некорректный JSON: {exc}")
            if "query" not in payload:
                # Also accept a bare query object copied from DevTools.
                payload = {"query": payload, "sort": {"price": "asc"}}
            league = None
            search_id, ids, total = self.search_from_payload(payload)
            return search_id, ids, total, league

        parsed = urlparse(text)
        parts = [unquote(x) for x in parsed.path.split("/") if x]
        # https://www.pathofexile.com/trade2/search/poe2/<league>/<search-id>
        try:
            idx = parts.index("search")
            if parts[idx + 1] != REALM:
                raise ValueError()
            league, search_id = parts[idx + 2], parts[idx + 3]
        except (ValueError, IndexError):
            raise TradeAPIError("Не удалось распознать ссылку. Нужна ссылка вида /trade2/search/poe2/Лига/ID или JSON тела запроса.")

        endpoint = f"{BASE}/api/trade2/search/{REALM}/{quote(league, safe='')}/{quote(search_id, safe='')}"
        data = self._check(self.s.get(endpoint, timeout=TIMEOUT), "Загрузка сохранённого поиска")
        ids = data.get("result") or []
        total = data.get("total", len(ids))
        if not ids:
            raise TradeAPIError(
                "Ссылка распознана, но API не вернул список ID лотов. "
                "Вставьте JSON тела POST-запроса из DevTools (Network → search → Payload), "
                "чтобы программа могла повторить поиск."
            )
        return search_id, ids, total, league

    def search_from_payload(self, payload):
        # The imported JSON is posted as-is, preserving official filters and stat groups.
        league = getattr(self, "_import_league", None)
        if not league:
            raise TradeAPIError(
                "Для JSON-запроса сначала укажите лигу в окне импорта."
            )
        sid, ids, total = self.search(league, payload)
        return sid, ids, total

    def collect_search_ids(self, league, search_id, first_ids, total, requested):
        """Collect additional Search API pages when the server exposes them via start=N."""
        ids = list(first_ids or [])
        seen = set(ids)
        self.last_search_page_warning = ""
        endpoint = f"{BASE}/api/trade2/search/{REALM}/{quote(league, safe='')}/{quote(search_id, safe='')}"
        while len(ids) < min(int(requested), int(total or requested)):
            offset = len(ids)
            try:
                response = self.s.get(endpoint, params={"start": offset}, timeout=TIMEOUT)
                _safe_log_response("SEARCH_PAGE", response)
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After", "10")
                    wait_seconds = int(retry_after) if str(retry_after).isdigit() else 10
                    LOGGER.warning("SEARCH_PAGE rate_limited start=%s retry_after=%s", offset, wait_seconds)
                    time.sleep(max(1, wait_seconds))
                    response = self.s.get(endpoint, params={"start": offset}, timeout=TIMEOUT)
                data = self._check(response, "Search API page")
                page = data.get("result") or []
                new_ids = [value for value in page if value not in seen]
                LOGGER.info("SEARCH_PAGE start=%s received=%s new=%s total=%s", offset, len(page), len(new_ids), total)
                if not new_ids:
                    self.last_search_page_warning = (
                        f"API не вернул следующую страницу после {len(ids)} ID; доступно {total} результатов."
                    )
                    break
                ids.extend(new_ids)
                seen.update(new_ids)
            except Exception as exc:
                self.last_search_page_warning = f"Не удалось загрузить следующую страницу Search API: {exc}"
                LOGGER.warning("SEARCH_PAGE stopped start=%s reason=%s", offset, str(exc)[:400])
                break
        return ids[:requested]

    def fetch(self, search_id, ids, limit=None):
        out = []
        self.last_fetch_warning = ""
        # Fetch all IDs returned by Search API unless an explicit diagnostic limit is supplied.
        selected_ids = ids if limit is None else ids[:limit]
        batches = [selected_ids[i:i + BATCH_SIZE]
                   for i in range(0, len(selected_ids), BATCH_SIZE)]
        for batch_index, batch in enumerate(batches):
            url = f"{BASE}/api/trade2/fetch/{','.join(batch)}"
            attempts = 0
            while True:
                fetch_query = search_id

                LOGGER.info(
                    "FETCH request batch=%s/%s ids=%s query_source=compressed_search_payload",
                    batch_index + 1,
                    len(batches),
                    len(batch)
                )

                fetch_started = time.perf_counter()
                r = self.s.get(
                    url,
                    params={"query": fetch_query, "realm": REALM},
                    timeout=TIMEOUT
                )
                fetch_elapsed = time.perf_counter() - fetch_started
                LOGGER.info(
                    "FETCH timing batch=%s/%s status=%s elapsed=%.3fs",
                    batch_index + 1, len(batches), r.status_code, fetch_elapsed
                )
                _safe_log_response("FETCH", r)
                if r.status_code == 429:
                    attempts += 1
                    message = ""
                    try:
                        payload = r.json()
                        err = payload.get("error", {})
                        message = err.get("message", "") if isinstance(err, dict) else str(err)
                    except ValueError:
                        message = r.text[:300]
                    retry_after = r.headers.get("Retry-After")
                    wait_match = re.search(r"wait\\s+(\\d+)\\s+seconds?", message, re.I)
                    wait_seconds = int(retry_after) if retry_after and retry_after.isdigit() else (
                        int(wait_match.group(1)) if wait_match else 10
                    )
                    if attempts > 12:
                        raise TradeAPIError(
                            f"Fetch API продолжает ограничивать запросы. "
                            f"Загружено {len(out)} из {len(selected_ids)} лотов; "
                            "список не построен, чтобы не показывать неполные результаты. "
                            "Подождите и повторите поиск."
                        )
                    time.sleep(max(1, wait_seconds))
                    continue
                data = self._check(r, "Fetch API")
                out.extend(data.get("result") or [])
                break
            # No fixed delay after successful responses: the next batch starts
            # immediately. HTTP 429 handling above still honors Retry-After.
        return out

    def fetch_parallel(self, search_id, ids, limit=None, max_workers=3, progress_callback=None):
        """Fetch result batches concurrently while publishing completed batches in original order."""
        selected_ids = list(ids if limit is None else ids[:limit])
        batches = [selected_ids[i:i + BATCH_SIZE] for i in range(0, len(selected_ids), BATCH_SIZE)]
        if not batches:
            return []

        def fetch_one(batch_index, batch):
            # Each worker owns its Session; requests.Session is not shared across threads.
            session = requests.Session()
            session.headers.update(self.s.headers)
            for cookie in self.s.cookies:
                session.cookies.set(cookie.name, cookie.value, domain=cookie.domain, path=cookie.path)
            url = f"{BASE}/api/trade2/fetch/{','.join(batch)}"
            attempts = 0
            while True:
                started = time.perf_counter()
                response = session.get(url, params={"query": search_id, "realm": REALM}, timeout=TIMEOUT)
                elapsed = time.perf_counter() - started
                LOGGER.info("FETCH parallel batch=%s/%s ids=%s status=%s elapsed=%.3fs",
                            batch_index + 1, len(batches), len(batch), response.status_code, elapsed)
                _safe_log_response("FETCH", response)
                if response.status_code == 429:
                    attempts += 1
                    message = ""
                    try:
                        payload = response.json()
                        err = payload.get("error", {})
                        message = err.get("message", "") if isinstance(err, dict) else str(err)
                    except ValueError:
                        message = response.text[:300]
                    retry_after = response.headers.get("Retry-After")
                    wait_match = re.search(r"wait\s+(\d+)\s+seconds?", message, re.I)
                    wait_seconds = int(retry_after) if retry_after and retry_after.isdigit() else (
                        int(wait_match.group(1)) if wait_match else 10)
                    if attempts > 12:
                        raise TradeAPIError("Fetch API продолжает ограничивать запросы. Подождите и повторите поиск.")
                    LOGGER.warning("FETCH parallel batch=%s rate_limited retry_after=%s attempt=%s",
                                   batch_index + 1, wait_seconds, attempts)
                    time.sleep(max(1, wait_seconds))
                    continue
                data = self._check(response, "Fetch API")
                return data.get("result") or []

        completed = {}
        next_publish = 0
        output = []
        with ThreadPoolExecutor(max_workers=max(1, min(int(max_workers), len(batches)))) as pool:
            futures = {pool.submit(fetch_one, i, batch): i for i, batch in enumerate(batches)}
            for future in as_completed(futures):
                index = futures[future]
                completed[index] = future.result()
                while next_publish in completed:
                    batch_rows = completed.pop(next_publish)
                    output.extend(batch_rows)
                    if progress_callback:
                        progress_callback(batch_rows, next_publish + 1, len(batches), len(output))
                    next_publish += 1
        return output

    def travel_to_hideout(self, hideout_token):
        """Send the official hideout-travel action and log safe diagnostics."""
        token = (hideout_token or "").strip()
        if not token:
            LOGGER.warning("WHISPER aborted: hideout_token_missing=True")
            raise TradeAPIError("Для этого лота отсутствует hideout_token. Обновите результаты поиска.")

        url = f"{BASE}/api/trade2/whisper"
        headers = {
            "Origin": BASE,
            "Referer": f"{BASE}/trade2/",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": ACCEPT_LANGUAGE,
            "X-Requested-With": "XMLHttpRequest",
        }

        # Never log cookie or hideout-token values.
        request_host = urlparse(url).hostname
        cookie = self.s.cookies.get("POESESSID", domain=request_host, path="/")
        cookie_domains = sorted({c.domain for c in self.s.cookies if c.name == "POESESSID"})
        LOGGER.info(
            "WHISPER request method=POST host=%s path=%s poesessid_attached=%s "
            "poesessid_cookie_domains=%s hideout_token_present=%s hideout_token_length=%s",
            request_host, urlparse(url).path, bool(cookie), cookie_domains,
            bool(token), len(token)
        )

        started = time.perf_counter()
        try:
            response = self.s.post(url, json={"token": token}, headers=headers, timeout=TIMEOUT)
        except requests.RequestException as exc:
            LOGGER.exception(
                "WHISPER transport_error type=%s message=%s elapsed=%.3fs",
                type(exc).__name__, str(exc)[:500], time.perf_counter() - started
            )
            raise

        elapsed = time.perf_counter() - started
        set_cookie_names = []
        try:
            raw_set_cookie = response.raw.headers.getlist("Set-Cookie")
        except Exception:
            raw_set_cookie = []
        for value in raw_set_cookie:
            name = value.split("=", 1)[0].strip()
            if name: set_cookie_names.append(name)

        redirect_chain = [
            {"status": previous.status_code, "host": urlparse(previous.url).hostname,
             "path": urlparse(previous.url).path}
            for previous in getattr(response, "history", [])
        ]

        try:
            response_json = response.json()
            if isinstance(response_json, dict):
                safe_response = {
                    key: value for key, value in response_json.items()
                    if not any(secret in str(key).casefold()
                               for secret in ("token", "cookie", "session", "password", "authorization"))
                }
                response_summary = json.dumps(safe_response, ensure_ascii=False, default=str)[:1200]
                response_keys = list(response_json.keys())
            else:
                response_summary = f"<{type(response_json).__name__}>"
                response_keys = []
        except ValueError:
            response_keys = []
            response_summary = f"<non-json body omitted; bytes={len(response.content or b'')}>"

        LOGGER.info(
            "WHISPER response status=%s elapsed=%.3fs final_host=%s final_path=%s "
            "redirect_chain=%s set_cookie_present=%s set_cookie_names=%s "
            "content_type=%s response_keys=%s response=%s",
            response.status_code, elapsed,
            urlparse(response.url).hostname, urlparse(response.url).path,
            json.dumps(redirect_chain, ensure_ascii=False),
            bool(set_cookie_names), set_cookie_names,
            response.headers.get("Content-Type", ""), response_keys, response_summary
        )

        if response.status_code == 403:
            raise TradeAPIError("Travel to Hideout: HTTP 403. Сервер отклонил запрос. Проверьте авторизацию на официальном сайте.")
        if response.status_code == 404:
            raise TradeAPIError("Travel to Hideout: HTTP 404. Проверьте, что лот ещё существует и hideout_token не истёк. Ответ сервера: " + response.text[:300])
        if response.status_code == 429:
            raise TradeAPIError("Слишком частые запросы. Подождите перед следующей попыткой.")
        if not response.ok:
            raise TradeAPIError(f"Travel to Hideout: HTTP {response.status_code}: {response.text[:300]}")
        try:
            data = response.json()
        except ValueError:
            data = {"message": response.text[:300]}
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise TradeAPIError(f"Travel to Hideout: {message}")
        return data

