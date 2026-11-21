import re
from typing import Optional
from urllib.parse import unquote, urlparse

from scraper.config.categories import CATEGORY_DISPLAY_NAMES
from scraper.config.recommendation_specs import recommendation_keys_for_category
from scraper.utils.helpers import is_error_page_name
from scraper.utils.product_group import compute_grupo_produto
from scraper.utils.spec_inference import (
    apply_title_precedence,
    fill_specs_from_description,
    merge_specs_from_product_title,
)
from scraper.utils.spec_value_normalize import canonicalize_recommendation_specs

BRANDS = [
    # Hardware (nomes longos primeiro — guess_brand ordena por tamanho)
    "western digital",
    "cooler master",
    "team group",
    "teamgroup",
    "attack shark",
    "aplus tech",
    "dr. office",
    "g skill",
    "g.skill",
    "kingston",
    "gigabyte",
    "samsung",
    "seagate",
    "crucial",
    "hyperx",
    "corsair",
    "asrock",
    "biostar",
    "pcware",
    "powercolor",
    "steelseries",
    "logitech",
    "redragon",
    "multilaser",
    "machenike",
    "fortrek",
    "rise mode",
    "t-dagger",
    "intel",
    "nvidia",
    "palit",
    "galax",
    "evga",
    "sapphire",
    "razer",
    "fantech",
    "xpg",
    "adata",
    "zotac",
    "xfx",
    "pny",
    "amd",
    "msi",
    "asus",
    "acer",
    "aoc",
    "wd",
    "husky",
    "havit",
    "mancer",
    "dazz",
    "exbom",
    "knup",
    "k-mex",
    "eksa",
    "pcyes",
    "ninja",
    "office",
    # Medidas nos produtos sem marca (nov/2026)
    "sandisk",
    "keepdata",
    "c3tech",
    "patriot",
    "lexar",
    "aula",
    "akko",
    "ajazz",
    "mchose",
    "wooting",
    "macrovip",
    "oex",
    "superframe",
    "evus",
    "trust",
    "hayom",
    "vinik",
    "hp",
    "fallen",
    "fifine",
    "gamdias",
    "clanm",
    "brx",
    "montech",
    "kalkan",
]

# Sufixos que não são modelo de produto (evita "Ddr4", "Matx", etc.)
_JUNK_MODEL_TOKENS = frozenset(
    {
        "ddr3",
        "ddr4",
        "ddr5",
        "matx",
        "m-atx",
        "micro atx",
        "atx",
        "itx",
        "mini itx",
        "e-atx",
        "eatx",
        "preto",
        "branco",
        "cinza",
        "prata",
        "vermelho",
        "azul",
        "verde",
        "amarelo",
        "rgb",
        "dimm",
        "sodimm",
    }
)

_BRAND_DISPLAY_OVERRIDES = {
    "hp": "HP",
    "oex": "OEX",
    "brx": "BRX",
    "c3tech": "C3Tech",
    "sandisk": "SanDisk",
    "keepdata": "KeepData",
    "amd": "AMD",
    "intel": "Intel",
    "msi": "MSI",
    "asus": "ASUS",
    "aoc": "AOC",
    "wd": "WD",
    "xpg": "XPG",
    "nvidia": "NVIDIA",
    "xfx": "XFX",
    "pny": "PNY",
    "pcware": "PCWare",
    "pcyes": "PCYes",
    "k-mex": "K-Mex",
    "g skill": "G.Skill",
    "g.skill": "G.Skill",
}

CATEGORY_TYPE_MAP = {
    "mouse": "periferico",
    "teclado": "periferico",
    "headset": "periferico",
    "fone_de_ouvido": "periferico",
    "microfone": "periferico",
    "controle": "periferico",
    "monitor": "periferico",
    "monitores": "periferico",
    "processador": "hardware",
    "processadores": "hardware",
    "placa_mae": "hardware",
    "placa_de_video": "hardware",
    "memoria_ram": "hardware",
    "memorias": "hardware",
    "ssd": "hardware",
    "ssd_m2": "hardware",
    "armazenamento": "hardware",
    "fonte": "hardware",
    "cooler": "hardware",
    "fans": "hardware",
    "gabinete": "hardware",
}

