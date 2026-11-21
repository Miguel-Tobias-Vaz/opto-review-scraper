"""Ponto de entrada do scraper OPTO Review."""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Set

from scraper.browser import (
    BrowserManager,
    check_listing,
    is_page_unavailable,
    open_page,
)
from scraper.browser.human_behavior import set_store_context
from scraper.config.categories import CATEGORIES
from scraper.config.recommendation_specs import ficha_recommendation_complete
from scraper.config.settings import (
    DEFAULT_PRODUCTS_PER_CATEGORY,
    EXTRACTION_DEBUG,
    FLUSH_BATCH_SIZE,
    MAX_PAGES_BY_STORE,
    TEST_MAX_PAGES_BY_STORE,
    TEST_MODE,
    TEST_PRODUCT_LIMIT,
    ensure_base_dirs,
    get_store_checkpoint_file,
    get_store_log_file,
    get_store_output_file,
)
from scraper.crawlers import CrawlContext, crawl_paginated, crawl_scroll
from scraper.extractors.pdp_fetch import fetch_product_details_with_retry
from scraper.extractors.product_record import (
    apply_listing_to_base_record,
    has_minimal_product_fields,
    merge_detail_into_base_record,
)
from scraper.modes.analyst import run_analyst
from scraper.modes.inventory import run_inventory
from scraper.runner import (
    ci_mode,
    run_all_stores,
    run_stores_in_parallel,
)
from scraper.stores import kabum, pichau, terabyte
from scraper.utils.analyst_queue import DirectedQueue, load_directed_queue
from scraper.utils.api_client import send_products_to_api
from scraper.utils.checkpoint import clear_checkpoint, load_checkpoint
from scraper.utils.helpers import _normalize_product_link, generate_product_id
from scraper.utils.incomplete_queue import (
    clear_incomplete,
    incomplete_queue_path,
    load_incomplete_links,
    mark_incomplete,
)
from scraper.utils.json_saver import save_products
from scraper.utils.listing_hash import listing_hash_from_card, listing_hash_match
from scraper.utils.logger import setup_logger
from scraper.utils.normalizer import extract_money_values, normalize_product
from scraper.utils.run_stats import RunStats, specs_are_complete
from scraper.utils.supabase_client import (
    fetch_listing_index,
    mark_links_unavailable,
    mark_missing_unavailable,
    patch_listing_fields,
    require_incremental_schema,
    upsert_products,
)
from scraper.utils.supabase_client import (
    is_configured as supabase_configured,
)


def _resolve_product_limit(product_limit: Optional[int]) -> Optional[int]:
    """
    None = sem teto (ilimitado). Inteiro > 0 = máximo de produtos por categoria por loja.
    --limit 0 força ilimitado.
    """
    if product_limit is not None:
        return None if product_limit == 0 else product_limit
    if TEST_MODE:
        return None if TEST_PRODUCT_LIMIT == 0 else TEST_PRODUCT_LIMIT
    return DEFAULT_PRODUCTS_PER_CATEGORY


