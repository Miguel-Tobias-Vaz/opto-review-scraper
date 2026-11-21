"""Integração: analyst report → fila dirigida → decisões (sem browser)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from scraper.utils.analyst_queue import load_directed_queue
from scraper.utils.helpers import _normalize_product_link
from scraper.utils.incomplete_queue import load_incomplete_links, mark_incomplete
from scraper.utils.run_stats import specs_are_complete


def _write_report(tmp_path: Path) -> Path:
    report = {
        "loja": "kabum",
        "resumo": {"new": 1, "changed": 1, "unchanged": 2, "missing": 1},
        "categorias": {
            "mouse": {"new": 1, "changed": 1, "status": "ok"},
        },
        "itens": [
            {
                "link": "https://www.kabum.com.br/produto/10",
                "categoria": "mouse",
                "status": "new",
                "nome": "Mouse Novo",
                "preco": 99.9,
                "imagem_url": "https://img/a.jpg",
                "disponivel": True,
            },
            {
                "link": "https://www.kabum.com.br/produto/20",
                "categoria": "mouse",
                "status": "changed",
                "nome": "Mouse Preco",
                "preco": 89.9,
                "preco_sem_desconto": 120.0,
                "disponivel": True,
            },
            {
                "link": "https://www.kabum.com.br/produto/30",
                "categoria": "mouse",
                "status": "missing",
            },
        ],
    }
    path = tmp_path / "analyst_kabum_latest.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_pipeline_queue_snapshot_and_missing(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("scraper.utils.analyst_queue.DATA_DIR", tmp_path)
    _write_report(tmp_path)
    queue = load_directed_queue("kabum", "latest")

    assert queue.status_for("https://www.kabum.com.br/produto/10") == "new"
    assert queue.status_for("https://www.kabum.com.br/produto/20") == "changed"
    assert _normalize_product_link("https://www.kabum.com.br/produto/30") in queue.missing_links
    # Snapshot: não depende de recalcular hash
    assert queue.item_for("https://www.kabum.com.br/produto/20")["preco"] == 89.9
    assert not queue.empty


def test_incomplete_quarantine_roundtrip(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("scraper.utils.incomplete_queue.DATA_DIR", tmp_path)
    monkeypatch.setattr(
        "scraper.utils.incomplete_queue.ensure_base_dirs", lambda: tmp_path.mkdir(exist_ok=True)
    )
    mark_incomplete("kabum", "https://www.kabum.com.br/produto/99", categoria="mouse")
    links = load_incomplete_links("kabum")
    assert "https://www.kabum.com.br/produto/99" in links
    assert not specs_are_complete("mouse", {})


def test_directed_runner_uses_report_without_listing_crawl(tmp_path: Path, monkeypatch):
    """Garante que o caminho dirigido processa itens do relatório e missing."""
    monkeypatch.setattr("scraper.utils.analyst_queue.DATA_DIR", tmp_path)
    monkeypatch.setattr("scraper.main.DATA_DIR" if False else "scraper.config.settings.DATA_DIR", tmp_path)

    from scraper.config import settings as settings_mod

    monkeypatch.setattr(settings_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr("scraper.utils.incomplete_queue.DATA_DIR", tmp_path)
    (tmp_path / "checkpoints").mkdir(exist_ok=True)

    _write_report(tmp_path)
    queue = load_directed_queue("kabum", str(tmp_path / "analyst_kabum_latest.json"))

    marked = []
    patched = []
    upserted = []

    def fake_mark(store, links):
        marked.extend(list(links))
        return len(links)

    def fake_patch(products):
        patched.extend(products)
        return len(products)

    def fake_upsert(products):
        upserted.extend(products)
        return len(products)

    fake_details = {
        "nome": "Mouse Novo",
        "preco": 99.9,
        "imagem_url": "https://img/a.jpg",
        "especificacoes": {"dpi": "16000", "sensor": "Hero"},
        "esgotado": False,
    }

    with (
        patch("scraper.main.supabase_configured", return_value=True),
        patch("scraper.main.require_incremental_schema"),
        patch("scraper.main.BrowserManager") as BM,
        patch("scraper.main.fetch_product_details_with_retry", return_value=(fake_details, 0)),
        patch("scraper.main.mark_links_unavailable", side_effect=fake_mark),
        patch("scraper.main.patch_listing_fields", side_effect=fake_patch),
        patch("scraper.main.upsert_products", side_effect=fake_upsert),
        patch("scraper.main.send_products_to_api"),
        patch("scraper.main.save_products"),
        patch("scraper.main.setup_logger"),
        patch("scraper.main.get_store_output_file", return_value=str(tmp_path / "out.json")),
        patch("scraper.main.get_store_log_file", return_value=str(tmp_path / "log.txt")),
        patch(
            "scraper.main.get_store_checkpoint_file",
            return_value=str(tmp_path / "checkpoints" / "ck.json"),
        ),
        patch("scraper.main.clear_checkpoint"),
    ):
        bm = MagicMock()
        bm.get_page.return_value = MagicMock()
        BM.return_value = bm

        from scraper.main import _run_directed_incremental

        _run_directed_incremental("kabum", queue, fresh=True, product_limit=None)

    assert any("produto/30" in x for x in marked)
    # new → upsert (PDP); changed → patch
    assert any("produto/10" in (p.get("link") or "") for p in upserted)
    assert any("produto/20" in (p.get("link") or "") for p in patched)
