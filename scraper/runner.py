"""Orquestra execução sequencial/paralela de lojas em processos isolados."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional, Set

from scraper.config.settings import get_store_output_file
from scraper.modes.inventory import get_inventory_file

REPO_ROOT = str(Path(__file__).resolve().parents[1])
RunStore = Callable[..., None]


def ci_mode() -> bool:
    return os.environ.get("SCRAPER_CI", "").strip().lower() in ("1", "true", "yes")


def env_with_repo_pythonpath() -> dict:
    env = os.environ.copy()
    previous = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = REPO_ROOT + (os.pathsep + previous if previous else "")
    return env


def build_child_cmd(
    store: str,
    mode: str,
    fresh: bool,
    category_filter: Optional[Set[str]],
    product_limit: Optional[int],
    resume: bool = False,
    only_changed_from: Optional[str] = None,
) -> list[str]:
    cmd = [
        sys.executable,
        "-m",
        "scraper.main",
        "--store",
        store,
        "--mode",
        mode,
    ]
    if fresh:
        cmd.append("--fresh")
    elif resume:
        cmd.append("--resume")
    if category_filter:
        cmd.extend(["--category", ",".join(sorted(category_filter))])
    if product_limit is not None:
        cmd.extend(["--limit", str(product_limit)])
    if only_changed_from:
        cmd.extend(["--only-changed-from", only_changed_from])
    return cmd


def validate_store_json(store: str, mode: str) -> Optional[str]:
    path = Path(
        get_inventory_file(store)
        if mode in ("inventory", "scanner")
        else get_store_output_file(store)
    )
    if not path.exists():
        return "arquivo JSON não gerado"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return "JSON inválido"
    if mode in ("inventory", "scanner"):
        if not isinstance(data, dict) or not data.get("categorias"):
            return "inventário vazio"
    elif not isinstance(data, list) or not data:
        return "nenhum produto coletado"
    return None


def exit_if_stores_failed(
    stores: list[str], mode: str, exit_codes: dict[str, int]
) -> None:
    problems = []
    for store in stores:
        code = exit_codes.get(store)
        if code not in (0, None):
            problems.append(f"{store}: processo encerrou com código {code}")
            continue
        error = validate_store_json(store, mode)
        if error:
            problems.append(f"{store}: {error}")
    if problems:
        print("\n=== ERROS POR LOJA ===", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        raise SystemExit(1)


def run_stores_sequential(
    stores: list[str],
    mode: str,
    *,
    run_store: RunStore,
    fresh: bool = False,
    resume: bool = False,
    category_filter: Optional[Set[str]] = None,
    product_limit: Optional[int] = None,
    only_changed_from: Optional[str] = None,
) -> None:
    print("\n=== EXECUÇÃO SEQUENCIAL POR LOJA ===")
    print(f"Ordem: {', '.join(stores)}")
    if ci_mode():
        print("(modo CI: uma loja por vez — evita falta de memória com 3 Chromium)\n")

    exit_codes: dict[str, int] = {}
    for store in stores:
        print(f"\n--- Iniciando {store} ---")
        run_store(
            store,
            mode,
            fresh=fresh,
            resume=resume,
            category_filter=category_filter,
            product_limit=product_limit,
            only_changed_from=only_changed_from,
        )
        error = validate_store_json(store, mode)
        exit_codes[store] = 0 if error is None else 1
        if error:
            print(f"{store}: {error}", file=sys.stderr)
        else:
            print(f"{store}: OK")

    print("\nResumo final:")
    for store, code in exit_codes.items():
        print(f"- {store}: {code}")

    exit_if_stores_failed(stores, mode, exit_codes)


def run_stores_in_parallel(
    stores: list[str],
    mode: str,
    *,
    fresh: bool = False,
    resume: bool = False,
    category_filter: Optional[Set[str]] = None,
    product_limit: Optional[int] = None,
    only_changed_from: Optional[str] = None,
) -> None:
    print("\n=== EXECUÇÃO PARALELA POR LOJA ===")
    print(f"Será iniciado 1 processo por loja ({len(stores)}):")
    for store in stores:
        print(f"- {store}")
    print()

    processes = []
    for store in stores:
        process = subprocess.Popen(
            build_child_cmd(
                store,
                mode,
                fresh,
                category_filter,
                product_limit,
                resume,
                only_changed_from=only_changed_from,
            ),
            cwd=REPO_ROOT,
            env=env_with_repo_pythonpath(),
        )
        processes.append((store, process))
        print(f"Processo iniciado para {store} | PID={process.pid}")

    print(f"\nAguardando finalização dos {len(stores)} processos...\n")

    exit_codes: dict[str, int] = {}
    for store, process in processes:
        process.wait()
        exit_codes[store] = process.returncode
        print(f"{store} finalizado com código {process.returncode}")

    print("\nResumo final:")
    for store, code in exit_codes.items():
        print(f"- {store}: {code}")

    print("\nArquivos esperados:")
    for store in stores:
        print(f"- data/produtos_{store}.json")

    exit_if_stores_failed(stores, mode, exit_codes)


def run_all_stores(
    mode: str,
    *,
    run_store: RunStore,
    fresh: bool = False,
    resume: bool = False,
    category_filter: Optional[Set[str]] = None,
    product_limit: Optional[int] = None,
    only_changed_from: Optional[str] = None,
) -> None:
    stores = ["kabum", "pichau", "terabyte"]
    if ci_mode():
        run_stores_sequential(
            stores,
            mode,
            run_store=run_store,
            fresh=fresh,
            resume=resume,
            category_filter=category_filter,
            product_limit=product_limit,
            only_changed_from=only_changed_from,
        )
        return
    run_stores_in_parallel(
        stores,
        mode,
        fresh=fresh,
        resume=resume,
        category_filter=category_filter,
        product_limit=product_limit,
        only_changed_from=only_changed_from,
    )

