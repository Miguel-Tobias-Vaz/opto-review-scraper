"""
Varredura de listagem sem coletar produtos.

inventory  abre uma página por categoria e lê o total que a própria loja anuncia
           ("1112 resultados", "323 produtos") + a última página da paginação.
           É o plano de coleta: rápido, alguns segundos por categoria.

scanner    percorre a listagem inteira (paginação da Pichau por clique, "ver mais"
           do Terabyte), confere o total item a item e mede quantos dados cada
           loja entrega — cobertura dos campos do card e amostra de PDPs.

O resultado vai para scraper/data/inventory_<loja>.json e é gravado a cada
categoria concluída, para o dashboard acompanhar em tempo real.
"""
from __future__ import annotations

import json
import logging
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Set

from scraper.browser import BrowserManager, is_page_unavailable, next_page, open_page, scroll_page
from scraper.config.categories import CATEGORIES
from scraper.config.settings import (
    DATA_DIR,
    MAX_PAGES_BY_STORE,
    MAX_PRODUCTS_PER_PAGE,
    ensure_base_dirs,
    get_store_checkpoint_file,
    get_store_log_file,
    worker_suffix,
)
from scraper.extractors.pdp_fetch import fetch_product_details_with_retry
from scraper.extractors.product_list import extract_listing_links, extract_product_cards
from scraper.stores import kabum, pichau, terabyte
from scraper.utils.checkpoint import clear_checkpoint, save_checkpoint
from scraper.utils.logger import setup_logger

STORE_ADAPTERS = {
    "kabum": kabum,
    "pichau": pichau,
    "terabyte": terabyte,
}

log = logging.getLogger("scraper.inventory")

# Campos que um card de vitrine pode trazer
LISTING_FIELDS = ("nome", "preco", "preco_sem_desconto", "imagem_url", "link")

# A varredura só lê a listagem (sem clique em produto), então usa ritmo mais
# rápido que a coleta: sem slow_mo e com pausas curtas entre páginas.
INVENTORY_SLOW_MO = int(os.environ.get("SCRAPER_INVENTORY_SLOW_MO", "0"))
INVENTORY_MIN_DELAY = float(os.environ.get("SCRAPER_INVENTORY_MIN_DELAY", "1.2"))
INVENTORY_MAX_DELAY = float(os.environ.get("SCRAPER_INVENTORY_MAX_DELAY", "2.8"))

# Limite de cliques em "ver mais produtos" (Terabyte) por categoria no scanner
MAX_LOAD_MORE = int(os.environ.get("SCRAPER_MAX_LOAD_MORE", "30"))
# Quantas PDPs por categoria o scanner abre para medir a riqueza de specs
SCANNER_PDP_SAMPLE = int(os.environ.get("SCRAPER_SCANNER_SAMPLE", "3"))

_TOTAL_RE = re.compile(r"([\d][\d\.\s]*)\s*(resultados?|produtos?|itens)", re.I)
_PAGE_LABEL_RE = re.compile(r"(\d+)\s*$")
_TERABYTE_MORE = "a.btn-pdmore, a.tfv2-more, a[class*='pdmore']"


def _pause() -> None:
    time.sleep(random.uniform(INVENTORY_MIN_DELAY, INVENTORY_MAX_DELAY))


def get_inventory_file(store_name: str) -> str:
    return str(Path(DATA_DIR) / f"inventory_{store_name}{worker_suffix()}.json")


def read_announced_total(page) -> Optional[int]:
    """
    Total que a própria vitrine informa ("1112 resultados", "323 produtos").

    Pega o maior número encontrado: o texto da página também traz coisas como
    "0 produto" (carrinho), que não são o total da categoria.
    """
    try:
        texto = page.eval_on_selector("body", "el => el.innerText || ''")
    except Exception:
        return None

    valores = []
    for match in _TOTAL_RE.finditer(texto or ""):
        raw = re.sub(r"[^\d]", "", match.group(1))
        if raw:
            valores.append(int(raw))
    return max(valores) if valores else None


def read_last_page(page) -> Optional[int]:
    """Última página anunciada pela paginação (aria-label do MUI ou href ?page=N)."""
    numeros = []
    try:
        labels = page.eval_on_selector_all(
            "[aria-label^='Go to page'], [aria-label^='Ir para a página']",
            "els => els.map(e => e.getAttribute('aria-label'))",
        )
        for label in labels or []:
            m = _PAGE_LABEL_RE.search(label or "")
            if m:
                numeros.append(int(m.group(1)))
    except Exception:
        pass

    try:
        hrefs = page.eval_on_selector_all(
            "a[href*='page='], a[href*='pagina=']",
            "els => els.map(e => e.getAttribute('href'))",
        )
        for href in hrefs or []:
            m = re.search(r"(?:page|pagina)=(\d+)", href or "", re.I)
            if m:
                numeros.append(int(m.group(1)))
    except Exception:
        pass

    return max(numeros) if numeros else None


