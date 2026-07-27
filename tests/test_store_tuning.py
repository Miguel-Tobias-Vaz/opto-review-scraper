"""Delays/workers/flush por loja (itens 3–5 de tuning)."""

from __future__ import annotations

import os

import pytest


def test_delay_range_kabum_faster_than_pichau(monkeypatch):
    monkeypatch.delenv("SCRAPER_CI", raising=False)
    # Reimporta settings limpo (módulo já pode estar cacheado com CI)
    import importlib
    import scraper.config.settings as settings

    monkeypatch.setattr(settings, "_ci", False)
    kabum = settings.delay_range_for_store("kabum")
    pichau = settings.delay_range_for_store("pichau")
    terabyte = settings.delay_range_for_store("terabyte")

    assert kabum[0] < pichau[0]
    assert kabum[1] < pichau[1]
    assert terabyte[0] >= kabum[0]
    assert settings.SINGLE_WORKER_STORES == frozenset({"pichau", "terabyte"})
    assert 25 <= settings.FLUSH_BATCH_SIZE <= 50


def test_slow_mo_pichau_higher_than_kabum(monkeypatch):
    import scraper.config.settings as settings

    monkeypatch.setattr(settings, "_ci", False)
    assert settings.slow_mo_for_store("pichau") > settings.slow_mo_for_store("kabum")


def test_human_delay_uses_store_context(monkeypatch):
    import scraper.browser.human_behavior as hb
    import scraper.config.settings as settings

    monkeypatch.setattr(settings, "_ci", False)
    sleeps = []

    def fake_sleep(sec):
        sleeps.append(sec)

    monkeypatch.setattr(hb.time, "sleep", fake_sleep)
    monkeypatch.setattr(
        hb.random,
        "uniform",
        lambda a, b: (a + b) / 2,
    )

    hb.set_store_context("kabum")
    hb.random_delay()
    kabum_mid = sleeps[-1]

    hb.set_store_context("pichau")
    hb.random_delay()
    pichau_mid = sleeps[-1]

    assert pichau_mid > kabum_mid


def test_server_caps_workers_for_pichau():
    """Garante constante alinhada com a API local."""
    from pathlib import Path
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "local-viewer" / "server.py"
    spec = importlib.util.spec_from_file_location("opto_server_test", path)
    mod = importlib.util.module_from_spec(spec)
    # Evita executar o __main__ — só carrega constantes via exec parcial
    source = path.read_text(encoding="utf-8")
    # Extrai SINGLE_WORKER_STORES sem subir HTTP server
    ns: dict = {}
    for line in source.splitlines():
        if line.startswith("SINGLE_WORKER_STORES"):
            exec(line, ns)
            break
    assert "pichau" in ns["SINGLE_WORKER_STORES"]
    assert "terabyte" in ns["SINGLE_WORKER_STORES"]
    assert "kabum" not in ns["SINGLE_WORKER_STORES"]
