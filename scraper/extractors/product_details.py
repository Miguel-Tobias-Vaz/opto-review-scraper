import json
import logging
import re
from typing import Optional
from urllib.parse import unquote, urljoin

from scraper.extractors.specs_parser import extract_specs
from scraper.utils.helpers import clean_price, is_error_page_name, normalize_name
from scraper.utils.normalizer import PARCELA_RE, _strip_parcelamento_do_texto


def _safe_text(el):
    try:
        if not el:
            return None
        return el.inner_text().strip()
    except Exception:
        return None


def _strip_parcelamento_prices(text: str) -> str:
    """Mesma regra de parcela do normalizador: qualquer Nx, com ou sem 'de'."""
    return _strip_parcelamento_do_texto(text)


def _looks_like_installment_pair(preco, preco_sem) -> bool:
    """True se preco parece parcela de preco_sem (ex.: 79,41 × 12 ≈ 952,93)."""
    try:
        p = float(preco)
        s = float(preco_sem)
    except (TypeError, ValueError):
        return False
    if p <= 0 or s <= 0 or p >= s:
        return False
    for n in range(2, 13):
        if abs(p * n - s) <= max(1.0, 0.02 * s):
            return True
    return False


def _extract_prices_from_html_text(text: str):
    """
    Fallback final. Remove parcelas antes do min/max — senão '12x de R$ 79,41'
    vira o preço principal.
    """
    if not text:
        return (None, None)

    cleaned = _strip_parcelamento_prices(text)
    price_re = re.compile(r"R\$\s*[\d\.]+,\d{2}")
    found = price_re.findall(cleaned)
    vals = [clean_price(x) for x in found]
    vals = [v for v in vals if v is not None]

    if not vals:
        return (None, None)

    if len(vals) == 1:
        return (vals[0], None)

    lo, hi = min(vals), max(vals)
    if _looks_like_installment_pair(lo, hi):
        return (hi, None)
    return (lo, hi)


def _parse_pichau_price_box(text: str):
    """
    Extrai à vista/PIX e preço cheio (cartão) do bloco de preços da Pichau.

    Ex.: "à vista R$ 699,99 no PIX ... R$ 823,52 em até 12x de R$ 68,63"
    """
    if not text:
        return None, None

    lowered = text.lower().replace("\xa0", " ")

    # Preço cheio antes de remover parcelas: "R$ 823,52 em até 12x de R$ 68,63"
    total = None
    m_total = re.search(
        r"r\$\s*([\d\.]+,\d{2})\s*em\s*at",
        lowered,
        re.I,
    )
    if m_total:
        total = clean_price(m_total.group(1))

    # Linha que começa com parcela (qualquer Nx) não entra no preço.
    cleaned_lines = []
    for line in lowered.splitlines():
        if PARCELA_RE.match(line.strip()):
            continue
        cleaned_lines.append(line)
    cleaned = " ".join(cleaned_lines)
    cleaned = _strip_parcelamento_prices(cleaned)

    vista = None
    m_vista = re.search(
        r"(?:a\s*vista|à\s*vista|no\s*pix)[^\d]{0,40}r\$\s*([\d\.]+,\d{2})",
        cleaned,
        re.I,
    )
    if not m_vista:
        m_vista = re.search(
            r"r\$\s*([\d\.]+,\d{2})\s*(?:no\s*pix|à\s*vista|a\s*vista)",
            cleaned,
            re.I,
        )
    if m_vista:
        vista = clean_price(m_vista.group(1))

    # Só total do cartão + "% de desconto" no PIX (comum na vitrine)
    if vista is None and total is not None:
        m_pct = re.search(
            r"(?:pix|a\s*vista|à\s*vista)[^\d%]{0,40}(\d{1,2})\s*%",
            lowered,
            re.I,
        )
        if not m_pct:
            m_pct = re.search(
                r"(\d{1,2})\s*%\s*(?:de\s+)?desconto",
                lowered,
                re.I,
            )
        if m_pct:
            pct = int(m_pct.group(1))
            if 1 <= pct <= 30:
                vista = round(total * (1 - pct / 100.0), 2)

    if vista is None and total is None:
        found = re.findall(r"r\$\s*([\d\.]+,\d{2})", cleaned, re.I)
        vals = [clean_price(x) for x in found]
        vals = [v for v in vals if v is not None]
        if len(vals) == 1:
            return vals[0], None
        if len(vals) >= 2:
            lo, hi = min(vals[0], vals[1]), max(vals[0], vals[1])
            if _looks_like_installment_pair(lo, hi):
                return hi, None
            # Dois preços principais: menor = PIX, maior = cheio
            return lo, hi

    if vista is not None and total is not None and _looks_like_installment_pair(vista, total):
        vista = None

    return vista, total