SPEC_ALIASES = {
    "marca": ["marca", "fabricante", "brand", "- marca"],
    "modelo": ["modelo", "model", "- modelo"],
    "ean": ["ean", "código ean", "codigo ean", "código de barras"],
    "part_number": ["part number", "part_number", "pn", "sku fabricante", "cód", "codigo", "código"],
    "dpi": ["dpi", "- dpi"],
    "polling_rate": [
        "polling rate",
        "polling",
        "taxa de polling",
        "- polling rate",
        "taxa de relatório",
        "taxa de relatorio",
        "taxa de report",
        "report rate",
        "polling frequency",
        "taxa de transmissão usb",
        "taxa de transmissao usb",
        "frequência de polling",
        "frequencia de polling",
    ],
    "peso": [
        "peso",
        "peso do produto",
        "- peso",
        "peso do mouse",
        "peso do headset",
        "peso do fone",
        "peso do equipamento",
        "peso do dispositivo",
        "muito leve",  # Terabyte rotula o peso assim em alguns mouses
        "ultraleve",
        "ultra leve",
        "super leve",
        "peso líquido",
        "peso liquido",
        "peso sem cabo",
        "peso (sem cabo)",
        "peso aproximado",
        "weight",
        "net weight",
    ],
    "cor": ["cor", "- cor"],
    "conectividade": ["conectividade", "conexao", "conexão", "- conectividade"],
    "iluminacao": ["iluminação", "iluminacao", "rgb", "- iluminação", "- iluminacao"],
    "botoes": ["botões programáveis", "botoes programaveis", "botões", "botoes", "- botões", "- botoes", "- botões programáveis"],
    "wireless": ["wireless", "sem fio", "bluetooth"],
    "sensor": ["sensor", "- sensor"],
    "switch": [
        "switch",
        "switches",
        "switches principais",
        "tipo de switch",
        "switch type",
        "tipo de tecla",
    ],
    "software": ["software", "- software"],
    "material": ["material", "materiais", "- materiais"],
    "comprimento_cabo": ["comprimento do cabo", "- comprimento do cabo"],
    "tipo_cabo": ["tipo de cabo", "- tipo de cabo"],
    "bateria": [
        "bateria",
        "capacidade da bateria",
        "autonomia",
        "duração da bateria",
        "duracao da bateria",
        "tempo de bateria",
        "battery life",
        "battery capacity",
    ],
    "formato": [
        "formato",
        "shape",
        "- shape",
        "form factor",
        "padrão atx",
        "padrao atx",
        "padrão sfx",
        "padrao sfx",
        "formato atx",
        "formato sfx",
        "layout",
        "tamanho do teclado",
    ],
    "design": ["design", "- design"],
    "dimensoes": ["dimensões", "dimensoes", "dimensões aproximadas do produto"],
    # Monitores (recomendação / comparador)
    "tamanho_tela": [
        "tamanho da tela",
        "polegadas",
        "diagonal",
        "tamanho em polegadas",
    ],
    "resolucao": ["resolução", "resolucao", "resolução nativa", "resolução máxima"],
    "taxa_atualizacao": [
        "taxa de atualização",
        "taxa de atualizacao",
        "refresh rate",
        "frequência de atualização",
    ],
    "tempo_resposta": ["tempo de resposta", "response time", "tempo de resposta gtg"],
    "painel": ["painel", "tipo de painel", "tecnologia do painel"],
    # CPU / compatibilidade
    "nucleos": ["núcleos", "nucleos", "cores físicos", "núcleos físicos"],
    "threads": ["threads", "threads lógicos"],
    "frequencia_ghz": [
        "frequência base",
        "clock base",
        "frequência máxima",
        "frequência turbo",
        "boost",
    ],
    "tdp": ["tdp", "consumo", "consumo energético"],
    "socket": ["socket", "soquete"],
    # GPU
    "vram_gb": ["memória de vídeo", "memoria de video", "vram", "memória dedicada"],
    # RAM / SSD
    "tipo_ddr": ["tipo de memória", "tipo ddr", "ddr4", "ddr5", "tecnologia da memória"],
    "capacidade": [
        "capacidade",
        "capacidade armazenamento",
        "capacidade da memória",
        "capacidade do ssd",
    ],
    "velocidade_mhz": [
        "velocidade da memória",
        "clock da memória",
        "frequência da memória",
        "ddr4-3200",
    ],
    "velocidade_leitura": [
        "leitura",
        "velocidade de leitura",
        "leitura sequencial",
        "leitura seq",
        "sequential read",
        "read speed",
        "seq read",
    ],
    "velocidade_gravacao": ["gravação", "gravacao", "velocidade de gravação", "gravação sequencial"],
    # Fonte
    "potencia_w": ["potência", "potencia", "potência nominal", "watts", "w"],
    "certificacao": [
        "certificação",
        "certificacao",
        "80 plus",
        "eficiência",
        "eficiencia",
        "certificação 80 plus",
        "certificacao 80 plus",
        "cybenetics",
        "80plus",
    ],
}


TRASH_KEYWORDS_IN_KEYS = [
    "loja",
    "cnpj",
    "email",
    "fale conosco",
    "vendido por",
    "segunda a sexta",
    "atendimento",
    "de segunda a sexta",
    "domingo",
    "sabado",
    "sábado",
    "frete grátis",
    "frete gratis",
    "horário",
    "horario",
    "dias ",
    "telefone",
    "whatsapp",
    "garantia estendida",
    "nota fiscal",
]

# Chaves canônicas (SPEC_ALIASES + nomes já normalizados) por categoria de listagem
_CATEGORY_SPEC_EXACT_KEYS = {
    "mouse": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "sensor",
            "dpi",
            "botoes",
            "peso",
            "cor",
            "conectividade",
            "polling_rate",
            "switch",
            "software",
            "material",
            "tipo_cabo",
            "comprimento_cabo",
            "bateria",
            "formato",
            "design",
            "dimensoes",
            "iluminacao",
            "wireless",
        }
    ),
    "teclado": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "cor",
            "peso",
            "conectividade",
            "switch",
            "software",
            "material",
            "formato",
            "design",
            "dimensoes",
            "iluminacao",
            "botoes",
            "comprimento_cabo",
            "bateria",
        }
    ),
    "fone_de_ouvido": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "cor",
            "peso",
            "conectividade",
            "material",
            "dimensoes",
            "bateria",
            "software",
        }
    ),
    "monitores": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "cor",
            "peso",
            "dimensoes",
            "conectividade",
            "material",
            "formato",
            "tamanho_tela",
            "resolucao",
            "taxa_atualizacao",
            "tempo_resposta",
            "painel",
        }
    ),
    "processadores": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "peso",
            "material",
            "dimensoes",
            "software",
            "socket",
            "nucleos",
            "threads",
            "frequencia_ghz",
            "tdp",
        }
    ),
    "placa_mae": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "peso",
            "formato",
            "dimensoes",
            "material",
            "conectividade",
            "socket",
        }
    ),
    "memorias": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "cor",
            "peso",
            "material",
            "dimensoes",
            "tipo_ddr",
            "capacidade",
            "velocidade_mhz",
        }
    ),
    "placa_de_video": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "cor",
            "peso",
            "conectividade",
            "dimensoes",
            "material",
            "software",
            "vram_gb",
        }
    ),
    "ssd": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "peso",
            "dimensoes",
            "material",
            "conectividade",
            "formato",
            "capacidade",
            "velocidade_leitura",
            "velocidade_gravacao",
        }
    ),
    "fonte": frozenset(
        {
            "marca",
            "modelo",
            "ean",
            "part_number",
            "peso",
            "dimensoes",
            "material",
            "conectividade",
            "formato",
            "bateria",
            "potencia_w",
            "certificacao",
        }
    ),
}

