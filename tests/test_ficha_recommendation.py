from scraper.config.recommendation_specs import ficha_recommendation_complete
from scraper.utils.normalizer import normalize_product, normalize_specs
from scraper.utils.spec_inference import (
    fill_empty_specs_from_title,
    merge_specs_from_product_title,
)


def test_ficha_mouse_dpi_only_is_incomplete():
    assert not ficha_recommendation_complete("mouse", {"dpi": 16000})
    assert not ficha_recommendation_complete(
        "mouse",
        {"marca": "Logitech", "modelo": "G502", "dpi": 16000},
    )


def test_ficha_mouse_full_is_complete():
    specs = {
        "marca": "Logitech",
        "modelo": "G Pro X Superlight",
        "sensor": "Hero",
        "dpi": 25600,
        "peso": 63,
        "conectividade": "Sem fio",
        "polling_rate": 1000,
    }
    assert ficha_recommendation_complete("mouse", specs)
    assert ficha_recommendation_complete("Mouse", specs)


def test_ficha_unknown_category_without_list_is_complete():
    assert ficha_recommendation_complete("acessorio_avulso", {"x": 1})


def test_infer_mouse_peso_com_unidade():
    out = merge_specs_from_product_title(
        "mouse", "Mouse Gamer Superlight 63g Wireless", {}
    )
    assert out["peso"] == "63 g"


def test_infer_mouse_nao_confunde_2_4g():
    out = merge_specs_from_product_title(
        "mouse", "Mouse Gamer Wireless 2.4G USB", {}
    )
    assert "peso" not in out


def test_infer_mouse_polling_hz_e_8k():
    hz = merge_specs_from_product_title(
        "mouse", "Mouse Gamer 1000Hz RGB", {}
    )
    assert hz["polling_rate"] == 1000
    k8 = merge_specs_from_product_title(
        "mouse", "Mouse Gamer 8K polling wireless", {}
    )
    assert k8["polling_rate"] == 8000


def test_infer_mouse_hero_25k_nao_e_polling():
    out = merge_specs_from_product_title(
        "mouse", "Mouse Logitech G PRO X Superlight 2 Hero 25K", {}
    )
    assert "polling_rate" not in out


def test_infer_headset_mah_e_fonte_ssd():
    hs = merge_specs_from_product_title(
        "fone_de_ouvido", "Headset Gamer 1200mAh Bluetooth", {}
    )
    assert hs["bateria"] == "1200 mAh"
    fonte = merge_specs_from_product_title(
        "fonte", "Fonte Corsair RM750x 750W 80 Plus Gold SFX", {}
    )
    assert fonte["formato"] == "SFX"
    assert "80 Plus Gold" in str(fonte["certificacao"])
    ssd = merge_specs_from_product_title(
        "ssd", 'SSD Kingston 1TB NVMe M.2', {}
    )
    assert ssd["formato"] == "M.2"
    sata = merge_specs_from_product_title(
        "ssd", 'SSD Crucial 480GB 2,5"', {}
    )
    assert sata["formato"] == '2,5"'


def test_infer_ssd_leitura_com_unidade():
    labeled = merge_specs_from_product_title(
        "ssd",
        "SSD Kingston A400 480GB Leitura 500MB/s Gravacao 450MB/s",
        {},
    )
    assert labeled["velocidade_leitura"] == "500 MB/s"
    single = merge_specs_from_product_title(
        "ssd_m2", "SSD NVMe 1TB 7000MB/s M.2", {}
    )
    assert single["velocidade_leitura"] == "7000 MB/s"
    gen5 = merge_specs_from_product_title(
        "ssd", "SSD 2TB leitura 7,4 GB/s", {}
    )
    assert gen5["velocidade_leitura"] == "7.4 GB/s"
    ambiguous = merge_specs_from_product_title(
        "ssd", "SSD 1TB 7000MB/s 6000MB/s", {}
    )
    assert "velocidade_leitura" not in ambiguous


def test_infer_numero_sem_unidade_nao_grava():
    out = merge_specs_from_product_title("mouse", "Mouse Gamer Modelo 63", {})
    assert "peso" not in out
    assert "polling_rate" not in out


