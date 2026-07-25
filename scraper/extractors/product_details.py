import logging
import re
from typing import Optional
from urllib.parse import unquote, urljoin

from scraper.extractors.specs_parser import extract_specs
from scraper.utils.helpers import clean_price, normalize_name


def _safe_text(el):
    try:
        if not el:
            return None
        return el.inner_text().strip()
    except Exception:
        return None


def _extract_prices_from_html_text(text: str):
    """
    Fallback final. Tenta achar preços no texto, mas remove parcela quando detecta.
    """
    if not text:
        return (None, None)

    price_re = re.compile(r"R\$\s*[\d\.]+,\d{2}")
    found = price_re.findall(text)
    vals = [clean_price(x) for x in found]
    vals = [v for v in vals if v is not None]

    if not vals:
        return (None, None)

    lowered = text.lower()

    # se houver parcelamento, remove o último valor (parcela)
    if ("x de" in lowered or "em até" in lowered) and len(vals) >= 3:
        vals = vals[:-1]

    if len(vals) == 1:
        return (vals[0], None)

    return (min(vals), max(vals))


def _extract_kabum_detail_prices(page, selectors):
    """Kabum — preço atual + preço riscado (sem desconto), quando existir."""
    preco = None
    preco_sem_desconto = None
    try:
        current_el = page.query_selector(selectors.get("detail_price"))
        if current_el:
            preco = clean_price(_safe_text(current_el))
    except Exception:
        pass
    try:
        old_sel = selectors.get("detail_old_price")
        if old_sel:
            old_el = page.query_selector(old_sel)
            if old_el:
                preco_sem_desconto = clean_price(_safe_text(old_el))
    except Exception:
        pass
    return preco, preco_sem_desconto


def _extract_pichau_detail_prices(page, selectors):
    """Pichau — PIX (detail_price) + total/cheio (detail_total_price) como sem desconto."""
    preco = None
    preco_sem_desconto = None
    try:
        current_el = page.query_selector(selectors.get("detail_price"))
        if current_el:
            preco = clean_price(_safe_text(current_el))
    except Exception:
        pass
    try:
        total_sel = selectors.get("detail_total_price")
        if total_sel:
            total_el = page.query_selector(total_sel)
            if total_el:
                preco_sem_desconto = clean_price(_safe_text(total_el))
    except Exception:
        pass
    return preco, preco_sem_desconto


def _absolute_image_url(url: str, page_url: str) -> Optional[str]:
    if not url or not str(url).strip():
        return None
    u = str(url).strip()
    if u.startswith("http://") or u.startswith("https://"):
        return u
    if u.startswith("//"):
        return "https:" + u
    try:
        return urljoin(page_url, u)
    except Exception:
        return None


def _extract_image_url(page, store_module) -> Optional[str]:
    selectors = getattr(store_module, "PRODUCT_SELECTORS", {}) or {}
    page_url = page.url or ""

    sel = selectors.get("product_image")
    if sel:
        try:
            el = page.query_selector(sel)
            if el:
                c = el.get_attribute("content")
                if c:
                    abs_u = _absolute_image_url(c, page_url)
                    if abs_u:
                        return abs_u
                for attr in ("src", "data-src", "data-lazy-src", "data-original"):
                    v = el.get_attribute(attr)
                    if v:
                        abs_u = _absolute_image_url(v, page_url)
                        if abs_u:
                            return abs_u
        except Exception:
            pass

    for meta_sel in (
        "meta[property='og:image']",
        "meta[property='og:image:secure_url']",
        "meta[name='twitter:image']",
        "meta[name='twitter:image:src']",
    ):
        try:
            el = page.query_selector(meta_sel)
            if el:
                c = el.get_attribute("content")
                if c:
                    abs_u = _absolute_image_url(c, page_url)
                    if abs_u:
                        return abs_u
        except Exception:
            pass

    return None