# Chaves não mapeadas em SPEC_ALIASES: permitir se a chave normalizada contém algum trecho
_CATEGORY_SPEC_SUBSTRINGS = {
    "mouse": (
        "resolu",
        "dpi",
        "sensor",
        "velocidade",
        "acelera",
        "polling",
        "botão",
        "botao",
        "conectiv",
        "ergonom",
        "tecno",
        "precis",
        "recurso",
        "ilumin",
        "rgb",
        "memória",
        "memoria",
        "switch",
        "dimens",
        "peso",
        "formato",
        "design",
        "bateria",
        "wireless",
        "lightspeed",
        "hero",
        "óptico",
        "optico",
    ),
    "teclado": (
        "layout",
        "switch",
        "mecânico",
        "mecanico",
        "abnt",
        "tecla",
        "anti-ghost",
        "rgb",
        "backlit",
        "usb",
        "bluetooth",
        "wireless",
        "dimens",
        "peso",
    ),
    "fone_de_ouvido": (
        "driver",
        "imped",
        "frequ",
        "microfone",
        "surround",
        "stereo",
        "usb",
        "bluetooth",
        "wireless",
        "sensibil",
        "cancel",
        "dimens",
        "peso",
    ),
    "monitores": (
        "pol",
        "resolu",
        "painel",
        "hz",
        "ms",
        "hdr",
        "vesa",
        "curv",
        "brilho",
        "contraste",
        "displayport",
        "hdmi",
        "sinc",
        "g-sync",
        "freesync",
        "tela",
        "polegada",
    ),
    "processadores": (
        "núcleo",
        "nucleo",
        "thread",
        "frequ",
        "socket",
        "cache",
        "tdp",
        "ghz",
        "nm",
        "intel",
        "amd",
        "arquitet",
    ),
    "placa_mae": (
        "socket",
        "chipset",
        "ddr",
        "m.2",
        "sata",
        "pci",
        "formato",
        "atx",
        "itx",
        "usb",
        "wifi",
        "audio",
    ),
    "memorias": (
        "ddr",
        "mhz",
        "gb",
        "laten",
        "voltag",
        "dimens",
        "memória",
        "memoria",
        "canal",
    ),
    "placa_de_video": (
        "gb",
        "gddr",
        "cuda",
        "clock",
        "boost",
        "mhz",
        "hdmi",
        "displayport",
        "consumo",
        "watts",
        "ray",
        "bus",
        "memória",
        "memoria",
    ),
    "ssd": (
        "gb",
        "tb",
        "leitura",
        "grava",
        "nvme",
        "sata",
        "m.2",
        "tbw",
        "mtbf",
        "sequen",
    ),
    "fonte": (
        "watt",
        "potên",
        "poten",
        "potencia",
        "certif",
        "80 plus",
        "plus",
        "modular",
        "pfc",
        "atx",
        "sata",
        "pci",
        "ventoinha",
        "fan",
        "amper",
        "voltag",
    ),
}

TRASH_KEYWORDS_IN_VALUES = [
    "segunda a sexta",
    "domingos e feriados",
    "são paulo",
    "curitiba",
    "vendas@",
    "rua ",
    "cep:",
    "cnpj",
    "terabyteshop",
    "kabum.com.br",
    "pichau.com.br",
]

COLOR_MAP = {
    "preto": "preto",
    "black": "preto",
    "branco": "branco",
    "white": "branco",
    "rosa": "rosa",
    "pink": "rosa",
    "azul": "azul",
    "blue": "azul",
    "vermelho": "vermelho",
    "red": "vermelho",
    "cinza": "cinza",
    "gray": "cinza",
    "grey": "cinza",
    "roxo": "roxo",
    "purple": "roxo",
    "verde": "verde",
    "green": "verde",
    "amarelo": "amarelo",
    "yellow": "amarelo",
    "prata": "prata",
    "silver": "prata",
}


def _normalize_spaces(text: str):
    return re.sub(r"\s+", " ", text).strip()


def _normalize_key(text: str):
    if not text:
        return None

    text = str(text).strip().lower()
    text = text.replace(":", "")
    text = text.replace("_", " ")
    text = text.replace("–", "-")
    text = _normalize_spaces(text)
    text = re.sub(r"^\-\s*", "", text).strip()

    return text


def _to_float_br(value):
    if value is None:
        return None

    value = str(value).replace("R$", "").replace("\xa0", " ").strip()
    value = value.replace(".", "").replace(",", ".")
    value = re.sub(r"[^\d.]", "", value)

    if not value:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _to_int_first_number(text):
    if text is None:
        return None

    s = str(text).lower().replace(".", "")
    m = re.search(r"(\d{1,6})", s)
    if not m:
        return None

    try:
        return int(m.group(1))
    except Exception:
        return None


def extract_money_values(text: str):
    if not text:
        return []

    matches = re.findall(r"R\$\s*[\d\.]+,\d{2}", text)
    values = []

    for m in matches:
        v = _to_float_br(m)
        if v is not None:
            values.append(v)

    return values


# Qualquer parcela, não um "8x" avulso: 2x, 10x, 12x, 21x, 36x...
# "Nx de R$ 10,00", "Nx R$ 10,00", "N× de R$ 10,00" ou "N vezes de R$ 10,00".
PARCELA_RE = re.compile(
    r"\d{1,2}\s*(?:x|×|vezes)\s*(?:de\s*)?R\$\s*[\d\.]+,\d{2}",
    re.IGNORECASE,
)


def _strip_parcelamento_do_texto(text: str) -> str:
    """
    Tira do texto o valor da parcela. Sem isso, o menor R$ do card vira o preço do produto.
    """
    if not text:
        return ""
    t = str(text).replace("\xa0", " ")
    return PARCELA_RE.sub(" ", t)


