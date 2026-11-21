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
SCHEMA_MODE = (os.getenv("SUPABASE_SCHEMA") or "opto").strip().lower()

_listing_hash_supported: bool | None = None
_grupo_produto_supported: bool | None = None


def is_configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def is_opto_schema() -> bool:
    return SCHEMA_MODE not in {"flat", "legacy", "scraper"}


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

    if is_opto_schema():
        from scraper.utils.supabase_opto import fetch_listing_index_opto

        return fetch_listing_index_opto(SUPABASE_URL, SUPABASE_KEY, loja)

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
            raise RuntimeError(
                "Coluna listing_hash ausente — rode supabase/migration_listing_hash.sql "
                "antes do modo incremental."
            )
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


def fetch_listing_catalog(loja: str) -> Dict[str, dict]:
    """
    Mapa link_normalizado → {listing_hash, categoria, disponivel, nome, preco, link}.
    Usado pelo modo analyst para classificar new/changed/missing.
    """
    if not is_configured():
        logger.warning("Supabase não configurado — catálogo analyst vazio.")
        return {}

    if is_opto_schema():
        from scraper.utils.supabase_opto import fetch_listing_catalog_opto

        return fetch_listing_catalog_opto(SUPABASE_URL, SUPABASE_KEY, loja)

    store = str(loja).strip().lower()
    catalog: Dict[str, dict] = {}
    page_size = 1000
    offset = 0
    select = "link,listing_hash,categoria,disponivel,nome_limpo,nome_original,preco,preco_sem_desconto"

    while True:
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{quote(store, safe='')}"
            f"&select={select}"
            f"&order=link.asc"
            f"&limit={page_size}&offset={offset}"
        )
        resp = requests.get(url, headers=_headers(), timeout=60)
        if resp.status_code not in (200, 206):
            # Fallback sem colunas opcionais
            if offset == 0 and "listing_hash" in select:
                select = "link,categoria,disponivel,nome_limpo,nome_original,preco,preco_sem_desconto"
                continue
            raise RuntimeError(f"Supabase GET catalog {resp.status_code}: {resp.text[:400]}")

        rows = resp.json() or []
        if not rows:
            break

        for row in rows:
            link = row.get("link")
            if not link:
                continue
            key = _normalize_product_link(link)
            nome = row.get("nome_limpo") or row.get("nome_original")
            h = row.get("listing_hash") or compute_listing_hash(
                nome,
                row.get("preco"),
                row.get("preco_sem_desconto"),
                bool(row.get("disponivel", True)),
            )
            catalog[key] = {
                "listing_hash": str(h),
                "categoria": str(row.get("categoria") or "").strip().lower() or None,
                "disponivel": bool(row.get("disponivel", True)),
                "nome": nome,
                "preco": row.get("preco"),
                "link": link,
            }

        if len(rows) < page_size:
            break
        offset += page_size

    logger.info("Catálogo Supabase %s: %s produtos", store, len(catalog))
    return catalog


def upsert_products(products: list[dict]) -> int:
    """Upsert lote no Supabase (on_conflict=loja,link). Retorna quantidade enviada."""
    global _grupo_produto_supported, _listing_hash_supported

    if not products:
        return 0
    if not is_configured():
        logger.warning("Supabase não configurado — upsert ignorado (%s itens).", len(products))
        return 0

    if is_opto_schema():
        from scraper.utils.supabase_opto import upsert_products_opto

        return upsert_products_opto(SUPABASE_URL, SUPABASE_KEY, products, BATCH_SIZE)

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

        if _is_missing_column(resp, "listing_hash") and include_hash:
            _listing_hash_supported = False
            raise RuntimeError(
                "Coluna listing_hash ausente — rode supabase/migration_listing_hash.sql."
            )

        if _is_missing_column(resp, "grupo_produto") and include_grupo:
            _grupo_produto_supported = False
            raise RuntimeError(
                "Coluna grupo_produto ausente — rode supabase/migration_grupo_lojas.sql."
            )

        if resp.status_code not in (200, 201, 204):
            raise RuntimeError(f"Supabase upsert {resp.status_code}: {resp.text[:500]}")

        if _grupo_produto_supported is None:
            _grupo_produto_supported = include_grupo
        if _listing_hash_supported is None:
            _listing_hash_supported = include_hash

        imported += len(rows)

    logger.info("Upsert Supabase: %s produtos", imported)
    return imported


