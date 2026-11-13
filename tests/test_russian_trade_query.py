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
