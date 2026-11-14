Assets for the desktop client.

trade_marker.png is the reference crop used by the automation to detect the in-game
"Торговля" header after a zone transition. It is based on the user's supplied
2048x1152 screenshot (Windows display scaling 150%).

If your game UI layout or resolution changes, replace this image and update
LOAD_MARKER_REGION / STASH_GRID_* in poe2_trade/config.py.
