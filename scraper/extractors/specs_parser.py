import logging
import re
import time

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from scraper.browser import wait_page_settled


def _safe_text(el):
    try:
        if not el:
            return None
        return el.inner_text().strip()
    except Exception:
        return None


def _store_specs_config(store_module):
    if not store_module:
        return {}
    return getattr(store_module, "SPECS_EXTRACTION", None) or {}


def _scroll_to_specs_section(page, cfg):
    texts = cfg.get("scroll_to_texts") or [
        "ESPECIFICAÇÕES TÉCNICAS",
        "ESPECIFICAÇÕES",
        "Especificações técnicas",
        "Especificações",
    ]
    for txt in texts:
        try:
            loc = page.locator(f"text={txt}").first
            if loc.count() > 0:
                loc.scroll_into_view_if_needed()
                return True
        except Exception:
            continue
    return False


def _click_specs_accordion(page, store_module=None):
    cfg = _store_specs_config(store_module)
    extra = list(cfg.get("accordion_selectors") or [])

    targets = extra + [
        "button:has-text('ESPECIFICAÇÕES TÉCNICAS')",
        "a:has-text('ESPECIFICAÇÕES TÉCNICAS')",
        "div:has-text('ESPECIFICAÇÕES TÉCNICAS')",
        "button:has-text('ESPECIFICACOES TECNICAS')",
        "a:has-text('ESPECIFICACOES TECNICAS')",
        "div:has-text('ESPECIFICACOES TECNICAS')",
        "[data-bs-toggle='collapse'][href*='especific']",
        "a[href*='especificacao']",
    ]

    for sel in targets:
        try:
            el = page.query_selector(sel)
            if not el:
                continue
            try:
                el.scroll_into_view_if_needed()
            except Exception:
                pass
            try:
                expanded = el.get_attribute("aria-expanded")
                if expanded and expanded.lower() == "true":
                    return True
            except Exception:
                pass
            el.click(timeout=3000)
            time.sleep(0.85)
            return True
        except Exception:
            continue

    try:
        any_el = page.query_selector("text=ESPECIFICAÇÕES TÉCNICAS")
        if any_el:
            try:
                any_el.scroll_into_view_if_needed()
            except Exception:
                pass
            any_el.click(timeout=3000)
            time.sleep(0.85)
            return True
    except Exception:
        pass

    return False


def _parse_table_specs(page, root=None):
    specs = {}
    scope = root if root is not None else page

    try:
        tables = scope.query_selector_all("table") or []
        for table in tables:
            rows = table.query_selector_all("tr") or []
            for row in rows:
                th = row.query_selector("th")
                td = row.query_selector("td")
                if not th or not td:
                    continue
                k = _safe_text(th)
                v = _safe_text(td)
                if k and v:
                    specs[k] = v
    except Exception:
        pass

    return specs


def _parse_dl_specs(page, root=None):
    specs = {}
    scope = root if root is not None else page

    try:
        dls = scope.query_selector_all("dl") or []
        for dl in dls:
            dts = dl.query_selector_all("dt") or []
            for dt in dts:
                dd = None
                try:
                    dd = dt.evaluate_handle("(n) => n.nextElementSibling")
                    dd = dd.as_element()
                except Exception:
                    dd = None

                k = _safe_text(dt)
                v = _safe_text(dd) if dd else None
                if k and v:
                    specs[k] = v
    except Exception:
        pass

    return specs


def _parse_text_colon_specs(page, root=None):
    specs = {}
    scope = root if root is not None else page

    try:
        if root is not None:
            text = scope.inner_text()
        else:
            text = page.inner_text("body")
        if not text:
            return specs

        for line in text.splitlines():
            line = line.strip()
            if not line or ":" not in line:
                continue
            if "http" in line.lower():
                continue
            k, v = line.split(":", 1)
            k = k.strip().lstrip("-•*– ").strip()  # "- Marca: X" (lista na descrição)
            v = v.strip()
            if not k or not v:
                continue
            if len(k) > 60:
                continue
            specs[k] = v
    except Exception:
        pass

    return specs


def _merge_specs(a, b):
    o = dict(a)
    o.update(b)
    return o


