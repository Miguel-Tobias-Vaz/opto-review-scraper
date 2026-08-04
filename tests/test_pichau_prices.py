from scraper.extractors.product_details import (
    _extract_prices_from_html_text,
    _looks_like_installment_pair,
    _parse_pichau_price_box,
)
from scraper.extractors.product_list import _extract_prices_from_text


def test_parse_pichau_price_box_prefers_pix_over_installment():
    text = (
        "a vista R$ 699,99 no PIX com 15% desconto "
        "R$ 823,52 em ate 12x de R$ 68,63 sem juros no cartao"
    )
    vista, total = _parse_pichau_price_box(text)
    assert vista == 699.99
    assert total == 823.52


def test_parse_pichau_price_box_ignores_installment_table():
    text = """
    a vista R$ 699,99 no PIX
    R$ 823,52 em ate 12x de R$ 68,63
    1x de R$741,17 (com 10% de desconto)
    12x de R$68,63 (sem juros)
    """
    vista, total = _parse_pichau_price_box(text)
    assert vista == 699.99
    assert total == 823.52


def test_parse_pichau_price_box_with_accents():
    text = (
        "à vista R$ 699,99 no PIX com 15% desconto "
        "R$ 823,52 em até 12x de R$ 68,63 sem juros no cartão"
    )
    vista, total = _parse_pichau_price_box(text)
    assert vista == 699.99
    assert total == 823.52


def test_parse_pichau_keychron_layout_price_before_label():
    """Layout real: valor grande, depois 'à vista' / 'em até 12x de'."""
    text = """
    R$ 1.117,64
    R$ 809,99
    à vista
    no PIX com 15% de desconto
    R$ 952,93
    em até 12x de R$ 79,41 sem juros no cartão
    """
    vista, total = _parse_pichau_price_box(text)
    assert vista == 809.99
    assert total == 952.93


def test_parse_pichau_card_only_recover_pix_from_percent():
    text = "R$ 952,93 em até 12x de R$ 79,41 no PIX com 15% de desconto"
    vista, total = _parse_pichau_price_box(text)
    assert total == 952.93
    assert vista == 809.99


def test_extract_prices_from_text_never_returns_installment():
    text = "R$ 952,93 em até 12x de R$ 79,41"
    preco, _ = _extract_prices_from_text(text)
    assert preco == 952.93
    assert not _looks_like_installment_pair(preco, 952.93)


def test_extract_html_text_keychron_skips_parcel():
    text = """
    R$ 1.117,64
    R$ 809,99 à vista no PIX
    R$ 952,93 em até 12x de R$ 79,41
    """
    preco, _ = _extract_prices_from_html_text(text)
    assert preco == 809.99


def test_looks_like_installment_pair():
    assert _looks_like_installment_pair(79.41, 952.93)
    assert not _looks_like_installment_pair(809.99, 952.93)
