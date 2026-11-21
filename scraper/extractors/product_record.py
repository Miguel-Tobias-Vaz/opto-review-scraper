"""
Contrato único de produto para listagem + detalhe (modo simples e completo).

Campos obrigatórios no fluxo (sempre presentes como chave; valor pode ser null só onde
a listagem não tiver imagem — o modo completo preenche imagem na PDP quando possível):

  - link
  - imagem_url
  - nome
  - preco

  preco_sem_desconto: opcional (null se não houver preço "De" / cheio).
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse

CORE_KEYS = ("link", "imagem_url", "nome", "preco", "preco_sem_desconto")

_CATEGORY_SLUGS = frozenset(
    {
        "intel",
        "amd",
        "nvidia",
        "processadores",
        "placas-mae",
        "placa-de-video",
        "memorias",
        "ssd",
        "fontes",
        "mouse",
        "teclado",
        "headset",
        "monitores",
    }
)


def is_valid_product_link(link: str, loja: Optional[str] = None) -> bool:
    """
    Rejeita URLs de vitrine/categoria/banner capturadas por engano como produto.
    Usado na listagem (product_list) e antes de persistir (has_minimal_product_fields).
    """
    if not link:
        return False

    lower = link.lower().split("?")[0]

    bad_parts = (
        "/cart",
        "/carrinho",
        "/checkout",
        "/login",
        "/conta",
        "/account",
        "/minha-conta",
        "/atendimento",
        "/blog",
        "/institucional",
        "/marca/",
        "/marcas/",
        "/busca",
        "/content/banner.php",
    )
    if any(part in lower for part in bad_parts):
        return False

    parsed = urlparse(link)
    path = parsed.path.strip("/")
    parts = [p for p in path.split("/") if p]
    if not parts:
        return False

    host = (parsed.netloc or "").lower()
    store = (loja or "").strip().lower()

    if store == "kabum" or "kabum.com.br" in host:
        return "/produto/" in lower

    if store == "terabyte" or "terabyteshop.com.br" in host:
        if "/produto/" not in lower:
            return False
        if len(parts) == 1 and parts[0] in _CATEGORY_SLUGS:
            return False
        if len(parts) == 2 and parts[0] in ("hardware", "monitores", "perifericos"):
            if parts[1] in _CATEGORY_SLUGS:
                return False
        return True

    if store == "pichau" or "pichau.com.br" in host:
        if "/produto/" in lower or "/produtos/" in lower:
            return True
        if len(parts) == 2 and parts[0] in ("perifericos", "hardware", "monitores"):
            if len(parts[1]) < 48:
                return False
        if len(parts) == 3 and parts[0] == "hardware":
            if parts[1] in ("processadores", "placa-de-video", "placas-mae") and parts[2] in (
                "intel",
                "amd",
                "nvidia",
            ):
                return False
        if len(parts) == 1 and parts[0] == "monitores":
            return False
        slug = parts[-1] if parts else ""
        if slug in _CATEGORY_SLUGS and len(slug) < 48:
            return False
        return True

    if "/produto/" in lower or "/produtos/" in lower:
        return True
    if len(parts) == 1 and parts[0] in _CATEGORY_SLUGS:
        return False
    return True


def apply_listing_to_base_record(
    listing: Dict[str, Any],
    *,
    id: str,
    coletado_em: str,
    loja: str,
    categoria: str,
) -> Dict[str, Any]:
    """Registro base a partir do card (antes de abrir PDP no modo completo)."""
    return {
        "id": id,
        "coletado_em": coletado_em,
        "loja": loja,
        "categoria": categoria,
        "nome": listing.get("nome"),
        "link": listing.get("link"),
        "preco": listing.get("preco"),
        "preco_sem_desconto": listing.get("preco_sem_desconto"),
        "imagem_url": listing.get("imagem_url"),
    }


def merge_detail_into_base_record(base: Dict[str, Any], details: Optional[Dict[str, Any]]) -> None:
    """Modo completo: PDP sobrescreve nome, preços, imagem e especificações técnicas."""
    if not details:
        return
    if details.get("nome"):
        base["nome"] = details["nome"]
    if details.get("preco") is not None:
        base["preco"] = details["preco"]
    if details.get("preco_sem_desconto") is not None:
        base["preco_sem_desconto"] = details["preco_sem_desconto"]
    if details.get("imagem_url"):
        base["imagem_url"] = details["imagem_url"]
    esp = details.get("especificacoes")
    if isinstance(esp, dict) and esp:
        base["especificacoes"] = esp
    if details.get("descricao"):
        base["descricao"] = details["descricao"]  # só para inferência; não vai ao payload


def has_minimal_product_fields(record: Dict[str, Any]) -> bool:
    """Modo simples e completo: link válido, nome, preço e imagem obrigatórios."""
    preco = record.get("preco")
    link = record.get("link")
    loja = record.get("loja")
    nome = record.get("nome")

    if not link or not is_valid_product_link(str(link), loja):
        return False

    if not nome or not str(nome).strip():
        return False

    # Títulos genéricos de vitrine (ex.: "Processadores Intel", "PLACA MÃE")
    nome_norm = re.sub(r"\s+", " ", str(nome).strip().lower())
    if nome_norm in ("processadores intel", "processadores amd", "placa mãe", "placa mae", "placa de vídeo", "placa de video"):
        return False

    if re.fullmatch(r"(www\.)?[\w-]+\.(com\.br|com)", nome_norm):
        return False
    if "terabyteshop.com" in nome_norm and len(nome_norm) <= 28:
        return False

    return bool(
        preco is not None
        and preco != ""
        and record.get("imagem_url")
    )
