import logging
import random
import time
from contextvars import ContextVar

from scraper.config.settings import delay_range_for_store

_current_store: ContextVar[str | None] = ContextVar("scraper_store", default=None)


def set_store_context(store_name: str | None) -> None:
    """Define a loja atual (delays/ritmo). Chamado no início de cada run."""
    _current_store.set((store_name or "").strip().lower() or None)


def get_store_context() -> str | None:
    return _current_store.get()


def random_delay():
    lo, hi = delay_range_for_store(get_store_context())
    delay = random.uniform(lo, hi)
    logging.info(f"Aguardando {delay:.2f}s")
    time.sleep(delay)


def random_scroll(page):
    try:
        total_scroll = random.randint(300, 1200)
        steps = random.randint(3, 8)

        for _ in range(steps):
            page.mouse.wheel(0, total_scroll // steps)
            time.sleep(random.uniform(0.1, 0.4))

    except Exception as e:
        logging.warning(f"Erro no scroll humano: {e}")


def random_mouse_move(page):
    try:
        viewport = page.viewport_size or {"width": 1200, "height": 800}

        x = random.randint(0, viewport["width"])
        y = random.randint(0, viewport["height"])

        page.mouse.move(x, y, steps=random.randint(5, 25))

    except Exception as e:
        logging.warning(f"Erro no movimento do mouse: {e}")
