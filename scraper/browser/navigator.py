import logging
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from scraper.config.settings import (
    BLOCK_COOLDOWN_MAX,
    BLOCK_COOLDOWN_MIN,
    CF_WAIT_SECONDS,
    HEADLESS,
    PAGE_TIMEOUT,
    SETTLE_TIMEOUT,
)

# Sempre relativo à pasta do projeto scraper (independe do cwd)
_DEBUG_DIR = Path(__file__).resolve().parent.parent / "logs" / "debug"

_CI_FLAGS = ("1", "true", "yes")


def _is_ci() -> bool:
    return (
        os.environ.get("SCRAPER_CI", "").strip().lower() in _CI_FLAGS
        or os.environ.get("CI", "").strip().lower() in _CI_FLAGS
    )


def wait_page_settled(page, timeout: int | None = None) -> None:
    """
    Após domcontentloaded: networkidle localmente.
    No CI, analytics/ads impedem networkidle — usa load + pausa para hidratação (React/MUI).
    """
    t = SETTLE_TIMEOUT if timeout is None else timeout
    if _is_ci():
        try:
            page.wait_for_load_state("load", timeout=min(30000, t))
        except Exception:
            pass
        time.sleep(random.uniform(1.2, 2.5))
        return

    try:
        page.wait_for_load_state("networkidle", timeout=t)
    except Exception:
        # Analytics/ads mantêm requests abertos: o DOM já serve, seguimos.
        try:
            page.wait_for_load_state("load", timeout=min(10000, t))
        except Exception:
            pass


def _navigation_wait_until() -> str:
    return "load" if _is_ci() else "domcontentloaded"


def _goto_resilient(page, url: str) -> None:
    """goto com fallbacks no CI (Terabyte/Pichau podem não estabilizar em domcontentloaded)."""
    primary = _navigation_wait_until()
    fallbacks = ("domcontentloaded", "commit") if _is_ci() else ("load",)
    last_err: Exception | None = None
    for wait in (primary, *fallbacks):
        try:
            page.goto(url, timeout=PAGE_TIMEOUT, wait_until=wait)
            return
        except Exception as e:
            last_err = e
            logging.warning("goto wait_until=%s falhou para %s: %s", wait, url, e)
    if last_err:
        raise last_err


def is_page_unavailable(page) -> tuple[bool, str]:
    """
    Página inútil para scraping (manutenção anti-bot, Cloudflare, etc.).
    Retorna (indisponível, motivo).
    """
    try:
        title = (page.title() or "").lower()
        if any(
            m in title
            for m in (
                "site em manutenção",
                "site em manutencao",
                "pru pru",
                "manutenção - pru",
                "manutencao - pru",
            )
        ):
            return True, "manutencao"
    except Exception:
        pass

    try:
        html = (page.content() or "").lower()
        if "site em manutenção" in html or "site em manutencao" in html:
            if "pru pru" in html or "manutenção" in html[:8000]:
                return True, "manutencao"
    except Exception:
        pass

    if _looks_blocked(page):
        return True, "bloqueio"
    return False, ""


def check_listing(page, url: str) -> tuple[bool, str]:
    """
    is_page_unavailable + vitrine que redirecionou para outro caminho.
    URL de categoria desatualizada costuma cair na home e coletar produtos aleatórios.
    """
    unavailable, reason = is_page_unavailable(page)
    if unavailable:
        return unavailable, reason
    try:
        from urllib.parse import urlparse

        want = urlparse(url).path.rstrip("/").lower()
        got = urlparse(page.url).path.rstrip("/").lower()
    except Exception:
        return False, ""
    if want and got != want:
        logging.error(
            "URL de categoria desatualizada: %s redirecionou para %s — categoria pulada.",
            url,
            page.url,
        )
        return True, "url_desatualizada"
    return False, ""


def _cf_wait_seconds() -> int:
    if _is_ci() or HEADLESS:
        return CF_WAIT_SECONDS if _is_ci() else 45
    # Navegador visível: dá tempo de uma pessoa resolver a verificação.
    return int(os.environ.get("SCRAPER_HUMAN_CHECK_SECONDS", "300"))


def _wait_access_granted(page, tag: str, max_seconds: int | None = None) -> bool:
    """Aguarda Cloudflare / challenge passar (comum na Pichau em IPs de datacenter)."""
    if not _looks_blocked(page):
        return True
    wait = max_seconds if max_seconds is not None else _cf_wait_seconds()
    if not (_is_ci() or HEADLESS):
        try:
            page.bring_to_front()
        except Exception:
            pass
        # server.py procura esta frase para mostrar o aviso no painel.
        logging.warning(
            "VERIFICACAO HUMANA: clique em 'Confirme que e humano' na janela do navegador (%s, ate %ss).",
            tag,
            wait,
        )
    logging.warning("Desafio Cloudflare/bloqueio detectado (%s). Aguardando liberação (%ss)...", tag, wait)
    deadline = time.time() + wait
    while time.time() < deadline:
        time.sleep(3)
        try:
            if not _looks_blocked(page):
                logging.info("Página liberada após desafio: %s", page.url)
                return True
        except Exception:
            pass
    if _looks_blocked(page):
        _dump_debug(page, f"blocked_timeout__{tag}")
        return False
    return True