def test_fill_empty_nunca_sobrescreve():
    specs, added = fill_empty_specs_from_title(
        "mouse",
        "Mouse 80g 8000Hz",
        {"peso": 55, "dpi": 16000},
    )
    assert specs["peso"] == 55
    assert "peso" not in added
    assert added.get("polling_rate") == 8000


def test_aliases_peso_polling_bateria_leitura():
    mapped = normalize_specs(
        {
            "Peso do mouse": "63 g",
            "Taxa de relatório": "1000 Hz",
            "Autonomia": "30 h",
            "Sequential Read": "7000 MB/s",
            "Peso (bruto com embalagem)": "320 g",
        }
    )
    assert mapped["peso"] == "63 g"
    assert mapped["polling_rate"] == 1000
    assert mapped["bateria"] == "30 h"
    assert mapped["velocidade_leitura"] == "7000 MB/s"
    assert "320" not in str(mapped.get("peso", ""))


def test_normalize_product_mapeia_peso_do_mouse():
    product = normalize_product(
        {
            "loja": "kabum",
            "categoria": "mouse",
            "nome": "Mouse Gamer Exemplo",
            "link": "https://example.com/p",
            "preco": 99,
            "imagem_url": "https://example.com/i.jpg",
            "especificacoes": {"Peso do mouse": "80 g", "DPI": "16000"},
        }
    )
    specs = product["especificacoes_padronizadas"]
    assert specs["peso"] == 80
    assert specs["dpi"] == 16000


def test_mouse_taxa_de_atualizacao_vira_polling():
    product = normalize_product(
        {
            "loja": "kabum",
            "categoria": "mouse",
            "nome": "Mouse Gamer Sem Fio Attack Shark",
            "link": "https://example.com/mouse",
            "preco": 120,
            "especificacoes": {"Taxa de atualização": "1000Hz"},
        }
    )
    assert product["especificacoes_padronizadas"]["polling_rate"] == 1000


def test_monitor_taxa_de_atualizacao_nao_vira_polling():
    product = normalize_product(
        {
            "loja": "kabum",
            "categoria": "monitores",
            "nome": "Monitor Gamer 27",
            "link": "https://example.com/monitor",
            "preco": 900,
            "especificacoes": {"Taxa de atualização": "144 Hz"},
        }
    )
    specs = product["especificacoes_padronizadas"]
    assert specs["taxa_atualizacao"] == "144 Hz"
    assert "polling_rate" not in specs


def test_pooling_rate_com_faixa_usa_o_maior_hz():
    product = normalize_product(
        {
            "loja": "terabyte",
            "categoria": "mouse",
            "nome": "Mouse Gamer PCYes Basaran",
            "link": "https://example.com/basaran",
            "preco": 80,
            "especificacoes": {"Pooling Rate": "125-1000Hz"},
        }
    )
    assert product["especificacoes_padronizadas"]["polling_rate"] == 1000


def test_interface_usb_vira_conectividade():
    product = normalize_product(
        {
            "loja": "kabum",
            "categoria": "teclado",
            "nome": "Teclado Mecânico Gamer",
            "link": "https://example.com/teclado",
            "preco": 200,
            "especificacoes": {"Interface": "USB"},
        }
    )
    assert product["especificacoes_padronizadas"]["conectividade"] == "USB"


def test_layout_de_teclas_vira_formato():
    full = normalize_product(
        {
            "loja": "kabum",
            "categoria": "teclado",
            "nome": "Teclado Styger",
            "link": "https://example.com/styger",
            "preco": 90,
            "especificacoes": {"Formato": "full (117 teclas)"},
        }
    )
    tkl = normalize_product(
        {
            "loja": "kabum",
            "categoria": "teclado",
            "nome": "Teclado Kumara Pro",
            "link": "https://example.com/kumara",
            "preco": 250,
            "especificacoes": {"Formato": "TKL"},
        }
    )
    teclas = normalize_product(
        {
            "loja": "terabyte",
            "categoria": "teclado",
            "nome": "Teclado Havit KB904L",
            "link": "https://example.com/havit",
            "preco": 300,
            "especificacoes": {"Layout": "85 teclas"},
        }
    )
    assert full["especificacoes_padronizadas"]["formato"] == "Full-size"
    assert tkl["especificacoes_padronizadas"]["formato"] == "TKL"
    assert teclas["especificacoes_padronizadas"]["formato"] == "85 teclas"


