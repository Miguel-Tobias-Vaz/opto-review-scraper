import re
import uuid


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


def generate_product_id():
    return str(uuid.uuid4())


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