"""
Sonda de fichas: abre o 1º produto de cada categoria de uma loja e registra
onde fica a ficha técnica, o que foi extraído/padronizado e o que ficou de fora.

Uso (raiz do repo):
    python scripts/probe_specs.py --store kabum
    python scripts/probe_specs.py --store pichau --category mouse,teclado --index 2

Saída: scraper/data/probe_specs_<loja>.json  (+ resumo no terminal)
Perfil de navegador separado (<loja>_probe) para não travar uma coleta em andamento.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SCRAPER_PROFILE_SUFFIX", "probe")

from scraper.browser.browser import BrowserManager  # noqa: E402
from scraper.browser.navigator import _looks_blocked, open_page  # noqa: E402
from scraper.config.categories import CATEGORIES  # noqa: E402
from scraper.config.recommendation_specs import (  # noqa: E402
    RECOMMENDATION_SPEC_ORDER,
    _spec_value_filled,
    ficha_recommendation_complete,
)
from scraper.extractors.product_details import extract_product_details  # noqa: E402
from scraper.extractors.product_list import extract_listing_links  # noqa: E402
from scraper.utils.normalizer import normalize_product, normalize_specs  # noqa: E402

# Palavras para achar na página um campo obrigatório que não foi padronizado.
HINTS = {
    "marca": r"marca",
    "modelo": r"modelo",
    "sensor": r"sensor",
    "dpi": r"\bdpi\b|cpi",
    "peso": r"peso|pesa|leve|weight",
    "conectividade": r"conex|conectividade|interface",
    "polling_rate": r"polling|taxa de (transmiss|relat|atualiza)|report rate",
    "switch": r"switch",
    "formato": r"formato|layout|form factor|padr[aã]o|tamanho",
    "bateria": r"bateria|autonomia|mah",
    "tamanho_tela": r"polegadas|tamanho da tela|tela",
    "resolucao": r"resolu",
    "taxa_atualizacao": r"taxa de atualiza|\bhz\b",
    "painel": r"painel|tipo de tela|tecnologia",
    "socket": r"socket|soquete",
    "nucleos": r"n[uú]cleos|cores",
    "frequencia_ghz": r"ghz|frequ",
    "tipo_ddr": r"ddr",
    "capacidade": r"capacidade|\b\d+\s*(gb|tb)\b",
    "velocidade_mhz": r"mhz|velocidade",
    "vram_gb": r"vram|gddr|mem[oó]ria",
    "velocidade_leitura": r"leitura|read",
    "potencia_w": r"pot[eê]ncia|watts|\bw\b",
    "certificacao": r"80 ?plus|certifica",
}

# Busca funda: palavra-chave + valor plausível (evita falso positivo em código/menus).
VALUE_HINTS = {
    "peso": r"(?:peso|pesa|leve|weight)[^\n<]{0,40}?\d+[.,]?\d*\s*(?:g\b|gr\b|gramas|kg)",
    "polling_rate": r"(?:polling|taxa de (?:transmiss|relat|atualiza|sondagem)\w*|report rate)[^\n<]{0,30}?\d+\s*k?hz",
    "bateria": r"(?:bateria|autonomia|dura[cç][aã]o)[^\n<]{0,50}?\d+\s*(?:h\b|horas|mah)",
    "painel": r"(?:painel|tipo de tela|tecnologia d[aoe] (?:tela|painel)|panel)[^\n<]{0,40}?\b(?:ips|va|tn|oled|qd-oled|mini ?led)\b",
    "socket": r"\b(?:lga\s*\d{3,4}|am[345]|fm2)\b",
    "formato": r"\b(?:atx|sfx|sfx-l|tfx)\b",
    "conectividade": r"\b(?:com fio|sem fio|wireless|bluetooth|cabo usb|com cabo|cabeado|2\.4\s*ghz)\b",
}

CONTAINERS = [
    "#technicalInfoSection",
    '[data-testid="technicalInfoSection"]',
    "div.tecnicas",
    "table.table-specification",
    "table",
    "dl",
    "#description",
    "[class*='specification' i]",
    "[class*='descri' i]",
]


def _containers(page) -> dict:
    out = {}
    for sel in CONTAINERS:
        try:
            els = page.query_selector_all(sel)
            if els:
                out[sel] = {"qtd": len(els), "texto": len(els[0].inner_text() or "")}
        except Exception:
            continue
    return out


def _hint_snippets(body: str, keys: list[str]) -> dict:
    out = {}
    for k in keys:
        m = re.search(HINTS.get(k, re.escape(k)), body, re.I)
        out[k] = re.sub(r"\s+", " ", body[max(0, m.start() - 30) : m.start() + 90]) if m else None
    return out


def _expand_hidden(page) -> None:
    """Abre abas/acordeões/"ver mais" para revelar texto escondido."""
    for label in ("Ver mais", "ver mais", "Descrição", "Especificações", "Informações", "Ficha"):
        try:
            for el in page.query_selector_all(f"button:has-text('{label}'), a:has-text('{label}')")[:4]:
                try:
                    el.click(timeout=1500)
                    page.wait_for_timeout(400)
                except Exception:
                    continue
        except Exception:
            continue


def _deep_sources(page) -> dict:
    src = {}
    try:
        src["visivel"] = page.inner_text("body")
    except Exception:
        src["visivel"] = ""
    try:
        html = page.content()
        no_code = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
        src["html_oculto"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "\n", no_code))
    except Exception:
        src["html_oculto"] = ""
    try:
        src["dados_estruturados"] = "\n".join(
            page.eval_on_selector_all(
                "script[type='application/ld+json'], script#__NEXT_DATA__, script[type='application/json']",
                "els => els.map(e => e.textContent || '')",
            )
        )
    except Exception:
        src["dados_estruturados"] = ""
    frames = []
    for fr in page.frames:
        if fr == page.main_frame:
            continue
        try:
            frames.append(fr.inner_text("body"))
        except Exception:
            continue
    src["iframes"] = "\n".join(frames)
    return src


def _deep_search(page, keys: list[str]) -> dict:
    """Para cada campo faltante: em que fonte da página aparece com valor (e o trecho)."""
    if not keys:
        return {}
    _expand_hidden(page)
    sources = _deep_sources(page)
    out = {}
    for k in keys:
        pattern = VALUE_HINTS.get(k)
        if not pattern:
            continue
        hits = {}
        for name, text in sources.items():
            m = re.search(pattern, text or "", re.I)
            if m:
                hits[name] = re.sub(r"\s+", " ", text[max(0, m.start() - 40) : m.end() + 40])
        out[k] = hits or "não encontrado em nenhuma fonte"
    return out


def probe_category(page, mod, store: str, cat: str, url: str, index: int) -> dict:
    rec: dict = {"categoria": cat, "listagem": url}
    open_page(page, url, tag=f"probe_{store}_{cat}")
    if _looks_blocked(page):
        return {**rec, "erro": "bloqueado na listagem"}
    links = list(dict.fromkeys(extract_listing_links(page, mod)))  # vitrine repete patrocinados
    if len(links) <= index:
        return {**rec, "erro": f"listagem com {len(links)} links"}
    link = links[index]
    rec["link"] = link

    open_page(page, link, tag=f"probe_{store}_{cat}_pdp")
    if _looks_blocked(page):
        return {**rec, "erro": "bloqueado na PDP"}

    det = extract_product_details(page, mod) or {}
    raw = det.get("especificacoes") or {}
    std = (
        normalize_product({**det, "link": link, "loja": store, "categoria": cat, "preco": det.get("preco") or 1})
        .get("especificacoes_padronizadas")
        or {}
    )
    required = RECOMMENDATION_SPEC_ORDER.get(cat, [])
    missing = [k for k in required if not _spec_value_filled(std, k)]
    try:
        body = page.inner_text("body")
    except Exception:
        body = ""

    return {
        **rec,
        "nome": det.get("nome"),
        "onde_esta_a_ficha": _containers(page),
        "chaves_brutas": len(raw),
        "padronizadas": std,
        "ficha_100": ficha_recommendation_complete(cat, std),
        "faltando": missing,
        # Existe na página? Trecho perto da palavra-chave do campo faltante.
        "pistas_na_pagina": _hint_snippets(body, missing),
        # Busca funda (oculto, JSON da página, iframes) com valor junto da palavra.
        "busca_funda": _deep_search(page, missing),
        # Chave que a loja mostra e o normalizador descarta (candidata a alias).
        "chaves_nao_mapeadas": {k: str(v)[:80] for k, v in raw.items() if not normalize_specs({k: v})},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True, choices=sorted(CATEGORIES))
    ap.add_argument("--category", default="", help="lista separada por vírgula (padrão: todas)")
    ap.add_argument("--index", type=int, default=0, help="qual produto da vitrine (0 = primeiro)")
    ap.add_argument("--count", type=int, default=1, help="quantos produtos por categoria")
    ap.add_argument("--out", default="", help="sufixo do arquivo de saída")
    args = ap.parse_args()

    mod = importlib.import_module(f"scraper.stores.{args.store}")
    cats = CATEGORIES[args.store]
    wanted = [c for c in args.category.split(",") if c] or list(cats)
    suffix = f"_{args.out}" if args.out else ""
    out_path = ROOT / "scraper" / "data" / f"probe_specs_{args.store}{suffix}.json"

    results = []
    bm = BrowserManager(args.store)
    try:
        page = bm.get_page()
        for cat in wanted:
            for idx in range(args.index, args.index + args.count):
                try:
                    r = probe_category(page, mod, args.store, cat, cats[cat], idx)
                except Exception as e:  # uma categoria quebrada não derruba a sonda
                    r = {"categoria": cat, "erro": str(e)[:200]}
                r["indice"] = idx
                results.append(r)
                # Salva a cada item: dá para ler parcial e não perde nada se cair.
                out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
                status = r.get("erro") or (
                    f"100%={r['ficha_100']} brutas={r['chaves_brutas']} faltando={r['faltando']}"
                )
                print(f"PROBE {args.store}/{cat}#{idx}: {status}", flush=True)
    finally:
        bm.close()
    print(f"Resultado: {out_path}")


if __name__ == "__main__":
    main()