def test_teclas_de_atalho_e_ansi_nao_viram_formato():
    atalho = normalize_product(
        {
            "loja": "kabum",
            "categoria": "teclado",
            "nome": "Teclado Knup",
            "link": "https://example.com/knup",
            "preco": 70,
            "especificacoes": {"Recurso": "12 teclas de atalho multimedia"},
        }
    )
    ansi = normalize_product(
        {
            "loja": "terabyte",
            "categoria": "teclado",
            "nome": "Teclado Akko 5075B",
            "link": "https://example.com/akko",
            "preco": 400,
            "especificacoes": {"Layout": "ANSI"},
        }
    )
    assert "formato" not in atalho["especificacoes_padronizadas"]
    assert "formato" not in ansi["especificacoes_padronizadas"]


def test_inferencia_sem_falsos_positivos():
    from scraper.utils.spec_inference import (
        _infer_peso_com_unidade,
        _infer_velocidade_leitura_ssd,
    )

    assert _infer_velocidade_leitura_ssd("ssd kingston a400 480gb sata iii") is None
    assert _infer_velocidade_leitura_ssd("ssd nv2 1tb leitura 3500mb/s") == "3500 MB/s"
    assert _infer_velocidade_leitura_ssd("ssd 2tb 7000 mbps") == "7000 MB/s"
    assert _infer_peso_com_unidade("mouse aceleracao 50g 26000 dpi") is None
    assert _infer_peso_com_unidade("mouse aceleração 50g 58g") == "58 g"
    assert _infer_peso_com_unidade("mouse viper v3 pro 54g") == "54 g"


def test_only_complete_filtra_envio_ao_banco(monkeypatch):
    from scraper.config.recommendation_specs import RECOMMENDATION_SPEC_ORDER
    from scraper.main import _only_complete_for_db

    completo = {
        "categoria": "mouse",
        "especificacoes_padronizadas": {k: "x" for k in RECOMMENDATION_SPEC_ORDER["mouse"]},
    }
    incompleto = {"categoria": "mouse", "especificacoes_padronizadas": {"dpi": 16000}}

    monkeypatch.delenv("SCRAPER_ONLY_COMPLETE", raising=False)
    assert _only_complete_for_db([completo, incompleto]) == [completo, incompleto]
    monkeypatch.setenv("SCRAPER_ONLY_COMPLETE", "1")
    assert _only_complete_for_db([completo, incompleto]) == [completo]


def test_fone_com_fio_nao_exige_bateria():
    base = {"marca": "Havit", "modelo": "H2002D", "peso": "300 g"}
    assert ficha_recommendation_complete("fone_de_ouvido", {**base, "conectividade": "P2 (3,5 mm)"})
    assert not ficha_recommendation_complete("fone_de_ouvido", {**base, "conectividade": "Bluetooth, Sem fio"})
    assert ficha_recommendation_complete(
        "fone_de_ouvido", {**base, "conectividade": "Bluetooth, Sem fio", "bateria": "30 h"}
    )


def test_marcas_novas_no_titulo():
    from scraper.utils.normalizer import _infer_marca_from_title

    assert _infer_marca_from_title("Headset Gamer HP H320, LED, Drivers 50mm - 8AA13AAUUF") == "HP"
    assert _infer_marca_from_title("SSD SanDisk Plus 1TB SATA") == "SanDisk"
    assert _infer_marca_from_title("Headset Gamer Fifine H9, USB - H9") == "Fifine"


def test_kabum_descricao_com_marcadores():
    from scraper.extractors.specs_parser import _parse_text_colon_specs

    class Fake:
        def inner_text(self):
            return "• Marca: ATTACK SHARK\n\n- Modelo: L90\n\n• Peso do equipamento: 215g"

    specs = _parse_text_colon_specs(None, root=Fake())
    assert specs == {"Marca": "ATTACK SHARK", "Modelo": "L90", "Peso do equipamento": "215g"}


