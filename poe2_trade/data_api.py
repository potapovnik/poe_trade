import requests
from .config import BASE, REALM, TIMEOUT, ACCEPT_LANGUAGE

class DataAPIError(RuntimeError):
    pass

class TradeData:
    def __init__(self, session_id=""):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": "P2C Trade Client/2.1 (local desktop application)",
            "Accept": "application/json",
            "Accept-Language": ACCEPT_LANGUAGE,
            "X-Requested-With": "XMLHttpRequest",
        })
        if session_id.strip():
            self.s.cookies.set("POESESSID", session_id.strip(),
                               domain="ru.pathofexile.com", path="/")

    def get_json(self, path):
        url = f"{BASE}/api/trade2/data/{path}"
        r = self.s.get(url, timeout=TIMEOUT)
        if r.status_code == 403:
            raise DataAPIError(
                f"HTTP 403 при загрузке справочника {path}. Сайт отклонил запрос; "
                "программа не пытается обходить защиту."
            )
        if not r.ok:
            raise DataAPIError(f"{path}: HTTP {r.status_code}: {r.text[:300]}")
        return r.json()

    def load_all(self):
        # Each dictionary is requested independently so errors identify the failing endpoint.
        return {
            "leagues": self.get_json("leagues"),
            "items": self.get_json("items"),
            "stats": self.get_json("stats"),
            "static": self.get_json("static"),
            "filters": self.get_json("filters"),
        }