def _first_clean_price_from_selectors(page_or_root, selectors: list[str], *, skip_parcelado: bool = True):
    for sel in selectors:
        try:
            els = page_or_root.query_selector_all(sel) or []
        except Exception:
            continue
        for el in els:
            try:
                cls = (el.get_attribute("class") or "").lower()
                if skip_parcelado and (
                    "parcelado" in cls or "installment" in cls or "parcela" in cls
                ):
                    continue
                txt = _safe_text(el) or ""
                val = clean_price(_strip_parcelamento_prices(txt))
                if val is not None:
                    return val
            except Exception:
                continue
    return None


def _price_from_number_flow_data(raw) -> Optional[float]:
    """
    Kabum desenha o à vista num <number-flow-react data="{...value: 189.9}">.
    O innerText da página não traz esse número — só o riscado e a parcela.
    """
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    value = payload.get("value")
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = clean_price(payload.get("valueAsString"))
    if value is None or value <= 0:
        return None
    return value


def _extract_kabum_detail_prices(page, selectors):
    """Kabum — preço atual + preço riscado (sem desconto), quando existir."""
    preco = None
    preco_sem_desconto = None
    try:
        for el in page.query_selector_all("number-flow-react") or []:
            preco = _price_from_number_flow_data(el.get_attribute("data"))
            if preco is not None:
                break
    except Exception:
        pass
    try:
        if preco is None:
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
    """
    Pichau — preço à vista/PIX (price_vista) + preço cheio (price_total).

    Nunca usa valor de parcela ("12x de R$ ...").
    """
    vista_sels = [
        s.strip()
        for s in str(selectors.get("detail_price") or "").split(",")
        if s.strip() and "data-cy" not in s
    ] or [
        "[class*='price_vista']",
        "[class*='priceVista']",
    ]
    total_sels = [
        s.strip()
        for s in str(selectors.get("detail_total_price") or "").split(",")
        if s.strip()
    ] or [
        "[class*='price_total']",
        "[class*='priceTotal']",
    ]

    preco = _first_clean_price_from_selectors(page, vista_sels)
    preco_sem_desconto = _first_clean_price_from_selectors(page, total_sels)

    def _price_box_text() -> str:
        try:
            box = page.inner_text("main") or ""
        except Exception:
            box = ""
        if not box:
            try:
                box = page.inner_text("body") or ""
            except Exception:
                box = ""
        return box

    if (
        preco is None
        or preco_sem_desconto is None
        or _looks_like_installment_pair(preco, preco_sem_desconto)
    ):
        vista, total = _parse_pichau_price_box(_price_box_text())
        if vista is not None and (
            preco is None or _looks_like_installment_pair(preco, preco_sem_desconto or total)
        ):
            preco = vista
        elif preco is not None and _looks_like_installment_pair(preco, preco_sem_desconto):
            preco = vista  # pode ficar None — melhor que parcela
        if preco_sem_desconto is None and total is not None:
            preco_sem_desconto = total
        elif (
            total is not None
            and preco_sem_desconto is not None
            and _looks_like_installment_pair(preco, preco_sem_desconto)
        ):
            preco_sem_desconto = total

    if (
        preco is not None
        and preco_sem_desconto is not None
        and preco_sem_desconto <= preco
    ):
        preco_sem_desconto = None

    if _looks_like_installment_pair(preco, preco_sem_desconto):
        # Último recurso: não publicar parcela como à vista
        preco = preco_sem_desconto
        preco_sem_desconto = None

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
                preco = clean_price(_strip_parcelamento_prices(_safe_text(el) or ""))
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
    if is_error_page_name(nome):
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


