"""Hash estável dos dados básicos da listagem (fonte da verdade incremental)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional


def compute_listing_hash(
    nome: Optional[str],
    preco: Any,
    preco_sem_desconto: Any,
    disponivel: bool = True,
) -> str:
    """
    SHA-256 de nome + preço + preço antigo + disponibilidade.
    Usado para decidir se a PDP precisa ser visitada no modo incremental.
    """

    def _money(v: Any) -> Optional[float]:
        if v is None or v == "":
            return None
        try:
            return round(float(v), 2)
        except (TypeError, ValueError):
            return None

    payload = {
        "nome": (str(nome).strip().lower() if nome else ""),
        "preco": _money(preco),
        "preco_sem_desconto": _money(preco_sem_desconto),
        "disponivel": bool(disponivel),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def listing_hash_from_card(listing: dict, *, disponivel: bool = True) -> str:
    return compute_listing_hash(
        listing.get("nome"),
        listing.get("preco"),
        listing.get("preco_sem_desconto"),
        disponivel,
    )
