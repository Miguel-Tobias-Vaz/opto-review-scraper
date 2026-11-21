"""
API local do dashboard OPTO — inicia/para o scraper e informa progresso.

Rotas:
  POST /api/scraper/start   {"stores": ["pichau","terabyte"], "mode": "incremental",
                             "fresh": false, "resume": true, "workersPerStore": 1}
  POST /api/scraper/stop    {"jobId": "pichau"}  (sem corpo = para tudo)
  GET  /api/scraper/status  (inclui checkpoints para Retomar)
  GET  /api/scraper/runs    (histórico de execuções)
  GET  /api/scraper/runs/<run_id>/log
  GET  /api/scraper/analyst (último relatório do modo analista)
  GET  /api/scraper/quarantine (fila de specs incompletas)
  GET  /api/inventory

Também serve o build do front (local-viewer/dist) se existir.
Uso: python server.py   (porta 8088, só localhost)
"""

import atexit
import importlib.util
import json
import math
import mimetypes
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DIST = HERE / "dist"
LOG_DIR = HERE / "logs"
RUNS_DIR = LOG_DIR / "runs"
HISTORY_FILE = LOG_DIR / "run_history.json"
DATA_DIR = REPO_ROOT / "scraper" / "data"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
PROFILES_DIR = REPO_ROOT / "scraper" / "profiles"

PORT = int(os.environ.get("SCRAPER_API_PORT", "8088"))
VALID_STORES = ("pichau", "terabyte", "kabum")
VALID_MODES = ("incremental", "complete", "simple", "inventory", "scanner", "analyst")
SCAN_MODES = ("inventory", "scanner", "analyst")
# Pichau/Terabyte: 2 workers = mais bloqueio, não mais velocidade útil
SINGLE_WORKER_STORES = frozenset({"pichau", "terabyte"})
HISTORY_MAX = 500

# Fallbacks quando ainda não há inventário para ponderar o progresso
MAX_PAGES_ESTIMATE = 40
MAX_SCROLL_ESTIMATE = 10