def _in_clause(links: list[str]) -> str:
    # PostgREST: in.("a","b") — aspas duplas e escape interno
    parts = []
    for link in links:
        escaped = link.replace("\\", "\\\\").replace('"', '\\"')
        parts.append(f'"{escaped}"')
    return "in.(" + ",".join(parts) + ")"


def patch_listing_fields(products: list[dict]) -> int:
    """
    Atualiza só campos da vitrine (preço/nome/imagem/hash) sem tocar em specs.
    Usado no incremental quando o produto já existe e só mudou listagem.
    """
    if not products:
        return 0
    if not is_configured():
        logger.warning("Supabase não configurado — patch de listagem ignorado.")
        return 0

    if is_opto_schema():
        from scraper.utils.supabase_opto import patch_listing_fields_opto

        return patch_listing_fields_opto(SUPABASE_URL, SUPABASE_KEY, products, BATCH_SIZE)

    updated = 0
    for item in products:
        loja = item.get("loja")
        link = item.get("link")
        if not loja or not link:
            continue
        norm = _normalize_product_link(link)
        payload = {
            "coletado_em": item.get("coletado_em"),
            "nome_original": item.get("nome_original"),
            "nome_limpo": item.get("nome_limpo"),
            "preco": item.get("preco"),
            "preco_sem_desconto": item.get("preco_sem_desconto"),
            "tem_desconto": item.get("tem_desconto", False),
            "desconto_percentual": item.get("desconto_percentual"),
            "imagem_url": item.get("imagem_url"),
            "disponivel": item.get("disponivel", True),
            "categoria": item.get("categoria"),
            "categoria_display": item.get("categoria_display"),
        }
        if item.get("listing_hash"):
            payload["listing_hash"] = item["listing_hash"]
        # Remove Nones para não zerar colunas
        payload = {k: v for k, v in payload.items() if v is not None}

        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{quote(str(loja).lower(), safe='')}"
            f"&link=eq.{quote(norm, safe='')}"
        )
        resp = requests.patch(
            url,
            headers=_headers(prefer="return=minimal"),
            json=payload,
            timeout=60,
        )
        if resp.status_code not in (200, 204):
            raise RuntimeError(
                f"Supabase PATCH listing {resp.status_code}: {resp.text[:400]}"
            )
        updated += 1

    if updated:
        logger.info("Patch listagem Supabase: %s produtos", updated)
    return updated