def _extract_generic_detail_prices(page, selectors):
    preco = None
    preco_sem_desconto = None
    try:
        price_sel = selectors.get("price")
        if price_sel:
            el = page.query_selector(price_sel)
            if el:
                preco = clean_price(_safe_text(el))
    except Exception:
        pass
    try:
        old_sel = selectors.get("old_price")
        if old_sel:
            el = page.query_selector(old_sel)
            if el:
                preco_sem_desconto = clean_price(_safe_text(el))
    except Exception:
        pass
    return preco, preco_sem_desconto


def _is_junk_detail_name(nome: Optional[str]) -> bool:
    if not nome or len(str(nome).strip()) < 6:
        return True
    n = str(nome).strip().lower()
    if "terabyteshop.com" in n and len(n) <= 32:
        return True
    if re.fullmatch(r"(www\.)?[\w-]+\.(com\.br|com)", n):
        return True
    return False


def _name_from_terabyte_url(link: str) -> Optional[str]:
    m = re.search(r"/produto/\d+/([^/?#]+)", link or "", re.I)
    if not m:
        return None
    slug = unquote(m.group(1))
    nome = re.sub(r"[-_]+", " ", slug)
    nome = re.sub(r"\s+", " ", nome).strip()
    return normalize_name(nome) if len(nome) >= 6 else None


def _extract_detail_name(page, store_module) -> Optional[str]:
    selectors = store_module.PRODUCT_SELECTORS
    store_name = getattr(store_module, "STORE_NAME", "").lower()
    nome = None

    try:
        name_sel = selectors.get("product_name") or "h1"
        el = page.query_selector(name_sel)
        if el:
            nome = normalize_name(el.inner_text())
    except Exception:
        pass

    if _is_junk_detail_name(nome):
        nome = None

    if not nome:
        for meta_sel in ("meta[property='og:title']", "meta[name='twitter:title']"):
            try:
                el = page.query_selector(meta_sel)
                if el:
                    raw = el.get_attribute("content") or ""
                    raw = re.sub(
                        r"\s*[-–|]\s*(TerabyteShop|Terabyte)\s*$",
                        "",
                        raw,
                        flags=re.I,
                    )
                    candidate = normalize_name(raw)
                    if candidate and not _is_junk_detail_name(candidate):
                        nome = candidate
                        break
            except Exception:
                continue

    if store_name == "terabyte" and _is_junk_detail_name(nome):
        nome = _name_from_terabyte_url(page.url) or nome

    return nome if not _is_junk_detail_name(nome) else _name_from_terabyte_url(page.url)


def extract_product_details(page, store_module):
    selectors = store_module.PRODUCT_SELECTORS
    store_name = getattr(store_module, "STORE_NAME", "").lower()

    nome = _extract_detail_name(page, store_module)
    preco = None
    preco_sem_desconto = None
    esgotado = False

    # Preço por loja (DETALHE)
    try:
        if store_name == "kabum":
            preco, preco_sem_desconto = _extract_kabum_detail_prices(page, selectors)

        elif store_name == "pichau":
            preco, preco_sem_desconto = _extract_pichau_detail_prices(page, selectors)

        else:
            preco, preco_sem_desconto = _extract_generic_detail_prices(page, selectors)

    except Exception:
        pass

    # Esgotado (só para pular o item; não vai no payload)
    try:
        stock_sel = selectors.get("stock_check")
        if stock_sel and page.query_selector(stock_sel):
            esgotado = True
    except Exception:
        pass

    try:
        if preco is None:
            body_text = page.inner_text("body")
            p1, p2 = _extract_prices_from_html_text(body_text)
            preco = p1
            if preco_sem_desconto is None:
                preco_sem_desconto = p2
    except Exception:
        pass

    imagem_url = _extract_image_url(page, store_module)

    especificacoes = {}
    try:
        especificacoes = extract_specs(page, store_module=store_module) or {}
        if not isinstance(especificacoes, dict):
            especificacoes = {}
    except Exception as e:
        logging.debug("extract_specs PDP: %s", e)

    return {
        "nome": nome,
        "preco": preco,
        "preco_sem_desconto": preco_sem_desconto,
        "esgotado": esgotado,
        "imagem_url": imagem_url,
        "especificacoes": especificacoes,
    }