def _load_categories() -> dict:
    """Importa CATEGORIES direto do arquivo, sem depender do pacote scraper."""
    path = REPO_ROOT / "scraper" / "config" / "categories.py"
    spec = importlib.util.spec_from_file_location("opto_categories", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CATEGORIES


CATEGORIES = _load_categories()

# RLock: _start/_runs_list já seguram o lock e chamam _spawn/_record_job_finished,
# que por sua vez entram em _append_history (mesmo lock). Lock() comum deadlockava
# o POST /start e todos os GET /status — o painel parecia "não iniciar".
_lock = threading.RLock()
_jobs: list[dict] = []


# ----------------------------------------------------------------------------
# Inventário
# ----------------------------------------------------------------------------


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _inventory_for(store: str) -> dict | None:
    """Junta inventory_<loja>.json e os de workers (sufixo) numa visão só."""
    merged: dict | None = None
    for path in sorted(DATA_DIR.glob(f"inventory_{store}*.json")):
        data = _read_json(path)
        if not data or data.get("loja") != store:
            continue
        if merged is None:
            merged = {**data, "categorias": dict(data.get("categorias") or {})}
            continue
        merged["categorias"].update(data.get("categorias") or {})
        merged["concluido"] = merged.get("concluido") and data.get("concluido")
        for key in ("total_itens", "total_esgotados", "total_paginas"):
            merged[key] = (merged.get(key) or 0) + (data.get(key) or 0)
    return merged


def _all_inventories() -> dict:
    result = {}
    for store in VALID_STORES:
        inv = _inventory_for(store)
        if inv:
            result[store] = inv
    return result


def _analyst_for(store: str) -> dict | None:
    """Prefere analyst_<loja>_latest.json; senão o dated mais recente."""
    latest = DATA_DIR / f"analyst_{store}_latest.json"
    data = _read_json(latest)
    if data and data.get("loja") == store:
        return data
    candidates = sorted(
        DATA_DIR.glob(f"analyst_{store}_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for path in candidates:
        if path.name.endswith("_latest.json"):
            continue
        data = _read_json(path)
        if data and data.get("loja") == store:
            return data
    return None


def _all_analyst_reports() -> dict:
    result = {}
    for store in VALID_STORES:
        report = _analyst_for(store)
        if report:
            # Front não precisa da lista completa de itens (pode ser grande)
            slim = {**report}
            itens = slim.get("itens") or []
            missing_itens = [i for i in itens if i.get("status") == "missing"]
            slim["itens_amostra"] = [
                i for i in itens if i.get("status") in ("new", "changed", "missing")
            ][:50]
            slim["itens_total"] = len(itens)
            slim["missing_hoje"] = len(missing_itens)
            slim["missing_amostra"] = missing_itens[:20]
            slim.pop("itens", None)
            result[store] = slim
    return result


def _quarantine_for(store: str) -> dict:
    path = DATA_DIR / f"incomplete_specs_{store}.json"
    data = _read_json(path) or {}
    links = data.get("links") or {}
    amostra = []
    for link, meta in list(links.items())[:30]:
        if isinstance(meta, dict):
            amostra.append(
                {
                    "link": meta.get("link") or link,
                    "categoria": meta.get("categoria"),
                    "motivo": meta.get("motivo"),
                    "marcado_em": meta.get("marcado_em"),
                }
            )
        else:
            amostra.append({"link": link})
    return {
        "loja": store,
        "total": len(links),
        "atualizado_em": data.get("atualizado_em"),
        "amostra": amostra,
    }


def _all_quarantine() -> dict:
    return {store: _quarantine_for(store) for store in VALID_STORES}


# ----------------------------------------------------------------------------
# Progresso
# ----------------------------------------------------------------------------


def _checkpoint_path(store: str, suffix: str) -> Path:
    name = f"checkpoint_{store}_{suffix}.json" if suffix else f"checkpoint_{store}.json"
    return CHECKPOINT_DIR / name


def _list_checkpoints() -> list[dict]:
    """Checkpoints em disco — usados pelo botão Retomar no dashboard."""
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for path in sorted(CHECKPOINT_DIR.glob("checkpoint_*.json")):
        data = _read_json(path)
        if not data:
            continue
        store = str(data.get("store_name") or "").lower()
        if store not in VALID_STORES:
            continue
        stem = path.stem  # checkpoint_pichau or checkpoint_pichau_w1
        suffix = ""
        prefix = f"checkpoint_{store}"
        if stem.startswith(prefix + "_"):
            suffix = stem[len(prefix) + 1 :]
        elif stem != prefix:
            continue
        out.append(
            {
                "store": store,
                "suffix": suffix,
                "mode": data.get("mode"),
                "category": data.get("category_name"),
                "page": data.get("page_no"),
                "scroll_pass": data.get("scroll_pass"),
                "collected": data.get("collected_count"),
                "updated_at": data.get("updated_at"),
            }
        )
    return out


# Fallbacks quando ainda não há inventário para ponderar o progresso
MAX_PAGES_ESTIMATE = 40
MAX_SCROLL_ESTIMATE = 10
# Cards por “página”/lote (Terabyte = cliques em “ver mais”)
ITEMS_PER_PAGE = {
    "kabum": 36,
    "pichau": 36,
    "terabyte": 55,
}


def _estimate_category_pages(store: str, current: dict, page: int | None) -> int:
    """
    Total de páginas/lotes esperado na categoria.

    Terabyte grava paginas=1 no inventário raso (só o 1º lote do “ver mais”).
    Sem correção, page_no=1 / paginas=1 → 100% no começo da categoria.
    """
    stored = int(current.get("paginas") or 0)
    anunciado = int(current.get("itens_anunciados") or 0)
    itens = int(current.get("itens") or 0)
    contados = int(current.get("itens_contados") or 0)
    target = max(anunciado, itens, contados, 0)
    per_page = ITEMS_PER_PAGE.get(store, 36)
    estimated = (
        max(1, math.ceil(target / per_page)) if target else MAX_PAGES_ESTIMATE
    )
    total = max(stored, estimated, int(page or 1), 1)
    # Inventário com 1 página mas catálogo grande → confiar na estimativa
    if stored <= 1 and target > per_page:
        total = max(estimated, int(page or 1), 1)
    return total


def _job_progress(job: dict) -> dict:
    """Progresso de um job, ponderado pelo inventário quando disponível."""
    store = job["store"]
    planned = job["categories"] or list(CATEGORIES.get(store, {}))
    info = {
        "percent": 0.0,
        "category": None,
        "page": None,
        "scroll_pass": None,
        "collected": None,
        "category_index": 0,
        "category_total": len(planned),
    }
    if not planned:
        return info

    ck = _read_json(_checkpoint_path(store, job["suffix"]))
    started = job.get("started_at")
    # Em retomada o checkpoint é anterior ao start — ainda é o progresso válido.
    if ck and started and not job.get("resume"):
        try:
            updated = datetime.fromisoformat(ck.get("updated_at", ""))
            if updated < started - timedelta(seconds=10):
                ck = None  # checkpoint de execução anterior
        except ValueError:
            pass

    if not ck or ck.get("store_name") != store:
        return info

    category = ck.get("category_name")
    page = ck.get("page_no")
    scroll = ck.get("scroll_pass")
    info.update(
        category=category,
        page=page,
        scroll_pass=scroll,
        collected=ck.get("collected_count"),
    )

    idx = planned.index(category) if category in planned else 0
    info["category_index"] = idx
    info["category_total"] = len(planned)
    inv = _inventory_for(store) or {}
    inv_cats = inv.get("categorias") or {}

    # Peso: preferir anunciados (plano real); fallback itens / 1
    weights = []
    for c in planned:
        cat = inv_cats.get(c) or {}
        w = int(cat.get("itens_anunciados") or cat.get("itens") or 0)
        weights.append(max(w, 0))
    if not any(weights):
        weights = [1] * len(planned)

    current = inv_cats.get(category) or {}
    running = job.get("proc") is not None and job["proc"].poll() is None

    if scroll is not None:
        total_passes = current.get("scroll_passes") or MAX_SCROLL_ESTIMATE
        frac = min(float(scroll) / max(int(total_passes), 1), 1.0)
    elif page is not None:
        total_pages = _estimate_category_pages(store, current, page)
        frac = min(float(page) / max(total_pages, 1), 1.0)
        # Ainda nesta categoria: não fecha em 100% só porque o inventário
        # tinha 1 página (caso clássico da Terabyte no 1º “ver mais”).
        if running and frac >= 1.0:
            frac = 0.92
    else:
        frac = 0.0

    done = sum(weights[:idx]) + frac * weights[idx]
    total = sum(weights) or 1
    info["percent"] = round(min(done / total, 1.0) * 100, 1)
    if running and info["percent"] >= 100.0:
        info["percent"] = 99.0
    return info


_SKIP_LINE = re.compile(
    r" \| INFO \| .*(?:UNCHANGED → skip|UNCHANGED -> skip|Ignorado \()"
)
_ERROR_LINE = re.compile(r" \| ERROR \| ")


def _live_log_stats(path: Path) -> dict:
    """Conta pulados e erros no log da execução (linhas com timestamp, sem duplicar)."""
    summary = _parse_log_summary(path)
    ignored = summary.get("ignored")
    errors = summary.get("pdp_failures")
    updated = summary.get("updated")
    if ignored is not None and errors is not None:
        return {"ignored": ignored, "errors": errors, "updated": updated}

    skipped = 0
    err = 0
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 1_048_576))
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return {
            "ignored": ignored if ignored is not None else 0,
            "errors": errors if errors is not None else 0,
            "updated": updated if updated is not None else 0,
        }

    for line in text.splitlines():
        if _SKIP_LINE.search(line):
            skipped += 1
        if _ERROR_LINE.search(line):
            err += 1

    return {
        "ignored": ignored if ignored is not None else skipped,
        "errors": errors if errors is not None else err,
        "updated": updated if updated is not None else 0,
    }


_FICHA_OK_LINE = re.compile(r"FICHA_OK completos=(\d+)")


def _complete_count(path: Path):
    """Última contagem de fichas 100% impressa pelo scraper (None se ainda não houver)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 1_048_576))
            hits = _FICHA_OK_LINE.findall(f.read().decode("utf-8", errors="replace"))
    except OSError:
        return None
    return int(hits[-1]) if hits else None


def _logs_tail(path: Path, max_lines: int = 30) -> list[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 16384))
            text = f.read().decode("utf-8", errors="replace")
        lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
        return lines[-max_lines:]
    except OSError:
        return []


_PATCH_LINE = re.compile(
    r"\| INFO \| .*Opto patch listagem: (\d+) produtos"
)
_PROGRESS_LINE = re.compile(
    r"PROGRESSO novos=(\d+) alterados=(\d+) listagem=(\d+) sem_mudanca=(\d+)"
)
_INCREMENTAL_LINE = re.compile(
    r"Incremental:\s*novos=(\d+)\s*\|\s*alterados=(\d+)\s*\|\s*sem mudanca=(\d+)"
)


def _parse_log_summary(path: Path) -> dict:
    """Extrai Coletados/Ignorados/Esgotados do RESUMO no fim do log."""
    out = {
        "collected": None,
        "ignored": None,
        "sold_out": None,
        "pdp_failures": None,
        "updated": None,
        "by_category": {},
    }
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    # Pega o último bloco de resumo
    m = re.search(
        r"Coletados:\s*(\d+)\s*\|\s*Ignorados:\s*(\d+)\s*\|\s*Esgotados:\s*(\d+)"
        r"(?:\s*\|\s*Falhas PDP[^:]*:\s*(\d+))?",
        text,
    )
    if m:
        out["collected"] = int(m.group(1))
        out["ignored"] = int(m.group(2))
        out["sold_out"] = int(m.group(3))
        if m.group(4) is not None:
            out["pdp_failures"] = int(m.group(4))
    progress = list(_PROGRESS_LINE.finditer(text))
    if progress:
        out["updated"] = int(progress[-1].group(2))
    else:
        inc = list(_INCREMENTAL_LINE.finditer(text))
        if inc:
            out["updated"] = int(inc[-1].group(2))
        else:
            patches = [int(n) for n in _PATCH_LINE.findall(text)]
            if patches:
                out["updated"] = sum(patches)
    m2 = re.search(r"Por categoria:\s*(.+)", text)
    if m2:
        cats = {}
        for part in m2.group(1).split(","):
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            try:
                cats[k.strip()] = int(v.strip())
            except ValueError:
                continue
        out["by_category"] = cats
    return out


def _load_history() -> list[dict]:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if not HISTORY_FILE.is_file():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _save_history(rows: list[dict]) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    trimmed = rows[-HISTORY_MAX:]
    HISTORY_FILE.write_text(
        json.dumps(trimmed, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _append_history(entry: dict) -> None:
    with _lock:
        rows = _load_history()
        # Atualiza se já existe o mesmo run_id (started → finished)
        rid = entry.get("run_id")
        if rid:
            for i, row in enumerate(rows):
                if row.get("run_id") == rid:
                    rows[i] = {**row, **entry}
                    _save_history(rows)
                    return
        rows.append(entry)
        _save_history(rows)


def _record_job_finished(job: dict) -> None:
    """Persiste execução concluída no histórico (não some ao reiniciar a API)."""
    log_path = Path(job["log_file"])
    summary = _parse_log_summary(log_path)
    started = job.get("started_at")
    finished = job.get("finished_at") or datetime.now()
    duration = None
    if started and finished:
        try:
            duration = max(0, int((finished - started).total_seconds()))
        except Exception:
            duration = None
    status = "running"
    if job.get("stopped_by_user"):
        status = "stopped"
    elif job.get("exit_code") == 0:
        status = "ok"
    elif job.get("exit_code") is not None:
        status = "error"

    # Arquiva cópia imutável do log desta execução
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_id = job.get("run_id") or f"{job['id']}_{int(started.timestamp()) if started else 0}"
    archived = RUNS_DIR / f"{run_id}.log"
    try:
        if log_path.is_file():
            if log_path.resolve() != archived.resolve():
                archived.write_bytes(log_path.read_bytes())
            mirror = job.get("log_mirror")
            if mirror:
                Path(mirror).write_bytes(log_path.read_bytes())
    except OSError:
        archived = log_path

    progress = _job_progress(job)
    _append_history(
        {
            "run_id": run_id,
            "job_id": job["id"],
            "store": job["store"],
            "mode": job["mode"],
            "categories": job.get("categories"),
            "resume": bool(job.get("resume")),
            "started_at": started.isoformat() if started else None,
            "finished_at": finished.isoformat() if finished else None,
            "duration_sec": duration,
            "exit_code": job.get("exit_code"),
            "status": status,
            "message": _job_message(job, running=False),
            "collected": summary.get("collected")
            if summary.get("collected") is not None
            else progress.get("collected"),
            "ignored": summary.get("ignored"),
            "sold_out": summary.get("sold_out"),
            "pdp_failures": summary.get("pdp_failures"),
            "by_category": summary.get("by_category") or {},
            "log_file": str(archived.name if archived.parent == RUNS_DIR else archived),
        }
    )


def _seed_history_from_legacy_logs() -> None:
    """Se ainda não há histórico, importa scraper-run-*.log já existentes."""
    if _load_history():
        return
    if not LOG_DIR.is_dir():
        return
    seeded = []
    for path in sorted(LOG_DIR.glob("scraper-run-*.log"), key=lambda p: p.stat().st_mtime):
        name = path.stem  # scraper-run-pichau
        job_id = name.replace("scraper-run-", "", 1)
        store = job_id.split("_")[0]
        if store not in VALID_STORES:
            continue
        summary = _parse_log_summary(path)
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        # Tenta achar início no log
        started = None
        try:
            head = path.read_text(encoding="utf-8", errors="replace")[:2000]
            m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", head)
            if m:
                started = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        except Exception:
            started = None
        run_id = f"legacy_{path.stem}_{int(path.stat().st_mtime)}"
        # Copia para runs/
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        archived = RUNS_DIR / f"{run_id}.log"
        try:
            if not archived.is_file():
                archived.write_bytes(path.read_bytes())
        except OSError:
            pass
        exit_guess = 0 if summary.get("collected") is not None else None
        seeded.append(
            {
                "run_id": run_id,
                "job_id": job_id,
                "store": store,
                "mode": None,
                "categories": None,
                "resume": False,
                "started_at": (started or mtime).isoformat(),
                "finished_at": mtime.isoformat(),
                "duration_sec": (
                    int((mtime - started).total_seconds())
                    if started and mtime >= started
                    else None
                ),
                "exit_code": exit_guess,
                "status": "ok" if exit_guess == 0 else "unknown",
                "message": "Importado do log local.",
                "collected": summary.get("collected"),
                "ignored": summary.get("ignored"),
                "sold_out": summary.get("sold_out"),
                "pdp_failures": summary.get("pdp_failures"),
                "by_category": summary.get("by_category") or {},
                "log_file": f"{run_id}.log",
            }
        )
    if seeded:
        _save_history(seeded)


def _runs_list() -> dict:
    """Histórico de execuções + totais para a página de Logs."""
    _seed_history_from_legacy_logs()
    # Fecha jobs terminados e grava no histórico se ainda não gravou
    with _lock:
        for job in _jobs:
            running = _refresh_job(job)
            if (
                not running
                and job.get("exit_code") is not None
                and not job.get("history_saved")
            ):
                try:
                    _record_job_finished(job)
                    job["history_saved"] = True
                except Exception as e:
                    print(f"[runs] falha ao gravar histórico: {e}", flush=True)

    rows = list(reversed(_load_history()))  # mais recente primeiro
    by_store: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in rows:
        store = str(row.get("store") or "?")
        status = str(row.get("status") or "?")
        by_store[store] = by_store.get(store, 0) + 1
        by_status[status] = by_status.get(status, 0) + 1

    return {
        "ok": True,
        "total": len(rows),
        "by_store": by_store,
        "by_status": by_status,
        "runs": rows,
    }


def _run_log(run_id: str) -> tuple[int, dict]:
    rid = (run_id or "").strip()
    if not rid or "/" in rid or "\\" in rid or ".." in rid:
        return 400, {"ok": False, "message": "run_id inválido."}

    rows = _load_history()
    meta = next((r for r in rows if r.get("run_id") == rid), None)
    path = RUNS_DIR / f"{rid}.log"
    if not path.is_file() and meta and meta.get("log_file"):
        candidate = Path(str(meta["log_file"]))
        if not candidate.is_absolute():
            candidate = RUNS_DIR / candidate.name
        if candidate.is_file():
            path = candidate
        elif (LOG_DIR / candidate.name).is_file():
            path = LOG_DIR / candidate.name

    if not path.is_file():
        return 404, {"ok": False, "message": "Log desta execução não encontrado."}

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return 500, {"ok": False, "message": str(e)}

    # Limita resposta gigante
    max_chars = 400_000
    truncated = len(text) > max_chars
    if truncated:
        text = text[-max_chars:]

    return 200, {
        "ok": True,
        "run_id": rid,
        "meta": meta,
        "truncated": truncated,
        "log": text,
    }


def _refresh_job(job: dict) -> bool:
    """Atualiza exit_code quando o processo termina. Retorna True se ainda roda."""
    proc = job["proc"]
    running = proc.poll() is None
    if not running and job["exit_code"] is None:
        job["exit_code"] = proc.returncode
        job["finished_at"] = datetime.now()
        handle = job.pop("log_handle", None)
        if handle:
            try:
                handle.close()
            except OSError:
                pass
        if not job.get("history_saved"):
            try:
                _record_job_finished(job)
                job["history_saved"] = True
            except Exception as e:
                print(f"[runs] falha ao gravar histórico: {e}", flush=True)
    return running


def _awaiting_human_check(log_file) -> bool:
    """Scraper parado na verificação da loja (última linha do log é o aviso de espera)."""
    tail = _logs_tail(log_file, 3) if log_file else []
    return any("Aguardando liberação" in ln or "VERIFICACAO HUMANA" in ln for ln in tail[-2:])


def _job_message(job: dict, running: bool) -> str:
    if running:
        if _awaiting_human_check(job.get("log_file")):
            return "⚠ Verificação da loja: clique em “Confirme que é humano” na janela do navegador."
        return "Rodando."
    if job.get("stopped_by_user"):
        return "Interrompido pelo usuário."
    code = job.get("exit_code")
    if code == 0:
        return "Concluído com sucesso."
    return f"Terminou com código {code}."


def _local_json_counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for store in VALID_STORES:
        path = DATA_DIR / f"produtos_{store}.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                counts[store] = len(data)
        except (OSError, json.JSONDecodeError):
            continue
    return counts


def _detect_blocks(jobs: list[dict]) -> list[dict]:
    """Sinais de anti-bot / bloqueio nos logs recentes."""
    markers = (
        "blocked",
        "bloqueado",
        "cloudflare",
        "indisponível",
        "indisponivel",
        "access denied",
        "captcha",
        "http 403",
        "http 429",
        "timeout",
    )
    out = []
    for job in jobs:
        hits = []
        for line in job.get("logs_tail") or []:
            low = line.lower()
            if any(m in low for m in markers):
                hits.append(line.strip()[:160])
        if hits:
            out.append(
                {
                    "store": job["store"],
                    "running": job.get("running"),
                    "samples": hits[-3:],
                }
            )
    return out


def _health(jobs_out: list[dict]) -> dict:
    local = _local_json_counts()
    supabase: dict[str, int] = {}
    supabase_error = None
    try:
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))
        from scraper.utils.supabase_client import count_products_by_store, is_configured

        if is_configured():
            supabase = count_products_by_store(timeout=3.0)
        else:
            supabase_error = "Supabase não configurado no server.py"
    except Exception as e:
        supabase_error = str(e)[:200]

    lag = []
    if not supabase_error:
        for store, local_n in local.items():
            remote_n = int(supabase.get(store) or 0)
            diff = local_n - remote_n
            if diff >= 50:
                lag.append(
                    {
                        "store": store,
                        "local_json": local_n,
                        "supabase": remote_n,
                        "diff": diff,
                        "hint": "JSON local à frente do Supabase (upsert falhou ou inclui esgotados).",
                    }
                )

    return {
        "local_json": local,
        "supabase": supabase,
        "supabase_error": supabase_error,
        "lag": lag,
        "blocks": _detect_blocks(jobs_out),
    }


def _status() -> dict:
    with _lock:
        jobs_snapshot = list(_jobs)

    jobs_out = []
    any_running = False
    percents = []

    for job in jobs_snapshot:
        running = _refresh_job(job)
        any_running = any_running or running
        progress = _job_progress(job)
        percent = progress["percent"]
        if not running and job.get("exit_code") == 0:
            percent = 100.0
        percents.append(percent)
        live = _live_log_stats(job["log_file"])

        jobs_out.append(
            {
                "id": job["id"],
                "store": job["store"],
                "mode": job["mode"],
                "categories": job["categories"],
                "running": running,
                "percent": percent,
                "category": progress["category"],
                "page": progress["page"],
                "scroll_pass": progress["scroll_pass"],
                "collected": progress["collected"],
                "complete": _complete_count(job["log_file"]),
                "updated": live.get("updated"),
                "ignored": live["ignored"],
                "errors": live["errors"],
                "category_index": progress.get("category_index") or 0,
                "category_total": progress.get("category_total") or 0,
                "started_at": job["started_at"].isoformat(),
                "finished_at": (
                    job["finished_at"].isoformat() if job.get("finished_at") else None
                ),
                "exit_code": job.get("exit_code"),
                "message": _job_message(job, running),
                "logs_tail": _logs_tail(job["log_file"]),
            }
        )

    overall = round(sum(percents) / len(percents), 1) if percents else 0.0
    first = jobs_out[0] if jobs_out else None

    if not jobs_out:
        message = "Nenhuma execução iniciada nesta sessão."
    elif any_running:
        rodando = [j["store"] for j in jobs_out if j["running"]]
        message = f"Rodando: {', '.join(rodando)}."
    else:
        falhas = [j["store"] for j in jobs_out if j.get("exit_code") not in (0, None)]
        message = (
            f"Última execução terminou com erro em: {', '.join(falhas)}."
            if falhas
            else "Última execução concluída com sucesso."
        )

    return {
        "server_version": 5,
        "running": any_running,
        "percent": overall,
        "jobs": jobs_out,
        "message": message,
        # Campos legados (primeiro job) para compatibilidade
        "store": first["store"] if first else None,
        "mode": first["mode"] if first else None,
        "category": first["category"] if first else None,
        "page": first["page"] if first else None,
        "scroll_pass": first["scroll_pass"] if first else None,
        "collected": first["collected"] if first else None,
        "started_at": first["started_at"] if first else None,
        "finished_at": first["finished_at"] if first else None,
        "exit_code": first["exit_code"] if first else None,
        "logs_tail": first["logs_tail"] if first else [],
        "inventory": _all_inventories(),
        "checkpoints": _list_checkpoints(),
        "health": _health(jobs_out),
    }


# ----------------------------------------------------------------------------
# Start / stop
# ----------------------------------------------------------------------------


_SINGLETON_LOCK_NAMES = (
    "SingletonLock",
    "SingletonCookie",
    "SingletonSocket",
)


def _clear_profile_singleton_locks() -> int:
    """Remove locks do Chromium que sobram quando o processo é morto à força."""
    if not PROFILES_DIR.is_dir():
        return 0
    removed = 0
    for name in _SINGLETON_LOCK_NAMES:
        for path in PROFILES_DIR.glob(f"**/{name}"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def _kill_orphan_profile_browsers() -> int:
    """Mata Chromium órfão ainda preso em scraper/profiles (ex.: API reiniciada)."""
    if not PROFILES_DIR.is_dir():
        return 0

    marker = str(PROFILES_DIR.resolve()).lower()
    killed = 0

    if sys.platform == "win32":
        try:
            raw = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    (
                        "Get-CimInstance Win32_Process "
                        "-Filter \"Name='chrome.exe' OR Name='chromium.exe'\" | "
                        "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
                    ),
                ],
                text=True,
                timeout=45,
                stderr=subprocess.DEVNULL,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            raw = ""

        procs: list[dict] = []
        if raw:
            try:
                parsed = json.loads(raw)
                procs = parsed if isinstance(parsed, list) else [parsed]
            except json.JSONDecodeError:
                procs = []

        for proc in procs:
            cmd = str(proc.get("CommandLine") or "").lower()
            if marker not in cmd:
                continue
            pid = proc.get("ProcessId")
            if not pid:
                continue
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                timeout=15,
            )
            killed += 1
    else:
        try:
            raw = subprocess.check_output(
                ["pgrep", "-af", "chrome|chromium"],
                text=True,
                timeout=15,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            raw = ""
        for line in raw.splitlines():
            if marker not in line.lower():
                continue
            parts = line.split(None, 1)
            if not parts or not parts[0].isdigit():
                continue
            subprocess.run(
                ["kill", "-9", parts[0]],
                capture_output=True,
                timeout=10,
            )
            killed += 1

    _clear_profile_singleton_locks()
    return killed


def _shutdown_tracked_jobs() -> None:
    """Ao sair da API: mata scrapers filhos + Chromiums de perfil."""
    with _lock:
        jobs = list(_jobs)
    for job in jobs:
        try:
            if job["proc"].poll() is None:
                _kill(job["proc"])
        except Exception:
            pass
        handle = job.get("log_handle")
        if handle:
            try:
                handle.close()
            except Exception:
                pass
    try:
        _kill_orphan_profile_browsers()
    except Exception:
        pass


atexit.register(_shutdown_tracked_jobs)


def _split_categories(store: str, workers: int) -> list[list[str] | None]:
    """Distribui as categorias da loja entre os workers (round-robin)."""
    if workers <= 1:
        return [None]
    cats = list(CATEGORIES.get(store, {}))
    buckets: list[list[str]] = [[] for _ in range(workers)]
    for i, cat in enumerate(cats):
        buckets[i % workers].append(cat)
    return [b for b in buckets if b]


def _spawn(
    store: str,
    mode: str,
    fresh: bool,
    categories,
    suffix: str,
    *,
    resume: bool = False,
    only_complete: bool = False,
) -> dict:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    job_id = f"{store}_{suffix}" if suffix else store
    started_at = datetime.now()
    run_id = f"{started_at.strftime('%Y%m%d_%H%M%S')}_{job_id}"
    log_file = RUNS_DIR / f"{run_id}.log"
    # Espelho legível na pasta logs/ (última execução da loja)
    mirror = LOG_DIR / f"scraper-run-{job_id}.log"
    log_handle = open(log_file, "w", encoding="utf-8", errors="replace")

    cmd = [
        sys.executable,
        "-m",
        "scraper",
        "--store",
        store,
        "--mode",
        mode,
        "--limit",
        "0",
    ]
    if fresh:
        cmd.append("--fresh")
    elif resume:
        cmd.append("--resume")
    if categories:
        cmd.extend(["--category", ",".join(categories)])
    if only_complete:
        cmd.append("--only-complete")

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if suffix:
        env["SCRAPER_PROFILE_SUFFIX"] = suffix
    else:
        env.pop("SCRAPER_PROFILE_SUFFIX", None)
    # Sandbox do Cursor injeta um cache temporário que some entre sessões;
    # sem a var o Playwright usa %LOCALAPPDATA%\ms-playwright (persistente).
    if "cursor-sandbox-cache" in env.get("PLAYWRIGHT_BROWSERS_PATH", ""):
        env.pop("PLAYWRIGHT_BROWSERS_PATH", None)

    # stdin=DEVNULL: prompts interativos não travam; --resume/--fresh cobrem o checkpoint.
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        env=env,
    )

    job = {
        "id": job_id,
        "run_id": run_id,
        "store": store,
        "mode": mode,
        "suffix": suffix,
        "categories": categories,
        "resume": bool(resume) and not fresh,
        "proc": proc,
        "started_at": started_at,
        "finished_at": None,
        "exit_code": None,
        "stopped_by_user": False,
        "log_file": log_file,
        "log_mirror": mirror,
        "log_handle": log_handle,
        "history_saved": False,
    }
    _append_history(
        {
            "run_id": run_id,
            "job_id": job_id,
            "store": store,
            "mode": mode,
            "categories": categories,
            "resume": bool(resume) and not fresh,
            "started_at": started_at.isoformat(),
            "finished_at": None,
            "duration_sec": None,
            "exit_code": None,
            "status": "running",
            "message": "Rodando.",
            "collected": None,
            "ignored": None,
            "sold_out": None,
            "pdp_failures": None,
            "by_category": {},
            "log_file": f"{run_id}.log",
        }
    )
    return job


def _start(payload: dict) -> tuple[int, dict]:
    stores = payload.get("stores")
    if not stores:
        single = str(payload.get("store", "")).lower()
        if single == "all":
            stores = list(VALID_STORES)
        elif single in ("locais", "local"):
            stores = ["pichau", "terabyte"]
        elif single:
            stores = [single]
    stores = [str(s).lower() for s in (stores or [])]

    invalid = [s for s in stores if s not in VALID_STORES]
    if not stores or invalid:
        return 400, {"ok": False, "message": f"Loja(s) inválida(s): {invalid or stores}"}

    mode = str(payload.get("mode", "incremental")).lower()
    if mode not in VALID_MODES:
        return 400, {"ok": False, "message": f"Modo inválido: {mode}"}

    fresh = bool(payload.get("fresh", False))
    resume = bool(payload.get("resume", False))
    only_complete = bool(payload.get("onlyComplete", False))
    if fresh and resume:
        return 400, {"ok": False, "message": "Use fresh ou resume, não os dois."}

    workers = int(payload.get("workersPerStore", 1) or 1)
    workers = max(1, min(workers, 2))

    # Retomada de um job específico (ex.: pichau_w1 com o mesmo split de categorias)
    explicit_categories = payload.get("categories")
    explicit_suffix = str(payload.get("suffix") or "")

    with _lock:
        if any(job["proc"].poll() is None for job in _jobs):
            return 409, {"ok": False, "message": "Já existe execução em andamento."}

    # Fora do lock: PowerShell/Get-CimInstance pode levar dezenas de segundos.
    orphans = _kill_orphan_profile_browsers()

    with _lock:
        if any(job["proc"].poll() is None for job in _jobs):
            return 409, {"ok": False, "message": "Já existe execução em andamento."}

        new_jobs = []
        try:
            if (
                resume
                and len(stores) == 1
                and explicit_categories is not None
            ):
                new_jobs.append(
                    _spawn(
                        stores[0],
                        mode,
                        fresh,
                        explicit_categories or None,
                        explicit_suffix,
                        resume=True,
                        only_complete=only_complete,
                    )
                )
            else:
                for store in stores:
                    store_workers = (
                        1 if store in SINGLE_WORKER_STORES else workers
                    )
                    for i, cats in enumerate(
                        _split_categories(store, store_workers)
                    ):
                        suffix = f"w{i + 1}" if store_workers > 1 else ""
                        new_jobs.append(
                            _spawn(
                                store,
                                mode,
                                fresh,
                                cats,
                                suffix,
                                resume=resume,
                                only_complete=only_complete,
                            )
                        )
        except OSError as e:
            for job in new_jobs:
                job["proc"].kill()
            return 500, {"ok": False, "message": f"Falha ao iniciar: {e}"}

        _jobs.clear()
        _jobs.extend(new_jobs)

    verb = "Retomado" if resume else "Iniciado"
    extra = f" (limpou {orphans} Chromium órfão(s))" if orphans else ""
    return 200, {
        "ok": True,
        "message": (
            f"{verb}: {len(new_jobs)} processo(s) — "
            f"{', '.join(stores)} ({mode}){extra}."
        ),
    }


def _kill(proc: subprocess.Popen) -> None:
    # Mata a árvore inteira (o scraper abre Chromium como filho)
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def _stop(payload: dict) -> tuple[int, dict]:
    job_id = payload.get("jobId")
    with _lock:
        targets = [
            job
            for job in _jobs
            if job["proc"].poll() is None and (not job_id or job["id"] == job_id)
        ]
        for job in targets:
            job["stopped_by_user"] = True

    if not targets:
        return 409, {"ok": False, "message": "Nenhum scraper rodando."}

    for job in targets:
        _kill(job["proc"])

    orphans = _kill_orphan_profile_browsers()
    extra = f" + {orphans} Chromium órfão(s)" if orphans else ""
    return 200, {
        "ok": True,
        "message": f"{len(targets)} processo(s) interrompido(s){extra}.",
    }


# ----------------------------------------------------------------------------
# Wipe Supabase (service_role só no servidor)
# ----------------------------------------------------------------------------


def _wipe_supabase(payload: dict) -> tuple[int, dict]:
    """Apaga domínio de produtos no schema Opto (ou flat legado)."""
    if str(payload.get("confirm") or "") != "APAGAR":
        return 400, {"ok": False, "message": "Confirmação inválida. Envie confirm=APAGAR."}

    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore

    env_path = REPO_ROOT / "supabase" / ".env"
    if load_dotenv and env_path.is_file():
        load_dotenv(env_path, override=True)

    url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    schema = (os.environ.get("SUPABASE_SCHEMA") or "opto").strip().lower()
    if not url or not key:
        return 500, {
            "ok": False,
            "message": "Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY em supabase/.env (se já estão lá, falta o python-dotenv: rode instalar.bat).",
        }

    import urllib.error
    import urllib.request

    def _delete(table: str, id_col: str) -> None:
        req = urllib.request.Request(
            f"{url}/rest/v1/{table}?{id_col}=not.is.null",
            data=b"{}",
            method="DELETE",
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            if resp.getcode() not in (200, 204):
                raise RuntimeError(f"{table} HTTP {resp.getcode()}")

    try:
        if schema in {"flat", "legacy", "scraper"}:
            _delete("produtos", "id")
        else:
            # Opto: ordem respeitando FKs de produto
            for table, pk in (
                ("itens_recomendacao", "id_produto"),
                ("usuario_favoritos", "id_favorito"),
                ("precos", "id_preco"),
                ("specs_tecnicas", "id_spec"),
                ("scraper_latest", "id_latest"),
                ("produtos", "id_produto"),
            ):
                try:
                    _delete(table, pk)
                except Exception as e:
                    # tabelas opcionais / vazias
                    if "404" not in str(e):
                        raise
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:300]
        return 502, {"ok": False, "message": f"Falha ao apagar ({e.code}): {body}"}
    except Exception as e:
        return 502, {"ok": False, "message": f"Falha ao apagar no Supabase: {e}"}

    return 200, {"ok": True, "message": "Produtos/preços apagados no Supabase."}


def _supabase_auth() -> tuple[str, str]:
    """URL e service_role lidas de supabase/.env. Valores vazios se faltar config."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore

    env_path = REPO_ROOT / "supabase" / ".env"
    if load_dotenv and env_path.is_file():
        load_dotenv(env_path, override=True)

    url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    return url, key


def _db_status() -> dict:
    """Ping leve em scraper_latest. Não baixa o catálogo."""
    url, key = _supabase_auth()
    if not url or not key:
        return {
            "ok": False,
            "connected": False,
            "total": None,
            "message": "Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY em supabase/.env (se já estão lá, falta o python-dotenv: rode instalar.bat).",
        }

    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        f"{url}/rest/v1/scraper_latest?select=id_latest&limit=1",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Prefer": "count=exact",
            "Range": "0-0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            cr = resp.headers.get("Content-Range") or ""
            total = None
            if "/" in cr and cr.split("/")[-1].isdigit():
                total = int(cr.split("/")[-1])
            label = (
                f"Conectado · {total:,} produtos".replace(",", ".")
                if total is not None
                else "Conectado ao Supabase."
            )
            return {
                "ok": True,
                "connected": True,
                "total": total,
                "message": label,
            }
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:180]
        return {
            "ok": False,
            "connected": False,
            "total": None,
            "message": f"Supabase HTTP {e.code}: {body}",
        }
    except Exception as e:
        return {
            "ok": False,
            "connected": False,
            "total": None,
            "message": f"Sem conexão com o Supabase: {e}",
        }


