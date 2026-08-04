import logging
import os
import re
import time
from typing import Optional
from urllib.parse import unquote, urljoin, urlparse

from scraper.browser.navigator import _dump_debug, is_page_unavailable
from scraper.extractors.product_record import is_valid_product_link
from scraper.extractors.product_details import (
    _looks_like_installment_pair,
    _parse_pichau_price_box,
)
from scraper.utils.helpers import clean_price, normalize_name, is_error_page_name
from scraper.utils.normalizer import _strip_parcelamento_do_texto

# Variações comuns em listagens (Terabyte/Kabum)
PRICE_RE = re.compile(r"R\$\s*[\d\.]+,\d{2}|R\$[\d\.]+,\d{2}")

# "De" costuma ser até ~15× o à vista; acima disso costuma ser lixo do DOM (outro card, frete, etc.)
_MAX_DE_VS_POR_RATIO = 15.0

_CI_FLAGS = ("1", "true", "yes")

_PICHAU_LISTING_SELECTORS = (
    "a[data-cy='list-product']",
    "a[href*='/produto/']",
    "article a[href]",
    "[class*='product'] a[href]",
    "main a[href]",
)

_TERABYTE_LISTING_SELECTORS = (
    "a[href*='/produto/']",
    ".product-item",
    "article a[href]",
)


def _is_ci() -> bool:
    return (
        os.environ.get("SCRAPER_CI", "").strip().lower() in _CI_FLAGS
        or os.environ.get("CI", "").strip().lower() in _CI_FLAGS
    )


def prepare_listing_page(page, store_module) -> None:
    """Aguarda vitrine hidratar (Pichau/Terabyte renderizam cards via JS após domcontentloaded)."""
    store_name = getattr(store_module, "STORE_NAME", "").lower()
    if store_name == "pichau":
        selectors = _PICHAU_LISTING_SELECTORS
    elif store_name == "terabyte":
        selectors = _TERABYTE_LISTING_SELECTORS
    else:
        return

    unavailable, reason = is_page_unavailable(page)
    if unavailable:
        logging.warning(
            "%s: página indisponível (%s), pulando espera de vitrine | title=%s",
            store_name,
            reason,
            page.title(),
        )
        if store_name == "pichau":
            _dump_debug(page, f"pichau_unavailable_{reason}")
        return

    timeout = 25000 if _is_ci() else 30000
    try:
        page.evaluate(
            "() => window.scrollBy(0, Math.min(900, document.body?.scrollHeight || 900))"
        )
    except Exception:
        pass

    for i, sel in enumerate(selectors):
        try:
            # Só o seletor principal merece a espera longa; os fallbacks existem
            # para markup antigo e não devem custar 30s cada.
            page.wait_for_selector(
                sel, timeout=timeout if i == 0 else 5000, state="attached"
            )
            logging.info("%s: vitrine detectada (%s)", store_name, sel)
            if store_name == "pichau":
                time.sleep(1.0 if _is_ci() else 0.5)
            return
        except Exception:
            continue

    logging.warning("%s: timeout aguardando produtos na vitrine", store_name)
    if store_name == "pichau":
        try:
            unavail, reason = is_page_unavailable(page)
            logging.warning("Pichau: indisponível=%s (%s) | title=%s", unavail, reason, page.title())
            _dump_debug(page, f"pichau_listing_empty_{store_name}")
        except Exception:
            pass


def _coerce_listing_prices_sane(preco, preco_sem_desconto):
    """
    Descarta preço antigo incoerente com o atual na vitrine.
    Evita min/max em texto do card pegando R$ de vizinhos (ex.: Kabum)
    e parcela (ex.: 79,41 × 12 ≈ 952,93) como se fosse à vista.
    """
    if preco is not None and preco_sem_desconto is not None:
        if _looks_like_installment_pair(preco, preco_sem_desconto):
            return preco_sem_desconto, None
    if preco is None or preco_sem_desconto is None:
        return preco, preco_sem_desconto
    if preco_sem_desconto <= preco:
        return preco, None
    if preco_sem_desconto > preco * _MAX_DE_VS_POR_RATIO:
        return preco, None
    return preco, preco_sem_desconto


def _get_root_domain(url: str) -> str:
    parts = url.split("/")
    if len(parts) >= 3:
        return parts[0] + "//" + parts[2]
    return url


