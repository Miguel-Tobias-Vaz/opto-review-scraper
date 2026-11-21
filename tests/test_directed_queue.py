import json
from pathlib import Path

from scraper.config.recommendation_specs import ficha_recommendation_complete
from scraper.utils.analyst_queue import load_directed_queue
from scraper.utils.helpers import _normalize_product_link
from scraper.utils.run_stats import RunStats, specs_are_complete


def test_load_directed_queue(tmp_path: Path, monkeypatch):
    report = {
        "loja": "kabum",
        "resumo": {"new": 1, "changed": 1, "unchanged": 5},
        "categorias": {
            "mouse": {"new": 1, "changed": 0},
            "teclado": {"new": 0, "changed": 1},
        },
        "itens": [
            {
                "link": "https://www.kabum.com.br/produto/1?x=1",
                "categoria": "mouse",
                "status": "new",
                "preco": 10,
            },
            {
                "link": "https://www.kabum.com.br/produto/2",
                "categoria": "teclado",
                "status": "changed",
                "preco": 20,
            },
            {
                "link": "https://www.kabum.com.br/produto/3",
                "categoria": "mouse",
                "status": "unchanged",
            },
            {
                "link": "https://www.kabum.com.br/produto/4",
                "categoria": "mouse",
                "status": "missing",
            },
        ],
    }
    path = tmp_path / "analyst_kabum_latest.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(
        "scraper.utils.analyst_queue.DATA_DIR",
        tmp_path,
    )

    queue = load_directed_queue("kabum", "latest")
    assert not queue.empty
    assert len(queue.links) == 2
    assert _normalize_product_link("https://www.kabum.com.br/produto/1?x=1") in queue
    assert "https://www.kabum.com.br/produto/3" not in queue
    assert queue.categories == {"mouse", "teclado"}
    # missing não entra em links de trabalho
    assert queue.by_status.get("https://www.kabum.com.br/produto/4") is None


def test_specs_completeness_gpu():
    assert not specs_are_complete("placa_de_video", {})
    assert not specs_are_complete("placa_de_video", {"marca": "X"})
    assert specs_are_complete("placa_de_video", {"vram_gb": 8})
    assert not ficha_recommendation_complete("placa_de_video", {"vram_gb": 8})
    assert ficha_recommendation_complete(
        "placa_de_video", {"marca": "X", "modelo": "Y", "vram_gb": 8}
    )


def test_run_stats_metrics_percentages():
    s = RunStats()
    s.inc_new = 2
    s.inc_changed = 3
    s.inc_unchanged = 5
    s.pdp_opened = 2
    s.collected = 2
    s.incomplete_specs = 1
    m = s.to_metrics("kabum", "incremental")
    assert m["pct_unchanged"] == 50.0
    assert m["pdp_abertas"] == 2
    assert "pct_pdp_sobre_trabalho" in m
    assert "incremental" in m
