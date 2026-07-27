from scraper.extractors.product_details import _parse_pichau_price_box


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
