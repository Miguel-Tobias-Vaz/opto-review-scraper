from scraper.crawlers.base import CrawlContext
from scraper.utils.run_stats import RunStats


def test_crawl_skips_sold_out_without_collecting():
    collected = []
    sold_out = set()
    seen_reconcile = set()
    stats = RunStats()

    def process_card(product, link, tag, seen_links):
        collected.append(link)
        return True

    ctx = CrawlContext(
        store_name="pichau",
        category_name="teclado",
        mode="simple",
        listing_page=None,
        store_module=None,
        checkpoint_file="x",
        product_limit=None,
        process_card=process_card,
        flush=lambda: None,
        collected_total=lambda: 0,
        seen_for_reconcile=seen_reconcile,
        sold_out_links=sold_out,
        on_sold_out=stats.record_sold_out,
    )

    ctx.accept(
        {"link": "https://www.pichau.com.br/a", "esgotado": True},
        "t1",
    )
    ctx.accept(
        {"link": "https://www.pichau.com.br/b", "esgotado": False},
        "t2",
    )

    assert collected == ["https://www.pichau.com.br/b"]
    assert "https://www.pichau.com.br/a" in sold_out
    assert "https://www.pichau.com.br/a" not in seen_reconcile
    assert "https://www.pichau.com.br/b" in seen_reconcile
    assert stats.sold_out == 1
    assert ctx.collected_in_category == 1
