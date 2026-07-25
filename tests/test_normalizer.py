import pytest

from scraper.utils.normalizer import (
    clean_product_name,
    normalize_price_fields,
    normalize_product,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "Mouse Gamer Logitech G PRO X Superlight, 25600 DPI - R$ 599,90 à vista",
            "Mouse Gamer Logitech G PRO X Superlight, 25600 DPI",
        ),
        (
            "Teclado Gamer R$ 299,90 em 10x de R$ 29,99",
            "Teclado Gamer",
        ),
    ],
)
def test_clean_product_name_removes_prices_and_installments(raw, expected):
    assert clean_product_name(raw) == expected


def test_normalize_price_fields_preserves_valid_discount():
    assert normalize_price_fields(
        "De R$ 499,90 por R$ 299,90", 299.9, 499.9
    ) == (299.9, 499.9)


def test_normalize_product_preserves_unavailable_and_infers_brand():
    product = normalize_product(
        {
            "id": "1",
            "loja": "kabum",
            "categoria": "mouse",
            "nome": "Mouse Gamer Logitech G203 Lightsync RGB",
            "link": "https://example.com/produto",
            "preco": 100,
            "imagem_url": "https://example.com/imagem.jpg",
            "disponivel": False,
        }
    )

    assert product["disponivel"] is False
    assert product["marca"] == "Logitech"
    assert product["categoria_display"] == "Mouse"
    assert product["tem_desconto"] is False