def _click_load_more(page) -> bool:
    """Terabyte: carrega o próximo lote de produtos. False quando não há mais."""
    try:
        el = page.query_selector(_TERABYTE_MORE)
        if not el or not el.is_visible():
            return False
        antes = page.eval_on_selector_all("a[href*='/produto/']", "els => els.length")
        el.scroll_into_view_if_needed()
        el.click(timeout=7000)
        deadline = time.time() + 15
        while time.time() < deadline:
            time.sleep(0.6)
            depois = page.eval_on_selector_all("a[href*='/produto/']", "els => els.length")
            if depois > antes:
                return True
        return False
    except Exception as e:
        log.warning("Falha no 'ver mais produtos': %s", e)
        return False


def _empty_entry(deep: bool) -> dict:
    entry = {
        "itens": 0,
        "itens_anunciados": None,
        "itens_contados": 0,
        "paginas": 0,
        "esgotados": 0,
        "erro": None,
    }
    if deep:
        entry["campos"] = {f: 0 for f in LISTING_FIELDS}
        entry["specs"] = {"amostras": 0, "media_campos": 0.0, "chaves": {}}
    return entry


def _count_fields(entry: dict, card: dict) -> None:
    for field in LISTING_FIELDS:
        if card.get(field) not in (None, "", []):
            entry["campos"][field] += 1