def test_deducoes_pelo_titulo_da_sonda():
    t = merge_specs_from_product_title
    assert t("gabinete", "Gabinete Gamer Husky Dome 100, Mid Tower, ATX, Lateral em Vidro", {})["formato"] == "Mid Tower"
    assert t("gabinete", "Gabinete Mini ITX Cooler Master NR200", {})["formato"] == "Mini ITX"
    assert t("microfone", "Microfone Dinâmico Gamer Fifine Ampligame, RGB, USB-C", {})["conectividade"] == "USB-C"
    assert t("controle", "Controle Gamer TGT AC130 Com Fio PC/PS3", {})["conectividade"] == "Com fio"
    assert t("teclado", "TECLADO MAGNETICO REDRAGON LANDSHAKER, 75%", {})["switch"] == "Magnético"
    assert t("teclado", "Teclado Mecânico Gamer Redragon Kumara", {})["switch"] == "Mecânico"


def test_check_listing_detecta_redirecionamento():
    from scraper.browser.navigator import check_listing

    class Page:
        def __init__(self, url):
            self.url = url

        def title(self):
            return "Loja"

        def content(self):
            return "<html>ok</html>"

        def query_selector(self, _sel):
            return None

        def inner_text(self, _sel):
            return "ok"

    url = "https://www.terabyteshop.com.br/hardware/ssd"
    assert check_listing(Page("https://www.terabyteshop.com.br/"), url) == (True, "url_desatualizada")
    assert check_listing(Page(url + "/"), url) == (False, "")
    assert check_listing(
        Page("https://www.pichau.com.br/perifericos?product_category=6476&page=2"),
        "https://www.pichau.com.br/perifericos?product_category=6476",
    ) == (False, "")


def test_velocidade_ssd_formato_terabyte():
    from scraper.utils.spec_inference import _infer_velocidade_leitura_ssd as v

    assert v("ssd kingston a400, 480gb, sata iii, leitura 500mbs gravação 450mbs") == "500 MB/s"
    assert v("ssd kingston a400 480gb sata iii") is None


def test_segunda_passada_pela_descricao():
    from scraper.utils.spec_inference import fill_specs_from_description as f

    # Kabum fonte: "Versão ATX" na ficha
    assert f("fonte", {"Versão ATX": "Intel ATX 3.1"}, "", {})["formato"] == "ATX"
    # Terabyte cooler: socket só na descrição
    desc = "controle PWM e compatibilidade com o socket AMD AM5, é a escolha ideal"
    assert f("cooler", {"Compatibilidade": "AMD"}, desc, {})["socket"] == "AM5"
    # "exceto LGA2011" não vira socket
    assert "socket" not in f("cooler", {}, "Compatibilidade: Todas as CPUs (exceto LGA2011)", {})
    assert f("cooler", {}, "Intel LGA 1851 e AMD AM5. Também AM4 e AM5.", {})["socket"] == "LGA1851, AM5, AM4"
    # Pichau controle: JSON-LD com "Cabo USB"
    assert f("controle", {}, "Controle TGT AC130 V2, Layout Xbox, Cabo USB, 2 m", {})["conectividade"] == "USB"
    # Peso bruto com embalagem não conta
    assert "peso" not in f("fone_de_ouvido", {"Peso (bruto com embalagem)": "376 gramas"}, "", {})
    assert f("fone_de_ouvido", {}, "Peso do headset: 280 g", {})["peso"] == "280 g"
    # Nunca sobrescreve valor existente
    assert f("fonte", {}, "Formato SFX", {"formato": "ATX"})["formato"] == "ATX"


def test_descricao_nao_vaza_para_o_payload():
    p = normalize_product(
        {
            "nome": "Air Cooler X, 120mm - A40",
            "categoria": "cooler",
            "loja": "kabum",
            "link": "https://www.kabum.com.br/produto/1/x",
            "preco": 100,
            "especificacoes": {"Marca": "MACH1", "Modelo": "A40"},
            "descricao": "compatível com os sockets Intel LGA 1851 e AMD AM5",
        }
    )
    assert "descricao" not in p
    assert p["especificacoes_padronizadas"]["socket"]