def _is_label_only_line(line: str) -> bool:
    """Linha só com rótulo, ex.: 'Marca:' ou 'Sensibilidade (S.P.L):', sem valor na mesma linha."""
    s = (line or "").strip()
    if ":" not in s:
        return False
    _before, _colon, after = s.rpartition(":")
    return bool(_before.strip()) and not after.strip()


def _parse_tecnicas_block_text(text: str) -> dict:
    """
    Texto típico de div.tecnicas (Terabyte): rótulo termina com ':' e o valor vem na(s) linha(s) seguinte(s).
    Também aceita 'Chave: valor' na mesma linha quando há conteúdo após os dois pontos.
    """
    specs = {}
    if not text or not text.strip():
        return specs

    lines = text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue

        if _is_label_only_line(raw):
            key = raw.rpartition(":")[0].strip()
            if not key:
                i += 1
                continue
            val_lines = []
            j = i + 1
            while j < n:
                nxt = lines[j].strip()
                if not nxt:
                    j += 1
                    continue
                if _is_label_only_line(nxt):
                    break
                # "Peso: 75g" na linha seguinte é outro campo, não continuação do valor.
                if val_lines and re.match(r"^[^:]{1,40}:\s*\S", nxt) and "http" not in nxt.lower():
                    break
                val_lines.append(nxt)
                j += 1
            value = "\n".join(val_lines).strip()
            if key and value:
                specs[key] = value
            i = j
            continue

        if ":" in raw and not _is_label_only_line(raw):
            k, _, rest = raw.partition(":")
            k, rest = k.strip(), rest.strip()
            if k and rest and "http" not in rest.lower():
                specs[k] = rest
        i += 1

    return specs


def _parse_tecnicas_div_specs(page, root=None):
    """Terabyte (e similares): ficha em div.tecnicas com <p><strong>Chave:</strong><br>valor</p>."""
    scope = root if root is not None else page
    try:
        div = scope.query_selector("div.tecnicas")
        if not div:
            return {}
        text = div.inner_text()
        return _parse_tecnicas_block_text(text or "")
    except Exception:
        return {}


def _parse_kabum_strong_paragraph_specs(main_block):
    """Kabum: <p><strong>Rótulo</strong></p><p>valor</p> (sem dois pontos na mesma linha)."""
    specs = {}
    if not main_block:
        return specs
    try:
        for p in main_block.query_selector_all("p"):
            strong = p.query_selector(":scope > strong")
            if not strong:
                continue
            key = (_safe_text(strong) or "").strip().rstrip(":").strip()
            if not key:
                continue
            val = p.evaluate(
                """(el) => {
                    const n = el.nextElementSibling;
                    if (!n || n.tagName !== 'P') return null;
                    return (n.innerText || '').trim();
                }"""
            )
            if key and val:
                specs[key] = val
    except Exception:
        pass
    return specs


def _parse_kabum_technical_section(page):
    """
    Kabum PDP: [data-testid='technicalInfoSection'] — texto com Chave: valor e <br>,
    blocos <strong> + <p>, e [data-testid='InfoPeso'] para peso bruto.
    """
    specs = {}
    # Kabum trocou data-testid por id (nov/2026); aceita os dois.
    root = page.query_selector('[data-testid="technicalInfoSection"], #technicalInfoSection')
    if not root:
        return specs

    try:
        region = root.query_selector('[role="region"]')
        main_block = None
        if region:
            wrap = region.query_selector(":scope > div")
            if wrap:
                for div in wrap.query_selector_all(":scope > div"):
                    if div.get_attribute("data-testid") == "InfoPeso":
                        continue
                    if _safe_text(div):
                        main_block = div
                        break

        main_block = main_block or root  # estrutura interna mudou: lê a seção inteira
        if main_block:
            specs.update(_parse_text_colon_specs(page, root=main_block))
            specs.update(_parse_kabum_strong_paragraph_specs(main_block))

        peso = root.query_selector('[data-testid="InfoPeso"]')
        if peso:
            cols = peso.query_selector_all(":scope > div")
            if len(cols) >= 2:
                val = (_safe_text(cols[1]) or "").strip()
                if val:
                    specs["Peso (bruto com embalagem)"] = val
    except Exception:
        pass

    return specs


def _apply_kabum_specs(page, store_name: str, specs: dict) -> dict:
    if (store_name or "").lower() != "kabum":
        return specs
    kab = _parse_kabum_technical_section(page)
    if not kab:
        return specs
    return _merge_specs(specs, kab)


