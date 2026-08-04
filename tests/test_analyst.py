from scraper.modes.analyst import _decision, _normalize_categoria
from scraper.utils.listing_hash import listing_hash_from_card


def test_analyst_decision_new_changed_unchanged():
    card = {
        "nome": "Mouse X",
        "preco": 99.9,
        "preco_sem_desconto": 120.0,
        "esgotado": False,
        "link": "https://www.kabum.com.br/produto/1",
    }
    h = listing_hash_from_card(card, disponivel=True)
    key = "https://www.kabum.com.br/produto/1"
    assert _decision(card["link"], card, {}) == "new"
    assert _decision(card["link"], card, {key: {"listing_hash": h}}) == "unchanged"
    assert _decision(card["link"], card, {key: {"listing_hash": "abc"}}) == "changed"


def test_normalize_categoria_display_and_key():
    assert _normalize_categoria("Mouse") == "mouse"
    assert _normalize_categoria("ssd") == "ssd"
    assert _normalize_categoria("Armazenamento") in {"ssd", "armazenamento"}
