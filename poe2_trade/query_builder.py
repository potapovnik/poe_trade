def _put_filter(query, group, key, value):
    if value is not None:
        query.setdefault("filters", {}).setdefault(group, {}).setdefault("filters", {})[key] = value

def build_query(state):
    # Trade2 exposes one status selector combining seller presence and buyout mode.
    # purchase_mode overrides the seller selector when a specific transaction type is chosen.
    mode = state.get("purchase_mode", "securable")
    status = state.get("status", "any")
    if mode == "securable":
        status = "securable"       # Instant Buyout only
    elif mode == "available":
        status = "available"       # Instant Buyout + In Person
    q = {"status": {"option": status}}
    item_name = (state.get("item_name") or "").strip()
    item_type = (state.get("item_type") or "").strip()
    category = (state.get("category") or "").strip()
    # If the text in the name field matches an official item base/type from
    # the loaded item dictionary, send it as query.type. Otherwise treat it as
    # a unique-item name and send query.name.
    known_types = state.get("known_item_types", {}) or {}
    normalized = item_name.casefold()
    matched_type = ""
    if isinstance(known_types, dict):
        matched_type = known_types.get(normalized, "")
    else:
        matched_type = next((x for x in known_types if str(x).casefold() == normalized), "")
    if item_type:
        q["type"] = item_type
    elif matched_type:
        q["type"] = matched_type
    elif item_name:
        q["name"] = item_name

    type_filters = {}
    if category and category.lower() not in ("any", ""):
        type_filters["category"] = {"option": category}
    if state.get("rarity"):
        type_filters["rarity"] = {"option": state["rarity"]}
    if type_filters:
        q.setdefault("filters", {})["type_filters"] = {"disabled": False, "filters": type_filters}

    misc = {}
    for key, low, high in (
        ("ilvl", "ilvl_min", "ilvl_max"),
        ("quality", "quality_min", "quality_max"),
        ("level", "level_min", "level_max"),
    ):
        part = {}
        if state.get(low) not in ("", None):
            part["min"] = int(state[low])
        if state.get(high) not in ("", None):
            part["max"] = int(state[high])
        if part:
            misc[key] = part
    if misc:
        _put_filter(q, "misc_filters", "misc_filters", None)
        q.setdefault("filters", {})["misc_filters"] = {"filters": misc}

    trade = {}
    price = {}
    if state.get("price_min"):
        price["min"] = float(state["price_min"])
    if state.get("price_max"):
        price["max"] = float(state["price_max"])
    if state.get("price_currency"):
        price["option"] = state["price_currency"]
    if price:
        trade["price"] = price
    if trade:
        q.setdefault("filters", {})["trade_filters"] = {"filters": trade}

    # The official trade API accepts separate AND / OR / NOT stat blocks.
    stats = []
    for group in ("and", "or", "not"):
        selected = []
        for row in state.get("stats", []):
            if row.get("group") != group or not row.get("id"):
                continue
            f = {"id": row["id"], "disabled": False}
            value = {}
            if row.get("min") not in ("", None):
                value["min"] = float(row["min"]) if "." in str(row["min"]) else int(row["min"])
            if row.get("max") not in ("", None):
                value["max"] = float(row["max"]) if "." in str(row["max"]) else int(row["max"])
            if value:
                f["value"] = value
            selected.append(f)
        if selected:
            stats.append({"type": group, "filters": selected})
    if stats:
        q["stats"] = stats

    return {"query": q, "sort": {"price": state.get("sort", "asc")}}
