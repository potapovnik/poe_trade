# Official Russian Path of Exile Trade host.
BASE = "https://ru.pathofexile.com"
REALM = "poe2"
TIMEOUT = 30
BATCH_SIZE = 10

ACCEPT_LANGUAGE = "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"

SERVICE = "poe2_trade_client"
USERNAME = "POESESSID"


# --- Game automation (Windows 150% scaling; coordinates from the supplied 2048x1152 screenshot) ---
# Saved reference image of the in-game "Торговля" header.
LOAD_MARKER_PATH = "assets/trade_marker.png"
# Restrict matching to the area around the header; (left, top, width, height).
LOAD_MARKER_REGION = (180, 100, 1000, 150)
LOAD_MARKER_THRESHOLD = 0.55
LOAD_MARKER_TIMEOUT = 30
LOAD_MARKER_POLL = 1.0
LOAD_MARKER_CONFIRM = 0.3

# 12x12 stash grid: first cell upper-left corner and cell pitch, based on the supplied screenshot.
# If the game resolution/UI layout changes, these four values must be recalibrated.
STASH_GRID_X = 265
STASH_GRID_Y = 190
STASH_GRID_STEP_X = 45.5
STASH_GRID_STEP_Y = 45.5
STASH_GRID_ROWS = 12
STASH_GRID_COLUMNS = 12

SCAN_MOVE_DURATION = 0.25
SCAN_HOVER_DELAY = 0.08
SCAN_AFTER_CLICK_DELAY = 0.30
CLICK_LIMIT = 60
