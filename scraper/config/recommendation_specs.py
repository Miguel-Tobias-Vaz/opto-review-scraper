"""
Chaves de especificação para recomendação e exibição.

Filosofia: poucos campos, bem preenchidos. Só entram chaves que:
- o webhook exige para considerar a ficha útil (grupos em SPECS_COMPLETENESS_RULES), ou
- aparecem com frequência real na PDP / título após normalização.

Alinhado ao frontend em `frontend/src/utils/recommendationSpecs.js`.
"""

from __future__ import annotations

from typing import Dict, FrozenSet, List, Optional

from scraper.config.categories import CATEGORY_DISPLAY_NAMES

# Ordem na UI — chaves ausentes são omitidas (não mostram linha vazia)
RECOMMENDATION_SPEC_ORDER: Dict[str, List[str]] = {
    "mouse": [
        "marca",
        "modelo",
        "sensor",
        "dpi",
        "peso",
        "conectividade",
        "polling_rate",
    ],
    "teclado": [
        "marca",
        "modelo",
        "switch",
        "formato",
        "conectividade",
    ],
    "fone_de_ouvido": [
        "marca",
        "modelo",
        "conectividade",
        "peso",
        "bateria",
    ],
    "monitores": [
        "marca",
        "modelo",
        "tamanho_tela",
        "resolucao",
        "taxa_atualizacao",
        "painel",
    ],
    "processadores": [
        "marca",
        "modelo",
        "socket",
        "nucleos",
        "frequencia_ghz",
    ],
    "placa_mae": [
        "marca",
        "modelo",
        "socket",
        "formato",
    ],
    "memorias": [
        "marca",
        "modelo",
        "tipo_ddr",
        "capacidade",
        "velocidade_mhz",
    ],
    "placa_de_video": [
        "marca",
        "modelo",
        "vram_gb",
    ],
    "ssd": [
        "marca",
        "modelo",
        "capacidade",
        "formato",
        "velocidade_leitura",
    ],
    "ssd_m2": [
        "marca",
        "modelo",
        "capacidade",
        "formato",
        "velocidade_leitura",
    ],
    "fonte": [
        "marca",
        "modelo",
        "potencia_w",
        "certificacao",
        "formato",
    ],
    "microfone": [
        "marca",
        "modelo",
        "conectividade",
    ],
    "controle": [
        "marca",
        "modelo",
        "conectividade",
    ],
    "cooler": [
        "marca",
        "modelo",
        "socket",
    ],
    "fans": [
        "marca",
        "modelo",
    ],
    "gabinete": [
        "marca",
        "modelo",
        "formato",
    ],
    "armazenamento": [
        "marca",
        "modelo",
        "capacidade",
        "formato",
    ],
}

RECOMMENDATION_SPEC_KEYS: Dict[str, FrozenSet[str]] = {
    k: frozenset(v) for k, v in RECOMMENDATION_SPEC_ORDER.items()
}


def recommendation_keys_for_category(categoria: str) -> FrozenSet[str]:
    key = normalize_categoria_key(categoria)
    if not key:
        return frozenset()
    return RECOMMENDATION_SPEC_KEYS.get(key, frozenset())


def normalize_categoria_key(categoria: Optional[str]) -> Optional[str]:
    """Aceita chave canônica (`mouse`) ou rótulo de exibição (`Mouse`)."""
    if not categoria:
        return None
    raw = str(categoria).strip().lower()
    if raw in RECOMMENDATION_SPEC_ORDER:
        return raw
    hits = [
        k
        for k, label in CATEGORY_DISPLAY_NAMES.items()
        if str(label).strip().lower() == raw
    ]
    if len(hits) == 1:
        return hits[0]
    return raw


def _spec_value_filled(specs: dict, key: str) -> bool:
    v = (specs or {}).get(key)
    if v is None or v == "":
        return False
    if isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):
        return bool(v.strip())
    return True


def ficha_recommendation_complete(categoria: str | None, specs: dict | None) -> bool:
    """True só se todos os campos de RECOMMENDATION_SPEC_ORDER estão preenchidos."""
    key = normalize_categoria_key(categoria)
    if not key:
        return False
    keys = RECOMMENDATION_SPEC_ORDER.get(key)
    if not keys:
        return True
    if not specs:
        return False
    if key == "fone_de_ouvido":
        # Peso é opcional (lojas raramente informam); fone com fio não tem bateria.
        keys = [k for k in keys if k != "peso" and (k != "bateria" or _is_wireless(specs))]
    return all(_spec_value_filled(specs, k) for k in keys)


def _is_wireless(specs: dict) -> bool:
    conect = str(specs.get("conectividade") or "").lower()
    return specs.get("wireless") is True or any(
        w in conect for w in ("sem fio", "bluetooth", "wireless", "2.4")
    )