def _parse_scoped(page, root):
    s = {}
    s.update(_parse_table_specs(page, root=root))
    s.update(_parse_dl_specs(page, root=root))
    return s


def _best_root_specs(page, root_selectors, min_pairs=2):
    best = {}
    for sel in root_selectors:
        try:
            root = page.query_selector(sel)
            if not root:
                continue
            s = _parse_scoped(page, root)
            if len(s) >= min_pairs and len(s) >= len(best):
                best = s
        except Exception:
            continue
    return best


def _merge_all_root_specs(page, root_selectors):
    """Une o parse de cada raiz (evita perder tabelas irmãs quando só uma tinha mais linhas)."""
    out = {}
    for sel in root_selectors:
        try:
            root = page.query_selector(sel)
            if not root:
                continue
            out = _merge_specs(out, _parse_scoped(page, root))
        except Exception:
            continue
    return out


def extract_specs(page, store_module=None):
    """
    Extrai especificações técnicas da PDP.
    Usa SPECS_EXTRACTION na loja (raiz, espera pós-accordion, scroll) quando definido.
    """
    store_name = (getattr(store_module, "STORE_NAME", "") or "").lower()
    cfg = _store_specs_config(store_module)

    min_before = int(cfg.get("min_keys_before_accordion", 5))
    min_after = int(cfg.get("min_keys_after_open", 3))
    force_accordion = bool(cfg.get("always_open_accordion"))
    root_selectors = list(cfg.get("root_selectors") or [])
    wait_selectors = list(cfg.get("wait_selectors") or [])
    merge_all_roots = bool(cfg.get("merge_all_root_selectors"))
    skip_full_page = bool(cfg.get("skip_full_page_specs_merge"))

    try:
        specs = {}
        if root_selectors:
            if merge_all_roots:
                specs = _merge_all_root_specs(page, root_selectors)
            else:
                scoped = _best_root_specs(page, root_selectors, min_pairs=2)
                if scoped:
                    specs = dict(scoped)

        if len(specs) < min_before and not skip_full_page:
            specs = _merge_specs(specs, _parse_scoped(page, page))

        specs = _apply_kabum_specs(page, store_name, specs)

        if len(specs) >= min_before and not force_accordion:
            return specs

        _scroll_to_specs_section(page, cfg)
        opened = _click_specs_accordion(page, store_module)

        if wait_selectors:
            for ws in wait_selectors:
                try:
                    page.wait_for_selector(ws, timeout=12000, state="visible")
                    break
                except PlaywrightTimeout:
                    continue
        elif opened:
            try:
                wait_page_settled(page, timeout=10000)
            except Exception:
                pass

        specs = {}
        if root_selectors:
            if merge_all_roots:
                specs = _merge_all_root_specs(page, root_selectors)
            else:
                scoped = _best_root_specs(page, root_selectors, min_pairs=2)
                if scoped:
                    specs = dict(scoped)

        if not skip_full_page:
            specs = _merge_specs(specs, _parse_scoped(page, page))

        for sel in root_selectors:
            root = page.query_selector(sel)
            if root:
                specs = _merge_specs(specs, _parse_scoped(page, root))

        if len(specs) < min_after and not skip_full_page:
            main_el = page.query_selector("main")
            if main_el:
                specs = _merge_specs(specs, _parse_text_colon_specs(page, root=main_el))
            specs = _merge_specs(specs, _parse_text_colon_specs(page, root=None))

        if store_name == "terabyte" and len(specs) < min_after:
            for fr in page.frames:
                if fr == page.main_frame:
                    continue
                try:
                    alt = _parse_scoped(fr, fr)
                    if len(alt) > len(specs):
                        specs = alt
                except Exception:
                    continue

        # Terabyte: bloco div.tecnicas (rótulo/valor em linhas separadas).
        tec = _parse_tecnicas_div_specs(page)
        if tec:
            # Se a ficha veio bem preenchida, evita misturar com lixo do fallback (rodapé, countdown, etc.).
            if len(tec) >= 4:
                specs = dict(tec)
            else:
                specs = _merge_specs(specs, tec)

        specs = _apply_kabum_specs(page, store_name, specs)

        return specs
    except Exception as e:
        logging.warning("Erro ao extrair especificações: %s", e)
        return {}
