from scraper.utils.listing_hash import compute_listing_hash, listing_hash_from_card


def test_hash_is_stable_for_case_whitespace_and_numeric_types():
    first = compute_listing_hash("  Mouse Gamer  ", "199.90", 249.9, True)
    second = compute_listing_hash("mouse gamer", 199.9, "249.90", True)
    assert first == second


def test_hash_changes_when_price_or_availability_changes():
    base = compute_listing_hash("Mouse Gamer", 199.9, 249.9, True)
    assert base != compute_listing_hash("Mouse Gamer", 189.9, 249.9, True)
    assert base != compute_listing_hash("Mouse Gamer", 199.9, 249.9, False)


def test_hash_changes_when_image_changes():
    base = compute_listing_hash(
        "Mouse Gamer", 199.9, 249.9, True, "https://cdn.example/a.jpg?x=1"
    )
    other = compute_listing_hash(
        "Mouse Gamer", 199.9, 249.9, True, "https://cdn.example/b.jpg"
    )
    same = compute_listing_hash(
        "Mouse Gamer", 199.9, 249.9, True, "https://other.cdn/a.jpg?y=2"
    )
    assert base != other
    assert base == same  # path /a.jpg estável


def test_hash_from_card_uses_listing_fields():
    card = {
        "nome": "Mouse Gamer",
        "preco": 199.9,
        "preco_sem_desconto": 249.9,
        "imagem_url": "https://cdn.example/a.jpg",
    }
    assert listing_hash_from_card(card, disponivel=False) == compute_listing_hash(
        "Mouse Gamer", 199.9, 249.9, False, "https://cdn.example/a.jpg"
    )


def test_legacy_hash_match_avoids_mass_changed():
    from scraper.utils.listing_hash import compute_listing_hash_v1, listing_hash_match

    card = {
        "nome": "Mouse Gamer",
        "preco": 199.9,
        "preco_sem_desconto": 249.9,
        "imagem_url": "https://cdn.example/a.jpg",
    }
    legacy = compute_listing_hash_v1("Mouse Gamer", 199.9, 249.9, True)
    matches, needs_upgrade = listing_hash_match(legacy, card, disponivel=True)
    assert matches is True
    assert needs_upgrade is True
    current = listing_hash_from_card(card, disponivel=True)
    matches2, up2 = listing_hash_match(current, card, disponivel=True)
    assert matches2 is True and up2 is False
