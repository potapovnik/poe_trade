from poe2_trade.dictionary import item_groups, stat_entries
from poe2_trade.query_builder import build_query


def test_russian_item_and_stat_labels_keep_api_ids():
    items = {"result": [{"label": "Бижутерия", "entries": [{"type": "Золотое кольцо"}]}]}
    stats = {"result": [{"label": "Псевдо", "entries": [
        {"id": "pseudo.pseudo_total_cold_resistance", "text": "Всего +#% к сопротивлению холоду", "type": "pseudo"}
    ]}]}

    groups = item_groups(items)
    catalog = stat_entries(stats)
    assert groups[0][1][0][0] == "Золотое кольцо"
    assert catalog[0][0] == "Всего +#% к сопротивлению холоду"

    query = build_query({
        "item_name": "Золотое кольцо",
        "known_item_types": {"золотое кольцо": "Золотое кольцо"},
        "stats": [{"id": catalog[0][1], "group": "and", "min": "12", "max": "15"}],
        "price_currency": "chaos",
        "price_max": "11",
    })
    assert query["query"]["type"] == "Золотое кольцо"
    assert query["query"]["stats"][0]["filters"][0]["id"] == "pseudo.pseudo_total_cold_resistance"


def test_waystone_filters_match_trade2_map_filter_schema_from_har():
    payload = build_query({
        "item_type": "Waystone (Tier 15)",
        "map_tier_min": "12",
        "map_magic_monsters_min": "13",
        "map_rare_monsters_min": "15",
        "map_bonus_min": "22",
        "map_experience_min": "21",
        "map_packsize_min": "23",
        "map_iir_min": "24",
        "map_revives_min": "25",
        "map_gold_min": "44",
        "ultimatum_hint": "Victorious",
    })
    filters = payload["query"]["filters"]["map_filters"]["filters"]
    assert filters == {
        "map_tier": {"min": 12},
        "map_magic_monsters": {"min": 13},
        "map_rare_monsters": {"min": 15},
        "map_bonus": {"min": 22},
        "map_experience": {"min": 21},
        "map_packsize": {"min": 23},
        "map_iir": {"min": 24},
        "map_revives": {"min": 25},
        "map_gold": {"min": 44},
        "ultimatum_hint": {"option": "Victorious"},
    }


def test_misc_advanced_filters_merge_with_item_level_filters():
    payload = build_query({
        "ilvl_min": "80",
        "gem_level_max": "20",
        "stack_size_min": "5",
        "corrupted": "true",
    })
    misc = payload["query"]["filters"]["misc_filters"]["filters"]
    assert misc["ilvl"] == {"min": 80}
    assert misc["gem_level"] == {"max": 20}
    assert misc["stack_size"] == {"min": 5}
    assert misc["corrupted"] == {"option": "true"}


def test_map_filters_are_sent_even_for_named_item_search_like_har():
    named_item = build_query({
        "item_name": "Forbidden Rites",
        "map_tier_min": "12",
        "map_magic_monsters_min": "14",
        "map_magic_monsters_max": "16",
        "map_rare_monsters_min": "13",
        "map_bonus_min": "22",
        "map_experience_min": "23",
        "map_packsize_min": "25",
        "map_iir_min": "24",
        "map_revives_min": "21",
        "map_gold_min": "32",
    })
    filters = named_item["query"]["filters"]
    assert filters["map_filters"]["filters"] == {
        "map_tier": {"min": 12},
        "map_magic_monsters": {"min": 14, "max": 16},
        "map_rare_monsters": {"min": 13},
        "map_bonus": {"min": 22},
        "map_experience": {"min": 23},
        "map_packsize": {"min": 25},
        "map_iir": {"min": 24},
        "map_revives": {"min": 21},
        "map_gold": {"min": 32},
    }

    ordinary = build_query({"item_type": "Gold Ring", "req_dex_min": "50", "map_tier_min": "10"})
    ordinary_filters = ordinary["query"]["filters"]
    assert ordinary_filters["req_filters"]["filters"]["dex"] == {"min": 50}
    assert ordinary_filters["map_filters"]["filters"]["map_tier"] == {"min": 10}