def _strip_unicode_junk_chars(text: str) -> str:
    """Remove zero-width, BOM e área de uso privado (ícones de card / fontes)."""
    if not text:
        return ""
    out = []
    for ch in text:
        o = ord(ch)
        if o in (0x200B, 0x200C, 0x200D, 0xFEFF):
            continue
        if 0xE000 <= o <= 0xF8FF:
            continue
        out.append(ch)
    return "".join(out)


def _strip_leading_commercial_prefixes(text: str) -> str:
    """Remove SELO/CUPOM, avaliação, patrocinado, frete grátis no início (Kabum e similares)."""
    t = text
    for _ in range(24):
        prev = t
        t = t.lstrip(" \t\n\r.,|–-•·")
        t = re.sub(r"(?i)^selo:\s*cupom\s+\S+\s+", "", t)
        t = re.sub(r"(?i)^selo:\s*", "", t)
        t = re.sub(r"(?i)^cupom\s+\S+\s+", "", t)
        t = re.sub(r"(?i)^avalia\w*\s+[\d.,]+\s+de\s+[\d.,]+\s*", "", t)
        t = re.sub(r"(?i)^produto\s+patrocinado\s*", "", t)
        t = re.sub(r"(?i)^frete\s+gratis\*?\s*", "", t)
        t = re.sub(r"(?i)^frete\s+grátis\*?\s*", "", t)
        if t == prev:
            break
    return t


def _strip_trailing_price_artifacts(text: str) -> str:
    """
    Corta antes do primeiro R$ deixa sufixos como ' de' / ' por' (Pichau: '... de R$ 541,16').
    """
    t = text.strip()
    for _ in range(4):
        t2 = re.sub(r"(?i)\s+\b(de|por|a partir)\s*$", "", t)
        t2 = t2.strip(" -,|–•·")
        if t2 == t:
            break
        t = t2
    return t


def _strip_pichau_listing_promo(text: str) -> str:
    """
    Remove prefixos de card Pichau: "45% OFF 52 UNID", "32% OFF EM ESTOQUE",
    "Frete Grátis: Sul e Sudeste", região sozinha e ":" residual.
    """
    if not text:
        return ""
    t = text
    for _ in range(32):
        prev = t
        t = t.lstrip(" \t\n\r•·")
        t = re.sub(r"^\s*:\s*", "", t)
        # "17% OFF 10 UNID " / "32% OFF EM ESTOQUE " (UNID opcional após % OFF)
        t = re.sub(
            r"(?i)^\d+\s*%\s*off\s+(?:em\s+estoque\s+|\d+\s+unid\.?\s*)",
            "",
            t,
        )
        t = re.sub(r"(?i)^(frete\s+grátis|frete\s+gratis)\s*:\s*", "", t)
        t = re.sub(
            r"(?i)^(sul\s+e\s+sudeste|norte\s+e\s+nordeste|centro[-\s]?oeste)\s+",
            "",
            t,
        )
        if t == prev:
            break
    return t


def _strip_inline_pichau_noise(text: str) -> str:
    """Trechos duplicados tipo ',Sul e Sudeste,17% OFF 10 UNID : Sul e Sudeste'."""
    if not text:
        return ""
    t = text
    t = re.sub(
        r"(?i)(?:[,;]\s*)?sul\s+e\s+sudeste\s*,\s*\d+\s*%\s*off\s+\d+\s+unid\.?\s*:\s*sul\s+e\s+sudeste\s*",
        " ",
        t,
    )
    t = re.sub(
        r"(?i)\s+:\s*sul\s+e\s+sudeste\s*,\s*\d+\s*%\s*off\s+\d+\s+unid\.?\s*:\s*sul\s+e\s+sudeste\s*",
        " ",
        t,
    )
    return t


def clean_product_name(name: str):
    if not name:
        return None

    cleaned = str(name)
    cleaned = _strip_unicode_junk_chars(cleaned)
    cleaned = _strip_inline_pichau_noise(cleaned)
    cleaned = _strip_pichau_listing_promo(cleaned)

    cleaned = re.sub(r"frete grátis\*?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"frete\s+gratis\*?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"restam\s+\d+\s+unid\.?", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"à vista no pix.*", "", cleaned, flags=re.IGNORECASE)
    cleaned = _strip_parcelamento_do_texto(cleaned)
    cleaned = re.sub(r"-\d+%.*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(carrinho\s+\d+\s+produto[s]?)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?i)\s*desconto:\s*[-]?\d+%\s*", " ", cleaned)
    cleaned = re.sub(r"(?i)\s*validade\s+de\s+oferta\s*:.*", "", cleaned)

    cleaned = _strip_leading_commercial_prefixes(cleaned)

    cleaned = re.split(r"R\$\s*[\d\.]+,\d{2}", cleaned)[0]
    cleaned = _normalize_spaces(cleaned.strip(" -,|"))
    cleaned = _strip_pichau_listing_promo(cleaned)
    cleaned = _strip_inline_pichau_noise(cleaned)
    cleaned = _strip_trailing_price_artifacts(cleaned)
    cleaned = _normalize_spaces(cleaned)

    return cleaned if cleaned else None


def guess_brand(name: str):
    if not name:
        return None

    n = str(name).lower()

    for brand in sorted(BRANDS, key=len, reverse=True):
        pattern = r"(?<![a-z0-9])" + re.escape(brand) + r"(?![a-z0-9])"
        if re.search(pattern, n):
            return brand

    return None


def _brand_display_name(brand_key: str) -> str:
    """Converte chave de BRANDS (minúscula) para exibição."""
    if not brand_key:
        return brand_key
    key = str(brand_key).strip().lower()
    if key in _BRAND_DISPLAY_OVERRIDES:
        return _BRAND_DISPLAY_OVERRIDES[key]
    return " ".join(w.capitalize() for w in key.split())


def extract_dpi(text: str):
    if not text:
        return None

    patterns = [
        r"(\d{3,5}(?:\.\d{3})?)\s*dpi",
        r"até\s*(\d{3,5}(?:\.\d{3})?)\s*dpi",
    ]

    for pattern in patterns:
        m = re.search(pattern, str(text), flags=re.IGNORECASE)
        if m:
            raw = m.group(1).replace(".", "")
            try:
                return int(raw)
            except Exception:
                pass

    return None


