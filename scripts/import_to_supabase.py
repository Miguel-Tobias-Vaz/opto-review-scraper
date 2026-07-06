"""
Importa JSON do scraper (scraper/data/produtos_*.json) para o Supabase.

Uso:
  pip install requests python-dotenv
  cp supabase/.env.example supabase/.env   # preencha URL e service role key
  python scripts/import_to_supabase.py
  python scripts/import_to_supabase.py scraper/data/produtos_kabum.json
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "supabase" / ".env")
load_dotenv(ROOT / "scraper" / ".env")

sys.path.insert(0, str(ROOT))
from scraper.utils.helpers import generate_product_id
from scraper.utils.product_group import compute_grupo_produto

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
TABLE = os.getenv("SUPABASE_TABLE", "produtos")
BATCH_SIZE = max(1, int(os.getenv("SUPABASE_BATCH_SIZE", "100")))


def _configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _headers() -> dict:
    if not _configured():
        raise SystemExit(
            "Defina SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY "
            "(supabase/.env ou secrets do GitHub Actions)."
        )
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }


def _row(item: dict) -> dict:
    specs = item.get("especificacoes_padronizadas") or {}
    loja = item.get("loja")
    link = item.get("link")
    return {
        "id": generate_product_id(loja, link),
        "coletado_em": item.get("coletado_em"),
        "loja": loja,
        "categoria": item.get("categoria"),
        "categoria_display": item.get("categoria_display"),
        "tipo_categoria": item.get("tipo_categoria"),
        "nome_original": item.get("nome_original"),
        "nome_limpo": item.get("nome_limpo"),
        "link": item.get("link"),
        "disponivel": item.get("disponivel", True),
        "preco": item.get("preco"),
        "preco_sem_desconto": item.get("preco_sem_desconto"),
        "tem_desconto": item.get("tem_desconto", False),
        "desconto_percentual": item.get("desconto_percentual"),
        "imagem_url": item.get("imagem_url"),
        "marca": item.get("marca") or specs.get("marca"),
        "modelo": item.get("modelo") or specs.get("modelo"),
        "grupo_produto": item.get("grupo_produto") or compute_grupo_produto(item),
        "especificacoes_padronizadas": specs,
    }


def import_file(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} deve ser um array JSON")

    rows = [_row(item) for item in data if item.get("link") and item.get("loja")]
    if not rows:
        print(f"Nenhum produto válido em {path}")
        return 0

    url = f"{SUPABASE_URL}/rest/v1/{TABLE}?on_conflict=loja,link"
    imported = 0
    for i in range(0, len(rows), BATCH_SIZE):
        chunk = rows[i : i + BATCH_SIZE]
        resp = requests.post(url, headers=_headers(), json=chunk, timeout=120)
        if resp.status_code not in (200, 201, 204):
            raise RuntimeError(f"Supabase {resp.status_code}: {resp.text[:500]}")
        imported += len(chunk)

    print(f"OK: {imported} produtos importados de {path.name}")
    return imported


def default_json_files() -> list[Path]:
    data_dir = ROOT / "scraper" / "data"
    return sorted(data_dir.glob("produtos_*.json"))


def main() -> None:
    if not _configured():
        raise SystemExit(
            "Supabase não configurado: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY."
        )

    paths = [Path(p) for p in sys.argv[1:]] or default_json_files()
    if not paths:
        raise SystemExit(
            "Nenhum JSON encontrado. Rode o scraper primeiro ou passe o caminho do arquivo."
        )

    total = 0
    imported_stores = []
    for path in paths:
        if not path.exists():
            print(f"Ignorado (não existe): {path}")
            continue
        n = import_file(path)
        total += n
        if n > 0:
            imported_stores.append(path.stem.replace("produtos_", ""))

    print(f"Total: {total} produtos")
    if imported_stores:
        print(f"Lojas importadas: {', '.join(sorted(imported_stores))}")

    expected = {"kabum", "pichau", "terabyte"}
    missing = expected - set(imported_stores)
    if paths == default_json_files() and missing and len(imported_stores) > 0:
        print(f"Aviso: sem dados de {', '.join(sorted(missing))}", file=sys.stderr)


if __name__ == "__main__":
    main()