def _safe_filename(text: str) -> str:
    text = re.sub(r"[^\w\-_.]+", "_", text.strip().lower())
    return text[:120] if len(text) > 120 else text


def _ensure_dir(path: str):
    if path and not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def _dump_debug(page, tag: str):
    _ensure_dir(str(_DEBUG_DIR))
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = str(_DEBUG_DIR / f"{ts}__{_safe_filename(tag)}")

    try:
        page.screenshot(path=f"{base}.png", full_page=True)
    except Exception as e:
        logging.warning(f"Falha ao salvar screenshot: {e}")

    try:
        html = page.content()
        with open(f"{base}.html", "w", encoding="utf-8") as f:
            f.write(html)
    except Exception as e:
        logging.warning(f"Falha ao salvar HTML: {e}")


def _looks_blocked(page) -> bool:
    try:
        title = (page.title() or "").lower()
        if "just a moment" in title or "attention required" in title:
            return True
        if any(
            m in title
            for m in (
                "503 service",
                "502 bad gateway",
                "504 gateway",
                "service temporarily unavailable",
                "service unavailable",
            )
        ):
            return True
    except Exception:
        pass

    try:
        url = (page.url or "").lower()
        if any(x in url for x in ["captcha", "challenge", "blocked", "access-denied", "cloudflare"]):
            return True
    except Exception:
        pass

    try:
        html = (page.content() or "").lower()
        # Evita falsos positivos: scripts/analytics costumam conter "challenge" ou "cloudflare".
        markers = [
            "challenges.cloudflare.com",
            "cf-browser-verification",
            "checking your browser before accessing",
            "just a moment...",
            "ddos protection by cloudflare",
            "verifique se você é humano",
            "verify you are human",
            "access denied",
            "temporarily blocked",
            "error 1020",
            "attention required! | cloudflare",
            "503 service temporarily unavailable",
            "http error 503",
            "<title>503",
        ]
        if any(m in html for m in markers):
            return True
    except Exception:
        pass

    return False


def _cooldown():
    s = random.uniform(BLOCK_COOLDOWN_MIN, BLOCK_COOLDOWN_MAX)
    logging.warning(f"Bloqueio detectado: cooldown de {s:.1f}s.")
    time.sleep(s)


def open_page(page, url: str, tag: str = ""):
    try:
        tag = tag or url
        logging.info(f"Abrindo página: {url}")

        _goto_resilient(page, url)
        wait_page_settled(page)

        logging.info(f"URL final: {page.url}")

        time.sleep(random.uniform(0.5, 1.5) if _is_ci() else random.uniform(0.8, 2.2))

        unavailable, reason = is_page_unavailable(page)
        if unavailable and reason == "manutencao":
            logging.error(
                "Página em manutenção/bloqueio anti-bot (%s): %s",
                tag,
                page.title(),
            )
            _dump_debug(page, f"unavailable_{reason}__{tag}")
            return

        if _looks_blocked(page):
            _wait_access_granted(page, tag)
            if _is_ci():
                if _looks_blocked(page):
                    logging.warning("Bloqueio persiste no CI (%s); seguindo sem cooldown longo.", tag)
                    _dump_debug(page, f"blocked__{tag}")
            else:
                if not _wait_access_granted(page, tag):
                    logging.warning("Bloqueio persiste; recarregando uma vez...")
                    _goto_resilient(page, url)
                    wait_page_settled(page)
                    _wait_access_granted(page, f"{tag}_retry")
                if _looks_blocked(page):
                    logging.warning("Possível bloqueio/captcha detectado. Salvando debug (HTML + screenshot).")
                    _dump_debug(page, f"blocked__{tag}")
                    _cooldown()

    except Exception as e:
        logging.error(f"Erro ao abrir página {url}: {e}")
        try:
            _dump_debug(page, f"open_error__{tag}")
        except Exception:
            pass


def scroll_page(page):
    try:
        steps = random.randint(3, 6)
        for _ in range(steps):
            page.mouse.wheel(0, random.randint(600, 1100))
            time.sleep(random.uniform(0.25, 0.6))
    except Exception as e:
        logging.warning(f"Erro ao fazer scroll: {e}")