def _is_junk_listing_name(nome: Optional[str]) -> bool:
    """Rejeita título de vitrine que é só domínio, URL, erro HTTP ou lixo curto."""
    if not nome or len(str(nome).strip()) < 6:
        return True
    if is_error_page_name(nome):
        return True
    n = re.sub(r"\s+", " ", str(nome).strip().lower())
    if n.startswith("http://") or n.startswith("https://"):
        return True
    if re.fullmatch(r"(www\.)?[\w-]+\.(com\.br|com|net|shop)(/[\w-]*)?", n):
        return True
    if n in ("www.terabyteshop.com.br", "terabyteshop.com.br", "www.kabum.com.br", "www.pichau.com.br"):
        return True
    if "terabyteshop.com" in n and len(n) <= 28:
        return True
    return False


def _name_from_link_slug(link: str, store_name: str) -> Optional[str]:
    """Fallback: slug legível a partir da URL do produto."""
    if not link:
        return None
    lower = link.lower()
    slug = None
    if store_name == "terabyte" or "terabyteshop" in lower:
        m = re.search(r"/produto/\d+/([^/?#]+)", link, re.I)
        if m:
            slug = unquote(m.group(1))
    elif store_name == "kabum" or "kabum.com.br" in lower:
        m = re.search(r"/produto/\d+/([^/?#]+)", link, re.I)
        if m:
            slug = unquote(m.group(1))
    elif store_name == "pichau" or "pichau.com.br" in lower:
        path = urlparse(link).path.strip("/")
        if path and "/produto" not in path.lower():
            slug = path.split("/")[-1]
    if not slug:
        return None
    nome = re.sub(r"[-_]+", " ", slug)
    nome = re.sub(r"\s+", " ", nome).strip()
    return normalize_name(nome) if len(nome) >= 6 else None


def _extract_terabyte_listing_name(a, container, selectors, link: str) -> Optional[str]:
    """Terabyte: título no card, atributos do link ou slug da URL — nunca só o domínio."""
    list_name_sel = selectors.get("list_name") or ""
    for sel in [s.strip() for s in list_name_sel.split(",") if s.strip()]:
        try:
            name_el = container.query_selector(sel)
            if name_el:
                candidate = normalize_name(_safe_text(name_el))
                if candidate and not _is_junk_listing_name(candidate):
                    return candidate
        except Exception:
            continue

    for attr in ("title", "aria-label"):
        try:
            candidate = normalize_name(a.get_attribute(attr))
            if candidate and not _is_junk_listing_name(candidate):
                return candidate
        except Exception:
            continue

    try:
        img = container.query_selector("img[alt]")
        if img:
            alt = normalize_name(img.get_attribute("alt"))
            if alt and not _is_junk_listing_name(alt):
                return alt
    except Exception:
        pass

    anchor_txt = normalize_name(_safe_text(a))
    if anchor_txt and not _is_junk_listing_name(anchor_txt):
        return anchor_txt

    return _name_from_link_slug(link, "terabyte")


def _safe_text(el):
    try:
        if not el:
            return None
        return el.inner_text().strip()
    except Exception:
        return None


def _closest_container(el):
    """
    Wrapper do card na listagem (não o próprio <a>).
    Se devolvermos só o link, o preço fica fora do container (comum na Terabyte) e preco fica null.
    """
    try:
        handle = el.evaluate_handle(
            """
            (node) => {
                if (!node) return null;
                const li = node.closest && node.closest('li, article');
                if (li) return li;
                let current = node.tagName === 'A' ? node.parentElement : node;
                for (let i = 0; i < 14 && current; i++) {
                    const t = current.tagName;
                    if (t && (t === 'ARTICLE' || t === 'LI' || t === 'SECTION')) {
                        return current;
                    }
                    if (t === 'DIV') {
                        const cls = String(current.className || '').toLowerCase();
                        if (cls.includes('product') || cls.includes('produto') || cls.includes('item')
                            || cls.includes('card') || cls.includes('box')) {
                            return current;
                        }
                    }
                    current = current.parentElement;
                }
                current = node.tagName === 'A' ? node.parentElement : node;
                for (let i = 0; i < 10 && current; i++) {
                    if (current.tagName && ['ARTICLE', 'LI', 'DIV', 'SECTION'].includes(current.tagName)) {
                        return current;
                    }
                    current = current.parentElement;
                }
                return node.parentElement || node;
            }
            """
        )
        return handle.as_element()
    except Exception:
        return None


