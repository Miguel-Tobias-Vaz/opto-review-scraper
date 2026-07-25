"""
Cliente Supabase (fonte da verdade do scraper incremental).

Lookup por loja+link e upsert em lote. Independente da loja — fácil adicionar adapters.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import quote

import requests
from dotenv import load_dotenv

from scraper.utils.helpers import _normalize_product_link, generate_product_id
from scraper.utils.listing_hash import compute_listing_hash
from scraper.utils.product_group import compute_grupo_produto

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_ROOT / "supabase" / ".env")
load_dotenv(_ROOT / "scraper" / ".env")

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
TABLE = os.getenv("SUPABASE_TABLE", "produtos")
BATCH_SIZE = max(1, int(os.getenv("SUPABASE_BATCH_SIZE", "100")))

_listing_hash_supported: bool | None = None
_grupo_produto_supported: bool | None = None


def is_configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _headers(*, prefer: Optional[str] = None) -> dict:
    if not is_configured():
        raise RuntimeError(
            "Supabase não configurado: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY."
        )
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        h["Prefer"] = prefer
    return h


def product_row(item: dict, *, include_grupo: bool = True, include_hash: bool = True) -> dict:
    """Converte item normalizado do scraper em row REST."""
    specs = item.get("especificacoes_padronizadas") or {}
    loja = item.get("loja")
    link = item.get("link")
    disponivel = item.get("disponivel", True)
    nome = item.get("nome_limpo") or item.get("nome_original") or item.get("nome")
    preco = item.get("preco")
    preco_sem = item.get("preco_sem_desconto")

    row: Dict[str, Any] = {
        "id": generate_product_id(loja, link),
        "coletado_em": item.get("coletado_em"),
        "loja": loja,
        "categoria": item.get("categoria"),
        "categoria_display": item.get("categoria_display"),
        "tipo_categoria": item.get("tipo_categoria"),
        "nome_original": item.get("nome_original"),
        "nome_limpo": item.get("nome_limpo"),
        "link": _normalize_product_link(link) if link else link,
        "disponivel": disponivel,
        "preco": preco,
        "preco_sem_desconto": preco_sem,
        "tem_desconto": item.get("tem_desconto", False),
        "desconto_percentual": item.get("desconto_percentual"),
        "imagem_url": item.get("imagem_url"),
        "marca": item.get("marca") or specs.get("marca"),
        "modelo": item.get("modelo") or specs.get("modelo"),
        "especificacoes_padronizadas": specs,
    }
    if include_grupo:
        row["grupo_produto"] = item.get("grupo_produto") or compute_grupo_produto(item)
    if include_hash:
        row["listing_hash"] = item.get("listing_hash") or compute_listing_hash(
            nome, preco, preco_sem, bool(disponivel)
        )
    return row


def _is_missing_column(resp: requests.Response, column: str) -> bool:
    if resp.status_code != 400:
        return False
    text = (resp.text or "").lower()
    col = column.lower()
    if col not in text:
        return False
    # PostgREST (PGRST204) ou Postgres direto (42703 / "does not exist")
    return any(
        marker in text
        for marker in (
            "pgrst204",
            "could not find",
            "42703",
            "does not exist",
            "undefined_column",
        )
    )


def fetch_listing_index(loja: str) -> Dict[str, str]:
    """
    Mapa link_normalizado → listing_hash para uma loja.
    Usado no modo incremental para decidir skip/PDP sem JSON local.
    """
    if not is_configured():
        logger.warning("Supabase não configurado — índice incremental vazio.")
        return {}

    store = str(loja).strip().lower()
    index: Dict[str, str] = {}
    page_size = 1000
    offset = 0
    select = "link,listing_hash"
    global _listing_hash_supported

    while True:
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{quote(store, safe='')}"
            f"&select={select}"
            f"&order=link.asc"
            f"&limit={page_size}&offset={offset}"
        )
        resp = requests.get(url, headers=_headers(), timeout=60)
        if _is_missing_column(resp, "listing_hash") and "listing_hash" in select:
            _listing_hash_supported = False
            logger.warning(
                "Coluna listing_hash ausente — rode supabase/migration_listing_hash.sql. "
                "Usando fallback preco/disponivel."
            )
            select = "link,preco,preco_sem_desconto,disponivel,nome_limpo,nome_original"
            offset = 0
            index.clear()
            continue
        if resp.status_code not in (200, 206):
            raise RuntimeError(f"Supabase GET {resp.status_code}: {resp.text[:400]}")

        rows = resp.json() or []
        if not rows:
            break

        for row in rows:
            link = row.get("link")
            if not link:
                continue
            key = _normalize_product_link(link)
            if row.get("listing_hash"):
                index[key] = str(row["listing_hash"])
            else:
                nome = row.get("nome_limpo") or row.get("nome_original")
                index[key] = compute_listing_hash(
                    nome,
                    row.get("preco"),
                    row.get("preco_sem_desconto"),
                    bool(row.get("disponivel", True)),
                )

        if len(rows) < page_size:
            break
        offset += page_size

    if _listing_hash_supported is None and select.startswith("link,listing_hash"):
        _listing_hash_supported = True

    logger.info("Índice Supabase %s: %s produtos", store, len(index))
    return index


def upsert_products(products: list[dict]) -> int:
    """Upsert lote no Supabase (on_conflict=loja,link). Retorna quantidade enviada."""
    global _grupo_produto_supported, _listing_hash_supported

    if not products:
        return 0
    if not is_configured():
        logger.warning("Supabase não configurado — upsert ignorado (%s itens).", len(products))
        return 0

    include_grupo = _grupo_produto_supported is not False
    include_hash = _listing_hash_supported is not False
    imported = 0
    url = f"{SUPABASE_URL}/rest/v1/{TABLE}?on_conflict=loja,link"

    for i in range(0, len(products), BATCH_SIZE):
        chunk = products[i : i + BATCH_SIZE]
        rows = [
            product_row(p, include_grupo=include_grupo, include_hash=include_hash)
            for p in chunk
            if p.get("link") and p.get("loja")
        ]
        if not rows:
            continue

        resp = requests.post(
            url,
            headers=_headers(prefer="resolution=merge-duplicates,return=minimal"),
            json=rows,
            timeout=120,
        )

        # Fallback se colunas novas ainda não existem no projeto
        retried = False
        if _is_missing_column(resp, "listing_hash") and include_hash:
            _listing_hash_supported = False
            include_hash = False
            rows = [
                product_row(p, include_grupo=include_grupo, include_hash=False)
                for p in chunk
                if p.get("link") and p.get("loja")
            ]
            resp = requests.post(
                url,
                headers=_headers(prefer="resolution=merge-duplicates,return=minimal"),
                json=rows,
                timeout=120,
            )
            retried = True
            logger.warning(
                "Upsert sem listing_hash (coluna ausente). Rode migration_listing_hash.sql."
            )

        if _is_missing_column(resp, "grupo_produto") and include_grupo:
            _grupo_produto_supported = False
            include_grupo = False
            rows = [
                product_row(p, include_grupo=False, include_hash=include_hash)
                for p in chunk
                if p.get("link") and p.get("loja")
            ]
            resp = requests.post(
                url,
                headers=_headers(prefer="resolution=merge-duplicates,return=minimal"),
                json=rows,
                timeout=120,
            )
            retried = True
            logger.warning(
                "Upsert sem grupo_produto (coluna ausente). Rode migration_grupo_lojas.sql."
            )

        if resp.status_code not in (200, 201, 204):
            raise RuntimeError(f"Supabase upsert {resp.status_code}: {resp.text[:500]}")

        if not retried:
            if _grupo_produto_supported is None:
                _grupo_produto_supported = include_grupo
            if _listing_hash_supported is None:
                _listing_hash_supported = include_hash

        imported += len(rows)

    logger.info("Upsert Supabase: %s produtos", imported)
    return imported


def mark_missing_unavailable(loja: str, seen_links: set[str]) -> int:
    """
    Marca disponivel=false para produtos da loja que não apareceram nesta execução.

    Só deve ser chamado após uma varredura completa da loja (sem --category/--limit).
    """
    if not is_configured():
        logger.warning("Supabase não configurado — reconciliação de estoque ignorada.")
        return 0

    store = str(loja).strip().lower()
    seen = {_normalize_product_link(link) for link in seen_links if link}
    if not seen:
        logger.warning(
            "Reconciliação ignorada para %s: nenhum link visto (evita zerar o catálogo).",
            store,
        )
        return 0

    # Busca links ainda marcados como disponíveis
    available: list[str] = []
    page_size = 1000
    offset = 0
    while True:
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{quote(store, safe='')}"
            f"&disponivel=eq.true"
            f"&select=link"
            f"&order=link.asc"
            f"&limit={page_size}&offset={offset}"
        )
        resp = requests.get(url, headers=_headers(), timeout=60)
        if resp.status_code not in (200, 206):
            raise RuntimeError(
                f"Supabase GET disponiveis {resp.status_code}: {resp.text[:400]}"
            )
        rows = resp.json() or []
        if not rows:
            break
        for row in rows:
            link = row.get("link")
            if link:
                available.append(_normalize_product_link(link))
        if len(rows) < page_size:
            break
        offset += page_size

    missing = [link for link in available if link not in seen]
    if not missing:
        logger.info("Reconciliação %s: nenhum item sumiu do catálogo.", store)
        return 0

    def _in_clause(links: list[str]) -> str:
        # PostgREST: in.("a","b") — aspas duplas e escape interno
        parts = []
        for link in links:
            escaped = link.replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'"{escaped}"')
        return "in.(" + ",".join(parts) + ")"

    updated = 0
    patch_url = f"{SUPABASE_URL}/rest/v1/{TABLE}"
    for i in range(0, len(missing), BATCH_SIZE):
        chunk = missing[i : i + BATCH_SIZE]
        url = (
            f"{patch_url}?loja=eq.{quote(store, safe='')}"
            f"&link={_in_clause(chunk)}"
        )
        resp = requests.patch(
            url,
            headers=_headers(prefer="return=minimal"),
            json={"disponivel": False},
            timeout=120,
        )
        if resp.status_code not in (200, 204):
            raise RuntimeError(
                f"Supabase PATCH indisponivel {resp.status_code}: {resp.text[:400]}"
            )
        updated += len(chunk)

    logger.info(
        "Reconciliação %s: %s produto(s) marcados como indisponíveis.",
        store,
        updated,
    )
    return updated
