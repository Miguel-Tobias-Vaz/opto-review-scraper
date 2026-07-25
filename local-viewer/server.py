"""
API local do dashboard OPTO — inicia/para o scraper e informa progresso.

Rotas:
  POST /api/scraper/start   {"stores": ["pichau","terabyte"], "mode": "incremental",
                             "fresh": false, "workersPerStore": 1}
  POST /api/scraper/stop    {"jobId": "pichau"}  (sem corpo = para tudo)
  GET  /api/scraper/status
  GET  /api/inventory

Também serve o build do front (local-viewer/dist) se existir.
Uso: python server.py   (porta 8088, só localhost)
"""

import importlib.util
import json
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

PORT = 8088
VALID_STORES = ("pichau", "terabyte", "kabum")
VALID_MODES = ("incremental", "complete", "simple", "inventory", "scanner")
SCAN_MODES = ("inventory", "scanner")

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
    if ck and started:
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

    # Peso de cada categoria: itens do inventário (ou 1 se ainda não inventariado)
    weights = [max(int((inv_cats.get(c) or {}).get("itens") or 0), 0) for c in planned]
    if not any(weights):
        weights = [1] * len(planned)

    current = inv_cats.get(category) or {}
    if scroll is not None:
        total_passes = current.get("scroll_passes") or MAX_SCROLL_ESTIMATE
        frac = min(float(scroll) / max(total_passes, 1), 1.0)
    elif page is not None:
        total_pages = current.get("paginas") or MAX_PAGES_ESTIMATE
        frac = min(float(page) / max(total_pages, 1), 1.0)
    else:
        frac = 0.0

    done = sum(weights[:idx]) + frac * weights[idx]
    total = sum(weights) or 1
    info["percent"] = round(min(done / total, 1.0) * 100, 1)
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
        "server_version": 3,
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
    }


# ----------------------------------------------------------------------------
# Start / stop
# ----------------------------------------------------------------------------


def _split_categories(store: str, workers: int) -> list[list[str] | None]:
    """Distribui as categorias da loja entre os workers (round-robin)."""
    if workers <= 1:
        return [None]
    cats = list(CATEGORIES.get(store, {}))
    buckets: list[list[str]] = [[] for _ in range(workers)]
    for i, cat in enumerate(cats):
        buckets[i % workers].append(cat)
    return [b for b in buckets if b]


def _spawn(store: str, mode: str, fresh: bool, categories, suffix: str) -> dict:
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

    # stdin=PIPE (não DEVNULL): no Windows o NUL passa por tty em
    # sys.stdin.isatty() e o scraper abriria prompt interativo.
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        stdin=subprocess.PIPE,
        env=env,
    )
    if proc.stdin:
        try:
            proc.stdin.write(b"1\n")  # responde o prompt de checkpoint, se houver
            proc.stdin.flush()
        except OSError:
            pass
        proc.stdin.close()

    return {
        "id": job_id,
        "store": store,
        "mode": mode,
        "suffix": suffix,
        "categories": categories,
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
    workers = int(payload.get("workersPerStore", 1) or 1)
    workers = max(1, min(workers, 2))

    with _lock:
        if any(job["proc"].poll() is None for job in _jobs):
            return 409, {"ok": False, "message": "Já existe execução em andamento."}

        new_jobs = []
        try:
            for store in stores:
                for i, cats in enumerate(_split_categories(store, workers)):
                    suffix = f"w{i + 1}" if workers > 1 else ""
                    new_jobs.append(_spawn(store, mode, fresh, cats, suffix))
        except OSError as e:
            for job in new_jobs:
                job["proc"].kill()
            return 500, {"ok": False, "message": f"Falha ao iniciar: {e}"}

        _jobs.clear()
        _jobs.extend(new_jobs)

    return 200, {
        "ok": True,
        "message": f"Iniciado: {len(new_jobs)} processo(s) — {', '.join(stores)} ({mode}).",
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

    return 200, {"ok": True, "message": f"{len(targets)} processo(s) interrompido(s)."}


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
    server = _Server(("127.0.0.1", PORT), Handler)
    print(f"OPTO API/dashboard em http://localhost:{PORT}")
    print("POST /api/scraper/start | POST /api/scraper/stop | GET /api/scraper/status")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
