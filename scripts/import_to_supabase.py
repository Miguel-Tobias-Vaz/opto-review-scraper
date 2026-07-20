"""
Importa JSON do scraper (scraper/data/produtos_*.json) para o Supabase.

Prefere o cliente compartilhado (scraper.utils.supabase_client) — mesma row/hash do incremental.

Uso:
  python scripts/import_to_supabase.py
  python scripts/import_to_supabase.py scraper/data/produtos_kabum.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper.utils.supabase_client import is_configured, upsert_products  # noqa: E402


def import_file(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} deve ser um array JSON")

    valid = [item for item in data if item.get("link") and item.get("loja")]
    if not valid:
        print(f"Nenhum produto válido em {path}")
        return 0

    n = upsert_products(valid)
    print(f"OK: {n} produtos importados de {path.name}")
    return n


def default_json_files() -> list[Path]:
    data_dir = ROOT / "scraper" / "data"
    return sorted(data_dir.glob("produtos_*.json"))


def main() -> None:
    if not is_configured():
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
