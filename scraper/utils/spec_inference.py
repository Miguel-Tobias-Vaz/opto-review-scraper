"""
Preenche chaves canônicas faltantes a partir do nome do produto (listagem/PDP limpo).
Só adiciona se a chave ainda não existir ou estiver vazia.

Alinhado às regras de completude do webhook (backend SPECS_COMPLETENESS_RULES).
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional


def _empty(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return not str(v).strip()
    return False


def _infer_conectividade(tl: str) -> Optional[str]:
    """Monta string de conectividade a partir de palavras-chave no título."""
    parts = []
    if re.search(r"bluetooth|bt\b", tl, re.I):
        parts.append("Bluetooth")
    if re.search(r"usb[\s-]?c|type[\s-]?c", tl, re.I):
        parts.append("USB-C")
    elif re.search(r"\busb\b", tl, re.I):
        parts.append("USB")
    if re.search(r"sem\s*fio|wireless|2\.4\s*ghz|lightspeed", tl, re.I):
        parts.append("Sem fio")
    if re.search(r"p2|3[.,]5\s*mm|jack", tl, re.I):
        parts.append("P2 (3,5 mm)")
    return ", ".join(parts) if parts else None


def _infer_socket(tl: str) -> Optional[str]:
    m = re.search(
        r"\b(am[45]|lga\s*\d{4,5}|s?tr\d|s?trx\d|fm\d+)\b",
        tl,
        re.I,
    )
    if not m:
        return None
    raw = m.group(1).upper().replace(" ", "")
    if raw.startswith("LGA"):
        return raw[:3] + raw[3:]
    return raw


def _infer_formato_placa(tl: str) -> Optional[str]:
    if re.search(r"\be-?atx\b", tl, re.I):
        return "E-ATX"
    if re.search(r"\bmini[\s-]?itx\b|\bitx\b", tl, re.I):
        return "Mini-ITX"
    if re.search(r"\bmatx\b|\bm-atx\b|\bmicro[\s-]?atx\b", tl, re.I):
        return "mATX"
    if re.search(r"\batx\b", tl, re.I):
        return "ATX"
    return None


def _infer_formato_teclado(tl: str) -> Optional[str]:
    m = re.search(r"\b(\d{2})\s*%", tl)
    if m:
        return f"{m.group(1)}%"
    if re.search(r"\btkl\b|tenkeyless", tl, re.I):
        return "TKL"
    if re.search(r"full[\s-]?size|com\s+numpad", tl, re.I):
        return "Full-size"
    if re.search(r"\bcompacto\b|\bcompact\b", tl, re.I):
        return "Compacto"
    return None


def _infer_switch_teclado(tl: str) -> Optional[str]:
    if re.search(r"semi[\s-]?mec", tl, re.I):
        return "Semi-mecânico"
    if re.search(r"\bmec[aâ]nic", tl, re.I):
        return "Mecânico"
    if re.search(r"membrana|dome|de\s+borracha", tl, re.I):
        return "Membrana"
    if re.search(r"\boptical\b|\bóptic", tl, re.I):
        return "Óptico"
    return None


def merge_specs_from_product_title(categoria: Optional[str], nome_limpo: Optional[str], existing: Dict[str, Any]) -> Dict[str, Any]:
    if not categoria or not nome_limpo:
        return existing
    if not isinstance(existing, dict):
        existing = {}

    out = dict(existing)
    t = str(nome_limpo)
    tl = t.lower()

    def set_if_missing(key: str, value: Any) -> None:
        if value is None:
            return
        cur = out.get(key)
        if cur is None or (isinstance(cur, str) and not str(cur).strip()):
            out[key] = value

    if categoria == "mouse":
        if _empty(out.get("dpi")):
            m = re.search(r"(\d{3,5})\s*dpi", tl, re.I)
            if m:
                set_if_missing("dpi", int(m.group(1)))
            else:
                m_k = re.search(r"hero\s*(\d{2})\s*k", tl, re.I)
                if m_k:
                    set_if_missing("dpi", int(m_k.group(1)) * 1000)
        if _empty(out.get("botoes")):
            m = re.search(r"(\d+)\s*bot", tl, re.I)
            if m:
                set_if_missing("botoes", int(m.group(1)))
        if _empty(out.get("sensor")):
            m = re.search(r"sensor\s+([a-z0-9][a-z0-9\s\-]{2,40}?)(?:,|\s+\d|\s*$)", t, re.I)
            if m:
                set_if_missing("sensor", m.group(1).strip().rstrip("."))
            else:
                m_h = re.search(r"\b(hero\s*\d{2}k|focus\s*pro|pixart\s*[a-z0-9]+)\b", tl, re.I)
                if m_h:
                    set_if_missing("sensor", m_h.group(1).upper().replace("  ", " "))
        if _empty(out.get("wireless")) and re.search(r"wireless|sem\s*fio|bluetooth|bt\b", tl, re.I):
            set_if_missing("wireless", True)
        if _empty(out.get("conectividade")):
            set_if_missing("conectividade", _infer_conectividade(tl))

    elif categoria == "teclado":
        if _empty(out.get("switch")):
            set_if_missing("switch", _infer_switch_teclado(tl))
        if _empty(out.get("formato")):
            set_if_missing("formato", _infer_formato_teclado(tl))
        if _empty(out.get("conectividade")):
            set_if_missing("conectividade", _infer_conectividade(tl))
        if _empty(out.get("iluminacao")) and re.search(
            r"\brainbow\b|\brgb\b|backlit|ilumin", tl, re.I
        ):
            set_if_missing("iluminacao", "RGB")

    elif categoria == "fone_de_ouvido":
        if _empty(out.get("conectividade")):
            conn = _infer_conectividade(tl)
            if conn:
                set_if_missing("conectividade", conn)
            elif not re.search(r"wireless|sem\s*fio|bluetooth|bt\b", tl, re.I):
                set_if_missing("conectividade", "Com fio")
        if _empty(out.get("wireless")) and re.search(
            r"wireless|sem\s*fio|bluetooth|bt\b", tl, re.I
        ):
            set_if_missing("wireless", True)

    elif categoria == "placa_mae":
        if _empty(out.get("socket")):
            set_if_missing("socket", _infer_socket(tl))
        if _empty(out.get("formato")):
            set_if_missing("formato", _infer_formato_placa(tl))

    elif categoria == "memorias":
        if _empty(out.get("tipo_ddr")):
            m = re.search(r"ddr\s*([45])\b", tl, re.I)
            if m:
                set_if_missing("tipo_ddr", f"ddr{m.group(1)}")
            elif "ddr5" in tl:
                set_if_missing("tipo_ddr", "ddr5")
            elif "ddr4" in tl:
                set_if_missing("tipo_ddr", "ddr4")
        if _empty(out.get("capacidade")):
            m = re.search(r"(\d+)\s*gb(?!\s*/\s*s)", tl, re.I)
            if m:
                set_if_missing("capacidade", f"{m.group(1)}GB")
        if _empty(out.get("velocidade_mhz")):
            m = re.search(r"(\d{3,5})\s*mhz", tl, re.I)
            if m:
                set_if_missing("velocidade_mhz", f"{m.group(1)} MHz")

    elif categoria == "placa_de_video":
        if _empty(out.get("vram_gb")):
            m = re.search(r"(\d+)\s*gb(?!\s*/)", tl, re.I)
            if m and int(m.group(1)) <= 48:
                set_if_missing("vram_gb", int(m.group(1)))

    elif categoria == "ssd":
        if _empty(out.get("capacidade")):
            m = re.search(r"(\d+)\s*(gb|tb)\b", tl, re.I)
            if m:
                u = m.group(2).lower()
                set_if_missing("capacidade", f"{m.group(1)}{u.upper()}")

    elif categoria == "fonte":
        if _empty(out.get("potencia_w")):
            m = re.search(r"(\d{3,5})\s*w", tl, re.I)
            if m:
                set_if_missing("potencia_w", int(m.group(1)))
        if _empty(out.get("certificacao")):
            m = re.search(r"80\s*plus\s*(gold|silver|bronze|platinum|titanium|white)?", tl, re.I)
            if m:
                tier = (m.group(1) or "").strip()
                set_if_missing("certificacao", f"80 Plus {tier.title()}".strip() if tier else "80 Plus")

    elif categoria == "monitores":
        if _empty(out.get("tamanho_tela")):
            m = re.search(r"(\d{2})\s*(?:['\"]|pol|polegadas?)\b", tl, re.I)
            if m:
                set_if_missing("tamanho_tela", f'{m.group(1)}"')
            else:
                m2 = re.search(r"\b(\d{2})\s*pol\b", tl, re.I)
                if m2:
                    set_if_missing("tamanho_tela", f'{m2.group(1)}"')
        if _empty(out.get("resolucao")):
            m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", t, re.I)
            if m:
                set_if_missing("resolucao", f"{m.group(1)}x{m.group(2)}")
            elif "full hd" in tl or "fhd" in tl:
                set_if_missing("resolucao", "1920x1080")
            elif re.search(r"\bhd\b|tela\s+hd", tl, re.I):
                set_if_missing("resolucao", "1366x768")
            elif "quad hd" in tl or "qhd" in tl or "2560" in tl:
                set_if_missing("resolucao", "2560x1440")
            elif "4k" in tl or "uhd" in tl:
                set_if_missing("resolucao", "3840x2160")
        if _empty(out.get("taxa_atualizacao")):
            m = re.search(r"(\d{2,4})\s*hz", tl, re.I)
            if m:
                set_if_missing("taxa_atualizacao", f"{m.group(1)} Hz")

    elif categoria == "processadores":
        if _empty(out.get("socket")):
            set_if_missing("socket", _infer_socket(tl))
        if _empty(out.get("frequencia_ghz")):
            m = re.search(r"(\d+[.,]\d+)\s*ghz", tl, re.I)
            if m:
                set_if_missing("frequencia_ghz", m.group(1).replace(",", ".") + " GHz")
        if _empty(out.get("nucleos")):
            m = re.search(r"(\d+)\s*[-]?\s*core", tl, re.I)
            if m:
                set_if_missing("nucleos", int(m.group(1)))
            else:
                m2 = re.search(r"(\d+)\s*n[uú]cleos?", tl, re.I)
                if m2:
                    set_if_missing("nucleos", int(m2.group(1)))

    return out


def _to_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    m = re.search(r"(\d{1,6})", str(value).replace(".", ""))
    return int(m.group(1)) if m else None


def _resolution_pixels(value: Any) -> Optional[int]:
    if value is None:
        return None
    m = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", str(value), re.I)
    if not m:
        return None
    return int(m.group(1)) * int(m.group(2))


def _max_dpi_from_title(tl: str) -> Optional[int]:
    values = []
    for m in re.finditer(r"(\d{3,5})\s*dpi", tl, re.I):
        values.append(int(m.group(1)))
    m_k = re.search(r"hero\s*(\d{2})\s*k", tl, re.I)
    if m_k:
        values.append(int(m_k.group(1)) * 1000)
    return max(values) if values else None


def _max_hz_from_title(tl: str) -> Optional[int]:
    values = [int(m.group(1)) for m in re.finditer(r"(\d{2,4})\s*hz", tl, re.I)]
    return max(values) if values else None


def _best_resolution_from_title(tl: str) -> Optional[str]:
    """Retorna a resolução de maior área de pixels inferível do título."""
    best = None
    best_px = 0
    for m in re.finditer(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", tl, re.I):
        w, h = int(m.group(1)), int(m.group(2))
        px = w * h
        if px > best_px:
            best_px = px
            best = f"{w}x{h}"
    if best:
        return best
    if "4k" in tl or "uhd" in tl:
        return "3840x2160"
    if "quad hd" in tl or "qhd" in tl:
        return "2560x1440"
    if "full hd" in tl or "fhd" in tl:
        return "1920x1080"
    return None


def apply_title_precedence(
    categoria: Optional[str],
    nome_limpo: Optional[str],
    specs: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Quando PDP traz mínimo/default (ex.: DPI 800 com título 12000 DPI),
    preferir o valor mais alto/confiável indicado no título.
    """
    if not categoria or not nome_limpo or not isinstance(specs, dict):
        return specs or {}

    out = dict(specs)
    tl = str(nome_limpo).lower()

    if categoria == "mouse":
        title_dpi = _max_dpi_from_title(tl)
        if title_dpi is not None:
            cur = _to_int(out.get("dpi"))
            if cur is None or title_dpi > cur:
                out["dpi"] = title_dpi

    elif categoria == "monitores":
        title_res = _best_resolution_from_title(tl)
        if title_res:
            cur_px = _resolution_pixels(out.get("resolucao"))
            title_px = _resolution_pixels(title_res)
            if title_px and (cur_px is None or title_px > cur_px):
                out["resolucao"] = title_res
        title_hz = _max_hz_from_title(tl)
        if title_hz is not None:
            cur_hz = _to_int(out.get("taxa_atualizacao"))
            if cur_hz is None or title_hz > cur_hz:
                out["taxa_atualizacao"] = f"{title_hz} Hz"

    return out
