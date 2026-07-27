import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from scraper.config.settings import ENABLE_CHECKPOINT


def _ensure_dir(path: str):
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)


def load_checkpoint(checkpoint_file: str):
    if not ENABLE_CHECKPOINT:
        return None

    file_path = Path(checkpoint_file)

    if not file_path.exists():
        return None

    try:
        with file_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict):
            logging.warning("Checkpoint inválido: conteúdo não é um dicionário.")
            return None

        logging.info(
            f"Checkpoint carregado | loja={data.get('store_name')} | "
            f"categoria={data.get('category_name')} | pagina={data.get('page_no')} | "
            f"scroll={data.get('scroll_pass')} | done_links={len(data.get('done_links') or [])}"
        )

        return data

    except Exception as e:
        logging.warning(f"Erro ao carregar checkpoint: {e}")
        return None


def save_checkpoint(
    checkpoint_file: str,
    store_name,
    category_name,
    mode,
    page_no=None,
    scroll_pass=None,
    collected_count=None,
    done_links: Optional[Iterable[str]] = None,
):
    if not ENABLE_CHECKPOINT:
        return

    _ensure_dir(checkpoint_file)

    # Preserva done_links anteriores da mesma página/categoria se não enviados
    previous = {}
    try:
        path = Path(checkpoint_file)
        if path.exists():
            previous = json.loads(path.read_text(encoding="utf-8")) or {}
    except Exception:
        previous = {}

    links: list[str] = []
    if done_links is not None:
        links = sorted({str(x) for x in done_links if x})
    elif (
        previous.get("store_name") == store_name
        and previous.get("category_name") == category_name
        and previous.get("page_no") == page_no
        and previous.get("scroll_pass") == scroll_pass
    ):
        links = list(previous.get("done_links") or [])

    payload = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "store_name": store_name,
        "category_name": category_name,
        "mode": mode,
        "page_no": page_no,
        "scroll_pass": scroll_pass,
        "collected_count": collected_count,
        "done_links": links,
    }

    try:
        with open(checkpoint_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=4)

        logging.info(
            f"Checkpoint salvo | loja={store_name} | categoria={category_name} | "
            f"pagina={page_no} | scroll={scroll_pass} | coletados={collected_count} | "
            f"done_links={len(links)}"
        )

    except Exception as e:
        logging.warning(f"Erro ao salvar checkpoint: {e}")


def clear_checkpoint(checkpoint_file: str):
    if not ENABLE_CHECKPOINT:
        return

    try:
        file_path = Path(checkpoint_file)
        if file_path.exists():
            file_path.unlink()
            logging.info("Checkpoint removido.")
    except Exception as e:
        logging.warning(f"Erro ao remover checkpoint: {e}")
