"""Fila dirigida a partir do relatório do modo analyst."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from scraper.config.settings import DATA_DIR
from scraper.utils.helpers import _normalize_product_link

logger = logging.getLogger(__name__)

DIRECTED_STATUSES = frozenset({"new", "changed"})
MISSING_STATUS = "missing"


@dataclass
class DirectedQueue:
    path: str
    loja: str
    links: set[str] = field(default_factory=set)
    by_status: dict[str, str] = field(default_factory=dict)
    items: dict[str, dict] = field(default_factory=dict)
    categories: set[str] = field(default_factory=set)
    missing_links: set[str] = field(default_factory=set)
    resumo: dict = field(default_factory=dict)

    def __contains__(self, link: str) -> bool:
        return _normalize_product_link(link) in self.links

    @property
    def empty(self) -> bool:
        return not self.links and not self.missing_links

    def status_for(self, link: str) -> Optional[str]:
        return self.by_status.get(_normalize_product_link(link))

    def item_for(self, link: str) -> dict:
        return self.items.get(_normalize_product_link(link)) or {}


def resolve_analyst_report_path(store_name: str, raw: str) -> Path:
    """
    Resolve caminho do relatório.
    Aceita path absoluto/relativo, ou 'latest' / 'auto' → analyst_<loja>_latest.json.
    """
    token = (raw or "").strip()
    if not token or token.lower() in ("latest", "auto", "ultimo", "último"):
        latest = Path(DATA_DIR) / f"analyst_{store_name}_latest.json"
        if latest.is_file():
            return latest
        candidates = sorted(
            Path(DATA_DIR).glob(f"analyst_{store_name}_*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not candidates:
            raise FileNotFoundError(
                f"Nenhum relatório analyst encontrado em {DATA_DIR} para {store_name}."
            )
        return candidates[0]

    path = Path(token)
    if not path.is_file():
        alt = Path(DATA_DIR) / token
        if alt.is_file():
            return alt
        raise FileNotFoundError(f"Relatório analyst não encontrado: {token}")
    return path


def load_directed_queue(store_name: str, raw_path: str) -> DirectedQueue:
    path = resolve_analyst_report_path(store_name, raw_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    loja = str(data.get("loja") or store_name).strip().lower()
    if loja and loja != store_name.strip().lower():
        logger.warning(
            "Relatório analyst é da loja %s, execução é %s — seguindo mesmo assim.",
            loja,
            store_name,
        )

    links: set[str] = set()
    by_status: dict[str, str] = {}
    items: dict[str, dict] = {}
    categories: set[str] = set()
    missing_links: set[str] = set()

    for item in data.get("itens") or []:
        status = str(item.get("status") or "").strip().lower()
        link = item.get("link")
        if not link:
            continue
        key = _normalize_product_link(link)
        cat = str(item.get("categoria") or "").strip().lower()
        if status == MISSING_STATUS:
            missing_links.add(key)
            if cat:
                categories.add(cat)
            continue
        if status not in DIRECTED_STATUSES:
            continue
        links.add(key)
        by_status[key] = status
        items[key] = dict(item)
        if cat:
            categories.add(cat)

    # Fallback: categorias com new/changed no resumo por categoria
    for cat, entry in (data.get("categorias") or {}).items():
        if not isinstance(entry, dict):
            continue
        if (entry.get("new") or 0) > 0 or (entry.get("changed") or 0) > 0:
            categories.add(str(cat).strip().lower())

    queue = DirectedQueue(
        path=str(path),
        loja=loja or store_name,
        links=links,
        by_status=by_status,
        items=items,
        categories=categories,
        missing_links=missing_links,
        resumo=dict(data.get("resumo") or {}),
    )
    logger.info(
        "Fila dirigida: %s | work=%d missing=%d | categorias=%s | new=%s changed=%s",
        path.name,
        len(queue.links),
        len(queue.missing_links),
        sorted(queue.categories) or "—",
        queue.resumo.get("new"),
        queue.resumo.get("changed"),
    )
    return queue