def extract_buttons(text: str):
    if not text:
        return None

    patterns = [
        r"(\d+)\s*botões",
        r"(\d+)\s*botoes",
        r"(\d+)\s*botões programáveis",
        r"(\d+)\s*botoes programaveis",
    ]

    for pattern in patterns:
        m = re.search(pattern, str(text), flags=re.IGNORECASE)
        if m:
            try:
                return int(m.group(1))
            except Exception:
                pass

    return None


def detect_wireless(text: str):
    if not text:
        return False

    t = str(text).lower()

    keywords = [
        "wireless",
        "sem fio",
        "bluetooth",
        "lightspeed",
        "tri-mode",
        "tri mode",
        "2.4ghz",
        "2.4 ghz",
    ]

    return any(k in t for k in keywords)


def detect_rgb(text: str):
    if not text:
        return False

    t = str(text).lower()

    keywords = [
        "rgb",
        "lightsync",
        "chroma",
        "led",
        "iluminação",
        "iluminacao",
        "rainbow",
    ]

    return any(k in t for k in keywords)


def extract_color(text: str):
    if not text:
        return None

    t = str(text).lower()

    for raw, normalized in COLOR_MAP.items():
        if raw in t:
            return normalized

    return None


def normalize_price_fields(raw_name: str, raw_preco, raw_preco_sem_desconto):
    """
    Preços no título da Kabum: PIX à vista + antigo + parcela. Sem remover parcela, min() vira o valor da parcela.
    """
    base = raw_name or ""
    limpo = _strip_parcelamento_do_texto(base)
    values = extract_money_values(limpo)
    text = limpo.lower()

    if "até" in text and "x de r$" in text and len(values) >= 2:
        values = values[:-1]

    values = [v for v in values if v is not None]

    if len(values) >= 2:
        return min(values), max(values)

    if len(values) == 1:
        return values[0], raw_preco_sem_desconto if raw_preco_sem_desconto else None

    return raw_preco, raw_preco_sem_desconto


def calculate_discount(preco, preco_sem_desconto):
    if preco is None or preco_sem_desconto is None:
        return None

    if preco_sem_desconto <= 0 or preco >= preco_sem_desconto:
        return None

    try:
        return round(((preco_sem_desconto - preco) / preco_sem_desconto) * 100, 2)
    except Exception:
        return None


def _is_trash_key(key: str):
    if not key:
        return True

    k = _normalize_key(key)

    if re.fullmatch(r"\d{1,4}", k):
        return True

    if k == "de":
        return True

    for bad in TRASH_KEYWORDS_IN_KEYS:
        if bad in k:
            return True

    return False


_PLACEHOLDER_VALUES = frozenset(
    {
        "não especificado", "nao especificado", "não especificada", "nao especificada",
        "não informado", "nao informado", "não informada", "nao informada",
        "não se aplica", "nao se aplica", "sem informação", "sem informacao",
        "indefinido", "n/a", "n/d", "na", "nd", "-", "--", "?",
    }
)


def _is_trash_value(value):
    if value is None:
        return True

    v = _normalize_spaces(str(value).lower())

    if not v:
        return True

    # Placeholder da loja não é dado (senão a ficha "fica 100%" com marca "Não especificado").
    if v.strip(" .") in _PLACEHOLDER_VALUES:
        return True

    if " por:" in v and "r$" in v:
        return True

    if "@" in v:
        return True

    if re.search(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}\-\d{2}\b", v):
        return True

    if re.search(r"\b\d{2}:\d{2}\b", v):
        return True

    for bad in TRASH_KEYWORDS_IN_VALUES:
        if bad in v:
            return True

    return False


def _map_alias(key: str):
    if not key:
        return None

    normalized = _normalize_key(key)
    if not normalized:
        return None

    # Peso de embalagem não é peso do produto (Kabum InfoPeso).
    if re.search(r"embalagem|bruto com|peso da caixa|peso do pacote", normalized):
        return normalized

    for std_key, aliases in SPEC_ALIASES.items():
        alias_set = [_normalize_key(a) for a in aliases]
        if normalized == _normalize_key(std_key) or normalized in alias_set:
            return std_key

    # Frase longa da loja contendo um alias (ex.: "peso do mouse sem cabo")
    candidates = []
    for std_key, aliases in SPEC_ALIASES.items():
        for alias in aliases:
            an = _normalize_key(alias)
            if an and len(an) >= 8 and an in normalized:
                candidates.append((len(an), std_key))
    if candidates:
        candidates.sort(reverse=True)
        return candidates[0][1]

    return normalized


def _normalize_spec_value(key: str, value):
    if value is None:
        return None

    if key in ("marca", "modelo"):
        # Marca/modelo são uma linha; o resto é texto vizinho que grudou no valor.
        value = next((ln for ln in str(value).splitlines() if ln.strip()), "")

    raw = _normalize_spaces(str(value))

    if not raw:
        return None

    if key in (
        "marca",
        "modelo",
        "ean",
        "part_number",
        "sensor",
        "material",
        "tipo_cabo",
        "formato",
        "design",
        "conectividade",
        "switch",
        "socket",
        "tamanho_tela",
        "resolucao",
        "taxa_atualizacao",
        "tempo_resposta",
        "painel",
        "tipo_ddr",
        "capacidade",
        "certificacao",
        "velocidade_leitura",
        "velocidade_gravacao",
        "velocidade_mhz",
        "frequencia_ghz",
        "tdp",
    ):
        return raw

    if key in ("nucleos", "threads"):
        n = _to_int_first_number(raw)
        return n if n is not None else raw

    if key in ("vram_gb", "potencia_w"):
        n = _to_int_first_number(raw)
        return n if n is not None else raw

    if key == "cor":
        return extract_color(raw) or raw.lower()

    if key == "dpi":
        return extract_dpi(raw) or _to_int_first_number(raw)

    if key == "botoes":
        return extract_buttons(raw) or _to_int_first_number(raw)

    if key == "polling_rate":
        return _to_int_first_number(raw)

    if key == "peso":
        return raw.lower()

    if key == "wireless":
        return detect_wireless(raw)

    if key == "iluminacao":
        return raw

    if key == "software":
        lowered = raw.lower()
        if lowered in ("sim", "yes", "true"):
            return True
        if lowered in ("não", "nao", "no", "false"):
            return False
        return raw

    if key in ("comprimento_cabo", "bateria", "dimensoes"):
        return raw.lower()

    return raw


