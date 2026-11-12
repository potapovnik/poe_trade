
import requests
from urllib.parse import quote, urlparse, unquote
import json
import time
import re
from .config import BASE, REALM, TIMEOUT, BATCH_SIZE

class TradeAPIError(RuntimeError):
    pass

class TradeAPI:
    def __init__(self, session_id=""):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": "P2C Trade Client/2.1",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        })
        if session_id.strip():
            self.s.cookies.set("POESESSID", session_id.strip(),
                               domain="www.pathofexile.com", path="/")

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
        data = self._check(self.s.post(url, json=payload, timeout=TIMEOUT), "Search API")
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
                r = self.s.get(url, params={"query": search_id, "realm": REALM}, timeout=TIMEOUT)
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
            # Keep below the short account/IP rate windows even when no 429 was returned.
            if batch_index < len(batches) - 1:
                time.sleep(0.75)
        return out
    def travel_to_hideout(self, hideout_token):
        """Ask the official trade website to initiate hideout travel for this listing."""
        token = (hideout_token or "").strip()
        if not token:
            raise TradeAPIError("Для этого лота отсутствует hideout_token. Обновите результаты поиска.")
        # The current PoE 2 Trade page sends this action to the trade2
        # endpoint (not the legacy /api/trade/whisper endpoint).
        url = f"{BASE}/api/trade2/whisper"
        headers = {
            "Origin": BASE,
            "Referer": f"{BASE}/trade2/",
            "Accept": "application/json, text/plain, */*",
            "X-Requested-With": "XMLHttpRequest",
        }
        response = self.s.post(
            url,
            json={"token": token},
            headers=headers,
            timeout=TIMEOUT,
        )
        if response.status_code == 403:
            raise TradeAPIError("Travel to Hideout: HTTP 403. Проверьте POESESSID и авторизацию на сайте.")
        if response.status_code == 404:
            raise TradeAPIError(
                "Travel to Hideout: HTTP 404. Проверьте, что лот ещё существует "
                "и hideout_token не истёк. Ответ сервера: " + response.text[:300]
            )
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

