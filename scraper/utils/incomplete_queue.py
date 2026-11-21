"""Fila de produtos com specs incompletas (cicatrização) — local + Supabase."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import requests

from scraper.config.settings import DATA_DIR, ensure_base_dirs, worker_suffix
from scraper.utils.helpers import _normalize_product_link

logger = logging.getLogger(__name__)


def incomplete_queue_path(store_name: str) -> Path:
    return Path(DATA_DIR) / f"incomplete_specs_{store_name}{worker_suffix()}.json"


def load_incomplete_links(store_name: str) -> set[str]:
    return set(load_incomplete_entries(store_name).keys())


def load_incomplete_entries(store_name: str, *, local_only: bool = False) -> dict[str, dict]:
    """Mescla arquivo local + Supabase (se configurado). local_only ignora o remoto."""
    local = _load_local(store_name)
    if local_only:
        return local
    remote = _fetch_remote(store_name)
    merged = dict(remote)
    merged.update(local)
    return merged


def _load_local(store_name: str) -> dict[str, dict]:
    path = incomplete_queue_path(store_name)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    raw = data.get("links") or {}
    return {_normalize_product_link(k): v for k, v in raw.items()}


def _save_local(store_name: str, links: dict[str, dict]) -> None:
    ensure_base_dirs()
    path = incomplete_queue_path(store_name)
    payload = {
        "loja": store_name,
        "atualizado_em": datetime.now().isoformat(timespec="seconds"),
        "total": len(links),
        "links": links,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _supabase() -> tuple[str, str] | None:
    try:
        from scraper.utils.supabase_client import SUPABASE_KEY, SUPABASE_URL, is_configured
    except Exception:
        return None
    if not is_configured():
        return None
    return SUPABASE_URL.rstrip("/"), SUPABASE_KEY  # type: ignore[return-value]


def _fetch_remote(store_name: str) -> dict[str, dict]:
    cfg = _supabase()
    if not cfg:
        return {}
    url, key = cfg
    store = store_name.strip().lower()
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    out: dict[str, dict] = {}
    try:
        resp = requests.get(
            f"{url}/rest/v1/scraper_quarantine"
            f"?loja=eq.{quote(store)}&select=id,link,categoria,motivo,marcado_em",
            headers=headers,
            timeout=30,
        )
    except requests.RequestException as e:
        logger.warning("Quarentena GET falhou: %s", e)
        return {}
    if resp.status_code == 404 or "scraper_quarantine" in (resp.text or "") and resp.status_code >= 400:
        # tabela ainda não criada
        if resp.status_code not in (200, 206):
            logger.warning(
                "Quarentena remota indisponível (%s). Rode migration_scraper_quarantine.sql",
                resp.status_code,
            )
            return {}
    if resp.status_code not in (200, 206):
        logger.warning("Quarentena GET %s: %s", resp.status_code, resp.text[:200])
        return {}
    for row in resp.json() or []:
        link = _normalize_product_link(row.get("link") or "")
        if not link:
            continue
        out[link] = {
            "link": link,
            "categoria": row.get("categoria"),
            "motivo": row.get("motivo") or "specs_incompletas",
            "marcado_em": row.get("marcado_em"),
        }
    return out


def _upsert_remote(store_name: str, entry: dict) -> None:
    cfg = _supabase()
    if not cfg:
        return
    url, key = cfg
    loja = store_name.strip().lower()
    link = _normalize_product_link(entry.get("link") or "")
    if not link:
        return
    row = {
        "id": f"{loja}|{link}",
        "loja": loja,
        "link": link,
        "categoria": entry.get("categoria"),
        "motivo": entry.get("motivo") or "specs_incompletas",
        "marcado_em": entry.get("marcado_em") or datetime.now().isoformat(),
    }
    try:
        resp = requests.post(
            f"{url}/rest/v1/scraper_quarantine?on_conflict=id",
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=minimal",
            },
            json=[row],
            timeout=30,
        )
        if resp.status_code not in (200, 201, 204):
            logger.warning("Quarentena upsert %s: %s", resp.status_code, resp.text[:200])
    except requests.RequestException as e:
        logger.warning("Quarentena upsert falhou: %s", e)


def _delete_remote(store_name: str, link: str) -> None:
    cfg = _supabase()
    if not cfg:
        return
    url, key = cfg
    loja = store_name.strip().lower()
    key_id = f"{loja}|{_normalize_product_link(link)}"
    try:
        resp = requests.delete(
            f"{url}/rest/v1/scraper_quarantine?id=eq.{quote(key_id)}",
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
            timeout=30,
        )
        if resp.status_code not in (200, 204):
            logger.warning("Quarentena delete %s: %s", resp.status_code, resp.text[:200])
    except requests.RequestException as e:
        logger.warning("Quarentena delete falhou: %s", e)


def mark_incomplete(
    store_name: str,
    link: str,
    *,
    categoria: Optional[str] = None,
    motivo: str = "specs_incompletas",
) -> None:
    key = _normalize_product_link(link)
    if not key:
        return
    entries = _load_local(store_name)
    meta = {
        "link": key,
        "categoria": categoria,
        "motivo": motivo,
        "marcado_em": datetime.now().isoformat(timespec="seconds"),
    }
    entries[key] = meta
    _save_local(store_name, entries)
    _upsert_remote(store_name, meta)
    logger.info("Quarentena specs: +%s (%s)", key, store_name)


def clear_incomplete(store_name: str, link: str) -> None:
    key = _normalize_product_link(link)
    entries = _load_local(store_name)
    if key in entries:
        del entries[key]
        _save_local(store_name, entries)
    _delete_remote(store_name, key)
    logger.info("Quarentena specs: -%s (%s)", key, store_name)


def replace_local_queue(store_name: str, entries: dict[str, dict]) -> None:
    """Substitui o arquivo local da quarentena (não mexe no remoto)."""
    normalized = {
        _normalize_product_link(k): v
        for k, v in (entries or {}).items()
        if _normalize_product_link(k)
    }
    _save_local(store_name, normalized)
    """Puxa Supabase → arquivo local (CI heal)."""
    remote = _fetch_remote(store_name)
    local = _load_local(store_name)
    merged = {**local, **remote}
    _save_local(store_name, merged)
    return len(merged)