def _list_produtos() -> tuple[int, dict]:
    """Lista anúncios via service_role (RLS do Opto bloqueia anon no browser)."""
    url, key = _supabase_auth()
    if not url or not key:
        return 500, {
            "ok": False,
            "message": "Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY em supabase/.env (se já estão lá, falta o python-dotenv: rode instalar.bat).",
            "rows": [],
        }

    import urllib.error
    import urllib.parse
    import urllib.request

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
    }
    rows_out: list[dict] = []
    page = 1000
    offset = 0
    total: int | None = None

    try:
        while True:
            qs = (
                "select=payload,nome_loja,url_produto,nome,categoria,preco,last_seen_at"
                f"&order=last_seen_at.desc.nullslast&limit={page}&offset={offset}"
            )
            req = urllib.request.Request(
                f"{url}/rest/v1/scraper_latest?{qs}",
                headers={
                    **headers,
                    **(
                        {"Prefer": "count=exact", "Range": f"{offset}-{offset + page - 1}"}
                        if offset == 0
                        else {"Range": f"{offset}-{offset + page - 1}"}
                    ),
                },
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                if offset == 0:
                    cr = resp.headers.get("Content-Range") or ""
                    if "/" in cr and cr.split("/")[-1].isdigit():
                        total = int(cr.split("/")[-1])
                batch = json.loads(raw) if raw else []

            if not isinstance(batch, list) or not batch:
                break

            for row in batch:
                payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
                label = str(row.get("nome_loja") or "").strip().lower()
                loja = payload.get("loja") or (
                    "kabum"
                    if label == "kabum"
                    else "pichau"
                    if label == "pichau"
                    else "terabyte"
                    if label == "terabyte"
                    else label
                )
                item = {
                    **payload,
                    "loja": loja,
                    "link": payload.get("link") or row.get("url_produto"),
                    "nome_limpo": payload.get("nome_limpo") or row.get("nome"),
                    "nome_original": payload.get("nome_original") or row.get("nome"),
                    "categoria_display": payload.get("categoria_display")
                    or row.get("categoria"),
                    "preco": payload.get("preco")
                    if payload.get("preco") is not None
                    else row.get("preco"),
                    "coletado_em": payload.get("coletado_em") or row.get("last_seen_at"),
                    "imagem_url": payload.get("imagem_url"),
                    "disponivel": payload.get("disponivel", True),
                }
                rows_out.append(item)

            if len(batch) < page:
                break
            offset += page
            if total is not None and offset >= total:
                break
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:300]
        return 502, {
            "ok": False,
            "message": f"Falha ao ler scraper_latest (HTTP {e.code}): {body}",
            "rows": [],
        }
    except Exception as e:
        return 502, {"ok": False, "message": f"Falha ao listar produtos: {e}", "rows": []}

    return 200, {
        "ok": True,
        "rows": rows_out,
        "total": total if total is not None else len(rows_out),
        "message": f"{len(rows_out)} produto(s).",
    }


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # silencia log por request
        pass

    def _send_json(self, code: int, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _read_payload(self) -> dict | None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return None

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/scraper/status":
            self._send_json(200, _status())
            return
        if path == "/api/scraper/runs":
            self._send_json(200, _runs_list())
            return
        if path.startswith("/api/scraper/runs/") and path.endswith("/log"):
            run_id = path[len("/api/scraper/runs/") : -len("/log")]
            code, body = _run_log(run_id)
            self._send_json(code, body)
            return
        if path == "/api/scraper/analyst":
            self._send_json(200, {"ok": True, "reports": _all_analyst_reports()})
            return
        if path == "/api/scraper/quarantine":
            self._send_json(200, {"ok": True, "quarantine": _all_quarantine()})
            return
        if path == "/api/inventory":
            self._send_json(200, {"inventory": _all_inventories()})
            return
        if path == "/api/db/status":
            self._send_json(200, _db_status())
            return
        if path == "/api/produtos":
            code, body = _list_produtos()
            self._send_json(code, body)
            return
        self._serve_static()

    def do_POST(self):
        path = self.path.split("?")[0]
        routes = {
            "/api/scraper/start": _start,
            "/api/scraper/stop": _stop,
            "/api/supabase/wipe": _wipe_supabase,
        }
        handler = routes.get(path)
        if handler is None:
            self._send_json(404, {"ok": False, "message": "Rota não encontrada."})
            return

        payload = self._read_payload()
        if payload is None:
            self._send_json(400, {"ok": False, "message": "JSON inválido."})
            return

        code, body = handler(payload)
        self._send_json(code, body)

    def _serve_static(self):
        if not DIST.is_dir():
            self._send_json(
                404,
                {
                    "ok": False,
                    "message": "Build não encontrado. Em dev use http://localhost:5173 (npm run dev).",
                },
            )
            return

        rel = self.path.split("?")[0].lstrip("/") or "index.html"
        target = (DIST / rel).resolve()
        if rel == "config.js" and (HERE / "public" / "config.js").is_file():
            target = HERE / "public" / "config.js"  # editar config sem rebuild
        elif not str(target).startswith(str(DIST.resolve())) or not target.is_file():
            target = DIST / "index.html"  # SPA fallback

        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class _Server(ThreadingHTTPServer):
    # No Windows, allow_reuse_address deixa dois servers na mesma porta
    # silenciosamente; melhor falhar alto se a 8088 já estiver em uso.
    allow_reuse_address = False


def main():
    # Sobras de uma API anterior (reinício / kill) não devem travar o próximo start.
    try:
        n = _kill_orphan_profile_browsers()
        if n:
            print(f"Limpou {n} Chromium órfão(s) de scraper/profiles.")
    except Exception as e:
        print(f"Aviso: falha ao limpar Chromiums órfãos: {e}")

    server = _Server(("127.0.0.1", PORT), Handler)
    print(f"OPTO API/dashboard em http://localhost:{PORT}")
    print("POST /api/scraper/start | POST /api/scraper/stop | GET /api/scraper/status")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _shutdown_tracked_jobs()


if __name__ == "__main__":
    main()
