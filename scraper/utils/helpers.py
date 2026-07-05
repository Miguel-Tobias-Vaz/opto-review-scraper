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
