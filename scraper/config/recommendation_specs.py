"""
Chaves de especificação para recomendação e exibição.

Filosofia: poucos campos, bem preenchidos. Só entram chaves que:
- o webhook exige para considerar a ficha útil (grupos em SPECS_COMPLETENESS_RULES), ou
- aparecem com frequência real na PDP / título após normalização.

Alinhado ao frontend em `frontend/src/utils/recommendationSpecs.js`.
"""

from __future__ import annotations

from typing import Dict, FrozenSet, List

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
    if not categoria:
        return frozenset()
    return RECOMMENDATION_SPEC_KEYS.get(categoria, frozenset())