def normalize_specs(raw_specs: dict):
    if not isinstance(raw_specs, dict):
        return {}

    normalized = {}

    for raw_key, raw_value in raw_specs.items():
        key = _normalize_key(raw_key)
        if not key:
            continue

        if _is_trash_key(key):
            continue

        if _is_trash_value(raw_value):
            continue

        mapped_key = _map_alias(key)
        if not mapped_key:
            continue

        normalized_value = _normalize_spec_value(mapped_key, raw_value)
        if normalized_value is None:
            continue

        normalized[mapped_key] = normalized_value

    return normalized


def filter_specs_by_category(categoria: str, specs: dict) -> dict:
    """
    Mantém só especificações relevantes para a categoria de listagem (menos ruído de rodapé/SEO).
    """
    if not categoria or not specs:
        return specs or {}

    exact = _CATEGORY_SPEC_EXACT_KEYS.get(categoria)
    if exact is None:
        return specs

    substrings = _CATEGORY_SPEC_SUBSTRINGS.get(categoria, ())

    out = {}
    for key, value in specs.items():
        if not key:
            continue
        k = key if isinstance(key, str) else str(key)
        kl = k.lower()

        if key in exact:
            out[key] = value
            continue

        for part in substrings:
            if part in kl:
                out[key] = value
                break

    return out


def filter_specs_for_recommendation(categoria: str, specs: dict) -> dict:
    """
    Mantém só chaves usadas em recomendação / ficha técnica enxuta (ver recommendation_specs.py).
    Se a categoria não tiver lista definida, mantém o que já passou em filter_specs_by_category.
    """
    if not specs:
        return {}

    allowed = recommendation_keys_for_category(categoria) if categoria else frozenset()
    if not allowed:
        return dict(specs)

    return {k: v for k, v in specs.items() if k in allowed}


def _is_junk_model_token(value: str) -> bool:
    if not value:
        return True
    normalized = re.sub(r"\s+", " ", str(value).strip().lower())
    if normalized in _JUNK_MODEL_TOKENS:
        return True
    if len(normalized) <= 2:
        return True
    if re.fullmatch(r"ddr[345]", normalized):
        return True
    return False


def _infer_processador_modelo(name: str) -> Optional[str]:
    """Linha comercial AMD/Intel (Ryzen 5 7600, Core i5-14400, etc.)."""
    if not name:
        return None

    patterns = [
        r"\b(Ryzen(?:\s+Threadripper)?\s+\d+\s+\d{4}[A-Za-z0-9]*)\b",
        r"\b(Ryzen\s+\d{4}[A-Za-z0-9]*)\b",
        r"\b(Core\s+Ultra\s+\d+\s+\d{3,4}[A-Za-z0-9]*)\b",
        r"\b(Core\s+i\d[\w-]*(?:\s+\d+[A-Za-z0-9]*)?)\b",
        r"\b(Pentium(?:\s+Gold|\s+Silver)?\s+[\w-]+)\b",
        r"\b(Celeron\s+[\w-]+)\b",
        r"\b(Xeon\s+[\w-]+)\b",
    ]

    for pattern in patterns:
        m = re.search(pattern, name, flags=re.IGNORECASE)
        if m:
            model = re.sub(r"\s+", " ", m.group(1).strip())
            if not _is_junk_model_token(model):
                return model
    return None


def _infer_marca_from_title(
    nome: str, categoria: Optional[str] = None
) -> Optional[str]:
    if not nome:
        return None

    guessed = guess_brand(nome)
    if guessed:
        return _brand_display_name(guessed)

    if categoria == "processadores":
        tl = nome.lower()
        if re.search(r"\bamd\b", tl):
            return "AMD"
        if re.search(r"\bintel\b", tl):
            return "Intel"

    return None


