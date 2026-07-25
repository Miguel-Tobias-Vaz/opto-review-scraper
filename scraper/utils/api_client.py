"""
Envio ao backend: POST /api/webhooks/atualizar-precos (JSON array).

Campos principais do normalizer enxuto:
  nome_limpo / nome_original  -> produtos.nome
  preco, loja, link           -> precos + produtos.preco_base
  preco_sem_desconto          -> desconto (tem_desconto / desconto_percentual no JSON)
  categoria_display, categoria -> categorias
  imagem_url                  -> produtos.imagem_url
  marca, modelo, especificacoes_padronizadas (opcional; filtrado para chaves de recomendação quando há `especificacoes`)
"""
import logging
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

env_path = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(env_path)

API_URL = os.getenv("API_URL")
API_KEY = os.getenv("SCRAPER_API_KEY")


def _strip_debug_keys(payload):
    """Remove chaves internas (ex.: `_extracao`) antes do POST."""
    if not isinstance(payload, list):
        return payload
    out = []
    for item in payload:
        if not isinstance(item, dict):
            out.append(item)
            continue
        public = {k: v for k, v in item.items() if not str(k).startswith("_")}
        out.append(public)
    return out


def send_products_to_api(products):
    if not API_URL or not API_KEY:
        logger.warning(
            "API_URL ou SCRAPER_API_KEY não configurados — lote salvo só em JSON local (%s itens).",
            len(products),
        )
        return

    try:
        logger.info(
            "Enviando %s produtos para API | URL=%s | API_KEY definida=%s",
            len(products),
            API_URL,
            bool(API_KEY),
        )

        response = requests.post(
            API_URL,
            json=_strip_debug_keys(products),
            headers={
                "Content-Type": "application/json",
                "x-api-key": API_KEY,
            },
            timeout=60,
        )

        logger.info("STATUS: %s", response.status_code)
        body_preview = (response.text or "")[:500]
        logger.debug("Resposta (trecho): %s", body_preview)

        if response.status_code == 200:
            try:
                data = response.json()
                rec = data.get("recebidos")
                ign = data.get("ignorados")
                errs = data.get("erros") or []
                logger.info(
                    "API: recebidos=%s ignorados=%s (lote=%s)",
                    rec,
                    ign,
                    len(products),
                )
                if ign:
                    logger.warning(
                        "Registros ignorados pela API (ex.: sem preço válido): %s",
                        errs[:5],
                    )
            except Exception:
                logger.info("%s produtos enviados (resposta não-JSON)", len(products))
        else:
            logger.warning("Envio retornou status != 200")

    except Exception as e:
        logger.exception("Erro ao enviar para API: %s", e)