def _save(result: dict, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


def _sample_pdps(detail_page, store_module, links: list, entry: dict, tag: str) -> None:
    """Abre algumas PDPs só para medir quantos campos a loja entrega."""
    total_campos = 0
    ok = 0
    for i, link in enumerate(links[:SCANNER_PDP_SAMPLE], start=1):
        try:
            details, _retries = fetch_product_details_with_retry(
                detail_page, store_module, link, tag=f"{tag}_scan{i:02d}"
            )
        except Exception as e:
            log.warning("Scanner: falha na PDP %s: %s", link, e)
            continue
        if not details:
            continue

        specs = details.get("especificacoes") or {}
        chaves = [k for k, v in specs.items() if v not in (None, "", [], {})]
        for k in chaves:
            entry["specs"]["chaves"][k] = entry["specs"]["chaves"].get(k, 0) + 1
        total_campos += len(chaves)
        ok += 1
        _pause()

    entry["specs"]["amostras"] = ok
    entry["specs"]["media_campos"] = round(total_campos / ok, 1) if ok else 0.0


def _scan_category_deep(
    page, store_name: str, store_module, entry: dict, on_progress
) -> tuple[set, list]:
    """Percorre a listagem inteira contando itens únicos e medindo campos."""
    seen: set[str] = set()
    primeiros: list[str] = []
    max_pages = MAX_PAGES_BY_STORE.get(store_name, 40)
    page_no = 1

    while page_no <= max_pages:
        on_progress(page_no)
        scroll_page(page)
        _pause()

        cards = extract_product_cards(
            page,
            store_module=store_module,
            # Terabyte acumula no DOM via "ver mais" — sem teto de 60
            max_items=None if store_name == "terabyte" else MAX_PRODUCTS_PER_PAGE,
        )
        novos = 0
        for card in cards:
            link = card.get("link")
            if not link or link in seen:
                continue
            seen.add(link)
            novos += 1
            if card.get("esgotado"):
                entry["esgotados"] += 1
                continue
            # Só disponíveis entram no plano de coleta / amostra de PDP
            _count_fields(entry, card)
            if len(primeiros) < SCANNER_PDP_SAMPLE:
                primeiros.append(link)

        entry["paginas"] = page_no
        entry["itens_contados"] = len(seen)
        entry["itens"] = max(0, len(seen) - entry["esgotados"])
        log.info(
            "%s | pagina/lote %02d: %d cards (%d novos, %d unicos, %d disponiveis, %d esgotados)",
            store_name,
            page_no,
            len(cards),
            novos,
            len(seen),
            entry["itens"],
            entry["esgotados"],
        )

        if store_name == "terabyte":
            if not _click_load_more(page):
                break
        elif not next_page(page, store_module=store_module, current_page_no=page_no):
            break

        page_no += 1
        _pause()

    return seen, primeiros


def run_inventory(
    store_name: str,
    deep: bool = False,
    category_filter: Optional[Set[str]] = None,
) -> dict:
    """Varre as listagens da loja sem coletar produtos. deep=True -> modo scanner."""
    ensure_base_dirs()
    setup_logger(get_store_log_file(store_name))

    mode_name = "scanner" if deep else "inventory"
    started = time.time()
    out_file = get_inventory_file(store_name)
    checkpoint_file = get_store_checkpoint_file(store_name)
    clear_checkpoint(checkpoint_file)

    categories = CATEGORIES.get(store_name, {})
    if category_filter:
        categories = {k: v for k, v in categories.items() if k in category_filter}

    result = {
        "loja": store_name,
        "modo": mode_name,
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "concluido": False,
        "total_itens": 0,
        "total_esgotados": 0,
        "total_paginas": 0,
        "categorias": {},
    }
    _save(result, out_file)

    log.info("===== %s: %s | %d categorias =====", store_name, mode_name.upper(), len(categories))

    store_module = STORE_ADAPTERS.get(store_name)
    if store_module is None:
        raise ValueError(f"Loja sem adapter: {store_name}")

    browser = BrowserManager(store_name, slow_mo=INVENTORY_SLOW_MO)
    listing_page = browser.get_page()
    detail_page = listing_page.context.new_page() if deep else None

    try:
        for category_name, url in categories.items():
            if not url:
                continue

            entry = _empty_entry(deep)
            result["categorias"][category_name] = entry

            log.info("--- %s | categoria: %s ---", mode_name, category_name)

            def progress(page_no: int, _cat=category_name) -> None:
                save_checkpoint(
                    checkpoint_file=checkpoint_file,
                    store_name=store_name,
                    category_name=_cat,
                    mode=mode_name,
                    page_no=page_no,
                    scroll_pass=None,
                    collected_count=result["total_itens"],
                )

            progress(1)
            open_page(listing_page, url, tag=f"{store_name}_{category_name}_{mode_name}")

            unavailable, reason = is_page_unavailable(listing_page)
            if unavailable:
                entry["erro"] = reason
                log.error("Categoria %s indisponivel (%s)", category_name, reason)
                _save(result, out_file)
                continue

            anunciado = read_announced_total(listing_page)
            ultima_pagina = read_last_page(listing_page)
            entry["itens_anunciados"] = anunciado

            if deep:
                seen, primeiros = _scan_category_deep(
                    listing_page, store_name, store_module, entry, progress
                )
                # Plano = só disponíveis (esgotados ficam em entry["esgotados"])
                entry["itens"] = max(0, len(seen) - entry["esgotados"])
                entry["itens_contados"] = len(seen)
                if primeiros and detail_page is not None:
                    _sample_pdps(
                        detail_page,
                        store_module,
                        primeiros,
                        entry,
                        tag=f"{store_name}_{category_name}",
                    )
            else:
                # Inventory raso: amostra a 1ª página e estima disponíveis
                # (anunciado costuma incluir esgotados).
                cards = extract_product_cards(
                    listing_page,
                    store_module=store_module,
                    max_items=None if store_name == "terabyte" else MAX_PRODUCTS_PER_PAGE,
                )
                vistos = len(cards)
                esgotados_pagina = sum(1 for c in cards if c.get("esgotado"))
                disponiveis_pagina = max(0, vistos - esgotados_pagina)
                entry["itens_contados"] = vistos
                entry["paginas"] = ultima_pagina or 1

                if anunciado and vistos > 0:
                    ratio = disponiveis_pagina / vistos
                    entry["itens"] = max(0, int(round(anunciado * ratio)))
                    entry["esgotados"] = max(0, anunciado - entry["itens"])
                elif vistos > 0:
                    entry["itens"] = disponiveis_pagina
                    entry["esgotados"] = esgotados_pagina
                else:
                    links = extract_listing_links(listing_page, store_module)
                    entry["itens_contados"] = len(links)
                    entry["itens"] = anunciado or len(links)
                    entry["esgotados"] = 0

            result["total_itens"] += entry["itens"]
            result["total_esgotados"] += entry["esgotados"]
            result["total_paginas"] += entry["paginas"]

            log.info(
                "%s | %s: %d disponiveis (+%d esgotados) anunciados=%s vistos=%d em %d paginas",
                store_name,
                category_name,
                entry["itens"],
                entry["esgotados"],
                entry["itens_anunciados"],
                entry["itens_contados"],
                entry["paginas"],
            )
            _save(result, out_file)
            _pause()
    finally:
        try:
            browser.close()
        except Exception:
            pass

    result["concluido"] = True
    result["duracao_seg"] = round(time.time() - started, 1)
    _save(result, out_file)
    clear_checkpoint(checkpoint_file)

    log.info(
        "===== %s %s concluido: %d disponiveis (+%d esgotados) em %d categorias (%.1fs) =====",
        store_name,
        mode_name.upper(),
        result["total_itens"],
        result["total_esgotados"],
        len(result["categorias"]),
        result["duracao_seg"],
    )
    return result