def _extract_prices_from_text(text: str):
    if not text:
        return (None, None)

    # Sem strip, "R$ 952,93 em até 12x de R$ 79,41" → min() = parcela.
    cleaned = _strip_parcelamento_do_texto(text)
    matches = PRICE_RE.findall(cleaned)
    if not matches:
        return (None, None)

    values = [clean_price(m) for m in matches]
    values = [v for v in values if v is not None]

    if not values:
        return (None, None)

    if len(values) == 1:
        return (values[0], None)

    lo, hi = min(values), max(values)
    if _looks_like_installment_pair(lo, hi):
        return (hi, None)
    return (lo, hi)


def _terabyte_is_sold_out(container) -> bool:
    try:
        sold = container.query_selector(
            "div.tbt_esgotado, .tbt_esgotado, [class*='esgotado'], "
            "button:has-text('Todos Vendidos'), span:has-text('Todos Vendidos')"
        )
        if sold:
            txt = (_safe_text(sold) or "").lower()
            if not txt:
                return True
            return (
                "todos vendidos" in txt
                or "vendidos" in txt
                or "esgotado" in txt
            )
    except Exception:
        pass
    return False


def _kabum_listing_sold_out(container, container_text: str) -> bool:
    """Kabum: badge/texto de esgotado, ou card sem preço na vitrine."""
    text = (container_text or "").lower()
    if (
        "esgotado" in text
        or "indisponível" in text
        or "indisponivel" in text
        or "sem estoque" in text
        or "avise-me" in text
        or "avise me" in text
    ):
        return True
    try:
        for sel in (
            "button:has-text('Esgotado')",
            "button:has-text('ESGOTADO')",
            "[class*='soldOut']",
            "[class*='outOfStock']",
            "[class*='unavailable']",
            "[data-testid*='sold']",
        ):
            if container.query_selector(sel):
                return True
    except Exception:
        pass
    # Sem preço no card (nem seletor, nem R$ no texto) ≈ esgotado na Kabum
    try:
        has_price_el = bool(
            container.query_selector(
                "span.priceCard, .priceCard, [class*='priceCard']"
            )
        )
    except Exception:
        has_price_el = False
    if not has_price_el and "r$" not in text and "r $" not in text:
        return True
    return False


def _pichau_listing_sold_out(container, container_text: str) -> bool:
    """Badge/botão de esgotado no card da vitrine Pichau."""
    try:
        for sel in (
            "button:has-text('ESGOTADO')",
            "button:has-text('Esgotado')",
            "[class*='outOfStock']",
            "[class*='soldOut']",
            "[class*='indispon']",
        ):
            if container.query_selector(sel):
                return True
    except Exception:
        pass

    text = (container_text or "").lower()
    return (
        "esgotado" in text
        or "produto indisponível" in text
        or "produto indisponivel" in text
        or "sem estoque" in text
    )


def _is_out_of_stock_by_text(text: str, store_module):
    if not text:
        return False

    t = text.lower()
    keywords = getattr(store_module, "STOCK_KEYWORDS", [])

    # Frases longas primeiro (menos falso positivo)
    ordered = sorted((keywords or []), key=lambda k: len(str(k)), reverse=True)
    for k in ordered:
        if k and str(k).lower() in t:
            return True

    return False


def _same_domain(page_url: str, href: str) -> bool:
    try:
        page_host = urlparse(page_url).netloc.replace("www.", "")
        href_host = urlparse(href).netloc.replace("www.", "")
        return page_host == href_host
    except Exception:
        return False


def _abs_image_url(page_url: str, src: str) -> Optional[str]:
    if not src or not str(src).strip():
        return None
    src = str(src).strip()
    if src.startswith("//"):
        return "https:" + src
    if src.startswith("http://") or src.startswith("https://"):
        return src
    if src.startswith("/"):
        return urljoin(page_url, src)
    return urljoin(page_url, "/" + src.lstrip("./"))


