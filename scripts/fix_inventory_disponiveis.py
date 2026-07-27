"""Recalcula inventory_*.json: itens = disponíveis (sem esgotados)."""
from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "scraper" / "data"


def fix_file(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    total = 0
    total_esg = 0
    for cat, entry in (data.get("categorias") or {}).items():
        old = int(entry.get("itens") or 0)
        esg = int(entry.get("esgotados") or 0)
        contados = int(entry.get("itens_contados") or 0)
        if esg > 0:
            if contados < old:
                contados = old
                entry["itens_contados"] = contados
            disponiveis = max(0, contados - esg)
            entry["itens"] = disponiveis
            print(f"  {cat}: {old} -> {disponiveis} (esgotados={esg})")
        else:
            disponiveis = old
        total += disponiveis
        total_esg += esg
    data["total_itens"] = total
    data["total_esgotados"] = total_esg
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{path.name}: total_itens={total} total_esgotados={total_esg}")


def main() -> None:
    for path in sorted(DATA.glob("inventory_*.json")):
        print(path.name)
        fix_file(path)


if __name__ == "__main__":
    main()
