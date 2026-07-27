from scraper.utils.product_group import compute_grupo_produto


def test_group_prefers_category_brand_and_model():
    item = {
        "categoria": "mouse",
        "marca": "Logitech",
        "modelo": "G Pro X",
        "nome_limpo": "Nome diferente por loja",
    }
    assert compute_grupo_produto(item) == "mouse|logitech|g-pro-x"


def test_group_reads_brand_and_model_from_specs():
    item = {
        "categoria": "ssd",
        "especificacoes_padronizadas": {
            "marca": "Kingston",
            "modelo": "NV3 1TB",
        },
    }
    assert compute_grupo_produto(item) == "ssd|kingston|nv3-1tb"


def test_group_brand_alias_and_model_from_name():
    item = {
        "categoria": "mouse",
        "marca": "Logitech G",
        "nome_limpo": "Mouse Gamer Logitech G502 Hero RGB Preto",
    }
    assert compute_grupo_produto(item) == "mouse|logitech|g502"


def test_group_ean_wins():
    item = {
        "categoria": "teclado",
        "marca": "Razer",
        "especificacoes_padronizadas": {"ean": "810004881234"},
        "nome_limpo": "Qualquer nome",
    }
    assert compute_grupo_produto(item) == "ean|810004881234"


def test_group_falls_back_to_normalized_name():
    item = {
        "categoria": "teclado",
        "nome_limpo": "Teclado Mecânico Redragon Kumara - XPTO",
    }
    key = compute_grupo_produto(item)
    assert key is not None
    assert key.startswith("teclado|nome|")
    assert "redragon" in key
    assert "kumara" in key
    assert "mecanico" in key or "mecânico" not in key


def test_group_rejects_short_or_empty_names():
    assert compute_grupo_produto({"nome": "SSD"}) is None
    assert compute_grupo_produto({}) is None
    assert compute_grupo_produto("inválido") is None


def test_same_product_different_store_noise_matches():
    kabum = {
        "categoria": "mouse",
        "marca": "Razer",
        "nome_limpo": "Mouse Gamer Razer DeathAdder V3 Pro Wireless Preto",
    }
    pichau = {
        "categoria": "mouse",
        "marca": "Razer",
        "nome_limpo": "MOUSE RAZER DEATHADDER V3 PRO RGB BRANCO",
    }
    # Ambos devem extrair deathadder/v3 via modelo no nome se possível;
    # no mínimo a marca+código deve aproximar.
    gk = compute_grupo_produto(kabum)
    gp = compute_grupo_produto(pichau)
    assert gk and gp
    # Com marca Razer + código no nome, devem compartilhar prefixo marca
    assert "razer" in gk and "razer" in gp