def _is_placeholder_image_url(url: str) -> bool:
    if not url:
        return True
    lower = url.lower()
    if lower.startswith("data:"):
        return True
    if "placeholder" in lower or "blank.gif" in lower or "1x1" in lower:
        return True
    if len(url) < 16:
        return True
    return False


def _img_src_attrs(img):
    if not img:
        return ""
    return (
        img.get_attribute("src")
        or img.get_attribute("data-src")
        or img.get_attribute("data-lazy-src")
        or img.get_attribute("data-original")
        or ""
    )


def _kabum_src_matches_product_pid(src: str, pid: str) -> bool:
    """
    O src precisa conter o ID do anúncio Kabum (mesmo de /produto/{id}/).
    Inclui marketplace Mirakl: .../fotos/sync_mirakl/{id}/... (não confunde com /fotos/{id}/).
    """
    if not src or not pid:
        return False
    s = src.replace("\\", "/")
    if f"sync_mirakl/{pid}/" in s:
        return True
    if f"/fotos/{pid}/" in s:
        return True
    if f"produtos/fotos/{pid}/" in s.lower():
        return True
    return False


def _kabum_listing_image_url(page_url: str, container, anchor, product_link: str) -> Optional[str]:
    """Só aceita <img> cujo src traz o ID do produto — evita roubar foto do card vizinho."""
    m = re.search(r"/produto/(\d+)/", product_link)
    if not m:
        return None
    pid = m.group(1)
    roots = []
    try:
        if anchor:
            roots.append(anchor)
    except Exception:
        pass
    roots.append(container)
    for root in roots:
        if not root:
            continue
        try:
            for img in root.query_selector_all("img[src], img[data-src], img[data-lazy-src]"):
                src = _img_src_attrs(img)
                if not src:
                    continue
                if not _kabum_src_matches_product_pid(src, pid):
                    continue
                u = _abs_image_url(page_url, src)
                if u and not _is_placeholder_image_url(u):
                    return u
        except Exception:
            continue
    return None


def _pichau_slug_tokens(product_link: str):
    """
    Partes do path úteis para casar com o nome do arquivo da imagem no catálogo.
    Ex.: .../mouse-acer-m117-...-m117-bk -> acer, m117, m117-bk, botoes-preto, ...
    """
    if not product_link:
        return []
    path = urlparse(product_link).path.strip("/").lower()
    if not path:
        return []
    parts = [p for p in path.split("-") if p]
    noise = frozenset(
        {
            "mouse",
            "gamer",
            "sem",
            "fio",
            "www",
            "com",
            "br",
            "pichau",
            "produto",
            "produtos",
        }
    )
    tokens = []
    for p in parts:
        if p in noise:
            continue
        if p.isdigit():
            continue
        if re.fullmatch(r"\d+dpi", p):
            continue
        if len(p) < 2:
            continue
        tokens.append(p)
    for i in range(len(parts) - 1):
        duo = f"{parts[i]}-{parts[i+1]}"
        if len(duo) >= 4:
            tokens.append(duo)
    # Último segmento costuma ser o SKU (ex.: g220-bk)
    if parts:
        tokens.append(parts[-1])
    # Arquivos às vezes usam SKU sem hífen (m117bk.jpg)
    extra = []
    for t in tokens:
        if "-" in t:
            extra.append(t.replace("-", ""))
    tokens.extend(extra)
    out, seen = [], set()
    for t in tokens:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _pichau_score_src_against_tokens(src_lower: str, tokens) -> int:
    if not src_lower or not tokens:
        return 0
    score = 0
    for t in tokens:
        if len(t) >= 2 and t in src_lower:
            score += len(t)
    return score


def _pichau_best_image_in_element(page_url: str, root, product_link: str):
    """Escolhe o <img> cujo src melhor casa com o slug do produto (evita sempre m617-lit0.jpg)."""
    tokens = _pichau_slug_tokens(product_link)
    try:
        imgs = root.query_selector_all("img[src], img[data-src], img[data-lazy-src], img[data-original]")
    except Exception:
        return None
    best_src = None
    best_score = -1
    for img in imgs:
        src = _img_src_attrs(img)
        if not src:
            continue
        sl = src.lower()
        sc = _pichau_score_src_against_tokens(sl, tokens)
        if sc > best_score:
            best_score = sc
            best_src = src
    if best_src and best_score > 0:
        u = _abs_image_url(page_url, best_src)
        if u and not _is_placeholder_image_url(u):
            return u
    for img in imgs:
        src = _img_src_attrs(img)
        u = _abs_image_url(page_url, src or "")
        if u and not _is_placeholder_image_url(u):
            return u
    return None


