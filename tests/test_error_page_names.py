from scraper.utils.helpers import is_error_page_name
from scraper.utils.normalizer import _name_from_product_link, normalize_product


def test_is_error_page_name_503():
    assert is_error_page_name("503 Service Temporarily Unavailable")
    assert is_error_page_name("502 Bad Gateway")
    assert not is_error_page_name("Mouse Gamer Logitech G502 Hero")


def test_normalize_product_replaces_503_with_slug():
    item = {
        "loja": "pichau",
        "link": "https://www.pichau.com.br/mouse-gamer-attack-shark-x11-wireless-preto",
        "nome": "503 Service Temporarily Unavailable",
        "categoria": "mouse",
        "preco": 769.99,
        "disponivel": True,
    }
    out = normalize_product(item)
    assert out["nome_limpo"]
    assert "503" not in out["nome_limpo"]
    assert "attack" in out["nome_limpo"].lower() or "shark" in out["nome_limpo"].lower()


def test_name_from_product_link_pichau():
    nome = _name_from_product_link(
        "https://www.pichau.com.br/mouse-gamer-logitech-g-pro-x-superlight-2"
    )
    assert nome
    assert "logitech" in nome.lower()