def _split_selector_list(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def _page_has_selector(page, selector: str) -> bool:
    try:
        return page.query_selector(selector) is not None
    except Exception:
        return False


def _pichau_detail_sold_out(page, selectors) -> bool:
    """
    Detecta esgotado na PDP da Pichau.

    Markup típico: botão desabilitado com "ESGOTADO" + "PRODUTO INDISPONÍVEL"
    e um rótulo vermelho "PRODUTO INDISPONÍVEL" acima do preço.
    """
    for sel in _split_selector_list(selectors.get("stock_check")):
        if _page_has_selector(page, sel):
            return True

    # Fallbacks explícitos (Playwright :has-text / text=)
    for sel in (
        "button:has-text('ESGOTADO')",
        "button:has-text('Esgotado')",
        "button:has-text('PRODUTO INDISPONÍVEL')",
        "button:has-text('Produto Indisponível')",
        "text=/PRODUTO\\s+INDISPON[IÍ]VEL/i",
        "text=/^\\s*ESGOTADO\\s*$/i",
    ):
        if _page_has_selector(page, sel):
            return True

    try:
        # Zona do buy box (direita): evita falso positivo em rodapé/menu
        snippet = ""
        for box_sel in (
            "main",
            "[data-cy*='product']",
            "[class*='Product']",
            "body",
        ):
            el = page.query_selector(box_sel)
            if el:
                snippet = (el.inner_text() or "")[:4000]
                if snippet:
                    break
        lowered = snippet.lower()
        strong = (
            "produto indisponível" in lowered
            or "produto indisponivel" in lowered
            or re.search(r"\besgotado\b", lowered) is not None
        )
        if strong:
            return True
    except Exception:
        pass

    return False


def _detect_sold_out(page, store_module) -> bool:
    selectors = store_module.PRODUCT_SELECTORS
    store_name = getattr(store_module, "STORE_NAME", "").lower()

    if store_name == "pichau":
        return _pichau_detail_sold_out(page, selectors)

    for sel in _split_selector_list(selectors.get("stock_check")):
        if _page_has_selector(page, sel):
            return True

    try:
        keywords = getattr(store_module, "STOCK_KEYWORDS", []) or []
        if keywords:
            body = (page.inner_text("body") or "").lower()[:5000]
            for key in keywords:
                if key and key.lower() in body:
                    return True
    except Exception:
        pass

    return False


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

    try:
        esgotado = _detect_sold_out(page, store_module)
    except Exception:
        esgotado = False

    try:
        # Kabum: o à vista não está no texto da página. O menor R$ do body
        # é de outro anúncio (relacionados), não deste produto.
        if preco is None and store_name != "kabum":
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
        "descricao": _extract_description(page, store_module),
    }


def _extract_description(page, store_module) -> str:
    """Texto livre do produto: bloco de descrição da loja ou, sem ele, JSON-LD Product.description."""
    sel = (getattr(store_module, "PRODUCT_SELECTORS", {}) or {}).get("description")
    if sel:
        try:
            el = page.query_selector(sel)
            txt = (el.inner_text() or "").strip() if el else ""
            if txt:
                return txt[:20000]
        except Exception:
            pass
    try:
        scripts = page.eval_on_selector_all(
            "script[type='application/ld+json']", "els => els.map(e => e.textContent || '')"
        )
    except Exception:
        return ""
    for raw in scripts:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for obj in data if isinstance(data, list) else [data]:
            if isinstance(obj, dict) and obj.get("@type") == "Product" and obj.get("description"):
                return str(obj["description"])[:20000]
    return ""