def mark_links_unavailable(loja: str, links: set[str] | list[str]) -> int:
    """Marca disponivel=false para os links informados (já esgotados na vitrine/PDP)."""
    if not is_configured():
        return 0

    if is_opto_schema():
        from scraper.utils.supabase_opto import mark_links_unavailable_opto

        return mark_links_unavailable_opto(SUPABASE_URL, SUPABASE_KEY, loja, links)

    store = str(loja).strip().lower()
    targets = sorted({_normalize_product_link(link) for link in links if link})
    if not targets:
        return 0

    updated = 0
    patch_url = f"{SUPABASE_URL}/rest/v1/{TABLE}"
    for i in range(0, len(targets), BATCH_SIZE):
        chunk = targets[i : i + BATCH_SIZE]
        url = (
            f"{patch_url}?loja=eq.{quote(store, safe='')}"
            f"&link={_in_clause(chunk)}"
            f"&disponivel=eq.true"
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

    if updated:
        logger.info(
            "Estoque %s: %s link(s) esgotado(s) marcados indisponíveis.",
            store,
            updated,
        )
    return updated


def mark_missing_unavailable(
    loja: str,
    seen_links: set[str],
    categories: set[str] | list[str] | None = None,
) -> int:
    """
    Marca disponivel=false para produtos da loja que não apareceram nesta execução.

    Se `categories` for informado, só reconcilia itens dessas categorias
    (permite workers / ondas CI com --category sem zerar o resto do catálogo).
    Sem categories = varredura completa da loja.
    """
    if not is_configured():
        logger.warning("Supabase não configurado — reconciliação de estoque ignorada.")
        return 0

    if is_opto_schema():
        from scraper.utils.supabase_opto import mark_missing_unavailable_opto

        return mark_missing_unavailable_opto(
            SUPABASE_URL, SUPABASE_KEY, loja, seen_links, categories=categories
        )

    store = str(loja).strip().lower()
    seen = {_normalize_product_link(link) for link in seen_links if link}
    if not seen:
        logger.warning(
            "Reconciliação ignorada para %s: nenhum link visto (evita zerar o catálogo).",
            store,
        )
        return 0

    cat_filter = {str(c).strip().lower() for c in (categories or []) if str(c).strip()}
    select = "link,categoria" if cat_filter else "link"

    available: list[str] = []
    page_size = 1000
    offset = 0
    while True:
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{quote(store, safe='')}"
            f"&disponivel=eq.true"
            f"&select={select}"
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
            if not link:
                continue
            if cat_filter:
                cat = str(row.get("categoria") or "").strip().lower()
                if cat not in cat_filter:
                    continue
            available.append(_normalize_product_link(link))
        if len(rows) < page_size:
            break
        offset += page_size

    missing = [link for link in available if link not in seen]
    scope = f"categorias={sorted(cat_filter)}" if cat_filter else "loja inteira"
    if not missing:
        logger.info("Reconciliação %s (%s): nenhum item sumiu do catálogo.", store, scope)
        return 0

    updated = mark_links_unavailable(store, missing)
    logger.info(
        "Reconciliação %s (%s): %s produto(s) marcados como indisponíveis.",
        store,
        scope,
        updated,
    )
    return updated


def require_incremental_schema() -> None:
    """
    Fail-fast só para listing_hash (necessário no skip incremental).
    grupo_produto é opcional: sem ele o upsert segue e o cruzamento de lojas fica off.
    """
    if not is_configured():
        raise RuntimeError(
            "Supabase não configurado (SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY)."
        )

    if is_opto_schema():
        from scraper.utils.supabase_opto import require_opto_schema

        require_opto_schema(SUPABASE_URL, SUPABASE_KEY)
        return

    global _listing_hash_supported, _grupo_produto_supported

    hash_url = f"{SUPABASE_URL}/rest/v1/{TABLE}?select=listing_hash&limit=1"
    hash_resp = requests.get(hash_url, headers=_headers(), timeout=30)
    if hash_resp.status_code in (200, 206):
        _listing_hash_supported = True
    elif _is_missing_column(hash_resp, "listing_hash"):
        raise RuntimeError(
            "Schema incompleto para incremental: falta listing_hash "
            "(rode supabase/migration_listing_hash.sql no SQL Editor)."
        )
    else:
        raise RuntimeError(
            f"Supabase schema check {hash_resp.status_code}: {hash_resp.text[:400]}"
        )

    grupo_url = f"{SUPABASE_URL}/rest/v1/{TABLE}?select=grupo_produto&limit=1"
    grupo_resp = requests.get(grupo_url, headers=_headers(), timeout=30)
    if grupo_resp.status_code in (200, 206):
        _grupo_produto_supported = True
    elif _is_missing_column(grupo_resp, "grupo_produto"):
        _grupo_produto_supported = False
        logger.warning(
            "Coluna grupo_produto ausente — incremental segue sem cruzamento de lojas. "
            "Opcional: rode supabase/migration_grupo_lojas.sql."
        )
    else:
        logger.warning(
            "Não foi possível checar grupo_produto (%s) — seguindo.",
            grupo_resp.status_code,
        )


def count_products_by_store(*, timeout: float = 8.0) -> dict[str, int]:
    """Contagem de produtos disponíveis por loja (service_role)."""
    if not is_configured():
        return {}
    if is_opto_schema():
        from scraper.utils.supabase_opto import count_products_by_store_opto

        return count_products_by_store_opto(SUPABASE_URL, SUPABASE_KEY, timeout=timeout)

    counts: dict[str, int] = {}
    for store in ("kabum", "pichau", "terabyte"):
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{store}&disponivel=eq.true&select=id"
        )
        try:
            resp = requests.get(
                url,
                headers={**_headers(), "Prefer": "count=exact", "Range": "0-0"},
                timeout=timeout,
            )
        except requests.RequestException:
            continue
        if resp.status_code not in (200, 206):
            continue
        cr = resp.headers.get("Content-Range") or ""
        total = 0
        if "/" in cr:
            try:
                total = int(cr.split("/")[-1])
            except ValueError:
                total = 0
        counts[store] = total
    return counts