def _infer_placa_mae_modelo(name: str, marca: Optional[str] = None) -> Optional[str]:
    """Modelo de placa-mãe: sufixo após ' - ' ou token após a marca no título."""
    if not name:
        return None

    suffix = re.search(r"\s+-\s+(.+)$", name)
    if suffix:
        candidate = re.sub(r"\s+", " ", suffix.group(1).strip())
        if candidate and not _is_junk_model_token(candidate):
            return candidate

    if marca:
        brand_pattern = re.escape(marca)
        m = re.search(
            rf"(?i)\b{brand_pattern}\s+([^,]+)",
            name,
        )
        if m:
            chunk = m.group(1).strip()
            chunk = re.split(
                r"\s+(?:rev\.|chipset|amd|intel|lga|am[45])\b",
                chunk,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip()
            if chunk and not _is_junk_model_token(chunk):
                return chunk

    return None


def _extract_model_from_name(name: str, categoria: Optional[str] = None):
    if not name:
        return None

    raw = str(name).strip()

    if categoria == "processadores":
        cpu_model = _infer_processador_modelo(raw)
        if cpu_model:
            return cpu_model

    if categoria == "placa_mae":
        marca_hint = _infer_marca_from_title(raw, categoria)
        board = _infer_placa_mae_modelo(raw, marca_hint)
        if board:
            return board

    # Sufixo após " - " (Kabum/Pichau: part number ou nome comercial)
    spaced_dash = re.search(r"\s+-\s+(.+)$", raw)
    if spaced_dash:
        suffix = re.sub(r"\s+", " ", spaced_dash.group(1).strip())
        if suffix and not _is_junk_model_token(suffix):
            return suffix

    if categoria == "processadores":
        part = re.search(r"\s+-\s+([A-Z0-9][A-Z0-9\-]{4,})$", raw, flags=re.IGNORECASE)
        if part and not _is_junk_model_token(part.group(1)):
            return part.group(1).strip()

    return None


def _fill_marca_modelo_from_title(
    specs: dict,
    nome_limpo: Optional[str],
    categoria: Optional[str] = None,
) -> dict:
    """Preenche marca/modelo canônicos a partir do título quando a PDP não trouxe."""
    if not isinstance(specs, dict):
        return specs or {}
    out = dict(specs)
    nome = nome_limpo or ""

    if _empty_spec_value(out.get("marca")):
        marca = _infer_marca_from_title(nome, categoria)
        if marca:
            out["marca"] = marca

    if _empty_spec_value(out.get("modelo")):
        modelo = _extract_model_from_name(nome, categoria)
        if modelo:
            out["modelo"] = modelo

    return out


def _empty_spec_value(v) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return not str(v).strip()
    return False


def _name_from_product_link(link: Optional[str]) -> Optional[str]:
    """Fallback legível a partir do slug da URL (quando o título veio de erro HTTP)."""
    if not link:
        return None
    lower = str(link).lower()
    slug = None
    m = re.search(r"/produto/\d+/([^/?#]+)", link, re.I)
    if m:
        slug = unquote(m.group(1))
    elif "pichau.com.br" in lower:
        path = urlparse(link).path.strip("/")
        if path:
            slug = path.split("/")[-1]
    if not slug:
        return None
    nome = re.sub(r"[-_]+", " ", slug)
    nome = re.sub(r"\s+", " ", nome).strip()
    if len(nome) < 6 or is_error_page_name(nome):
        return None
    return nome.title() if nome.islower() or nome.isupper() else nome


def _resolve_product_name_for_inference(item: dict) -> Optional[str]:
    """Nome para inferência de specs: aceita payload bruto ou já normalizado."""
    if not isinstance(item, dict):
        return None
    for key in ("nome_limpo", "nome", "nome_original"):
        stored = item.get(key)
        if isinstance(stored, str) and stored.strip() and not is_error_page_name(stored):
            cleaned = clean_product_name(stored) if key != "nome_limpo" else stored.strip()
            if cleaned and not is_error_page_name(cleaned):
                return cleaned
    return _name_from_product_link(item.get("link"))


def _formato_teclado_util(value) -> bool:
    """Valor já canônico: 60%, TKL, Full-size, Compacto ou “85 teclas”."""
    if _empty_spec_value(value):
        return False
    text = str(value).strip()
    if re.fullmatch(r"\d{2}%", text):
        return True
    if text in {"TKL", "Full-size", "Compacto"}:
        return True
    counted = re.fullmatch(r"(\d{2,3}) teclas", text)
    if counted and _formato_from_key_count(int(counted.group(1))) == text:
        return True
    return False


def _formato_from_key_count(n: int) -> Optional[str]:
    if 60 <= n <= 64:
        return "60%"
    if 65 <= n <= 71:
        return "65%"
    if 72 <= n <= 84:
        return "75%"
    if 85 <= n <= 86:
        return f"{n} teclas"
    if 87 <= n <= 89:
        return "TKL"
    if 90 <= n <= 99:
        return "96%"
    if 100 <= n <= 130:
        return "Full-size"
    return None


def _formato_teclado_from_text(text: str) -> Optional[str]:
    raw = str(text or "").strip()
    if not raw:
        return None
    lowered = raw.lower()
    noisy = re.search(
        r"atalho|fun[cç][aã]o|anti-?ghost|multimedia|multim[ií]dia|pix|desconto",
        lowered,
    )
    percent = re.search(r"\b(\d{2})\s*%", lowered)
    if percent and not noisy:
        return f"{percent.group(1)}%"
    if re.search(r"\btkl\b|tenkeyless", lowered):
        return "TKL"
    if re.search(r"full[\s-]?size|\bfull\b|tamanho completo", lowered):
        return "Full-size"
    if re.search(r"\bcompacto\b|\bcompact\b", lowered) and not noisy:
        return "Compacto"
    if noisy or re.search(r"ergon", lowered):
        return None
    if re.search(r"\b(ansi|abnt2?|iso)\b", lowered) and not re.search(
        r"\d{2,3}\s*teclas", lowered
    ):
        return None
    count = re.search(r"\b(\d{2,3})\s*teclas\b", lowered)
    if count:
        return _formato_from_key_count(int(count.group(1)))
    return None


def _polling_hz_from_text(text: str) -> Optional[int]:
    compact = re.sub(r"\s+", "", str(text or "").lower())
    if "khz" in compact or "20hz" in compact:
        return None
    found = [
        int(n)
        for n in re.findall(r"(\d{2,5})\s*hz", str(text or ""), flags=re.I)
    ]
    found = [n for n in found if 125 <= n <= 8000]
    if found:
        return max(found)
    bare = re.search(r"\b(\d{3,4})\b", str(text or ""))
    if bare:
        n = int(bare.group(1))
        if 125 <= n <= 8000:
            return n
    return None


def _promote_store_labels(categoria: str, raw: dict, specs: dict) -> dict:
    """
    Rótulos da ficha da loja que o alias genérico não leva ao campo da comparação.
    Mouse: taxa de atualização / pooling rate → polling.
    Teclado, mouse e headset: interface → conectividade.
    Teclado: layout / número de teclas → formato. ANSI e teclas de atalho ficam de fora.
    """
    out = dict(specs or {})
    if not isinstance(raw, dict):
        return out

    if categoria == "mouse" and _empty_spec_value(out.get("polling_rate")):
        hz = None
        for key, value in raw.items():
            label = _normalize_key(key) or ""
            if not re.search(
                r"polling|pooling|taxa de atualiza|taxa de relat|report rate",
                label,
            ):
                continue
            hz = _polling_hz_from_text(str(value or ""))
            if hz is not None:
                break
        if hz is None and out.get("taxa_atualizacao"):
            hz = _polling_hz_from_text(str(out.get("taxa_atualizacao")))
        if hz is not None:
            out["polling_rate"] = hz
    if categoria == "mouse":
        out.pop("taxa_atualizacao", None)

    if categoria in ("teclado", "mouse", "fone_de_ouvido") and _empty_spec_value(
        out.get("conectividade")
    ):
        from scraper.utils.spec_inference import _infer_conectividade

        for key, value in raw.items():
            label = _normalize_key(key) or ""
            if label not in {"interface", "tipo de conexao", "tipo de conexão"} and not label.startswith(
                "interface "
            ):
                continue
            text = str(value or "")
            if re.search(r"pci|hdmi|displayport|sata|nvme", text, re.I):
                continue
            conn = _infer_conectividade(text)
            if conn:
                out["conectividade"] = conn
                break

    if categoria == "teclado":
        fmt = None
        for key, value in raw.items():
            label = _normalize_key(key) or ""
            if re.search(r"atalho|fun[cç]|ghost|multimedia|multim", label):
                continue
            if not re.search(
                r"formato|layout|tamanho|numero de teclas|número de teclas|quantidade de teclas|teclado num",
                label,
            ):
                continue
            text = str(value or "")
            if re.search(r"teclado num", label) and re.search(r"\bsim\b", text, re.I):
                fmt = "Full-size"
                break
            parsed = _formato_teclado_from_text(text)
            if parsed:
                fmt = parsed
                break
        if fmt and not _formato_teclado_util(out.get("formato")):
            out["formato"] = fmt
        elif not _formato_teclado_util(out.get("formato")) and not _empty_spec_value(
            out.get("formato")
        ):
            out.pop("formato", None)

    return out


def _promote_wireless_to_conectividade(specs: dict) -> dict:
    """Wireless boolean vira conectividade legível antes do filtro de recomendação."""
    if not isinstance(specs, dict):
        return specs or {}
    out = dict(specs)
    if out.get("wireless") and _empty_spec_value(out.get("conectividade")):
        out["conectividade"] = "Sem fio"
    return out


def _build_especificacoes_recomendacao(
    item: dict, categoria: str, nome_limpo: Optional[str] = None
) -> dict:
    """Normaliza e filtra especificações brutas para o conjunto de recomendação."""
    raw = item.get("especificacoes")
    if not isinstance(raw, dict) or not raw:
        raw = item.get("especificacoes_padronizadas")

    nome_infer = nome_limpo or _resolve_product_name_for_inference(item)

    if not isinstance(raw, dict) or not raw:
        inferred = merge_specs_from_product_title(categoria, nome_infer, {})
        inferred = _fill_marca_modelo_from_title(inferred, nome_infer, categoria)
        inferred = apply_title_precedence(categoria, nome_infer, inferred)
        inferred = fill_specs_from_description(categoria, None, item.get("descricao"), inferred)
        inferred = _promote_wireless_to_conectividade(inferred)
        return filter_specs_for_recommendation(
            categoria,
            canonicalize_recommendation_specs(categoria, inferred),
        )

    norm = normalize_specs(raw)
    norm = _promote_store_labels(categoria, raw, norm)
    norm = filter_specs_by_category(categoria, norm)
    norm = merge_specs_from_product_title(categoria, nome_infer, norm)
    norm = apply_title_precedence(categoria, nome_infer, norm)
    norm = _fill_marca_modelo_from_title(norm, nome_infer, categoria)
    norm = fill_specs_from_description(categoria, raw, item.get("descricao"), norm)
    norm = _promote_wireless_to_conectividade(norm)
    norm = filter_specs_for_recommendation(categoria, norm)
    norm = canonicalize_recommendation_specs(categoria, norm)
    return norm


def normalize_product(item: dict):
    """
    Saída enxuta: nome, preço(ões), link, imagem (+ metadados de coleta).
    Especificações: tabela PDP + inferência leve no nome (só chaves canônicas vazias).
    """
    raw_name = item.get("nome") or item.get("nome_original")
    categoria = item.get("categoria")

    nome_limpo = _resolve_product_name_for_inference(item) or clean_product_name(raw_name)

    categoria_display = None
    if categoria:
        categoria_display = CATEGORY_DISPLAY_NAMES.get(categoria) or str(categoria).replace("_", " ").title()

    preco_raw = item.get("preco")
    preco_sem_desconto_raw = item.get("preco_sem_desconto")
    preco, preco_sem_desconto = normalize_price_fields(
        raw_name,
        preco_raw,
        preco_sem_desconto_raw,
    )

    specs_rec = (
        _build_especificacoes_recomendacao(item, categoria, nome_limpo) if categoria else {}
    )
    # Controle: loja muitas vezes não diz se é com/sem fio; mostra explícito em vez de travar a ficha.
    if categoria == "controle" and _empty_spec_value(specs_rec.get("conectividade")):
        specs_rec["conectividade"] = "Sem informação"

    payload = {
        "id": item.get("id"),
        "coletado_em": item.get("coletado_em"),
        "loja": item.get("loja"),
        "categoria": categoria,
        "categoria_display": categoria_display,
        "tipo_categoria": CATEGORY_TYPE_MAP.get(categoria, None),
        "nome_original": raw_name,
        "nome_limpo": nome_limpo,
        "link": item.get("link"),
        "disponivel": bool(item.get("disponivel", True)),
        "preco": preco,
        "preco_sem_desconto": preco_sem_desconto,
        "tem_desconto": bool(
            preco is not None and preco_sem_desconto is not None and preco < preco_sem_desconto
        ),
        "desconto_percentual": calculate_discount(preco, preco_sem_desconto),
        "imagem_url": item.get("imagem_url"),
        "marca": specs_rec.get("marca"),
        "modelo": specs_rec.get("modelo"),
        "especificacoes_padronizadas": specs_rec,
    }
    payload["grupo_produto"] = compute_grupo_produto(payload)
    return payload