def _extract_listing_image_url(page, container, store_module, anchor=None, product_link: Optional[str] = None):
    """
    URL da imagem principal do card (seletores da loja + fallback em <img>).

    Kabum: só aceita img cujo src contém o mesmo ID de /produto/{id}/ (incl. Mirakl sync_mirakl/{id}/).
    Não usa primeiro img genérico; evita roubar foto do card vizinho e URLs duplicadas erradas.

    Pichau: prioriza img dentro do <article> do card (evita cache genérico do grid).
    """
    selectors = getattr(store_module, "PRODUCT_SELECTORS", {}) or {}
    list_img = selectors.get("list_image")
    page_url = page.url
    store_name = getattr(store_module, "STORE_NAME", "").lower()

    # Kabum — só img cujo src contém o ID (incl. Mirakl). Sem fallback genérico (evita duplicata errada).
    if store_name == "kabum" and product_link:
        u = _kabum_listing_image_url(page_url, container, anchor, product_link)
        if u:
            return u
        return None

    # Terabyte — mesmo problema: primeiro img do card pode ser de outro SKU
    if store_name == "terabyte" and product_link:
        m = re.search(r"/produto/(\d+)/", product_link)
        if m:
            pid = m.group(1)
            try:
                for img in container.query_selector_all("img[src], img[data-src], img[data-lazy-src]"):
                    src = _img_src_attrs(img)
                    if not src:
                        continue
                    if pid in src:
                        u = _abs_image_url(page_url, src)
                        if u and not _is_placeholder_image_url(u):
                            return u
            except Exception:
                pass

    # Pichau — escolhe img pelo slug do link (vários <img> no card; primeiro costuma ser outro SKU)
    if store_name == "pichau" and anchor and product_link:
        try:
            handle = anchor.evaluate_handle(
                "el => (el && el.closest) ? el.closest('article') : null"
            )
            art = handle.as_element()
            roots = [art] if art else []
            if not roots:
                roots = [container]
            for root in roots:
                if not root:
                    continue
                u = _pichau_best_image_in_element(page_url, root, product_link)
                if u:
                    return u
        except Exception:
            pass

    if list_img:
        for sel in [s.strip() for s in list_img.split(",") if s.strip()]:
            try:
                el = container.query_selector(sel)
                if not el:
                    continue
                src = _img_src_attrs(el)
                u = _abs_image_url(page_url, src or "")
                if u and not _is_placeholder_image_url(u):
                    return u
            except Exception:
                continue

    try:
        imgs = container.query_selector_all("img[src], img[data-src], img[data-lazy-src]")
        for img in imgs:
            src = _img_src_attrs(img)
            u = _abs_image_url(page_url, src or "")
            if u and not _is_placeholder_image_url(u):
                return u
    except Exception:
        pass

    return None


def _normalize_href(base: str, href: str, store_module):
    if not href:
        return None

    href = href.strip()

    if href.startswith("#") or href.lower().startswith("javascript:") or href.lower().startswith("mailto:"):
        return None

    if href.startswith("/"):
        href = base + href

    try:
        href = store_module.normalize_link(href)
    except Exception:
        pass

    return href