def _build_next_url(current_url: str, next_page_number: int) -> str:
    if "?" not in current_url:
        return f"{current_url}?page={next_page_number}"

    if "page=" in current_url:
        return re.sub(r"page=\d+", f"page={next_page_number}", current_url)
    if "pagina=" in current_url:
        return re.sub(r"pagina=\d+", f"pagina={next_page_number}", current_url)
    if "p=" in current_url:
        return re.sub(r"p=\d+", f"p={next_page_number}", current_url)

    return current_url + f"&page={next_page_number}"


def _is_disabled(el) -> bool:
    if el.get_attribute("disabled") is not None:
        return True
    aria = el.get_attribute("aria-disabled")
    if aria and aria.lower() == "true":
        return True
    cls = el.get_attribute("class") or ""
    return "Mui-disabled" in cls or "disabled" in cls.split()


def _first_card_href(page, store_module) -> Optional[str]:
    sel = None
    if store_module:
        sel = (store_module.PRODUCT_SELECTORS or {}).get("product_card")
    try:
        return page.eval_on_selector(sel or "a[href]", "el => el.getAttribute('href')")
    except Exception:
        return None


def _wait_listing_changed(page, store_module, before: Optional[str], timeout: float = 12.0) -> bool:
    """Paginação client-side (Pichau/MUI): espera a vitrine trocar de conteúdo."""
    if not before:
        return True
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _first_card_href(page, store_module) != before:
            return True
        time.sleep(0.5)
    return False


def next_page(page, store_module=None, current_page_no: int = 1) -> bool:
    """
    Paginação robusta:
    - Kabum: nextLink
    - Pichau: a[aria-label='Go to next page'] (só o clique avança; ?page=N por URL volta à 1)
    - fallback: rel=next / textos / URL
    """
    try:
        next_selector = None
        if store_module:
            next_selector = store_module.PRODUCT_SELECTORS.get("next_page")

        # 1) seletor da loja
        if next_selector:
            el = page.query_selector(next_selector)
            if el:
                try:
                    if _is_disabled(el):
                        logging.info("Botão de próxima página desabilitado: fim da paginação.")
                        return False

                    before = _first_card_href(page, store_module)

                    logging.info("Indo para próxima página (click)")
                    el.scroll_into_view_if_needed()
                    time.sleep(random.uniform(0.3, 0.9))
                    el.click(timeout=7000)

                    wait_page_settled(page)
                    changed = _wait_listing_changed(page, store_module, before)
                    logging.info(f"URL final (next): {page.url} | vitrine trocou={changed}")

                    time.sleep(random.uniform(1.0, 2.5))

                    if _looks_blocked(page):
                        logging.warning("Bloqueio após next_page. Salvando debug e cooldown.")
                        _dump_debug(page, "blocked__next_page")
                        _cooldown()

                    if not changed:
                        logging.info("Vitrine não mudou após o clique: fim da paginação.")
                        return False

                    return True
                except Exception:
                    pass

        # 2) fallback por seletores comuns
        for sel in [
            "a[rel='next']",
            "a.nextLink[rel='next']",
            "ul.pagination a.nextLink",
            "button[aria-label='Go to next page']",
            "button[aria-label*='next page']",
            "button[aria-label*='next']",
            "a:has-text('Próxima')",
            "button:has-text('Próxima')",
            "a:has-text('Next')",
            "button:has-text('Next')",
        ]:
            el = page.query_selector(sel)
            if el:
                try:
                    disabled = el.get_attribute("disabled")
                    aria_disabled = el.get_attribute("aria-disabled")

                    if disabled is not None or (aria_disabled and aria_disabled.lower() == "true"):
                        continue

                    logging.info("Indo para próxima página (fallback click)")
                    el.scroll_into_view_if_needed()
                    time.sleep(random.uniform(0.3, 0.9))
                    el.click(timeout=7000)

                    wait_page_settled(page)
                    logging.info(f"URL final (next): {page.url}")

                    time.sleep(random.uniform(1.0, 2.5))

                    if _looks_blocked(page):
                        logging.warning("Bloqueio após next_page. Salvando debug e cooldown.")
                        _dump_debug(page, "blocked__next_page")
                        _cooldown()

                    return True
                except Exception:
                    continue

        # 3) fallback por URL
        next_no = current_page_no + 1
        next_url = _build_next_url(page.url, next_no)

        if next_url != page.url:
            logging.info(f"Indo para próxima página (url): {next_url}")
            page.goto(next_url, wait_until=_navigation_wait_until(), timeout=PAGE_TIMEOUT)
            wait_page_settled(page)
            logging.info(f"URL final (next): {page.url}")

            time.sleep(random.uniform(1.0, 2.5))

            if _looks_blocked(page):
                logging.warning("Bloqueio após next_page (url). Salvando debug e cooldown.")
                _dump_debug(page, "blocked__next_page_url")
                _cooldown()

            return True

        return False

    except Exception as e:
        logging.warning(f"Erro ao navegar para próxima página: {e}")
        return False