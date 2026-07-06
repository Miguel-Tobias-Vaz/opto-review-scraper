"""
Chave de agrupamento para o mesmo produto em lojas diferentes (Kabum, Pichau, Terabyte).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Optional


def _slug(text: str) -> str:
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKD", str(text))
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug


def _normalize_nome_grupo(nome: str) -> str:
    n = str(nome).strip().lower()
    n = re.sub(r"\s+-\s+[a-z0-9][a-z0-9\-]{2,}$", "", n, flags=re.I)
    n = re.sub(r"\s+", " ", n)
    return _slug(n)[:120]


def compute_grupo_produto(item: Dict[str, Any]) -> Optional[str]:
    """
    Identificador estável do "mesmo produto" entre lojas.
    Prioridade: categoria + marca + modelo; senão categoria + nome normalizado.
    """
    if not isinstance(item, dict):
        return None

    specs = item.get("especificacoes_padronizadas") or {}
    if not isinstance(specs, dict):
        specs = {}

    marca = (item.get("marca") or specs.get("marca") or "").strip()
    modelo = (item.get("modelo") or specs.get("modelo") or "").strip()
    categoria = (item.get("categoria") or "").strip().lower()

    if marca and modelo:
        parts = [_slug(marca), _slug(modelo)]
        if categoria:
            return f"{categoria}|{'|'.join(parts)}"
        return "|".join(parts)

    nome = (item.get("nome_limpo") or item.get("nome_original") or item.get("nome") or "").strip()
    nome_key = _normalize_nome_grupo(nome) if nome else ""
    if not nome_key or len(nome_key) < 8:
        return None

    if categoria:
        return f"{categoria}|nome|{nome_key}"
    return f"nome|{nome_key}"