def fetch_all_product_payloads(loja: str | None = None) -> list[dict]:
    """Payloads atuais (Opto: scraper_latest; flat: tabela produtos)."""
    if not is_configured():
        raise RuntimeError(
            "Supabase não configurado: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY."
        )
    if is_opto_schema():
        from scraper.utils.supabase_opto import fetch_all_payloads_opto

        return fetch_all_payloads_opto(SUPABASE_URL, SUPABASE_KEY, loja)

    out: list[dict] = []
    page = 500
    offset = 0
    while True:
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?select=id,loja,link,categoria,nome_limpo,nome_original,"
            f"especificacoes_padronizadas,marca,modelo"
            f"&limit={page}&offset={offset}"
        )
        if loja:
            url += f"&loja=eq.{quote(str(loja).lower(), safe='')}"
        resp = requests.get(url, headers=_headers(), timeout=120)
        if resp.status_code not in (200, 206):
            raise RuntimeError(f"GET {TABLE} {resp.status_code}: {resp.text[:300]}")
        rows = resp.json() or []
        if not rows:
            break
        for row in rows:
            payload = dict(row)
            out.append(
                {
                    "unique_key": row.get("id"),
                    "loja": row.get("loja"),
                    "link": row.get("link"),
                    "payload": payload,
                }
            )
        if len(rows) < page:
            break
        offset += page
    return out


def patch_product_payloads(updates: list[dict]) -> int:
    """Grava só specs no payload (Opto) ou especificacoes_padronizadas (flat)."""
    if not updates:
        return 0
    if not is_configured():
        raise RuntimeError(
            "Supabase não configurado: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY."
        )
    if is_opto_schema():
        from scraper.utils.supabase_opto import patch_payloads_opto

        return patch_payloads_opto(SUPABASE_URL, SUPABASE_KEY, updates, BATCH_SIZE)

    updated = 0
    for row in updates:
        payload = row.get("payload") or {}
        loja = payload.get("loja") or row.get("loja")
        link = payload.get("link") or row.get("link")
        if not loja or not link:
            continue
        body = {
            "especificacoes_padronizadas": payload.get("especificacoes_padronizadas"),
        }
        if payload.get("marca") is not None:
            body["marca"] = payload["marca"]
        if payload.get("modelo") is not None:
            body["modelo"] = payload["modelo"]
        url = (
            f"{SUPABASE_URL}/rest/v1/{TABLE}"
            f"?loja=eq.{quote(str(loja).lower(), safe='')}"
            f"&link=eq.{quote(_normalize_product_link(link), safe='')}"
        )
        resp = requests.patch(
            url,
            headers=_headers(prefer="return=minimal"),
            json=body,
            timeout=60,
        )
        if resp.status_code not in (200, 204):
            raise RuntimeError(
                f"PATCH specs {resp.status_code}: {resp.text[:400]}"
            )
        updated += 1
    return updated
