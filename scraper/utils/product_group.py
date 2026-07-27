"""
Chave de agrupamento para o mesmo produto em lojas diferentes (Kabum, Pichau, Terabyte).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Optional

# Aliases comuns de marca entre lojas
_BRAND_ALIASES = {
    "logi": "logitech",
    "logitech g": "logitech",
    "hyperx by hp": "hyperx",
    "kingston fury": "kingston",
    "corsair gaming": "corsair",
    "asus rog": "asus",
    "asus tuf": "asus",
    "msi gaming": "msi",
    "gigabyte aorus": "gigabyte",
    "galax": "galax",
    "redragon": "redragon",
    "razer": "razer",
}

# Códigos de modelo frequentes (G502, RZ03-0264, KF552C16, etc.)
_MODEL_CODE_RE = re.compile(
    r"\b("
    r"[a-z]{1,5}[\-]?\d{2,5}[a-z0-9\-]{0,12}"
    r"|rz\d{2}[\-][a-z0-9\-]+"
    r"|kf\d{3,}[a-z0-9]*"
    r"|cm\d{4,}[a-z0-9\-]*"
    r")\b",
    re.I,
)

_NOISE_WORDS = re.compile(
    r"\b("
    r"gamer|gaming|rgb|argb|led|wireless|sem\s*fio|bluetooth|usb|"
    r"preto|preta|branco|branca|black|white|cinza|"
    r"oficial|original|novo|lan[cç]amento"
    r")\b",
    re.I,
)


def _slug(text: str) -> str:
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKD", str(text))
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug


def _canon_brand(marca: str) -> str:
    raw = re.sub(r"\s+", " ", (marca or "").strip().lower())
    if not raw:
        return ""
    if raw in _BRAND_ALIASES:
        return _BRAND_ALIASES[raw]
    for prefix, canon in _BRAND_ALIASES.items():
        if raw.startswith(prefix + " ") or raw == prefix:
            return canon
    return _slug(raw)


def _normalize_nome_grupo(nome: str) -> str:
    n = str(nome).strip().lower()
    n = re.sub(r"\s+-\s+[a-z0-9][a-z0-9\-]{2,}$", "", n, flags=re.I)
    n = _NOISE_WORDS.sub(" ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return _slug(n)[:120]


def _model_from_name(nome: str) -> str:
    if not nome:
        return ""
    matches = _MODEL_CODE_RE.findall(nome)
    if not matches:
        return ""
    # Prefere o código mais longo (geralmente o SKU/modelo)
    best = max((m for m in matches if m), key=lambda m: len(m))
    return _slug(best)


def compute_grupo_produto(item: Dict[str, Any]) -> Optional[str]:
    """
    Identificador estável do "mesmo produto" entre lojas.
    Prioridade: EAN/SKU → categoria+marca+modelo → marca+código no nome → nome normalizado.
    """
    if not isinstance(item, dict):
        return None

    specs = item.get("especificacoes_padronizadas") or {}
    if not isinstance(specs, dict):
        specs = {}

    categoria = (item.get("categoria") or "").strip().lower()

    ean = str(specs.get("ean") or item.get("ean") or "").strip()
    if ean and re.fullmatch(r"\d{8,14}", ean):
        return f"ean|{ean}"

    sku = str(specs.get("sku") or item.get("sku") or "").strip()
    if sku and len(_slug(sku)) >= 5:
        key = _slug(sku)
        return f"{categoria}|sku|{key}" if categoria else f"sku|{key}"

    marca = (item.get("marca") or specs.get("marca") or "").strip()
    modelo = (item.get("modelo") or specs.get("modelo") or "").strip()
    nome = (
        item.get("nome_limpo") or item.get("nome_original") or item.get("nome") or ""
    ).strip()

    marca_key = _canon_brand(marca)
    modelo_key = _slug(modelo) if modelo else ""

    if not modelo_key and nome:
        modelo_key = _model_from_name(nome)

    if marca_key and modelo_key and len(modelo_key) >= 3:
        parts = [marca_key, modelo_key]
        if categoria:
            return f"{categoria}|{'|'.join(parts)}"
        return "|".join(parts)

    nome_key = _normalize_nome_grupo(nome) if nome else ""
    if not nome_key or len(nome_key) < 8:
        return None

    if categoria:
        return f"{categoria}|nome|{nome_key}"
    return f"nome|{nome_key}"
