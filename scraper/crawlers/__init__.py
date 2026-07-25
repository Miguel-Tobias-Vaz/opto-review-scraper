"""Estratégias de navegação de catálogo."""

from scraper.crawlers.base import CrawlContext
from scraper.crawlers.paginated import crawl_paginated
from scraper.crawlers.scroll import crawl_scroll

__all__ = ["CrawlContext", "crawl_paginated", "crawl_scroll"]

