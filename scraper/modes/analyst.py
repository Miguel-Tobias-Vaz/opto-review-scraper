"""
Modo analista: varre vitrines, compara listing_hash com o Supabase e gera relatório.

Não abre PDP, não faz upsert e não baixa imagens — só classifica:
  new | changed | unchanged | missing | broken (categoria).
"""
from __future__ import annotations

import json
import logging
import os
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Set

from scraper.browser import BrowserManager, is_page_unavailable, next_page, open_page, scroll_page
from scraper.config.categories import CATEGORIES, CATEGORY_DISPLAY_NAMES
from scraper.config.settings import (
    DATA_DIR,
    MAX_PAGES_BY_STORE,
    MAX_PRODUCTS_PER_PAGE,
    ensure_base_dirs,
    get_store_checkpoint_file,
    get_store_log_file,
    worker_suffix,
)
from scraper.extractors.product_list import extract_product_cards
from scraper.stores import kabum, pichau, terabyte
from scraper.utils.checkpoint import clear_checkpoint, save_checkpoint
from scraper.utils.helpers import _normalize_product_link
from scraper.utils.listing_hash import listing_hash_from_card, listing_hash_match
from scraper.utils.logger import setup_logger
from scraper.utils.supabase_client import fetch_listing_catalog, is_configured

STORE_ADAPTERS = {
    "kabum": kabum,
    "pichau": pichau,
    "terabyte": terabyte,
}

log = logging.getLogger("scraper.analyst")

ANALYST_SLOW_MO = int(os.environ.get("SCRAPER_ANALYST_SLOW_MO", "0"))
ANALYST_MIN_DELAY = float(os.environ.get("SCRAPER_ANALYST_MIN_DELAY", "1.0"))
ANALYST_MAX_DELAY = float(os.environ.get("SCRAPER_ANALYST_MAX_DELAY", "2.5"))
MAX_LOAD_MORE = int(os.environ.get("SCRAPER_MAX_LOAD_MORE", "30"))
_TERABYTE_MORE = "a.btn-pdmore, a.tfv2-more, a[class*='pdmore']"

_DISPLAY_TO_KEY = {
    str(v).strip().lower(): k for k, v in CATEGORY_DISPLAY_NAMES.items()
}