def _extract_prices_by_store(container, store_module):
    """Preço principal + preço sem desconto (De), quando existir no card."""
    store_name = getattr(store_module, "STORE_NAME", "").lower()
    selectors = getattr(store_module, "PRODUCT_SELECTORS", {}) or {}

    preco = None
    preco_sem_desconto = None

    try:
        if store_name in ("kabum", "pichau"):
            list_price_sels = selectors.get("list_price") or ""
            old_sel = selectors.get("list_old_price")
            for sel in [s.strip() for s in list_price_sels.split(",") if s.strip()]:
                # Pichau: não misturar nó de parcela no preço à vista
                if store_name == "pichau" and "data-cy" in sel:
                    continue
                els = container.query_selector_all(sel) or []
                for current_el in els:
                    cls = (current_el.get_attribute("class") or "").lower()
                    if store_name == "pichau" and (
                        "parcelado" in cls or "installment" in cls
                    ):
                        continue
                    txt = _safe_text(current_el) or ""
                    if store_name == "pichau" and re.search(r"\d+\s*x\s*de", txt, re.I):
                        continue
                    preco = clean_price(txt)
                    if preco is not None:
                        break
                if preco is not None:
                    break
            if old_sel:
                for sel in [s.strip() for s in old_sel.split(",") if s.strip()]:
                    old_el = container.query_selector(sel)
                    if old_el:
                        preco_sem_desconto = clean_price(_safe_text(old_el))
                        if preco_sem_desconto is not None:
                            break
            return preco, preco_sem_desconto

        if store_name == "terabyte" and selectors.get("list_price"):
            list_sel = selectors.get("list_price")
            old_sel = selectors.get("list_old_price")
            for sel in [s.strip() for s in list_sel.split(",") if s.strip()]:
                el = container.query_selector(sel)
                if el:
                    p = clean_price(_safe_text(el))
                    if p is not None:
                        preco = p
                        break
            if old_sel:
                for sel in [s.strip() for s in old_sel.split(",") if s.strip()]:
                    el = container.query_selector(sel)
                    if el:
                        p = clean_price(_safe_text(el))
                        if p is not None:
                            preco_sem_desconto = p
                            break
            return preco, preco_sem_desconto

        price_sel = selectors.get("price")
        old_sel = selectors.get("old_price")
        if price_sel:
            el = container.query_selector(price_sel)
            if el:
                preco = clean_price(_safe_text(el))
        if old_sel:
            el = container.query_selector(old_sel)
            if el:
                preco_sem_desconto = clean_price(_safe_text(el))

        return preco, preco_sem_desconto

    except Exception:
        return None, None


def extract_listing_links(page, store_module) -> list:
    """
    Só os links de produto da vitrine, numa única chamada ao DOM.

    Usado pelo inventário: extrair nome/preço/imagem de cada card custa vários
    round-trips por item, o que é desnecessário quando o objetivo é contar.
    """
    prepare_listing_page(page, store_module)

    selectors = getattr(store_module, "PRODUCT_SELECTORS", {}) or {}
    store_name = getattr(store_module, "STORE_NAME", "").lower()
    candidates = [selectors.get("product_card", "a[href]")]
    if store_name == "pichau":
        candidates += list(_PICHAU_LISTING_SELECTORS)

    hrefs = []
    for sel in candidates:
        try:
            hrefs = (
                page.eval_on_selector_all(
                    sel, "els => els.map(e => e.getAttribute('href'))"
                )
                or []
            )
        except Exception as e:
            logging.warning("Falha lendo hrefs com seletor %s: %s", sel, e)
            hrefs = []
        if hrefs:
            break

    base = _get_root_domain(page.url)
    links = []
    seen = set()
    for href in hrefs:
        if not href:
            continue
        link = _normalize_href(base, href, store_module)
        if not link or link in seen:
            continue
        seen.add(link)
        if not is_valid_product_link(link, store_name):
            continue
        links.append(link)

    logging.info("%s links de produto na vitrine", len(links))
    return links


