"""
Métricas de uma execução do scraper + regras de completude (alinhado ao webhook em backend/server.js).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

from scraper.config.recommendation_specs import ficha_recommendation_complete

# Por categoria: cada grupo exige pelo menos uma chave preenchida (OR).
SPECS_COMPLETENESS_RULES: Dict[str, List[List[str]]] = {
    "mouse": [["dpi", "sensor"]],
    "memorias": [["tipo_ddr", "capacidade"]],
    "placa_de_video": [["vram_gb"]],
    "fonte": [["potencia_w"]],
    "monitores": [["tamanho_tela", "resolucao"]],
    "ssd": [["capacidade"]],
    "ssd_m2": [["capacidade"]],
    "armazenamento": [["capacidade"]],
    "processadores": [["socket", "nucleos"]],
    "teclado": [["switch", "formato"]],
    "fone_de_ouvido": [["conectividade"]],
    "placa_mae": [["socket", "formato"]],
            "cooler": [["socket"]],
            "controle": [["conectividade"]],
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
        self.pdp_opened = 0
        self.completeness_retries = 0
        self.empty_specs = 0
        self.incomplete_specs = 0
        self.complete_specs = 0
        self.inc_unchanged = 0
        self.inc_new = 0
        self.inc_changed = 0
        self.listing_patches = 0
        self.directed_skipped = 0
        self.flush_errors = 0
        self.by_category: Dict[str, int] = defaultdict(int)
        self.incomplete_by_category: Dict[str, int] = defaultdict(int)
        self.duration_by_category: Dict[str, float] = {}

    def record_collected(self, normalized: dict) -> None:
        self.collected += 1
        cat = normalized.get("categoria") or "?"
        self.by_category[cat] += 1
        specs = normalized.get("especificacoes_padronizadas") or {}
        # Mesma regra do filtro --only-complete (_only_complete_for_db).
        complete = ficha_recommendation_complete(normalized.get("categoria"), specs)
        if complete:
            self.complete_specs += 1
        if not specs:
            self.empty_specs += 1
        elif not complete:
            self.incomplete_specs += 1
            self.incomplete_by_category[cat] += 1
        # Lido pelo dashboard (server.py) para o card "Ficha 100%" ao vivo.
        print(f"FICHA_OK completos={self.complete_specs}", flush=True)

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

    def record_pdp_opened(self) -> None:
        self.pdp_opened += 1

    def record_completeness_retry(self) -> None:
        self.completeness_retries += 1

    def record_incremental_unchanged(self) -> None:
        self.inc_unchanged += 1

    def record_incremental_new(self) -> None:
        self.inc_new += 1

    def record_incremental_changed(self) -> None:
        self.inc_changed += 1

    def record_listing_patch(self) -> None:
        self.listing_patches += 1

    def record_directed_skip(self) -> None:
        self.directed_skipped += 1

    def record_flush_error(self) -> None:
        self.flush_errors += 1

    def record_category_duration(self, categoria: str, seconds: float) -> None:
        self.duration_by_category[categoria] = round(seconds, 1)

    def _considered(self) -> int:
        return max(
            1,
            self.inc_new + self.inc_changed + self.inc_unchanged + self.sold_out,
        )

    def to_metrics(self, store_name: str, mode: str) -> dict:
        considered = self._considered()
        work = max(1, self.inc_new + self.inc_changed)
        return {
            "loja": store_name,
            "modo": mode,
            "coletados": self.collected,
            "ignorados": self.skipped,
            "esgotados": self.sold_out,
            "pdp_abertas": self.pdp_opened,
            "pdp_falhas": self.pdp_failures,
            "pct_pdp_sobre_trabalho": round(100.0 * self.pdp_opened / work, 1),
            "pct_unchanged": round(100.0 * self.inc_unchanged / considered, 1),
            "pct_specs_incompletas": round(
                100.0 * self.incomplete_specs / max(1, self.collected), 1
            ),
            "incremental": {
                "new": self.inc_new,
                "changed": self.inc_changed,
                "unchanged": self.inc_unchanged,
            },
            "listing_patches": self.listing_patches,
            "directed_skipped": self.directed_skipped,
            "completeness_retries": self.completeness_retries,
            "empty_specs": self.empty_specs,
            "incomplete_specs": self.incomplete_specs,
            "by_category": dict(self.by_category),
            "duration_by_category": dict(self.duration_by_category),
        }

    def format_summary(self, store_name: str, mode: str) -> str:
        considered = self._considered()
        lines = [
            "",
            "========== RESUMO DA COLETA ==========",
            f"Loja: {store_name} | Modo: {mode}",
            f"Coletados: {self.collected} | Ignorados: {self.skipped} | "
            f"Esgotados: {self.sold_out} | Falhas PDP (apos retries): {self.pdp_failures}",
            f"PDPs abertas: {self.pdp_opened} "
            f"({100.0 * self.pdp_opened / max(1, self.inc_new + self.inc_changed):.1f}% do trabalho new+changed)",
            f"Specs vazias: {self.empty_specs} | Incompletas (recomendacao): {self.incomplete_specs} "
            f"({100.0 * self.incomplete_specs / max(1, self.collected):.1f}% dos coletados)",
        ]
        if self.flush_errors:
            lines.append(f"Falhas de flush (API/Supabase): {self.flush_errors}")
        if mode == "incremental" or self.inc_unchanged or self.inc_new or self.inc_changed:
            lines.append(
                f"Incremental: novos={self.inc_new} | alterados={self.inc_changed} | "
                f"sem mudanca={self.inc_unchanged} "
                f"({100.0 * self.inc_unchanged / considered:.1f}% unchanged)"
            )
            if self.listing_patches:
                lines.append(
                    f"Atualizacoes so listagem (sem PDP): {self.listing_patches}"
                )
            if self.directed_skipped:
                lines.append(
                    f"Fila dirigida: pulados fora da fila={self.directed_skipped}"
                )
        if self.completeness_retries:
            lines.append(
                f"Retries por specs incompletas: {self.completeness_retries}"
            )
        if self.pdp_retry_events:
            lines.append(f"Retentativas PDP (erro/rede): {self.pdp_retry_events}")

        if self.by_category:
            cat_parts = [f"{k}={v}" for k, v in sorted(self.by_category.items())]
            lines.append(f"Por categoria: {', '.join(cat_parts)}")

        if self.duration_by_category:
            dur_parts = [
                f"{k}={v:.0f}s"
                for k, v in sorted(
                    self.duration_by_category.items(), key=lambda kv: -kv[1]
                )
            ]
            lines.append(f"Duracao por categoria: {', '.join(dur_parts)}")

        if self.incomplete_by_category:
            inc_parts = [f"{k}={v}" for k, v in sorted(self.incomplete_by_category.items())]
            lines.append(f"Incompletas por categoria: {', '.join(inc_parts)}")

        lines.append("======================================")
        lines.append("")
        return "\n".join(lines)

    def write_ci_summary(self, store_name: str, mode: str) -> None:
        """Append métricas ao $GITHUB_STEP_SUMMARY quando roda no Actions."""
        import os
        from pathlib import Path

        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary:
            return
        metrics = self.to_metrics(store_name, mode)
        lines = [
            f"## Scraper — {store_name} ({mode})",
            f"- Coletados: **{metrics['coletados']}**",
            f"- PDPs abertas: **{metrics['pdp_abertas']}** ({metrics.get('pct_pdp_sobre_trabalho')}% do trabalho)",
            f"- Unchanged: **{metrics['incremental']['unchanged']}** ({metrics['pct_unchanged']}%)",
            f"- Specs incompletas: **{metrics['incomplete_specs']}** ({metrics['pct_specs_incompletas']}%)",
            f"- Listing patches: **{metrics['listing_patches']}**",
            f"- Fila dirigida pulados: **{metrics['directed_skipped']}**",
            f"- Completeness retries: **{metrics['completeness_retries']}**",
        ]
        if metrics["duration_by_category"]:
            parts = ", ".join(
                f"{k}={v:.0f}s"
                for k, v in sorted(
                    metrics["duration_by_category"].items(), key=lambda kv: -kv[1]
                )[:12]
            )
            lines.append(f"- Duração/categoria: {parts}")
        Path(summary).open("a", encoding="utf-8").write("\n".join(lines) + "\n")