def _normalize_categoria(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    raw = str(value).strip().lower()
    if raw in CATEGORY_DISPLAY_NAMES:
        return raw
    return _DISPLAY_TO_KEY.get(raw, raw)


def _pause() -> None:
    time.sleep(random.uniform(ANALYST_MIN_DELAY, ANALYST_MAX_DELAY))


def get_analyst_file(store_name: str, day: Optional[str] = None) -> str:
    stamp = day or datetime.now().strftime("%Y%m%d")
    return str(Path(DATA_DIR) / f"analyst_{store_name}{worker_suffix()}_{stamp}.json")


def get_analyst_latest_file(store_name: str) -> str:
    return str(Path(DATA_DIR) / f"analyst_{store_name}{worker_suffix()}_latest.json")


def _save(payload: dict, *paths: str) -> None:
    raw = json.dumps(payload, ensure_ascii=False, indent=2)
    for path in paths:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(raw, encoding="utf-8")


def _decision(link: str, listing: dict, catalog: dict[str, dict]) -> str:
    key = _normalize_product_link(link)
    disponivel = not bool(listing.get("esgotado"))
    existing = catalog.get(key)
    if existing is None:
        return "new"
    matches, _upgrade = listing_hash_match(
        str(existing.get("listing_hash") or "") or None,
        listing,
        disponivel=disponivel,
    )
    if matches:
        return "unchanged"
    return "changed"


def _click_load_more(page) -> bool:
    try:
        btn = page.query_selector(_TERABYTE_MORE)
        if not btn or not btn.is_visible():
            return False
        before = page.eval_on_selector_all(
            "a[href*='/produto/']",
            "els => els.length",
        )
        btn.click()
        page.wait_for_timeout(1500)
        after = page.eval_on_selector_all(
            "a[href*='/produto/']",
            "els => els.length",
        )
        return after > before
    except Exception:
        return False


def _scan_category_cards(
    page,
    store_name: str,
    store_module,
    *,
    product_limit: Optional[int],
    on_progress,
) -> dict[str, dict]:
    """Percorre a listagem e devolve link_normalizado → card (último visto)."""
    seen: dict[str, dict] = {}
    max_pages = MAX_PAGES_BY_STORE.get(store_name, 40)
    page_no = 1
    load_more_clicks = 0

    while page_no <= max_pages:
        on_progress(page_no)
        scroll_page(page)
        _pause()

        cards = extract_product_cards(
            page,
            store_module=store_module,
            max_items=None if store_name == "terabyte" else MAX_PRODUCTS_PER_PAGE,
        )
        for card in cards:
            link = card.get("link")
            if not link:
                continue
            key = _normalize_product_link(link)
            if key not in seen:
                seen[key] = card
            if product_limit is not None and len(seen) >= product_limit:
                return seen

        if store_name == "terabyte":
            if load_more_clicks >= MAX_LOAD_MORE or not _click_load_more(page):
                break
            load_more_clicks += 1
        elif not next_page(page, store_module=store_module, current_page_no=page_no):
            break

        page_no += 1
        _pause()

    return seen


def run_analyst(
    store_name: str,
    category_filter: Optional[Set[str]] = None,
    product_limit: Optional[int] = None,
) -> dict:
    """Compara vitrine × Supabase e grava relatório JSON."""
    ensure_base_dirs()
    setup_logger(get_store_log_file(store_name))

    started = time.time()
    day = datetime.now().strftime("%Y%m%d")
    out_file = get_analyst_file(store_name, day)
    latest_file = get_analyst_latest_file(store_name)
    checkpoint_file = get_store_checkpoint_file(store_name)
    clear_checkpoint(checkpoint_file)

    categories = CATEGORIES.get(store_name, {})
    if category_filter:
        categories = {k: v for k, v in categories.items() if k in category_filter}

    # Dedup por URL: se duas chaves apontam ao mesmo path, analisa só a primeira
    seen_urls: set[str] = set()
    unique_categories: dict[str, str] = {}
    for name, url in categories.items():
        if not url:
            continue
        key = url.strip().rstrip("/").lower()
        if key in seen_urls:
            log.info("Analista: pulando %s (URL duplicada de outra categoria)", name)
            continue
        seen_urls.add(key)
        unique_categories[name] = url

    result: dict = {
        "loja": store_name,
        "modo": "analyst",
        "rodado_em": datetime.now().isoformat(timespec="seconds"),
        "concluido": False,
        "resumo": {
            "new": 0,
            "changed": 0,
            "unchanged": 0,
            "missing": 0,
            "broken_categories": [],
            "categorias_ok": 0,
            "cards_vistos": 0,
        },
        "categorias": {},
        "itens": [],
    }
    _save(result, out_file, latest_file)

    if not is_configured():
        log.warning("Supabase não configurado — índice vazio (tudo será 'new').")
        catalog: dict[str, dict] = {}
    else:
        catalog = fetch_listing_catalog(store_name)

    store_module = STORE_ADAPTERS.get(store_name)
    if store_module is None:
        raise ValueError(f"Loja sem adapter: {store_name}")

    log.info(
        "===== %s ANALYST | %d categorias | catalogo=%d =====",
        store_name,
        len(unique_categories),
        len(catalog),
    )

    browser = BrowserManager(store_name, slow_mo=ANALYST_SLOW_MO)
    page = browser.get_page()
    seen_all: set[str] = set()
    scanned_cats: set[str] = set()

    try:
        for category_name, url in unique_categories.items():
            cat_entry = {
                "url": url,
                "status": "ok",
                "erro": None,
                "cards": 0,
                "new": 0,
                "changed": 0,
                "unchanged": 0,
            }
            result["categorias"][category_name] = cat_entry

            def progress(page_no: int, _cat=category_name) -> None:
                save_checkpoint(
                    checkpoint_file=checkpoint_file,
                    store_name=store_name,
                    category_name=_cat,
                    mode="analyst",
                    page_no=page_no,
                    scroll_pass=None,
                    collected_count=result["resumo"]["cards_vistos"],
                )

            log.info("--- analyst | categoria: %s ---", category_name)
            progress(1)
            open_page(page, url, tag=f"{store_name}_{category_name}_analyst")

            unavailable, reason = is_page_unavailable(page)
            if unavailable:
                cat_entry["status"] = "broken"
                cat_entry["erro"] = reason
                result["resumo"]["broken_categories"].append(
                    {"categoria": category_name, "url": url, "erro": reason}
                )
                log.error("Categoria %s broken (%s)", category_name, reason)
                _save(result, out_file, latest_file)
                continue

            cards_by_link = _scan_category_cards(
                page,
                store_name,
                store_module,
                product_limit=product_limit,
                on_progress=progress,
            )

            if not cards_by_link:
                cat_entry["status"] = "broken"
                cat_entry["erro"] = "zero_cards"
                result["resumo"]["broken_categories"].append(
                    {"categoria": category_name, "url": url, "erro": "zero_cards"}
                )
                log.error("Categoria %s broken (0 cards)", category_name)
                _save(result, out_file, latest_file)
                continue

            scanned_cats.add(category_name)
            cat_entry["cards"] = len(cards_by_link)
            result["resumo"]["cards_vistos"] += len(cards_by_link)
            result["resumo"]["categorias_ok"] += 1

            for key, card in cards_by_link.items():
                seen_all.add(key)
                status = _decision(card.get("link") or key, card, catalog)
                cat_entry[status] = cat_entry.get(status, 0) + 1
                result["resumo"][status] = result["resumo"].get(status, 0) + 1

                if status != "unchanged":
                    result["itens"].append(
                        {
                            "link": card.get("link") or key,
                            "categoria": category_name,
                            "status": status,
                            "nome": card.get("nome"),
                            "preco": card.get("preco"),
                            "preco_sem_desconto": card.get("preco_sem_desconto"),
                            "imagem_url": card.get("imagem_url"),
                            "disponivel": not bool(card.get("esgotado")),
                        }
                    )

            log.info(
                "%s | %s: cards=%d new=%d changed=%d unchanged=%d",
                store_name,
                category_name,
                cat_entry["cards"],
                cat_entry["new"],
                cat_entry["changed"],
                cat_entry["unchanged"],
            )
            _save(result, out_file, latest_file)
            _pause()

        # Missing: no banco (disponível) na(s) categoria(s) varrida(s) e não visto
        if scanned_cats and catalog:
            for key, meta in catalog.items():
                if meta.get("disponivel") is False:
                    continue
                cat = _normalize_categoria(meta.get("categoria"))
                if scanned_cats and cat and cat not in scanned_cats:
                    continue
                if not cat and category_filter:
                    # Sem categoria no banco: só conta missing em varredura completa
                    continue
                if key in seen_all:
                    continue
                result["resumo"]["missing"] += 1
                result["itens"].append(
                    {
                        "link": meta.get("link") or key,
                        "categoria": cat or None,
                        "status": "missing",
                        "nome": meta.get("nome"),
                        "preco": meta.get("preco"),
                    }
                )

    finally:
        try:
            browser.close()
        except Exception:
            pass

    result["concluido"] = True
    result["duracao_seg"] = round(time.time() - started, 1)
    _save(result, out_file, latest_file)
    clear_checkpoint(checkpoint_file)

    r = result["resumo"]
    log.info(
        "===== %s ANALYST concluido: new=%d changed=%d unchanged=%d missing=%d "
        "broken=%d (%.1fs) =====",
        store_name,
        r["new"],
        r["changed"],
        r["unchanged"],
        r["missing"],
        len(r["broken_categories"]),
        result["duracao_seg"],
    )
    print(
        f"[analyst] {store_name}: new={r['new']} changed={r['changed']} "
        f"unchanged={r['unchanged']} missing={r['missing']} "
        f"broken={len(r['broken_categories'])} ({result['duracao_seg']}s)"
    )
    return result
