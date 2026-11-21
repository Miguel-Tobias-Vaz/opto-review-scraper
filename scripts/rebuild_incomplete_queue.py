"""
Reconstrói a quarentena local com critério ficha 100% (payloads atuais).

Dry-run por padrão. Usa a categoria do payload (corrige SSD marcado como cooler, etc.).

Uso:
  python scripts/rebuild_incomplete_queue.py
  python scripts/rebuild_incomplete_queue.py --categories mouse,teclado,fone_de_ouvido
  python scripts/rebuild_incomplete_queue.py --apply
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper.config.recommendation_specs import (  # noqa: E402
    ficha_recommendation_complete,
    normalize_categoria_key,
)
from scraper.utils.helpers import _normalize_product_link  # noqa: E402
from scraper.utils.incomplete_queue import replace_local_queue  # noqa: E402
from scraper.utils.supabase_client import fetch_all_product_payloads, is_configured  # noqa: E402

PRIORITY = ("teclado", "mouse", "fone_de_ouvido")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconstrói quarentena ficha 100%.")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--loja", choices=("kabum", "pichau", "terabyte"))
    parser.add_argument(
        "--categories",
        default=",".join(PRIORITY),
        help="Categorias a enfileirar (vírgula). Vazio = todas.",
    )
    args = parser.parse_args()

    if not is_configured():
        raise SystemExit(
            "Supabase não configurado: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY."
        )

    wanted = {
        normalize_categoria_key(c.strip())
        for c in (args.categories or "").split(",")
        if c.strip()
    }
    wanted.discard(None)

    rows = fetch_all_product_payloads(args.loja)
    by_store: dict[str, dict[str, dict]] = defaultdict(dict)
    counts: dict[tuple[str, str], int] = defaultdict(int)
    complete = 0

    now = datetime.now().isoformat(timespec="seconds")
    for row in rows:
        payload = row.get("payload") or {}
        store = str(row.get("loja") or payload.get("loja") or "").strip().lower()
        link = _normalize_product_link(row.get("link") or payload.get("link") or "")
        cat = normalize_categoria_key(
            payload.get("categoria") or payload.get("categoria_display")
        )
        if not store or not link or not cat:
            continue
        specs = payload.get("especificacoes_padronizadas") or {}
        if not isinstance(specs, dict):
            specs = {}
        if ficha_recommendation_complete(cat, specs):
            complete += 1
            continue
        if wanted and cat not in wanted:
            continue
        by_store[store][link] = {
            "link": link,
            "categoria": cat,
            "motivo": "ficha_100",
            "marcado_em": now,
        }
        counts[(store, cat)] += 1

    print(f"Produtos lidos: {len(rows)}")
    print(f"Já com ficha 100%: {complete}")
    print()
    stores = sorted(by_store) if not args.loja else [args.loja]
    for store in stores:
        n = len(by_store.get(store, {}))
        print(f"{store}: {n} na fila")
        cats = sorted(
            ((cat, counts[(store, cat)]) for cat in {c for s, c in counts if s == store}),
            key=lambda x: -x[1],
        )
        for cat, n_cat in cats:
            print(f"  {cat}: {n_cat}")

    if not args.apply:
        print()
        print("Dry-run: nada gravado. Use --apply para substituir incomplete_specs_*.json")
        return

    for store in stores:
        replace_local_queue(store, by_store.get(store, {}))
        print(f"Gravado: scraper/data/incomplete_specs_{store}.json")


if __name__ == "__main__":
    main()