def extract_product_cards(page, store_module, max_items=None):
    prepare_listing_page(page, store_module)

    selectors = getattr(store_module, "PRODUCT_SELECTORS", {}) or {}
    card_sel = selectors.get("product_card", "a[href]")

    anchors = page.query_selector_all(card_sel) or []
    store_name = getattr(store_module, "STORE_NAME", "").lower()
    # Pichau: markup muda; se não achou âncoras, tenta links no grid/main
    if store_name == "pichau" and not anchors:
        for sel in (
            "h2 a[href]",
            "a:has(h2)",
            "[class*='grid'] a[href]",
            "[class*='Product'] a[href]",
            "main a[href]",
            "a[href*='pichau.com.br/']",
        ):
            anchors = page.query_selector_all(sel) or []
            if anchors:
                break
    if store_name == "pichau":
        logging.info("Pichau: %s âncoras candidatas (seletor card)", len(anchors))
    produtos = []

    base = _get_root_domain(page.url)
    seen_links = set()

    for a in anchors:
        try:
            link = a.get_attribute("href")
            if not link:
                continue

            link = _normalize_href(base, link, store_module)
            if not link:
                continue

            if link in seen_links:
                continue
            seen_links.add(link)

            if not is_valid_product_link(link, getattr(store_module, "STORE_NAME", "")):
                continue

            container = _closest_container(a)
            if not container:
                continue

            # nome
            nome = None
            list_name_sel = selectors.get("list_name")
            if store_name == "terabyte":
                nome = _extract_terabyte_listing_name(a, container, selectors, link)
            elif store_name == "pichau":
                nome = (
                    _safe_text(a)
                    or a.get_attribute("aria-label")
                    or a.get_attribute("title")
                )
            if not nome and list_name_sel and store_name != "terabyte":
                try:
                    name_el = container.query_selector(list_name_sel)
                    if name_el:
                        nome = _safe_text(name_el)
                except Exception:
                    pass

            if not nome:
                nome = _safe_text(a) or a.get_attribute("title") or a.get_attribute("aria-label")

            nome = normalize_name(nome)

            try:
                container_text = container.inner_text()
            except Exception:
                container_text = ""

            if not nome or _is_junk_listing_name(nome):
                nome = normalize_name(container_text.split("R$")[0].strip() if container_text else None)

            if not nome or _is_junk_listing_name(nome):
                nome = _name_from_link_slug(link, store_name)

            if not nome or _is_junk_listing_name(nome):
                continue

            if store_name == "pichau":
                esgotado = _pichau_listing_sold_out(container, container_text or "")
            elif store_name == "terabyte":
                esgotado = _terabyte_is_sold_out(container) or _is_out_of_stock_by_text(
                    container_text or "", store_module
                )
            elif store_name == "kabum":
                esgotado = _kabum_listing_sold_out(container, container_text or "")
            else:
                esgotado = _is_out_of_stock_by_text(container_text or "", store_module)

            # preço — Kabum: o texto do <a.productLink> traz os mesmos R$ do título; o container
            # costuma ser grande demais e os seletores span.oldPriceCard pegam lixo.
            if store_name == "kabum":
                anchor_txt = _strip_parcelamento_do_texto(_safe_text(a) or "")
                preco, preco_sem_desconto = _extract_prices_from_text(anchor_txt)
                if preco is None:
                    preco, preco_sem_desconto = _extract_prices_by_store(container, store_module)
                    if preco is None:
                        p1, p2 = _extract_prices_from_text(container_text or "")
                        preco = p1
                        if preco_sem_desconto is None:
                            preco_sem_desconto = p2
            elif store_name == "pichau":
                preco, preco_sem_desconto = _extract_prices_by_store(container, store_module)
                if (
                    preco is None
                    or preco_sem_desconto is None
                    or _looks_like_installment_pair(preco, preco_sem_desconto)
                ):
                    vista, total = _parse_pichau_price_box(container_text or "")
                    if vista is not None and (
                        preco is None
                        or _looks_like_installment_pair(preco, preco_sem_desconto or total)
                    ):
                        preco = vista
                    if total is not None and (
                        preco_sem_desconto is None
                        or _looks_like_installment_pair(preco, preco_sem_desconto)
                    ):
                        preco_sem_desconto = total
                if preco is None:
                    p1, p2 = _extract_prices_from_text(container_text or "")
                    preco = p1
                    if preco_sem_desconto is None:
                        preco_sem_desconto = p2
            else:
                preco, preco_sem_desconto = _extract_prices_by_store(container, store_module)

                if preco is None:
                    p1, p2 = _extract_prices_from_text(container_text or "")
                    preco = p1
                    if preco_sem_desconto is None:
                        preco_sem_desconto = p2

            preco, preco_sem_desconto = _coerce_listing_prices_sane(preco, preco_sem_desconto)

            imagem_url = _extract_listing_image_url(
                page, container, store_module, anchor=a, product_link=link
            )

            produtos.append(
                {
                    "nome": nome,
                    "link": link,
                    "preco": preco,
                    "preco_sem_desconto": preco_sem_desconto,
                    "imagem_url": imagem_url,
                    "esgotado": esgotado,
                }
            )

            if max_items and len(produtos) >= max_items:
                break

        except Exception as e:
            logging.warning(f"Erro ao extrair card de produto: {e}")
            continue

    logging.info(f"{len(produtos)} produtos encontrados na página")
    return produtos