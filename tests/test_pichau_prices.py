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


def test_extract_html_text_kabum_parcela_sem_de():
    """PDP Kabum: '8x R$ 26,37' não tem a palavra 'de'. Não pode virar o preço."""
    text = "R$ 288,88\n-10%\nà vista no PIX\n8x R$ 26,37 s/ juros ou em até 36x no NuPay"
    preco, _ = _extract_prices_from_html_text(text)
    assert preco == 288.88
    assert preco != 26.37


def test_extract_listing_text_kabum_parcela_sem_de():
    text = "R$ 288,88\nR$\n189,90\n8x R$ 26,37 s/ juros"
    preco, antigo = _extract_prices_from_text(text)
    assert preco == 189.90
    assert antigo == 288.88


def test_price_from_number_flow_data():
    from scraper.extractors.product_details import _price_from_number_flow_data

    raw = (
        '{"pre":[{"type":"currency","value":"R$"}],'
        '"integer":[{"type":"integer","value":1},{"type":"integer","value":8},{"type":"integer","value":9}],'
        '"fraction":[{"type":"fraction","value":9},{"type":"fraction","value":0}],'
        '"valueAsString":"R$ 189,90","value":189.9}'
    )
    assert _price_from_number_flow_data(raw) == 189.9
    assert _price_from_number_flow_data("") is None
    assert _price_from_number_flow_data("nao-json") is None


def test_parcela_qualquer_nx_nao_vira_preco():
    """2x, 8x, 10x, 12x, 21x e 36x passam pela mesma regra."""
    amostras = [
        "2x de R$ 50,00",
        "8x R$ 26,37",
        "10x de R$ 10,00",
        "12x de R$ 79,41",
        "21x R$ 15,00",
        "36x de R$ 8,33",
        "12× de R$ 68,63",
        "4 vezes de R$ 47,50",
    ]
    for frase in amostras:
        preco, _ = _extract_prices_from_text(f"R$ 189,90 à vista\n{frase}")
        assert preco == 189.90, frase


def test_parse_pichau_ignores_installment_without_de():
    text = "R$ 189,90 à vista no PIX\n8x R$ 26,37 s/ juros"
    vista, _ = _parse_pichau_price_box(text)
    assert vista == 189.90

    only_parcel = "8x R$ 26,37 s/ juros"
    vista, total = _parse_pichau_price_box(only_parcel)
    assert vista is None
    assert total is None


def test_looks_like_installment_pair():
    assert _looks_like_installment_pair(79.41, 952.93)
    assert not _looks_like_installment_pair(809.99, 952.93)
