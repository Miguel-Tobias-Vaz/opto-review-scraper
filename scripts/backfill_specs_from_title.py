"""
Recalcula specs vazias a partir do título nos payloads já gravados.

Dry-run por padrão (não escreve). Só preenche chave vazia — nunca sobrescreve.

Uso:
  python scripts/backfill_specs_from_title.py
  python scripts/backfill_specs_from_title.py --loja kabum --limit 200
  python scripts/backfill_specs_from_title.py --apply
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper.config.recommendation_specs import (  # noqa: E402
    ficha_recommendation_complete,
    normalize_categoria_key,
)
from scraper.utils.normalizer import normalize_product  # noqa: E402
from scraper.utils.supabase_client import (  # noqa: E402
    fetch_all_product_payloads,
    is_configured,
    patch_product_payloads,
)


def _empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return False


def _categoria(payload: dict) -> Optional[str]:
    return normalize_categoria_key(
        payload.get("categoria") or payload.get("categoria_display")
    )


def propose_fills(payload: dict) -> tuple[dict, dict]:
    """Roda normalize_product e devolve só chaves que estavam vazias."""
    old = payload.get("especificacoes_padronizadas")
    if not isinstance(old, dict):
        old = {}
    item = dict(payload)
    raw = item.get("especificacoes")
    if not isinstance(raw, dict) or not raw:
        item["especificacoes"] = dict(old)
    recomputed = normalize_product(item)
    new_full = recomputed.get("especificacoes_padronizadas") or {}
    merged = dict(old)
    added: Dict[str, Any] = {}
    for key, value in new_full.items():
        if _empty(old.get(key)) and not _empty(value):
            merged[key] = value
            added[key] = value
    return merged, added


def _apply_to_payload(payload: dict, merged: dict) -> dict:
    out = dict(payload)
    out["especificacoes_padronizadas"] = merged
    if _empty(out.get("marca")) and merged.get("marca"):
        out["marca"] = merged["marca"]
    if _empty(out.get("modelo")) and merged.get("modelo"):
        out["modelo"] = merged["modelo"]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill de specs vazias via título (sem chute)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Grava no Supabase. Sem esta flag, só relata (dry-run).",
    )
    parser.add_argument("--loja", choices=("kabum", "pichau", "terabyte"))
    parser.add_argument("--limit", type=int, default=0, help="0 = todos")
    args = parser.parse_args()

    if not is_configured():
        raise SystemExit(
            "Supabase não configurado: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY."
        )

    rows = fetch_all_product_payloads(args.loja)
    if args.limit and args.limit > 0:
        rows = rows[: args.limit]

    before_ok = 0
    after_ok = 0
    changed = 0
    by_cat: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "antes": 0, "depois": 0, "preenchidos": 0}
    )
    updates = []

    for row in rows:
        payload = row.get("payload") or {}
        cat = _categoria(payload) or "?"
        specs = payload.get("especificacoes_padronizadas") or {}
        if not isinstance(specs, dict):
            specs = {}
        was_complete = ficha_recommendation_complete(cat, specs)
        by_cat[cat]["total"] += 1
        if was_complete:
            before_ok += 1
            by_cat[cat]["antes"] += 1

        merged, added = propose_fills(payload)
        now_complete = ficha_recommendation_complete(cat, merged)
        if now_complete:
            after_ok += 1
            by_cat[cat]["depois"] += 1
        if added:
            changed += 1
            by_cat[cat]["preenchidos"] += 1
            new_payload = _apply_to_payload(payload, merged)
            updates.append({**row, "payload": new_payload, "added": added})

    total = len(rows) or 1
    print(f"Produtos lidos: {len(rows)}")
    print(
        f"Ficha 100% antes: {before_ok} ({100 * before_ok / total:.1f}%)"
    )
    print(
        f"Ficha 100% depois: {after_ok} ({100 * after_ok / total:.1f}%)"
        f"  delta +{after_ok - before_ok}"
    )
    print(f"Payloads com alguma chave nova: {changed}")
    print()
    print(f"{'categoria':<18} {'total':>6} {'antes':>7} {'depois':>7} {'delta':>6} {'fills':>6}")
    for cat in sorted(by_cat, key=lambda c: by_cat[c]["total"], reverse=True):
        s = by_cat[cat]
        delta = s["depois"] - s["antes"]
        print(
            f"{cat:<18} {s['total']:>6} {s['antes']:>7} {s['depois']:>7} {delta:>+6} {s['preenchidos']:>6}"
        )

    if not args.apply:
        print()
        print("Dry-run: nada gravado. Use --apply para upsert só das chaves vazias.")
        return

    if not updates:
        print("Nada para gravar.")
        return

    written = patch_product_payloads(
        [{"unique_key": u["unique_key"], "payload": u["payload"]} for u in updates]
    )
    print()
    print(f"Gravados: {written} payloads (somente chaves que estavam vazias).")


if __name__ == "__main__":
    main()
