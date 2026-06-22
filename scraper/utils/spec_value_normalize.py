"""Normaliza valores canônicos em especificações já mapeadas (recomendação)."""

from __future__ import annotations

import re
from typing import Any, Dict, Optional


def _to_float(s: str) -> Optional[float]:
    try:
        return float(str(s).replace(",", ".").strip())
    except (ValueError, TypeError):
        return None


def peso_to_grams(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    if not isinstance(value, str):
        return value
    s = value.strip().lower()
    if not s:
        return value
    m = re.search(r"([\d.,]+)\s*(kg|k|g|gr|grama|gramas)?\b", s)
    if not m:
        n = _to_float(s)
        if n is None:
            return value
        return int(round(n))
    num = _to_float(m.group(1))
    if num is None:
        return value
    unit = (m.group(2) or "").lower()
    if unit in ("kg", "k"):
        return int(round(num * 1000))
    return int(round(num))


def normalize_resolution_value(value: Any) -> Any:
    if value is None:
        return value
    s = str(value).strip()
    m = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", s, re.I)
    if m:
        return f"{int(m.group(1))}x{int(m.group(2))}"
    return value


def potencia_to_w_int(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    if not isinstance(value, str):
        return value
    m = re.search(r"(\d{2,5})\s*w", str(value), re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d{2,5})", str(value))
    if m:
        return int(m.group(1))
    return value


def ensure_mhz_suffix(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    s = value.strip()
    if not s:
        return value
    if re.search(r"(mhz|ghz)\b", s, re.I):
        return s
    if re.match(r"^\d{3,5}$", s):
        return f"{s} MHz"
    return s


def ensure_ghz_suffix(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    s = value.strip()
    if not s:
        return value
    if re.search(r"ghz\b", s, re.I):
        return re.sub(r"\s*ghz\b.*", " GHz", s, flags=re.I).strip() or s
    m = re.match(r"^(\d+[.,]\d+|\d+)\s*$", s)
    if m:
        return f"{m.group(1).replace(',', '.')} GHz"
    return s


def polling_to_hz_int(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    if isinstance(value, str):
        m = re.search(r"(\d{2,5})\s*hz", value, re.I)
        if m:
            return int(m.group(1))
        m = re.search(r"^(\d{2,5})$", value.strip())
        if m:
            return int(m.group(1))
    return value


def taxa_atualizacao_display(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    m = re.search(r"(\d{2,4})\s*hz", value, re.I)
    if m:
        return f"{m.group(1)} Hz"
    return value


def _clean_sensor_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    s = value.strip().rstrip(".,;")
    return s if s else value


def _clean_dimensoes_value(value: Any) -> Any:
    """Remove valores que são lixo de parser (ex.: cabo copiado como dimensão)."""
    if not isinstance(value, str):
        return value
    s = value.strip()
    if re.search(r"comprimento\s+do\s+cabo", s, re.I):
        return None
    return s


def canonicalize_recommendation_specs(categoria: str, specs: Dict[str, Any]) -> Dict[str, Any]:
    _ = categoria
    if not isinstance(specs, dict):
        return specs
    out = dict(specs)
    if "sensor" in out:
        out["sensor"] = _clean_sensor_value(out["sensor"])
    if "dimensoes" in out:
        cleaned = _clean_dimensoes_value(out["dimensoes"])
        if cleaned is None:
            del out["dimensoes"]
        else:
            out["dimensoes"] = cleaned
    if "peso" in out:
        out["peso"] = peso_to_grams(out["peso"])
    if "resolucao" in out:
        out["resolucao"] = normalize_resolution_value(out["resolucao"])
    if "potencia_w" in out:
        out["potencia_w"] = potencia_to_w_int(out["potencia_w"])
    if "velocidade_mhz" in out:
        out["velocidade_mhz"] = ensure_mhz_suffix(out["velocidade_mhz"])
    if "frequencia_ghz" in out:
        out["frequencia_ghz"] = ensure_ghz_suffix(out["frequencia_ghz"])
    if "polling_rate" in out:
        out["polling_rate"] = polling_to_hz_int(out["polling_rate"])
    if "taxa_atualizacao" in out:
        out["taxa_atualizacao"] = taxa_atualizacao_display(out["taxa_atualizacao"])
    return out
