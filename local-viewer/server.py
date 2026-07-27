"""
API local do dashboard OPTO — inicia/para o scraper e informa progresso.

Rotas:
  POST /api/scraper/start   {"stores": ["pichau","terabyte"], "mode": "incremental",
                             "fresh": false, "resume": true, "workersPerStore": 1}
  POST /api/scraper/stop    {"jobId": "pichau"}  (sem corpo = para tudo)
  GET  /api/scraper/status  (inclui checkpoints para Retomar)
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
DATA_DIR = REPO_ROOT / "scraper" / "data"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
PROFILES_DIR = REPO_ROOT / "scraper" / "profiles"

PORT = int(os.environ.get("SCRAPER_API_PORT", "8088"))
VALID_STORES = ("pichau", "terabyte", "kabum")
VALID_MODES = ("incremental", "complete", "simple", "inventory", "scanner")
SCAN_MODES = ("inventory", "scanner")
# Pichau/Terabyte: 2 workers = mais bloqueio, não mais velocidade útil
SINGLE_WORKER_STORES = frozenset({"pichau", "terabyte"})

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

_lock = threading.Lock()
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
    return running


def _job_message(job: dict, running: bool) -> str:
    if running:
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
) -> dict:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    job_id = f"{store}_{suffix}" if suffix else store
    log_file = LOG_DIR / f"scraper-run-{job_id}.log"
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

    return {
        "id": job_id,
        "store": store,
        "mode": mode,
        "suffix": suffix,
        "categories": categories,
        "resume": bool(resume) and not fresh,
        "proc": proc,
        "started_at": datetime.now(),
        "finished_at": None,
        "exit_code": None,
        "stopped_by_user": False,
        "log_file": log_file,
        "log_handle": log_handle,
    }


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

        # API reiniciada / job morto à força deixa Chromium preso no perfil.
        orphans = _kill_orphan_profile_browsers()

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
                                store, mode, fresh, cats, suffix, resume=resume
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


def _wipe_supabase(payload: dict) -> tuple[int, dict]:
    """Apaga todos os produtos usando a service_role só no servidor (nunca no browser)."""
    if str(payload.get("confirm") or "") != "APAGAR":
        return 400, {"ok": False, "message": "Confirmação inválida. Envie confirm=APAGAR."}

    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore

    env_path = REPO_ROOT / "supabase" / ".env"
    if load_dotenv and env_path.is_file():
        load_dotenv(env_path)

    url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not url or not key:
        return 500, {
            "ok": False,
            "message": "Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY em supabase/.env.",
        }

    import urllib.request

    req = urllib.request.Request(
        f"{url}/rest/v1/produtos?id=not.is.null",
        data=b"{}",
        method="DELETE",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            code = resp.getcode()
    except Exception as e:
        return 502, {"ok": False, "message": f"Falha ao apagar no Supabase: {e}"}

    if code not in (200, 204):
        return 502, {"ok": False, "message": f"Supabase retornou HTTP {code}."}
    return 200, {"ok": True, "message": "Todos os produtos foram apagados."}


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
        if path == "/api/inventory":
            self._send_json(200, {"inventory": _all_inventories()})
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
        if not str(target).startswith(str(DIST.resolve())) or not target.is_file():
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
