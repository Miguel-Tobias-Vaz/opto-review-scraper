import re
import uuid

_PRODUCT_ID_NAMESPACE = uuid.UUID("7f9e3b2c-8d4a-4e1f-9c2b-1a0e5d6f7b8c")


def _normalize_product_link(link: str) -> str:
    return str(link).strip().split("?")[0].rstrip("/")


def generate_product_id(loja: str | None = None, link: str | None = None) -> str:
    """ID estável por loja+link (upsert no Supabase); UUID aleatório se faltar link."""
    if loja and link:
        key = f"{str(loja).strip().lower()}|{_normalize_product_link(link)}"
        return str(uuid.uuid5(_PRODUCT_ID_NAMESPACE, key))
    return str(uuid.uuid4())


def clean_price(price_text):
    if not price_text:
        return None

    try:
        # extrai apenas números tipo 1.299,90
        match = re.search(r"[\d\.]+,\d{2}", price_text)
        if not match:
            return None

        price = match.group()

        price = price.replace(".", "")
        price = price.replace(",", ".")

        return float(price)

    except ValueError:
        return None


def normalize_name(name):
    if not name:
        return None

    name = name.strip()
    name = re.sub(r"\s+", " ", name)

    return name


# Títulos de página de erro/anti-bot que às vezes vazam como "nome" do produto.
_ERROR_PAGE_NAME_MARKERS = (
    "503 service temporarily unavailable",
    "502 bad gateway",
    "504 gateway timeout",
    "500 internal server error",
    "404 not found",
    "403 forbidden",
    "401 unauthorized",
    "access denied",
    "just a moment",
    "attention required",
    "cf-error",
    "error 1020",
    "service unavailable",
    "temporarily unavailable",
    "site em manutenção",
    "site em manutencao",
)


def is_error_page_name(name) -> bool:
    """True se o texto parece título de erro HTTP / Cloudflare, não de produto."""
    if not name:
        return False
    n = re.sub(r"\s+", " ", str(name).strip().lower())
    if any(m in n for m in _ERROR_PAGE_NAME_MARKERS):
        return True
    # "503", "HTTP 503", etc. como título inteiro ou prefixo dominante
    if re.match(r"^(error\s*)?\d{3}\b", n) and (
        "unavailable" in n
        or "gateway" in n
        or "forbidden" in n
        or "not found" in n
        or "error" in n
        or len(n) < 48
    ):
        return True
    return False


def detect_brand(name):
    if not name:
        return None

    brands = [
        "ASUS",
        "MSI",
        "GIGABYTE",
        "CORSAIR",
        "KINGSTON",
        "HYPERX",
        "INTEL",
        "AMD",
        "NVIDIA",
        "LOGITECH",
        "REDRAGON",
        "COOLER MASTER",
        "ZOTAC",
        "ASROCK",
    ]

    name_upper = name.upper()

    for brand in brands:
        if brand in name_upper:
            return brand

    return None
