"""
Abertura de PDP com retentativas quando specs vazias ou erro transitório (timeout, etc.).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from scraper.config.settings import PDP_MAX_ATTEMPTS
from scraper.extractors.product_details import extract_product_details
from scraper.scraper.human_behavior import random_delay
from scraper.scraper.navigator import open_page

logger = logging.getLogger(__name__)


def _has_raw_specs(details: Dict[str, Any]) -> bool:
    specs = details.get("especificacoes")
    return isinstance(specs, dict) and bool(specs)


def fetch_product_details_with_retry(
    page,
    store_module,
    link: str,
    *,
    tag: str,
    max_attempts: Optional[int] = None,
) -> Tuple[Optional[Dict[str, Any]], int]:
    """
    Tenta abrir a PDP e extrair detalhes até `max_attempts` vezes.

    Retorna (details, retries) onde retries = tentativas extras após a primeira.
    None se todas as tentativas falharem com exceção.
    """
    attempts = max(1, max_attempts if max_attempts is not None else PDP_MAX_ATTEMPTS)
    retries = 0
    last_error: Optional[Exception] = None

    for attempt in range(1, attempts + 1):
        try:
            open_page(
                page,
                link,
                tag=f"{tag}_try{attempt:02d}",
            )
            random_delay()

            details = extract_product_details(page, store_module=store_module) or {}

            if details.get("esgotado"):
                return details, retries

            if _has_raw_specs(details):
                if attempt > 1:
                    logger.info("PDP ok na tentativa %s/%s: %s", attempt, attempts, link)
                return details, retries

            if attempt < attempts:
                retries += 1
                logger.warning(
                    "PDP sem especificacoes (tentativa %s/%s), retentando: %s",
                    attempt,
                    attempts,
                    link,
                )
                random_delay()
                continue

            logger.warning(
                "PDP sem especificacoes apos %s tentativas (produto segue so com titulo): %s",
                attempts,
                link,
            )
            return details, retries

        except Exception as exc:
            last_error = exc
            if attempt < attempts:
                retries += 1
                logger.warning(
                    "Erro na PDP (tentativa %s/%s): %s — %s",
                    attempt,
                    attempts,
                    link,
                    exc,
                )
                random_delay()
            else:
                logger.warning(
                    "PDP descartada apos %s tentativas: %s — %s",
                    attempts,
                    link,
                    exc,
                )

    if last_error is not None:
        logger.debug("Ultimo erro PDP: %s", last_error)
    return None, retries