def _preflight() -> None:
    """Avisos de ambiente antes de abrir o navegador."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        print(
            "\n[Aviso] scraper/.env nao encontrado.\n"
            "  - Os JSON em scraper/data/ serao salvos normalmente.\n"
            "  - Para enviar ao backend, copie scraper/.env.example para scraper/.env\n"
        )

    try:
        import playwright  # noqa: F401
    except ImportError:
        print(
            "\n[Erro] Playwright não instalado.\n"
            "  Rode na raiz do projeto:\n"
            "    pip install -r requirements.txt\n"
            "    playwright install chromium\n"
            "  Ou: instalar.bat\n"
        )
        raise SystemExit(1)


def _choose_store(default: str = "kabum") -> str:
    default_choice = {"kabum": "1", "pichau": "2", "terabyte": "3", "all": "4"}.get(
        default, "1"
    )
    print("\n=== Loja ===")
    print("1) Kabum")
    print("2) Pichau")
    print("3) Terabyte")
    print("4) Todas (paralelo)")
    print("0) Sair")

    choice = input(f"Escolha [Enter = {default}]: ").strip() or default_choice

    if choice == "0":
        raise SystemExit

    mapping = {
        "1": "kabum",
        "2": "pichau",
        "3": "terabyte",
        "4": "all",
        "kabum": "kabum",
        "pichau": "pichau",
        "terabyte": "terabyte",
        "all": "all",
    }

    if choice not in mapping:
        print(f"Opção inválida. Usando {default}.")
        return default

    return mapping[choice]


def _choose_mode(default: str = "incremental") -> str:
    default_map = {
        "simple": "1",
        "complete": "2",
        "incremental": "3",
        "inventory": "4",
        "scanner": "5",
        "analyst": "6",
    }
    default_choice = default_map.get(default, "3")
    print("\n=== Modo ===")
    print("1) Simples      — só vitrine (rápido, sem PDP)")
    print("2) Completo     — visita TODAS as PDPs (semanal/manual)")
    print("3) Incremental  — PDP só se novo ou hash mudou (diário)")
    print("4) Inventário   — só conta itens e páginas (planejamento)")
    print("5) Scanner      — inventário + cobertura de campos por loja")
    print("6) Analista     — compara vitrine × banco (sem extrair / sem PDP)")
    print("0) Sair")

    choice = input(f"Escolha [Enter = {default}]: ").strip() or default_choice

    if choice == "0":
        raise SystemExit

    if choice in ("1", "simple", "simples"):
        return "simple"
    if choice in ("2", "complete", "completo"):
        return "complete"
    if choice in ("3", "incremental", "incr"):
        return "incremental"
    if choice in ("4", "inventory", "inventario", "inventário"):
        return "inventory"
    if choice in ("5", "scanner", "scan"):
        return "scanner"
    if choice in ("6", "analyst", "analista"):
        return "analyst"

    print(f"Opção inválida. Usando {default}.")
    return default


def _choose_limit(default: int = 5) -> Optional[int]:
    raw = input(f"\nProdutos por categoria [{default}, 0 = ilimitado]: ").strip()
    if not raw:
        return default
    try:
        value = int(raw)
        return None if value == 0 else value
    except ValueError:
        print(f"Valor inválido. Usando {default}.")
        return default


def _choose_fresh(default: bool = True) -> bool:
    hint = "S" if default else "n"
    raw = input(f"\nComeçar do zero (apagar checkpoint)? [{hint}/n]: ").strip().lower()
    if not raw:
        return default
    return raw in ("s", "sim", "y", "yes")


def _interactive_run() -> None:
    print("\n========================================")
    print("  OPTO Review — Scraper")
    print("========================================")
    print("Enter = valor entre colchetes\n")
    print("Atalhos:")
    print("  1) Teste rápido  — Kabum, 5 produtos/cat, completo")
    print("  2) Personalizado — escolher loja, modo e limite")
    print("  0) Sair")

    shortcut = input("\nOpção [1]: ").strip() or "1"

    if shortcut == "0":
        raise SystemExit

    if shortcut == "1":
        print("\n>> Teste rapido: Kabum | incremental | 5 por categoria | do zero\n")
        run_single_store("kabum", "incremental", fresh=True, product_limit=5)
        return

    store = _choose_store("kabum")
    mode = _choose_mode("incremental")
    limit = _choose_limit(5)
    fresh = _choose_fresh(True)

    if store == "all":
        run_all_stores(
            mode, run_store=run_single_store, fresh=fresh, product_limit=limit
        )
        return

    run_single_store(store, mode, fresh=fresh, product_limit=limit)


def _attach_extracao_debug(base_record, mode, listing_p, details=None):
    """Rastreia origem dos valores (listagem vs página de produto). Só se EXTRACTION_DEBUG."""
    if not EXTRACTION_DEBUG:
        return
    base_record["_extracao"] = {
        "modo_coleta": mode,
        "listagem": {
            "preco": listing_p.get("preco"),
            "preco_sem_desconto": listing_p.get("preco_sem_desconto"),
            "nome_preview": (listing_p.get("nome") or "")[:240],
            "imagem_url": listing_p.get("imagem_url"),
        },
    }
    if details:
        base_record["_extracao"]["detalhe_pagina"] = {
            "preco": details.get("preco"),
            "preco_sem_desconto": details.get("preco_sem_desconto"),
            "nome_preview": (details.get("nome") or "")[:240],
            "imagem_url": details.get("imagem_url"),
        }


def _finalize_extracao_debug(base_record, normalized):
    """Após normalize_product: mostra efeito do normalizer (ex.: vários R$ no título)."""
    if not EXTRACTION_DEBUG or not base_record.get("_extracao"):
        return normalized
    raw_name = base_record.get("nome") or ""
    normalized["_extracao"] = {
        **base_record["_extracao"],
        "apos_normalizer": {
            "preco": normalized.get("preco"),
            "preco_sem_desconto": normalized.get("preco_sem_desconto"),
        },
        "nome_tem_varios_precos_no_texto": len(extract_money_values(raw_name)) >= 2,
        "nota": "Se nome_tem_varios_precos_no_texto no modo simples, normalize_price_fields pode escolher outro R$ que não é o do card.",
    }
    return normalized


STORE_ADAPTERS = {
    "kabum": kabum,
    "pichau": pichau,
    "terabyte": terabyte,
}


def _ask_resume_checkpoint(checkpoint):
    if not sys.stdin.isatty():
        logging.info("Sem terminal interativo — checkpoint ignorado (use --resume ou --fresh).")
        return False

    print("\n=== CHECKPOINT ENCONTRADO ===")
    print(f"Loja: {checkpoint.get('store_name')}")
    print(f"Categoria: {checkpoint.get('category_name')}")
    print(f"Modo: {checkpoint.get('mode')}")
    print(f"Página: {checkpoint.get('page_no')}")
    print(f"Scroll-pass: {checkpoint.get('scroll_pass')}")
    print(f"Atualizado em: {checkpoint.get('updated_at')}")
    print("\n1) Retomar checkpoint")
    print("2) Ignorar checkpoint e começar do zero")

    try:
        choice = input("Escolha (1/2): ").strip()
    except EOFError:  # Windows: stdin=NUL (painel) passa no isatty() mas não tem resposta
        logging.info("Sem resposta no terminal — checkpoint ignorado (use --resume ou --fresh).")
        return False
    return choice == "1"


def _resolve_resume(checkpoint, *, fresh: bool, resume: bool) -> bool:
    """Decide se a execução deve retomar o checkpoint."""
    if fresh or not checkpoint:
        return False
    if resume:
        return True
    return _ask_resume_checkpoint(checkpoint)


def _get_max_pages_for_store(store_name: str, limited: bool) -> int:
    if limited or TEST_MODE:
        return TEST_MAX_PAGES_BY_STORE.get(store_name, 5)
    return MAX_PAGES_BY_STORE.get(store_name, 200)


def _effective_mode(store_name: str, mode: str) -> str:
    """
    Incremental nunca é forçado para simple (precisa de PDP em novos/alterados).
    No CI, complete em Pichau/Terabyte pode cair para listagem (bloqueio datacenter).
    """
    if mode == "incremental":
        return mode
    if mode != "complete" or not ci_mode():
        return mode
    raw = os.environ.get("SCRAPER_CI_LISTING_ONLY_STORES", "pichau,terabyte").strip()
    if raw.lower() in ("", "0", "none", "false", "no"):
        return mode
    listing_only = {s.strip().lower() for s in raw.split(",") if s.strip()}
    if store_name.strip().lower() in listing_only:
        logging.warning(
            "CI: loja %s em modo listagem (sem PDP) — defina SCRAPER_CI_LISTING_ONLY_STORES= para desativar.",
            store_name,
        )
        return "simple"
    return mode


def _needs_detail_page(mode: str) -> bool:
    return mode in ("complete", "incremental")


def _incremental_decision(
    link: str,
    listing_p: dict,
    listing_index: dict,
) -> str:
    """
    Retorna: 'new' | 'changed' | 'unchanged'.
    Aceita hash v1 (sem imagem) como unchanged para não mass-changed no deploy.
    """
    key = _normalize_product_link(link)
    disponivel = not bool(listing_p.get("esgotado"))
    existing = listing_index.get(key)
    if existing is None:
        return "new"
    matches, needs_upgrade = listing_hash_match(
        str(existing) if existing else None,
        listing_p,
        disponivel=disponivel,
    )
    if matches:
        if needs_upgrade:
            # Atualiza índice em memória para o próximo flush gravar v2 se houver patch
            listing_index[key] = listing_hash_from_card(
                listing_p, disponivel=disponivel
            )
            listing_p["_hash_upgrade"] = True
        return "unchanged"
    return "changed"


def _parse_args():
    parser = argparse.ArgumentParser(
        description="Coleta produtos Kabum, Pichau e Terabyte.",
        epilog="Sem argumentos: menu interativo. Atalho: python -m scraper ou iniciar-scraper.bat",
    )
    parser.add_argument("--store", choices=["kabum", "pichau", "terabyte", "all"])
    parser.add_argument(
        "--mode",
        choices=["simple", "complete", "incremental", "inventory", "scanner", "analyst"],
        help="simple=vitrine | complete=todas PDPs | incremental=PDP se novo/alterado (Supabase) | "
        "inventory=conta itens e páginas (sem PDP) | scanner=inventory + cobertura de campos | "
        "analyst=compara vitrine × listing_hash (sem PDP/upsert)",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Remove checkpoint da loja e começa do zero (sem prompt interativo)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Retoma do checkpoint se existir (sem prompt; útil no dashboard/CI)",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        help="Uma ou mais categorias (chaves em config), separadas por vírgula. Ex: mouse",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Máximo de produtos por categoria em cada loja. 0 = ilimitado. "
        "Se omitido, usa SCRAPER_PRODUCTS_PER_CATEGORY (padrão ilimitado).",
    )
    parser.add_argument(
        "--parallel-stores",
        nargs="+",
        choices=["kabum", "pichau", "terabyte"],
        metavar="STORE",
        help="Roda só estas lojas em paralelo (cada uma em um processo). Requer --mode.",
    )
    parser.add_argument(
        "--only-changed-from",
        type=str,
        default=None,
        metavar="FILE",
        help="Fila dirigida: path do analyst_*.json ou 'latest'. "
        "Só processa itens new/changed do relatório (incremental).",
    )
    parser.add_argument(
        "--only-incomplete",
        action="store_true",
        help="Incremental: só reabre PDPs da quarentena (ficha 100%% incompleta).",
    )
    parser.add_argument(
        "--only-complete",
        action="store_true",
        help="Só envia ao banco/API produtos com ficha 100%% completa. "
        "Incompletos ficam no JSON local e na quarentena.",
    )
    return parser.parse_args()


def _only_complete_for_db(items: list) -> list:
    """Com SCRAPER_ONLY_COMPLETE=1, filtra fichas incompletas antes de enviar ao banco."""
    if os.environ.get("SCRAPER_ONLY_COMPLETE") != "1":
        return items
    ok = [
        p
        for p in items
        if ficha_recommendation_complete(
            p.get("categoria"), p.get("especificacoes_padronizadas") or {}
        )
    ]
    if len(ok) < len(items):
        logging.info(
            "Ficha incompleta: %d de %d produtos não enviados ao banco.",
            len(items) - len(ok),
            len(items),
        )
    return ok


def _append_listing_price_update(
    base_record: dict,
    listing_p: dict,
    mode: str,
    buffer_new: list,
    seen_links: set,
    link: str,
    stats: RunStats,
    listing_index: Optional[dict] = None,
) -> bool:
    """Incremental ALTERADO: atualiza preço/vitrine sem reabrir PDP (mantém specs)."""
    # Patch de listagem: imagem opcional (Opto preserva a anterior no merge)
    if not base_record.get("link") or not base_record.get("nome"):
        return False
    if base_record.get("preco") is None or base_record.get("preco") == "":
        return False

    _attach_extracao_debug(base_record, mode, listing_p)
    normalized = normalize_product(base_record)
    normalized = _finalize_extracao_debug(base_record, normalized)
    normalized["disponivel"] = True
    normalized["listing_hash"] = listing_hash_from_card(listing_p, disponivel=True)
    normalized["_patch_listing_only"] = True
    if listing_index is not None:
        listing_index[_normalize_product_link(link)] = normalized["listing_hash"]
    buffer_new.append(normalized)
    seen_links.add(link)
    # Não infla "coletados" — patch ≠ coleta com specs
    stats.record_listing_patch()
    return True


def _append_simple_product(
    base_record: dict,
    listing_p: dict,
    mode: str,
    buffer_new: list,
    seen_links: set,
    link: str,
    stats: RunStats,
) -> bool:
    disponivel = not bool(listing_p.get("esgotado"))
    base_record["disponivel"] = disponivel

    if not disponivel:
        stats.record_sold_out()
        return False

    if not has_minimal_product_fields(base_record):
        logging.warning(
            "Card ignorado (faltam link, nome, preco ou imagem): %s",
            base_record.get("link"),
        )
        stats.record_skip()
        return False

    _attach_extracao_debug(base_record, mode, listing_p)
    normalized = normalize_product(base_record)
    normalized = _finalize_extracao_debug(base_record, normalized)
    normalized["disponivel"] = True
    normalized["listing_hash"] = listing_hash_from_card(listing_p, disponivel=True)
    buffer_new.append(normalized)
    seen_links.add(link)
    stats.record_collected(normalized)
    return True


def _append_complete_product(
    detail_page,
    store_module,
    base_record: dict,
    listing_p: dict,
    link: str,
    mode: str,
    tag: str,
    buffer_new: list,
    seen_links: set,
    stats: RunStats,
    listing_index: Optional[dict] = None,
    sold_out_links: Optional[set] = None,
    seen_for_reconcile: Optional[set] = None,
) -> bool:
    stats.record_pdp_opened()
    details, retry_count = fetch_product_details_with_retry(
        detail_page,
        store_module,
        link,
        tag=tag,
    )
    stats.record_pdp_retries(retry_count)

    if details is None:
        stats.record_pdp_failure()
        return False

    esgotado = bool(listing_p.get("esgotado") or details.get("esgotado"))
    if esgotado:
        norm = _normalize_product_link(link)
        if sold_out_links is not None:
            sold_out_links.add(norm)
        if seen_for_reconcile is not None:
            seen_for_reconcile.discard(norm)
        stats.record_sold_out()
        logging.info("Ignorado (esgotado/indisponivel): %s", link)
        return False

    base_record["disponivel"] = True
    merge_detail_into_base_record(base_record, details)

    if not has_minimal_product_fields(base_record):
        logging.warning(
            "Produto ignorado apos PDP (faltam link, nome, preco ou imagem): %s",
            link,
        )
        stats.record_skip()
        return False

    _attach_extracao_debug(base_record, mode, listing_p, details)
    normalized = normalize_product(base_record)
    normalized = _finalize_extracao_debug(base_record, normalized)
    normalized["disponivel"] = True
    # Hash da listagem (não da PDP) — critério de skip na próxima execução incremental
    normalized["listing_hash"] = listing_hash_from_card(listing_p, disponivel=True)

    # Completeness gate: 1 retry se a categoria exige specs mínimas e falhou
    cat = normalized.get("categoria")
    specs = normalized.get("especificacoes_padronizadas") or {}
    if cat and not specs_are_complete(cat, specs):
        stats.record_completeness_retry()
        logging.info(
            "Specs incompletas (%s) — retry PDP: %s",
            cat,
            link,
        )
        details2, retry2 = fetch_product_details_with_retry(
            detail_page,
            store_module,
            link,
            tag=f"{tag}_complete",
            max_attempts=1,
        )
        stats.record_pdp_retries(retry2)
        if details2 and not details2.get("esgotado"):
            merge_detail_into_base_record(base_record, details2)
            _attach_extracao_debug(base_record, mode, listing_p, details2)
            normalized = normalize_product(base_record)
            normalized = _finalize_extracao_debug(base_record, normalized)
            normalized["disponivel"] = True
            normalized["listing_hash"] = listing_hash_from_card(
                listing_p, disponivel=True
            )

    if listing_index is not None:
        listing_index[_normalize_product_link(link)] = normalized["listing_hash"]
    buffer_new.append(normalized)
    seen_links.add(link)
    stats.record_collected(normalized)

    # Quarentena: cicatriza specs incompletas em runs futuros (PDP)
    store = normalized.get("loja") or ""
    cat = normalized.get("categoria")
    specs = normalized.get("especificacoes_padronizadas") or {}
    if store and cat and not ficha_recommendation_complete(cat, specs):
        mark_incomplete(store, link, categoria=cat)
    elif store:
        clear_incomplete(store, link)
    return True


def _process_listing_item(
    *,
    mode: str,
    store_name: str,
    category_name: str,
    listing_p: dict,
    link: str,
    tag: str,
    detail_page,
    store_module,
    buffer_new: list,
    seen_links: set,
    stats: RunStats,
    listing_index: dict,
    sold_out_links: Optional[set] = None,
    seen_for_reconcile: Optional[set] = None,
    directed_queue: Optional[DirectedQueue] = None,
) -> bool:
    """
    Processa um card da vitrine conforme o modo.
    Retorna True se o produto foi coletado (vai para buffer/Supabase).
    """
    if listing_p.get("esgotado"):
        if sold_out_links is not None:
            sold_out_links.add(_normalize_product_link(link))
        stats.record_sold_out()
        return False

    # Fila dirigida: fora de new/changed → só conta como visto (estoque)
    if directed_queue is not None and link not in directed_queue:
        seen_links.add(link)
        stats.record_directed_skip()
        return False

    base_record = apply_listing_to_base_record(
        listing_p,
        id=generate_product_id(store_name, link),
        coletado_em=datetime.now().isoformat(timespec="seconds"),
        loja=store_name,
        categoria=category_name,
    )
    base_record["disponivel"] = True

    if mode == "simple":
        return _append_simple_product(
            base_record, listing_p, mode, buffer_new, seen_links, link, stats
        )

    if mode == "incremental":
        decision = _incremental_decision(link, listing_p, listing_index)
        incomplete = load_incomplete_links(store_name)
        key = _normalize_product_link(link)
        needs_heal = key in incomplete

        if decision == "unchanged" and not needs_heal:
            # Hash igual (v2 ou legado v1): sem PDP.
            # Se só v1 bateu, faz patch leve só para gravar hash v2.
            if listing_p.get("_hash_upgrade"):
                logging.info("Incremental hash v1→v2 (sem PDP): %s", link)
                if _append_listing_price_update(
                    base_record,
                    listing_p,
                    mode,
                    buffer_new,
                    seen_links,
                    link,
                    stats,
                    listing_index=listing_index,
                ):
                    stats.record_incremental_unchanged()
                    return True
            logging.info("Incremental UNCHANGED → skip: %s", link)
            seen_links.add(link)
            stats.record_incremental_unchanged()
            return False

        if decision == "new" or needs_heal:
            if decision == "new":
                stats.record_incremental_new()
                logging.info("Incremental NOVO → PDP: %s", link)
            else:
                stats.record_incremental_changed()
                logging.info("Incremental HEAL specs → PDP: %s", link)
            return _append_complete_product(
                detail_page,
                store_module,
                base_record,
                listing_p,
                link,
                mode,
                tag,
                buffer_new,
                seen_links,
                stats,
                listing_index=listing_index,
                sold_out_links=sold_out_links,
                seen_for_reconcile=seen_for_reconcile,
            )

        # ALTERADO: patch listagem; se sem preço na vitrine → PDP
        stats.record_incremental_changed()
        logging.info("Incremental ALTERADO → listagem (sem PDP): %s", link)
        if _append_listing_price_update(
            base_record,
            listing_p,
            mode,
            buffer_new,
            seen_links,
            link,
            stats,
            listing_index=listing_index,
        ):
            return True
        logging.info("Incremental ALTERADO sem preco na vitrine → PDP: %s", link)
        return _append_complete_product(
            detail_page,
            store_module,
            base_record,
            listing_p,
            link,
            mode,
            tag,
            buffer_new,
            seen_links,
            stats,
            listing_index=listing_index,
            sold_out_links=sold_out_links,
            seen_for_reconcile=seen_for_reconcile,
        )

    # complete: sempre PDP
    return _append_complete_product(
        detail_page,
        store_module,
        base_record,
        listing_p,
        link,
        mode,
        tag,
        buffer_new,
        seen_links,
        stats,
        listing_index=listing_index,
        sold_out_links=sold_out_links,
        seen_for_reconcile=seen_for_reconcile,
    )


SCAN_MODES = ("inventory", "scanner")
ANALYST_MODES = ("analyst",)
_CI_HARD_STORES = frozenset({"pichau", "terabyte"})


def _ci_guard_store(store_name: str) -> None:
    """Pichau/Terabyte no Actions sem proxy = bloqueio + reconciliação perigosa."""
    if not ci_mode():
        return
    if store_name not in _CI_HARD_STORES:
        return
    proxy = os.environ.get("SCRAPER_PROXY_URL", "").strip()
    if proxy:
        return
    raise RuntimeError(
        f"CI: loja '{store_name}' bloqueada sem SCRAPER_PROXY_URL. "
        "Use Kabum no Actions ou configure proxy; rode Pichau/Terabyte localmente."
    )


def _listing_from_directed_item(item: dict, link: str) -> dict:
    return {
        "link": link,
        "nome": item.get("nome"),
        "preco": item.get("preco"),
        "preco_sem_desconto": item.get("preco_sem_desconto"),
        "imagem_url": item.get("imagem_url"),
        "esgotado": item.get("disponivel") is False,
    }


def _run_directed_incremental(
    store_name: str,
    directed_queue: DirectedQueue,
    *,
    fresh: bool = False,
    product_limit: Optional[int] = None,
) -> None:
    """
    Coleta dirigida sem re-crawl de vitrine.
    Confia no snapshot do analyst (new/changed/missing) e só abre PDP quando preciso.
    """
    ensure_base_dirs()
    setup_logger(get_store_log_file(store_name))
    output_file = get_store_output_file(store_name)
    checkpoint_file = get_store_checkpoint_file(store_name)
    if fresh:
        clear_checkpoint(checkpoint_file)

    limit = None if product_limit is None or product_limit == 0 else product_limit
    store_module = STORE_ADAPTERS.get(store_name)
    if not store_module:
        raise ValueError(f"Loja sem adapter: {store_name}")

    if not supabase_configured():
        raise RuntimeError("Modo dirigido exige Supabase configurado.")
    require_incremental_schema()

    incomplete = load_incomplete_links(store_name)
    stats = RunStats()
    buffer_new: list = []
    all_data: list = []
    seen_links: set = set()
    sold_out_links: set = set()
    max_flush_errors = int(os.environ.get("SCRAPER_MAX_FLUSH_ERRORS", "3"))
    listing_index: dict = {}

    def flush():
        nonlocal all_data, buffer_new
        if not buffer_new:
            if sold_out_links and supabase_configured():
                pending = set(sold_out_links)
                sold_out_links.clear()
                try:
                    mark_links_unavailable(store_name, pending)
                except Exception as e:
                    sold_out_links.update(pending)
                    stats.record_flush_error()
                    logging.error("Erro ao marcar esgotados: %s", e)
            return

        batch = list(buffer_new)
        listing_only = []
        full = []
        for item in batch:
            if item.pop("_patch_listing_only", False):
                listing_only.append(item)
            else:
                full.append(item)
        full_db = _only_complete_for_db(full)
        if full:
            try:
                if full_db:
                    send_products_to_api(full_db)
            except Exception as e:
                stats.record_flush_error()
                logging.error("Erro API: %s", e)
                if stats.flush_errors >= max_flush_errors:
                    raise
            try:
                if full_db:
                    upsert_products(full_db)
                all_data.extend(full)
            except Exception as e:
                stats.record_flush_error()
                logging.error("Erro Supabase upsert: %s", e)
                all_data.extend(full)
                if stats.flush_errors >= max_flush_errors:
                    raise
        if listing_only:
            try:
                patch_listing_fields(listing_only)
                all_data.extend(listing_only)
            except Exception as e:
                stats.record_flush_error()
                logging.error("Erro patch listagem: %s", e)
                all_data.extend(listing_only)
                if stats.flush_errors >= max_flush_errors:
                    raise
        save_products(all_data, output_file)
        buffer_new = []
        print(
            "PROGRESSO "
            f"novos={stats.inc_new} alterados={stats.inc_changed} "
            f"listagem={stats.listing_patches} sem_mudanca={stats.inc_unchanged}",
            flush=True,
        )

        if sold_out_links and supabase_configured():
            pending = set(sold_out_links)
            sold_out_links.clear()
            try:
                marked = mark_links_unavailable(store_name, pending)
                if marked:
                    logging.info("Esgotados: %s marcados indisponíveis.", marked)
            except Exception as e:
                sold_out_links.update(pending)
                stats.record_flush_error()
                logging.error("Erro estoque: %s", e)

    logging.info(
        "===== DIRIGIDO %s | work=%d missing=%d incomplete_q=%d =====",
        store_name,
        len(directed_queue.links),
        len(directed_queue.missing_links),
        len(incomplete),
    )

    browser = BrowserManager(store_name)
    detail_page = browser.get_page()
    processed = 0

    try:
        work_items = list(directed_queue.by_status.items())
        for key, status in work_items:
            if limit is not None and processed >= limit:
                break
            item = directed_queue.item_for(key)
            link = item.get("link") or key
            categoria = str(item.get("categoria") or "desconhecida")
            listing_p = _listing_from_directed_item(item, link)
            base_record = apply_listing_to_base_record(
                listing_p,
                id=generate_product_id(store_name, link),
                coletado_em=datetime.now().isoformat(timespec="seconds"),
                loja=store_name,
                categoria=categoria,
            )
            base_record["disponivel"] = listing_p.get("esgotado") is not True
            tag = f"{store_name}_{categoria}_dir"
            needs_heal = key in incomplete

            # Snapshot do analyst = verdade (não recalcula hash)
            if status == "new" or needs_heal:
                if status == "new":
                    stats.record_incremental_new()
                else:
                    stats.record_incremental_changed()
                logging.info(
                    "Dirigido %s → PDP: %s",
                    "NOVO" if status == "new" else "HEAL",
                    link,
                )
                ok = _append_complete_product(
                    detail_page,
                    store_module,
                    base_record,
                    listing_p,
                    link,
                    "incremental",
                    tag,
                    buffer_new,
                    seen_links,
                    stats,
                    listing_index=listing_index,
                    sold_out_links=sold_out_links,
                )
                if ok:
                    processed += 1
            elif status == "changed":
                stats.record_incremental_changed()
                logging.info("Dirigido ALTERADO → patch: %s", link)
                if _append_listing_price_update(
                    base_record,
                    listing_p,
                    "incremental",
                    buffer_new,
                    seen_links,
                    link,
                    stats,
                    listing_index=listing_index,
                ):
                    processed += 1
                else:
                    logging.info("Dirigido ALTERADO sem preco → PDP: %s", link)
                    ok = _append_complete_product(
                        detail_page,
                        store_module,
                        base_record,
                        listing_p,
                        link,
                        "incremental",
                        tag,
                        buffer_new,
                        seen_links,
                        stats,
                        listing_index=listing_index,
                        sold_out_links=sold_out_links,
                    )
                    if ok:
                        processed += 1
            if len(buffer_new) >= FLUSH_BATCH_SIZE:
                flush()

        flush()

        # Missing do analyst: marca indisponível sem reabrir categorias
        if directed_queue.missing_links and supabase_configured():
            try:
                marked = mark_links_unavailable(
                    store_name, directed_queue.missing_links
                )
                logging.info(
                    "Dirigido missing: %s produto(s) marcados indisponíveis.",
                    marked,
                )
            except Exception as e:
                logging.error("Falha ao marcar missing do analyst: %s", e)

        if not Path(output_file).exists():
            save_products([], output_file)
        clear_checkpoint(checkpoint_file)
    finally:
        try:
            browser.close()
        except Exception:
            pass
        summary = stats.format_summary(store_name, "incremental-directed")
        print(summary)
        logging.info(summary.replace("\n", " | "))
        try:
            metrics_path = Path(output_file).with_name(f"run_metrics_{store_name}.json")
            metrics_path.write_text(
                __import__("json").dumps(
                    stats.to_metrics(store_name, "incremental-directed"),
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception as e:
            logging.warning("Falha run_metrics: %s", e)
        try:
            stats.write_ci_summary(store_name, "incremental-directed")
        except Exception as e:
            logging.warning("Falha CI summary: %s", e)


def run_single_store(
    store_name: str,
    mode: str,
    fresh: bool = False,
    category_filter: Optional[Set[str]] = None,
    product_limit: Optional[int] = None,
    resume: bool = False,
    only_changed_from: Optional[str] = None,
    only_incomplete: bool = False,
):
    ensure_base_dirs()
    set_store_context(store_name)
    _ci_guard_store(store_name)

    directed_queue: Optional[DirectedQueue] = None
    if only_incomplete and mode == "incremental":
        from scraper.utils.incomplete_queue import load_incomplete_entries

        entries = load_incomplete_entries(store_name, local_only=True)
        if category_filter:
            entries = {
                k: v
                for k, v in entries.items()
                if str(v.get("categoria") or "").strip().lower() in category_filter
            }
        if not entries:
            print(f"[heal] {store_name}: quarentena vazia.", flush=True)
            return
        by_status = {k: "new" for k in entries}
        items = {
            k: {
                "link": v.get("link") or k,
                "categoria": v.get("categoria") or "desconhecida",
                "status": "new",
                "nome": None,
                "preco": None,
            }
            for k, v in entries.items()
        }
        directed_queue = DirectedQueue(
            path=str(incomplete_queue_path(store_name)),
            loja=store_name,
            links=set(entries.keys()),
            by_status=by_status,
            items=items,
            categories={
                str(v.get("categoria")).lower()
                for v in entries.values()
                if v.get("categoria")
            },
            missing_links=set(),
            resumo={"new": len(entries), "changed": 0},
        )
        _run_directed_incremental(
            store_name,
            directed_queue,
            fresh=fresh,
            product_limit=product_limit,
        )
        return

    if only_changed_from:
        if mode != "incremental":
            logging.warning(
                "--only-changed-from só se aplica ao modo incremental (modo=%s).",
                mode,
            )
        else:
            directed_queue = load_directed_queue(store_name, only_changed_from)
            if directed_queue.empty:
                logging.info(
                    "Fila dirigida vazia (nada new/changed/missing) — nada a coletar."
                )
                print(
                    f"[directed] {store_name}: fila vazia — skip coleta.",
                    flush=True,
                )
                return
            # Sem re-crawl: processa URLs do relatório direto
            _run_directed_incremental(
                store_name,
                directed_queue,
                fresh=fresh,
                product_limit=product_limit,
            )
            return

    if mode in SCAN_MODES:
        run_inventory(
            store_name,
            deep=(mode == "scanner"),
            category_filter=category_filter,
        )
        return

    if mode in ANALYST_MODES:
        # Analista: padrão ilimitado (só aplica teto se --limit > 0).
        if product_limit is None or product_limit == 0:
            analyst_limit = None
        else:
            analyst_limit = product_limit
        run_analyst(
            store_name,
            category_filter=category_filter,
            product_limit=analyst_limit,
        )
        return

    limit = _resolve_product_limit(product_limit)
    limited = limit is not None

    mode = _effective_mode(store_name, mode)

    output_file = get_store_output_file(store_name)
    print("OUTPUT_FILE:", output_file)
    log_file = get_store_log_file(store_name)
    checkpoint_file = get_store_checkpoint_file(store_name)

    setup_logger(log_file)

    if fresh:
        clear_checkpoint(checkpoint_file)

    checkpoint = load_checkpoint(checkpoint_file)
    resume_from_checkpoint = _resolve_resume(
        checkpoint, fresh=fresh, resume=resume
    )
    if resume_from_checkpoint:
        logging.info(
            "Retomando checkpoint | categoria=%s | pagina=%s | scroll=%s",
            checkpoint.get("category_name"),
            checkpoint.get("page_no"),
            checkpoint.get("scroll_pass"),
        )

    logging.info(
        f"Iniciando scraper | loja={store_name} | modo={mode} | "
        f"TEST_MODE={TEST_MODE} | limite_produtos={limit} | "
        f"flush_batch={FLUSH_BATCH_SIZE}"
    )

    # Mantém apenas o ÚLTIMO snapshot do dia/execução (evita crescimento infinito do arquivo).
    all_data = []
    buffer_new = []
    stats = RunStats()

    # Links vistos nesta execução (para reconciliação de estoque).
    # Dedup de página/scroll é por categoria — assim a categoria do card
    # que estamos varrendo prevalece (último upsert ganha se o link
    # aparecer em mais de uma categoria).
    seen_for_reconcile: set[str] = set()
    sold_out_links: set[str] = set()
    max_flush_errors = int(os.environ.get("SCRAPER_MAX_FLUSH_ERRORS", "3"))

    def _merge_listing_into_all_data(items: list) -> None:
        nonlocal all_data
        by_link = {
            _normalize_product_link(p.get("link")): i
            for i, p in enumerate(all_data)
            if p.get("link")
        }
        listing_keys = (
            "coletado_em",
            "nome_original",
            "nome_limpo",
            "preco",
            "preco_sem_desconto",
            "tem_desconto",
            "desconto_percentual",
            "imagem_url",
            "disponivel",
            "categoria",
            "categoria_display",
            "listing_hash",
        )
        for item in items:
            key = _normalize_product_link(item.get("link"))
            if key in by_link:
                dest = all_data[by_link[key]]
                for field in listing_keys:
                    if item.get(field) is not None:
                        dest[field] = item[field]
            else:
                all_data.append(item)
                by_link[key] = len(all_data) - 1

    def flush():
        nonlocal all_data, buffer_new

        if buffer_new:
            batch = list(buffer_new)
            listing_only = []
            full = []
            for item in batch:
                if item.pop("_patch_listing_only", False):
                    listing_only.append(item)
                else:
                    full.append(item)

            full_db = _only_complete_for_db(full)
            if full:
                try:
                    if full_db:
                        send_products_to_api(full_db)
                except Exception as e:
                    stats.record_flush_error()
                    logging.error(f"Erro ao enviar lote para API: {e}")
                    if stats.flush_errors >= max_flush_errors:
                        raise RuntimeError(
                            f"Abortando após {stats.flush_errors} falhas de flush (API/webhook)."
                        ) from e

                try:
                    if full_db:
                        upsert_products(full_db)
                    all_data.extend(full)
                except Exception as e:
                    stats.record_flush_error()
                    logging.error(f"Erro ao enviar lote para Supabase: {e}")
                    all_data.extend(full)
                    if stats.flush_errors >= max_flush_errors:
                        _merge_listing_into_all_data(listing_only)
                        save_products(all_data, output_file)
                        buffer_new = []
                        raise RuntimeError(
                            f"Abortando após {stats.flush_errors} falhas de flush (Supabase)."
                        ) from e
                    # Segue para patch de listagem (independente do upsert completo)

            if listing_only:
                try:
                    patch_listing_fields(listing_only)
                    _merge_listing_into_all_data(listing_only)
                except Exception as e:
                    stats.record_flush_error()
                    logging.error(f"Erro ao patch listagem no Supabase: {e}")
                    _merge_listing_into_all_data(listing_only)
                    save_products(all_data, output_file)
                    buffer_new = []
                    if stats.flush_errors >= max_flush_errors:
                        raise RuntimeError(
                            f"Abortando após {stats.flush_errors} falhas de flush (Supabase)."
                        ) from e
                    return

            if full or listing_only:
                save_products(all_data, output_file)
                print(
                    "PROGRESSO "
                    f"novos={stats.inc_new} alterados={stats.inc_changed} "
                    f"listagem={stats.listing_patches} sem_mudanca={stats.inc_unchanged}",
                    flush=True,
                )
            buffer_new = []

        if sold_out_links and supabase_configured():
            pending = set(sold_out_links)
            sold_out_links.clear()
            try:
                marked = mark_links_unavailable(store_name, pending)
                if marked:
                    logging.info(
                        "Esgotados: %s produto(s) marcados indisponíveis no Supabase.",
                        marked,
                    )
            except Exception as e:
                sold_out_links.update(pending)
                stats.record_flush_error()
                logging.error(f"Erro ao marcar esgotados no Supabase: {e}")
                if stats.flush_errors >= max_flush_errors:
                    raise RuntimeError(
                        f"Abortando após {stats.flush_errors} falhas de flush (estoque)."
                    ) from e

    browser = BrowserManager(store_name)
    listing_page = browser.get_page()
    detail_page = listing_page.context.new_page() if _needs_detail_page(mode) else None

    listing_index: dict = {}
    if mode == "incremental":
        if not supabase_configured():
            logging.error(
                "Modo incremental exige Supabase (SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY). "
                "Abortando loja %s.",
                store_name,
            )
            print(
                f"[Erro] incremental sem Supabase configurado — loja {store_name} abortada.",
                file=sys.stderr,
            )
            try:
                browser.close()
            except Exception:
                pass
            return
        try:
            require_incremental_schema()
            listing_index = fetch_listing_index(store_name)
        except Exception as e:
            logging.error("Falha ao carregar índice Supabase: %s", e)
            raise

    try:
        categories = CATEGORIES.get(store_name, {})
        store_module = STORE_ADAPTERS.get(store_name)

        if not categories:
            logging.warning(f"Nenhuma categoria encontrada para {store_name}.")
            return

        if not store_module:
            logging.warning(f"Loja sem adapter: {store_name}.")
            return

        max_pages_for_store = _get_max_pages_for_store(store_name, limited)

        logging.info(
            f"===== LOJA: {store_name} ===== | limite_paginas={max_pages_for_store}"
        )

        category_items = list(categories.items())
        if category_filter:
            category_items = [
                (n, u) for n, u in category_items if n in category_filter
            ]
            if not category_items:
                logging.warning(
                    f"Nenhuma categoria coincide com o filtro {category_filter}."
                )
                return

        if resume_from_checkpoint and checkpoint and checkpoint.get("store_name") == store_name:
            ck_category = checkpoint.get("category_name")
            try:
                idx = [name for name, _ in category_items].index(ck_category)
                category_items = category_items[idx:]
            except ValueError:
                pass

        for category_name, url in category_items:
            if not url:
                logging.info(f"Categoria {category_name} com URL vazia. Ignorando.")
                continue

            if directed_queue is not None and directed_queue.categories:
                if category_name not in directed_queue.categories:
                    logging.info(
                        "Fila dirigida: pulando categoria %s (sem new/changed)",
                        category_name,
                    )
                    continue

            logging.info(f"--- Categoria: {category_name} ---")
            cat_started = time.time()

            open_page(listing_page, url, tag=f"{store_name}_{category_name}")

            unavailable, unavail_reason = check_listing(listing_page, url)
            if unavailable:
                logging.error(
                    "Loja %s indisponível em %s (%s) | title=%s",
                    store_name,
                    category_name,
                    unavail_reason,
                    listing_page.title(),
                )
                if store_name in ("pichau", "terabyte") and not all_data and not buffer_new:
                    logging.error(
                        "Abortando loja %s: site bloqueado/manutenção no datacenter do CI.",
                        store_name,
                    )
                    break
                continue

            def process_card(product, link, tag, seen_links, _cat=category_name):
                collected = _process_listing_item(
                    mode=mode,
                    store_name=store_name,
                    category_name=_cat,
                    listing_p=product,
                    link=link,
                    tag=tag,
                    detail_page=detail_page,
                    store_module=store_module,
                    buffer_new=buffer_new,
                    seen_links=seen_links,
                    stats=stats,
                    listing_index=listing_index,
                    sold_out_links=sold_out_links,
                    seen_for_reconcile=seen_for_reconcile,
                    directed_queue=directed_queue,
                )
                if len(buffer_new) >= FLUSH_BATCH_SIZE or len(sold_out_links) >= 50:
                    flush()
                return collected

            crawl_context = CrawlContext(
                store_name=store_name,
                category_name=category_name,
                mode=mode,
                listing_page=listing_page,
                store_module=store_module,
                checkpoint_file=checkpoint_file,
                product_limit=limit,
                process_card=process_card,
                flush=flush,
                collected_total=lambda: len(all_data) + len(buffer_new),
                seen_for_reconcile=seen_for_reconcile,
                sold_out_links=sold_out_links,
                on_sold_out=stats.record_sold_out,
            )

            # Retomada fina: links já feitos na mesma página/scroll
            if (
                resume_from_checkpoint
                and checkpoint
                and checkpoint.get("store_name") == store_name
                and checkpoint.get("category_name") == category_name
            ):
                done = {
                    _normalize_product_link(x)
                    for x in (checkpoint.get("done_links") or [])
                    if x
                }
                crawl_context.skip_links.update(done)
                crawl_context.done_links.update(done)

            if store_name == "terabyte":
                start_pass = 1
                if (
                    resume_from_checkpoint
                    and checkpoint
                    and checkpoint.get("store_name") == store_name
                    and checkpoint.get("category_name") == category_name
                    and checkpoint.get("scroll_pass")
                ):
                    start_pass = int(checkpoint["scroll_pass"])
                crawl_scroll(crawl_context, start_pass=start_pass)
                stats.record_category_duration(category_name, time.time() - cat_started)
                continue

            start_page = 1
            if (
                resume_from_checkpoint
                and checkpoint
                and checkpoint.get("store_name") == store_name
                and checkpoint.get("category_name") == category_name
                and checkpoint.get("page_no")
            ):
                start_page = int(checkpoint["page_no"])
            crawl_paginated(
                crawl_context,
                max_pages=max_pages_for_store,
                start_page=start_page,
            )
            stats.record_category_duration(category_name, time.time() - cat_started)

        flush()
        clear_checkpoint(checkpoint_file)

        # Reconcilia estoque: loja inteira OU só as categorias desta execução
        # (workers / ondas CI com --category).
        should_reconcile = (
            limit is None
            and not TEST_MODE
            and mode not in SCAN_MODES
            and mode not in ANALYST_MODES
            and bool(seen_for_reconcile)
        )
        if should_reconcile and supabase_configured():
            try:
                cats = set(category_filter) if category_filter else None
                marked = mark_missing_unavailable(
                    store_name, seen_for_reconcile, categories=cats
                )
                logging.info(
                    "Reconciliação de estoque: %s item(ns) marcados indisponíveis.",
                    marked,
                )
            except Exception as e:
                logging.error("Falha na reconciliação de estoque: %s", e)

        # Incremental pode não coletar nada (tudo sem mudança) — ainda gera JSON vazio
        if not Path(output_file).exists():
            save_products([], output_file)

    except KeyboardInterrupt:
        logging.warning("Interrompido pelo usuário (CTRL+C). Salvando o que foi coletado...")
        flush()

    finally:
        try:
            if detail_page:
                detail_page.close()
        except Exception:
            pass

        try:
            browser.close()
        except Exception:
            pass

        summary = stats.format_summary(store_name, mode)
        print(summary)
        logging.info(summary.replace("\n", " | "))
        try:
            metrics_path = Path(get_store_output_file(store_name)).with_name(
                f"run_metrics_{store_name}.json"
            )
            metrics_path.write_text(
                __import__("json").dumps(
                    stats.to_metrics(store_name, mode),
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception as e:
            logging.warning("Falha ao gravar run_metrics: %s", e)
        try:
            stats.write_ci_summary(store_name, mode)
        except Exception as e:
            logging.warning("Falha ao gravar GITHUB_STEP_SUMMARY: %s", e)
        logging.info("Scraper finalizado.")


def main():
    args = _parse_args()
    if args.only_complete:
        os.environ["SCRAPER_ONLY_COMPLETE"] = "1"  # herdado pelos processos filhos (--store all)
    _preflight()
    ensure_base_dirs()

    category_filter: Optional[Set[str]] = None
    if args.category:
        category_filter = {
            x.strip().lower() for x in args.category.split(",") if x.strip()
        }

    if args.parallel_stores:
        if not args.mode:
            print("--mode é obrigatório ao usar --parallel-stores", file=sys.stderr)
            sys.exit(2)
        run_stores_in_parallel(
            args.parallel_stores,
            args.mode,
            fresh=args.fresh,
            resume=args.resume,
            category_filter=category_filter,
            product_limit=args.limit,
            only_changed_from=args.only_changed_from,
        )
        return

    if args.store and args.mode:
        if args.fresh and args.resume:
            print("Use só --fresh ou --resume, não os dois.", file=sys.stderr)
            sys.exit(2)
        if args.only_changed_from and args.only_incomplete:
            print("Use só --only-changed-from ou --only-incomplete.", file=sys.stderr)
            sys.exit(2)
        if args.store == "all":
            run_all_stores(
                args.mode,
                run_store=run_single_store,
                fresh=args.fresh,
                resume=args.resume,
                category_filter=category_filter,
                product_limit=args.limit,
                only_changed_from=args.only_changed_from,
            )
            return
        run_single_store(
            args.store,
            args.mode,
            fresh=args.fresh,
            resume=args.resume,
            category_filter=category_filter,
            product_limit=args.limit,
            only_changed_from=args.only_changed_from,
            only_incomplete=bool(args.only_incomplete),
        )
        return

    _interactive_run()


if __name__ == "__main__":
    main()