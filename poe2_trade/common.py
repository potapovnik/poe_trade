import re

def find_hideout_token(value):
    """Find hideout_token anywhere in a listing/fetch record."""
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z]", "", str(key).casefold())
            if normalized in ("hideouttoken", "tokenhideout", "tokenhidout") and isinstance(child, str) and child.strip():
                return child.strip()
        for child in value.values():
            found = find_hideout_token(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_hideout_token(child)
            if found:
                return found
    return ""

