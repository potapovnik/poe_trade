from http.cookies import SimpleCookie

from poe2_trade.app import DesktopBridge


def test_poe_session_cookie_accepts_pywebview_simple_cookie():
    cookie = SimpleCookie()
    cookie["POESESSID"] = "session-value"

    assert DesktopBridge._get_poe_session_cookie(cookie) == "session-value"


def test_poe_session_cookie_accepts_cookie_dict():
    assert DesktopBridge._get_poe_session_cookie(
        {"name": "POESESSID", "value": "session-value"}
    ) == "session-value"
    assert DesktopBridge._get_poe_session_cookie(
        {"name": "OTHER", "value": "ignored"}
    ) is None


def test_search_keeps_saved_session_when_form_session_is_empty():
    bridge = DesktopBridge.__new__(DesktopBridge)
    bridge.session_id = "saved-session"
    bridge.known_item_types = {}

    bridge._search_state({})

    assert bridge.session_id == "saved-session"
