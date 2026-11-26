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

    req_filters = {}
    for key, low, high in (
        ("lvl", "req_lvl_min", "req_lvl_max"),
        ("str", "req_str_min", "req_str_max"),
        ("dex", "req_dex_min", "req_dex_max"),
        ("int", "req_int_min", "req_int_max"),
    ):
        part = {}
        if state.get(low) not in ("", None): part["min"] = int(float(state[low]))
        if state.get(high) not in ("", None): part["max"] = int(float(state[high]))
        if part: req_filters[key] = part
    if req_filters:
        q.setdefault("filters", {})["req_filters"] = {"filters": req_filters}

    # Official high-level/map filters (validated against the user's HAR).
    map_filters = {}
    for key, low, high in (
        ("map_tier", "map_tier_min", "map_tier_max"),
        ("map_packsize", "map_packsize_min", "map_packsize_max"),
        ("map_magic_monsters", "map_magic_monsters_min", "map_magic_monsters_max"),
        ("map_iir", "map_iir_min", "map_iir_max"),
        ("map_rare_monsters", "map_rare_monsters_min", "map_rare_monsters_max"),
        ("map_revives", "map_revives_min", "map_revives_max"),
        ("map_bonus", "map_bonus_min", "map_bonus_max"),
        ("map_gold", "map_gold_min", "map_gold_max"),
        ("map_experience", "map_experience_min", "map_experience_max"),
    ): 
        part = {}
        if state.get(low) not in ("", None): part["min"] = int(float(state[low]))
        if state.get(high) not in ("", None): part["max"] = int(float(state[high]))
        if part: map_filters[key] = part
    ultimatum_hint = state.get("ultimatum_hint", "")
    if ultimatum_hint: map_filters["ultimatum_hint"] = {"option": ultimatum_hint}
    # The official Trade2 request in the user HAR sends map_filters even when
    # the query is a named item and no map category/type is selected. Do not
    # gate these filters behind category/name heuristics: send them whenever set.
    if map_filters:
        q.setdefault("filters", {})["map_filters"] = {"filters": map_filters}

    misc_advanced = {}
    for key, low, high in (
        ("gem_level", "gem_level_min", "gem_level_max"),
        ("gem_sockets", "gem_sockets_min", "gem_sockets_max"),
        ("area_level", "area_level_min", "area_level_max"),
        ("stack_size", "stack_size_min", "stack_size_max"),
        ("sanctum_gold", "sanctum_gold_min", "sanctum_gold_max"),
        ("unidentified_tier", "unidentified_tier_min", "unidentified_tier_max"),
    ): 
        part = {}
        if state.get(low) not in ("", None): part["min"] = int(float(state[low]))
        if state.get(high) not in ("", None): part["max"] = int(float(state[high]))
        if part: misc_advanced[key] = part
    for key in ("identified", "fractured_item", "corrupted", "sanctified", "twice_corrupted",
                "mutated", "veiled", "desecrated", "crafted", "foreseeing", "mirrored"):
        value = state.get(key, "")
        if value in ("true", "false"): misc_advanced[key] = {"option": value}
    if misc_advanced:
        q.setdefault("filters", {}).setdefault("misc_filters", {}).setdefault("filters", {}).update(misc_advanced)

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
