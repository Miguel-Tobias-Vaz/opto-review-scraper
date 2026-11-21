"""Camada de navegação Playwright (browser, delays, paginação)."""

from scraper.browser.browser import BrowserManager
from scraper.browser.human_behavior import random_delay, random_mouse_move, random_scroll
from scraper.browser.navigator import (
    check_listing,
    is_page_unavailable,
    next_page,
    open_page,
    scroll_page,
    wait_page_settled,
)

__all__ = [
    "BrowserManager",
    "random_delay",
    "random_mouse_move",
    "random_scroll",
    "check_listing",
    "is_page_unavailable",
    "next_page",
    "open_page",
    "scroll_page",
    "wait_page_settled",
]
