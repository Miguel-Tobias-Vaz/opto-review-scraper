from scraper.utils.listing_hash import compute_listing_hash, listing_hash_from_card


def test_hash_is_stable_for_case_whitespace_and_numeric_types():
    first = compute_listing_hash("  Mouse Gamer  ", "199.90", 249.9, True)
    second = compute_listing_hash("mouse gamer", 199.9, "249.90", True)
    assert first == second


def test_hash_changes_when_price_or_availability_changes():
    base = compute_listing_hash("Mouse Gamer", 199.9, 249.9, True)
    assert base != compute_listing_hash("Mouse Gamer", 189.9, 249.9, True)
    assert base != compute_listing_hash("Mouse Gamer", 199.9, 249.9, False)


def test_hash_from_card_uses_listing_fields():
    card = {
        "nome": "Mouse Gamer",
        "preco": 199.9,
        "preco_sem_desconto": 249.9,
    }
    assert listing_hash_from_card(card, disponivel=False) == compute_listing_hash(
        "Mouse Gamer", 199.9, 249.9, False
    )

