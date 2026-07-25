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


def test_group_falls_back_to_normalized_name():
    item = {
        "categoria": "teclado",
        "nome_limpo": "Teclado Mecânico Redragon Kumara - XPTO",
    }
    assert compute_grupo_produto(item) == (
        "teclado|nome|teclado-mecanico-redragon-kumara"
    )


def test_group_rejects_short_or_empty_names():
    assert compute_grupo_produto({"nome": "SSD"}) is None
    assert compute_grupo_produto({}) is None
    assert compute_grupo_produto("inválido") is None

