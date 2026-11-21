"""
Adapter Supabase para o schema Opto original (produtos + precos + scraper_latest).

Ativado por padrão (SUPABASE_SCHEMA=opto). Use SUPABASE_SCHEMA=flat só no legado.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict
from urllib.parse import quote

import requests

from scraper.utils.helpers import _normalize_product_link
from scraper.utils.listing_hash import compute_listing_hash

logger = logging.getLogger(__name__)

LOJA_LABEL = {"kabum": "Kabum", "pichau": "Pichau", "terabyte": "Terabyte"}


def _label(loja: str | None) -> str:
    return LOJA_LABEL.get(str(loja or "").lower(), str(loja or "").title())


def _unique_key(loja: str, link: str) -> str:
    return f"{str(loja).lower()}|{_normalize_product_link(link)}"


def fetch_listing_index_opto(url: str, key: str, loja: str) -> Dict[str, str]:
    """Mapa link → listing_hash a partir de scraper_latest."""
    store = str(loja).strip().lower()
    label = _label(store)
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
    }
    index: Dict[str, str] = {}
    page = 1000
    offset = 0
    while True:
        endpoint = (
            f"{url}/rest/v1/scraper_latest"
            f"?nome_loja=eq.{quote(label)}"
            f"&select=url_produto,payload,preco,nome"
            f"&limit={page}&offset={offset}"
        )
        resp = requests.get(endpoint, headers=headers, timeout=60)
        if resp.status_code not in (200, 206):
            raise RuntimeError(f"Opto GET scraper_latest {resp.status_code}: {resp.text[:300]}")
        rows = resp.json() or []
        if not rows:
            break
        for row in rows:
            link = row.get("url_produto")
            if not link:
                continue
            payload = row.get("payload") or {}
            h = None
            if isinstance(payload, dict):
                h = payload.get("listing_hash")
            if not h:
                h = compute_listing_hash(
                    row.get("nome") or (payload.get("nome_limpo") if isinstance(payload, dict) else None),
                    row.get("preco"),
                    payload.get("preco_sem_desconto") if isinstance(payload, dict) else None,
                    bool(payload.get("disponivel", True)) if isinstance(payload, dict) else True,
                )
            index[_normalize_product_link(link)] = str(h)
        if len(rows) < page:
            break
        offset += page
    logger.info("Índice Opto %s: %s produtos", store, len(index))
    return index


def fetch_listing_catalog_opto(url: str, key: str, loja: str) -> Dict[str, dict]:
    """Mapa link → meta (hash, categoria, disponivel) a partir de scraper_latest."""
    store = str(loja).strip().lower()
    label = _label(store)
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
    }
    catalog: Dict[str, dict] = {}
    page = 1000
    offset = 0
    while True:
        endpoint = (
            f"{url}/rest/v1/scraper_latest"
            f"?nome_loja=eq.{quote(label)}"
            f"&select=url_produto,payload,preco,nome,categoria"
            f"&limit={page}&offset={offset}"
        )
        resp = requests.get(endpoint, headers=headers, timeout=60)
        if resp.status_code not in (200, 206):
            raise RuntimeError(
                f"Opto GET catalog scraper_latest {resp.status_code}: {resp.text[:300]}"
            )
        rows = resp.json() or []
        if not rows:
            break
        for row in rows:
            link = row.get("url_produto")
            if not link:
                continue
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            h = payload.get("listing_hash")
            if not h:
                h = compute_listing_hash(
                    row.get("nome") or payload.get("nome_limpo"),
                    row.get("preco"),
                    payload.get("preco_sem_desconto"),
                    bool(payload.get("disponivel", True)),
                )
            cat = str(payload.get("categoria") or "").strip().lower()
            if not cat:
                # display name na coluna; tenta mapear depois no analyst por chave
                cat = str(row.get("categoria") or "").strip().lower() or None
            catalog[_normalize_product_link(link)] = {
                "listing_hash": str(h),
                "categoria": cat,
                "disponivel": bool(payload.get("disponivel", True)),
                "nome": row.get("nome") or payload.get("nome_limpo"),
                "preco": row.get("preco"),
                "link": link,
            }
        if len(rows) < page:
            break
        offset += page
    logger.info("Catálogo Opto %s: %s produtos", store, len(catalog))
    return catalog


def patch_listing_fields_opto(
    url: str, key: str, products: list[dict], batch_size: int = 100
) -> int:
    """
    Patch cirúrgico: atualiza scraper_latest (preço/payload listagem) + precos.
    Não cria produto novo — só atualiza linhas existentes por unique_key / url.
    """
    if not products:
        return 0
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    updated = 0
    for i in range(0, len(products), batch_size):
        chunk = [p for p in products[i : i + batch_size] if p.get("link") and p.get("loja")]
        for item in chunk:
            loja = str(item.get("loja")).lower()
            link = _normalize_product_link(item.get("link"))
            uk = _unique_key(loja, link)
            seen = item.get("coletado_em") or datetime.now().isoformat()
            # Busca payload atual para merge raso (preserva specs no payload)
            get_resp = requests.get(
                f"{url}/rest/v1/scraper_latest?unique_key=eq.{quote(uk)}&select=payload,preco",
                headers={"apikey": key, "Authorization": f"Bearer {key}"},
                timeout=30,
            )
            if get_resp.status_code not in (200, 206):
                logger.warning(
                    "Opto patch: GET scraper_latest falhou %s para %s",
                    get_resp.status_code,
                    link,
                )
                continue
            rows = get_resp.json() or []
            if not rows:
                logger.warning("Opto patch: produto inexistente, skip %s", link)
                continue
            old_payload = rows[0].get("payload") if isinstance(rows[0].get("payload"), dict) else {}
            new_payload = dict(old_payload)
            for field in (
                "nome_original",
                "nome_limpo",
                "preco",
                "preco_sem_desconto",
                "tem_desconto",
                "desconto_percentual",
                "imagem_url",
                "disponivel",
                "listing_hash",
                "categoria",
                "categoria_display",
                "coletado_em",
            ):
                if item.get(field) is not None:
                    new_payload[field] = item.get(field)
            patch_latest = {
                "nome": item.get("nome_limpo") or item.get("nome_original") or old_payload.get("nome_limpo"),
                "preco": item.get("preco"),
                "payload": new_payload,
                "last_seen_at": seen,
            }
            if item.get("categoria_display") or item.get("categoria"):
                patch_latest["categoria"] = item.get("categoria_display") or item.get("categoria")
            patch_latest = {k: v for k, v in patch_latest.items() if v is not None}
            pr = requests.patch(
                f"{url}/rest/v1/scraper_latest?unique_key=eq.{quote(uk)}",
                headers=headers,
                json=patch_latest,
                timeout=60,
            )
            if pr.status_code not in (200, 204):
                raise RuntimeError(
                    f"Opto PATCH scraper_latest {pr.status_code}: {pr.text[:400]}"
                )
            price_patch = {
                "preco": item.get("preco"),
                "data_ultima_verificacao": seen,
            }
            price_patch = {k: v for k, v in price_patch.items() if v is not None}
            pr2 = requests.patch(
                f"{url}/rest/v1/precos?url_produto=eq.{quote(link, safe='')}",
                headers=headers,
                json=price_patch,
                timeout=60,
            )
            if pr2.status_code not in (200, 204):
                logger.warning(
                    "Opto patch precos falhou %s: %s", pr2.status_code, pr2.text[:200]
                )
            updated += 1
    if updated:
        logger.info("Opto patch listagem: %s produtos", updated)
    return updated


def upsert_products_opto(url: str, key: str, products: list[dict], batch_size: int = 100) -> int:
    """
    Atualiza scraper_latest + precos (e campos básicos do produto se já existir).
    Não cria fabricante/categoria novos em runtime (migração já populou o catálogo).
    """
    if not products:
        return 0
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    imported = 0
    for i in range(0, len(products), batch_size):
        chunk = [p for p in products[i : i + batch_size] if p.get("link") and p.get("loja")]
        if not chunk:
            continue
        latest_rows = []
        for item in chunk:
            loja = str(item.get("loja")).lower()
            link = _normalize_product_link(item.get("link"))
            nome = item.get("nome_limpo") or item.get("nome_original") or item.get("nome")
            seen = item.get("coletado_em") or datetime.now().isoformat()
            latest_rows.append(
                {
                    "unique_key": _unique_key(loja, link),
                    "nome_loja": _label(loja),
                    "url_produto": link,
                    "nome": nome,
                    "categoria": item.get("categoria_display") or item.get("categoria"),
                    "preco": item.get("preco"),
                    "payload": item,
                    "last_seen_at": seen,
                }
            )
        resp = requests.post(
            f"{url}/rest/v1/scraper_latest?on_conflict=unique_key",
            headers=headers,
            json=latest_rows,
            timeout=120,
        )
        if resp.status_code not in (200, 201, 204):
            # unique_key pode não ter constraint nomeada — tenta sem on_conflict
            resp = requests.post(
                f"{url}/rest/v1/scraper_latest",
                headers={
                    **headers,
                    "Prefer": "resolution=merge-duplicates,return=minimal",
                },
                json=latest_rows,
                timeout=120,
            )
            if resp.status_code not in (200, 201, 204):
                raise RuntimeError(f"Opto upsert scraper_latest {resp.status_code}: {resp.text[:400]}")

        # patch precos por url
        for item in chunk:
            link = _normalize_product_link(item.get("link"))
            patch = {
                "preco": item.get("preco"),
                "data_ultima_verificacao": item.get("coletado_em")
                or datetime.now().isoformat(),
            }
            patch = {k: v for k, v in patch.items() if v is not None}
            pr = requests.patch(
                f"{url}/rest/v1/precos?url_produto=eq.{quote(link, safe='')}",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "Prefer": "return=minimal",
                },
                json=patch,
                timeout=60,
            )
            if pr.status_code not in (200, 204):
                logger.warning("Opto patch precos falhou %s: %s", pr.status_code, pr.text[:200])
        imported += len(chunk)
    logger.info("Upsert Opto: %s produtos", imported)
    return imported


def count_products_by_store_opto(url: str, key: str, *, timeout: float = 8.0) -> dict[str, int]:
    counts: dict[str, int] = {}
    for store, label in LOJA_LABEL.items():
        endpoint = f"{url}/rest/v1/precos?nome_loja=eq.{quote(label)}&select=id_preco"
        try:
            resp = requests.get(
                endpoint,
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {key}",
                    "Prefer": "count=exact",
                    "Range": "0-0",
                },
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


def require_opto_schema(url: str, key: str) -> None:
    resp = requests.get(
        f"{url}/rest/v1/scraper_latest?select=unique_key&limit=1",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=30,
    )
    if resp.status_code not in (200, 206):
        raise RuntimeError(
            f"Schema Opto incompleto (scraper_latest): {resp.status_code} {resp.text[:300]}"
        )


def _auth_headers(key: str, *, prefer: str | None = None) -> dict:
    h = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if prefer:
        h["Prefer"] = prefer
    return h


def _in_urls(urls: list[str]) -> str:
    # PostgREST: in.("a","b")
    escaped = ",".join(f'"{u.replace(chr(34), chr(34) * 2)}"' for u in urls)
    return f"in.({escaped})"


def mark_links_unavailable_opto(
    url: str, key: str, loja: str, links: set[str] | list[str], *, batch_size: int = 50
) -> int:
    """
    Marca disponivel=false no payload de scraper_latest (Opto não tem coluna disponivel).
    """
    store = str(loja).strip().lower()
    label = _label(store)
    targets = sorted({_normalize_product_link(link) for link in links if link})
    if not targets:
        return 0

    updated = 0
    headers_get = _auth_headers(key)
    headers_patch = _auth_headers(key, prefer="return=minimal")

    for i in range(0, len(targets), batch_size):
        chunk = targets[i : i + batch_size]
        endpoint = (
            f"{url}/rest/v1/scraper_latest"
            f"?nome_loja=eq.{quote(label)}"
            f"&url_produto={_in_urls(chunk)}"
            f"&select=unique_key,url_produto,nome,categoria,preco,payload"
        )
        resp = requests.get(endpoint, headers=headers_get, timeout=60)
        if resp.status_code not in (200, 206):
            raise RuntimeError(
                f"Opto GET scraper_latest indisponivel {resp.status_code}: {resp.text[:400]}"
            )
        rows = resp.json() or []
        for row in rows:
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            if payload.get("disponivel") is False:
                continue
            new_payload = dict(payload)
            new_payload["disponivel"] = False
            # Recalcula hash com estoque falso para o incremental não “ressuscitar”
            new_payload["listing_hash"] = compute_listing_hash(
                new_payload.get("nome_limpo") or row.get("nome"),
                new_payload.get("preco")
                if new_payload.get("preco") is not None
                else row.get("preco"),
                new_payload.get("preco_sem_desconto"),
                False,
            )
            patch = {"payload": new_payload}
            uk = row.get("unique_key")
            link = row.get("url_produto")
            if uk:
                patch_url = f"{url}/rest/v1/scraper_latest?unique_key=eq.{quote(str(uk), safe='')}"
            elif link:
                patch_url = (
                    f"{url}/rest/v1/scraper_latest"
                    f"?nome_loja=eq.{quote(label)}"
                    f"&url_produto=eq.{quote(link, safe='')}"
                )
            else:
                continue
            pr = requests.patch(patch_url, headers=headers_patch, json=patch, timeout=60)
            if pr.status_code not in (200, 204):
                raise RuntimeError(
                    f"Opto PATCH payload indisponivel {pr.status_code}: {pr.text[:400]}"
                )
            updated += 1

    if updated:
        logger.info(
            "Estoque Opto %s: %s link(s) esgotado(s) marcados no payload.",
            store,
            updated,
        )
    return updated


def mark_missing_unavailable_opto(
    url: str,
    key: str,
    loja: str,
    seen_links: set[str],
    categories: set[str] | list[str] | None = None,
) -> int:
    """
    Marca indisponível no payload os anúncios da loja que não apareceram nesta execução.
    """
    store = str(loja).strip().lower()
    label = _label(store)
    seen = {_normalize_product_link(link) for link in seen_links if link}
    if not seen:
        logger.warning(
            "Reconciliação Opto ignorada para %s: nenhum link visto.",
            store,
        )
        return 0

    cat_filter = {str(c).strip().lower() for c in (categories or []) if str(c).strip()}
    available: list[str] = []
    page_size = 1000
    offset = 0
    headers = _auth_headers(key)

    while True:
        endpoint = (
            f"{url}/rest/v1/scraper_latest"
            f"?nome_loja=eq.{quote(label)}"
            f"&select=url_produto,categoria,payload"
            f"&order=url_produto.asc"
            f"&limit={page_size}&offset={offset}"
        )
        resp = requests.get(endpoint, headers=headers, timeout=60)
        if resp.status_code not in (200, 206):
            raise RuntimeError(
                f"Opto GET disponiveis {resp.status_code}: {resp.text[:400]}"
            )
        rows = resp.json() or []
        if not rows:
            break
        for row in rows:
            link = row.get("url_produto")
            if not link:
                continue
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            if payload.get("disponivel") is False:
                continue
            if cat_filter:
                cat_key = str(payload.get("categoria") or "").strip().lower()
                if cat_key not in cat_filter:
                    continue
            available.append(_normalize_product_link(link))
        if len(rows) < page_size:
            break
        offset += page_size

    missing = [link for link in available if link not in seen]
    scope = f"categorias={sorted(cat_filter)}" if cat_filter else "loja inteira"
    if not missing:
        logger.info(
            "Reconciliação Opto %s (%s): nenhum item sumiu do catálogo.",
            store,
            scope,
        )
        return 0

    updated = mark_links_unavailable_opto(url, key, store, missing)
    logger.info(
        "Reconciliação Opto %s (%s): %s produto(s) marcados como indisponíveis.",
        store,
        scope,
        updated,
    )
    return updated


_LOJA_FROM_LABEL = {v.lower(): k for k, v in LOJA_LABEL.items()}


def fetch_all_payloads_opto(
    url: str, key: str, loja: str | None = None
) -> list[dict]:
    """Lista unique_key + payload de scraper_latest (paginado)."""
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
    }
    out: list[dict] = []
    page = 500
    offset = 0
    while True:
        endpoint = (
            f"{url}/rest/v1/scraper_latest"
            f"?select=unique_key,nome_loja,url_produto,payload"
        )
        if loja:
            endpoint += f"&nome_loja=eq.{quote(_label(loja))}"
        endpoint += f"&limit={page}&offset={offset}"
        resp = requests.get(endpoint, headers=headers, timeout=120)
        if resp.status_code not in (200, 206):
            raise RuntimeError(
                f"Opto GET payloads scraper_latest {resp.status_code}: {resp.text[:300]}"
            )
        rows = resp.json() or []
        if not rows:
            break
        for row in rows:
            payload = row.get("payload")
            if not isinstance(payload, dict):
                continue
            label = str(row.get("nome_loja") or "").strip().lower()
            store = _LOJA_FROM_LABEL.get(label) or payload.get("loja")
            out.append(
                {
                    "unique_key": row.get("unique_key"),
                    "loja": store,
                    "link": row.get("url_produto") or payload.get("link"),
                    "payload": payload,
                }
            )
        if len(rows) < page:
            break
        offset += page
    logger.info("Opto payloads: %s linhas", len(out))
    return out


def patch_payloads_opto(url: str, key: str, items: list[dict], batch_size: int = 80) -> int:
    """Atualiza só a coluna payload por unique_key. Não toca last_seen_at / nome_loja."""
    _ = batch_size
    if not items:
        return 0
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    updated = 0
    for row in items:
        uk = row.get("unique_key")
        payload = row.get("payload")
        if not uk or not isinstance(payload, dict):
            continue
        resp = requests.patch(
            f"{url}/rest/v1/scraper_latest?unique_key=eq.{quote(str(uk), safe='')}",
            headers=headers,
            json={"payload": payload},
            timeout=60,
        )
        if resp.status_code not in (200, 204):
            raise RuntimeError(
                f"Opto PATCH payload {resp.status_code}: {resp.text[:400]}"
            )
        updated += 1
    logger.info("Opto payloads atualizados: %s", updated)
    return updated