def test_placeholder_da_loja_nao_conta_como_dado():
    p = normalize_product(
        {
            "nome": "Fonte MSI MAG A1200PLS PCIE5, 1200W, 80 Plus Platinum, ATX",
            "categoria": "fonte",
            "loja": "kabum",
            "link": "https://www.kabum.com.br/produto/1/x",
            "preco": 100,
            "especificacoes": {"Marca": "Não especificado", "Modelo": "Não especificado", "Potência": "1200W"},
        }
    )
    s = p["especificacoes_padronizadas"]
    assert s.get("marca") == "MSI"  # cai para a dedução pelo título
    assert s.get("modelo") != "Não especificado"


def test_fone_sem_peso_e_controle_sem_conectividade():
    fone = {"marca": "SuperFrame", "modelo": "Odin", "conectividade": "USB"}
    assert ficha_recommendation_complete("fone_de_ouvido", fone)
    assert not ficha_recommendation_complete("fone_de_ouvido", {**fone, "conectividade": "Bluetooth"})  # sem fio: bateria segue obrigatória

    p = normalize_product(
        {
            "nome": "Controle Gamer TGT T90, PC/PS3/Android, Verde - TGT-T90-GR01",
            "categoria": "controle",
            "loja": "pichau",
            "link": "https://www.pichau.com.br/x",
            "preco": 100,
            "especificacoes": {"Marca": "TGT", "Modelo": "TGT-T90-GR01"},
        }
    )
    assert p["especificacoes_padronizadas"]["conectividade"] == "Sem informação"
    assert ficha_recommendation_complete("controle", p["especificacoes_padronizadas"])


def test_peso_rotulado_como_muito_leve():
    p = normalize_product(
        {
            "nome": "Mouse Gamer Fallen Falcão Wireless, Bluetooth, 26000 DPI, Pixart 3395IC, Preto, MO00241",
            "categoria": "mouse",
            "loja": "terabyte",
            "link": "https://www.terabyteshop.com.br/produto/42290/x",
            "preco": 100,
            "especificacoes": {"Marca": "Fallen", "Muito leve": "55g", "Polling Rate": "1000Hz"},
        }
    )
    assert p["especificacoes_padronizadas"]["peso"] == 55

    from scraper.utils.spec_inference import fill_specs_from_description as f

    desc = "Com design ultraleve de aproximadamente 55g. Aceleração de 50G."
    assert f("mouse", {}, desc, {})["peso"] == "55 g"
    assert "peso" not in f("mouse", {}, "rastreamento de 650 IPS e aceleração de 50G", {})


def test_ficha_terabyte_nao_gruda_campos_no_modelo():
    from scraper.extractors.specs_parser import _parse_tecnicas_block_text

    txt = "Marca:\nPCYes\nModelo:\nPMOC12W\nPeso: 75g\nResolução: 1200DPI\nConteúdo da embalagem:\n1 Mouse\n1 Manual"
    specs = _parse_tecnicas_block_text(txt)
    assert specs["Modelo"] == "PMOC12W"
    assert specs["Peso"] == "75g"
    assert specs["Conteúdo da embalagem"] == "1 Mouse\n1 Manual"  # multilinha legítimo continua


def test_modelo_fica_so_com_a_primeira_linha():
    from scraper.utils.normalizer import normalize_specs

    assert normalize_specs({"Modelo": "PMOC12W\nEspecificações Técnicas\n3 botões"})["modelo"] == "PMOC12W"


def test_mouse_conectividade_pela_descricao():
    from scraper.utils.spec_inference import fill_specs_from_description as f

    desc = "Você escolhe o melhor jeito de jogar: via Bluetooth, wireless dongle 2.4GHz ou cabo USB-C."
    conn = f("mouse", {}, desc, {})["conectividade"]
    assert "Bluetooth" in conn and "Sem fio" in conn
