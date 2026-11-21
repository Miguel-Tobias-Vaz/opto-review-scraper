"""Testes de reconciliação por categoria e fail-fast de schema."""

from unittest.mock import MagicMock, patch

from scraper.utils.supabase_client import mark_missing_unavailable


def test_mark_missing_filters_by_category():
    rows_page = [
        {"link": "https://www.kabum.com.br/a", "categoria": "mouse"},
        {"link": "https://www.kabum.com.br/b", "categoria": "teclado"},
        {"link": "https://www.kabum.com.br/c", "categoria": "mouse"},
    ]

    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = rows_page

    empty = MagicMock()
    empty.status_code = 200
    empty.json.return_value = []

    with (
        patch("scraper.utils.supabase_client.is_configured", return_value=True),
        patch("scraper.utils.supabase_client.is_opto_schema", return_value=False),
        patch("scraper.utils.supabase_client.requests.get", side_effect=[resp, empty]),
        patch(
            "scraper.utils.supabase_client.mark_links_unavailable",
            return_value=2,
        ) as mark,
    ):
        # Viu só o link a — b é outra categoria; c sumiu de mouse
        n = mark_missing_unavailable(
            "kabum",
            {"https://www.kabum.com.br/a"},
            categories={"mouse"},
        )

    assert n == 2
    missing = set(mark.call_args.args[1])
    assert "https://www.kabum.com.br/c" in missing
    assert "https://www.kabum.com.br/b" not in missing
