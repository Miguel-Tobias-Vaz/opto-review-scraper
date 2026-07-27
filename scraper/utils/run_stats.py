"""
Métricas de uma execução do scraper + regras de completude (alinhado ao webhook em backend/server.js).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

# Por categoria: cada grupo exige pelo menos uma chave preenchida (OR).
SPECS_COMPLETENESS_RULES: Dict[str, List[List[str]]] = {
    "mouse": [["dpi", "sensor"]],
    "memorias": [["tipo_ddr", "capacidade"]],
    "placa_de_video": [["vram_gb"]],
    "fonte": [["potencia_w"]],
    "monitores": [["tamanho_tela", "resolucao"]],
    "ssd": [["capacidade"]],
    "processadores": [["socket", "nucleos"]],
    "teclado": [["switch", "formato"]],
    "fone_de_ouvido": [["conectividade"]],
    "placa_mae": [["socket", "formato"]],
}


def _spec_filled(specs: dict, key: str) -> bool:
    v = specs.get(key)
    if v is None or v == "":
        return False
    if isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):
        return bool(v.strip())
    return True


def specs_are_complete(categoria: Optional[str], specs: dict) -> bool:
    if not categoria or not specs:
        return False
    groups = SPECS_COMPLETENESS_RULES.get(categoria)
    if not groups:
        return True
    return all(any(_spec_filled(specs, k) for k in group) for group in groups)


class RunStats:
    def __init__(self) -> None:
        self.collected = 0
        self.skipped = 0
        self.sold_out = 0
        self.pdp_failures = 0
        self.pdp_retry_events = 0
        self.empty_specs = 0
        self.incomplete_specs = 0
        self.inc_unchanged = 0
        self.inc_new = 0
        self.inc_changed = 0
        self.listing_patches = 0
        self.flush_errors = 0
        self.by_category: Dict[str, int] = defaultdict(int)
        self.incomplete_by_category: Dict[str, int] = defaultdict(int)

    def record_collected(self, normalized: dict) -> None:
        self.collected += 1
        cat = normalized.get("categoria") or "?"
        self.by_category[cat] += 1
        specs = normalized.get("especificacoes_padronizadas") or {}
        if not specs:
            self.empty_specs += 1
        elif not specs_are_complete(cat, specs):
            self.incomplete_specs += 1
            self.incomplete_by_category[cat] += 1

    def record_skip(self) -> None:
        self.skipped += 1

    def record_sold_out(self) -> None:
        self.sold_out += 1
        self.record_skip()

    def record_pdp_failure(self) -> None:
        self.pdp_failures += 1
        self.record_skip()

    def record_pdp_retries(self, count: int) -> None:
        if count > 0:
            self.pdp_retry_events += count

    def record_incremental_unchanged(self) -> None:
        self.inc_unchanged += 1

    def record_incremental_new(self) -> None:
        self.inc_new += 1

    def record_incremental_changed(self) -> None:
        self.inc_changed += 1

    def record_listing_patch(self) -> None:
        self.listing_patches += 1

    def record_flush_error(self) -> None:
        self.flush_errors += 1

    def format_summary(self, store_name: str, mode: str) -> str:
        lines = [
            "",
            "========== RESUMO DA COLETA ==========",
            f"Loja: {store_name} | Modo: {mode}",
            f"Coletados: {self.collected} | Ignorados: {self.skipped} | "
            f"Esgotados: {self.sold_out} | Falhas PDP (apos retries): {self.pdp_failures}",
            f"Specs vazias: {self.empty_specs} | Incompletas (recomendacao): {self.incomplete_specs}",
        ]
        if self.flush_errors:
            lines.append(f"Falhas de flush (API/Supabase): {self.flush_errors}")
        if mode == "incremental" or self.inc_unchanged or self.inc_new or self.inc_changed:
            lines.append(
                f"Incremental: novos={self.inc_new} | alterados={self.inc_changed} | "
                f"sem mudanca (skip PDP)={self.inc_unchanged}"
            )
            if self.listing_patches:
                lines.append(
                    f"Atualizacoes so listagem (sem PDP): {self.listing_patches}"
                )
        if self.pdp_retry_events:
            lines.append(f"Retentativas PDP (specs vazias/erro): {self.pdp_retry_events}")

        if self.by_category:
            cat_parts = [f"{k}={v}" for k, v in sorted(self.by_category.items())]
            lines.append(f"Por categoria: {', '.join(cat_parts)}")

        if self.incomplete_by_category:
            inc_parts = [f"{k}={v}" for k, v in sorted(self.incomplete_by_category.items())]
            lines.append(f"Incompletas por categoria: {', '.join(inc_parts)}")

        lines.append("======================================")
        lines.append("")
        return "\n".join(lines)
