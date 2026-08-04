"""Hash estável dos dados básicos da listagem (fonte da verdade incremental)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional, Tuple
from urllib.parse import urlparse


def _money(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def _normalize_image(url: Optional[str]) -> str:
    if not url:
        return ""
    raw = str(url).strip().split("?")[0].rstrip("/").lower()
    try:
        parts = urlparse(raw)
        return parts.path or raw
    except Exception:
        return raw


def _digest(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def compute_listing_hash_v1(
    nome: Optional[str],
    preco: Any,
    preco_sem_desconto: Any,
    disponivel: bool = True,
) -> str:
    """Hash legado (sem imagem) — compat com linhas gravadas antes da v2."""
    return _digest(
        {
            "nome": (str(nome).strip().lower() if nome else ""),
            "preco": _money(preco),
            "preco_sem_desconto": _money(preco_sem_desconto),
            "disponivel": bool(disponivel),
        }
    )


def compute_listing_hash(
    nome: Optional[str],
    preco: Any,
    preco_sem_desconto: Any,
    disponivel: bool = True,
    imagem_url: Optional[str] = None,
) -> str:
    """
    SHA-256 v2: nome + preços + disponibilidade + imagem (path).
    """
    return _digest(
        {
            "nome": (str(nome).strip().lower() if nome else ""),
            "preco": _money(preco),
            "preco_sem_desconto": _money(preco_sem_desconto),
            "disponivel": bool(disponivel),
            "imagem": _normalize_image(imagem_url),
        }
    )


def listing_hash_from_card(listing: dict, *, disponivel: bool = True) -> str:
    return compute_listing_hash(
        listing.get("nome"),
        listing.get("preco"),
        listing.get("preco_sem_desconto"),
        disponivel,
        listing.get("imagem_url") or listing.get("imagem"),
    )


def listing_hash_match(
    existing: Optional[str],
    listing: dict,
    *,
    disponivel: bool = True,
) -> Tuple[bool, bool]:
    """
    Compara hash armazenado com o card.

    Retorna (matches, needs_hash_upgrade):
    - matches True se v2 igual OU legado v1 igual (evita mass-changed no deploy)
    - needs_hash_upgrade True se só o v1 bateu (atualizar hash em silêncio)
    """
    if not existing:
        return False, False
    current = listing_hash_from_card(listing, disponivel=disponivel)
    if existing == current:
        return True, False
    legacy = compute_listing_hash_v1(
        listing.get("nome"),
        listing.get("preco"),
        listing.get("preco_sem_desconto"),
        disponivel,
    )
    if existing == legacy:
        return True, True
    return False, False
