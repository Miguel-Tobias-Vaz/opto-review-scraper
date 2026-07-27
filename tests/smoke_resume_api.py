"""
Smoke test da API Parar/Retomar em porta isolada (não mexe no :8088).

Uso: python tests/smoke_resume_api.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 18088
BASE = f"http://127.0.0.1:{PORT}"


def req(method: str, path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    with urllib.request.urlopen(request, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_status(predicate, timeout=30.0) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = req("GET", "/api/scraper/status")
        if predicate(last):
            return last
        time.sleep(0.5)
    raise AssertionError(f"Timeout esperando status. Último={last}")


def main() -> int:
    env = os.environ.copy()
    env["SCRAPER_API_PORT"] = str(PORT)
    env["PYTHONUNBUFFERED"] = "1"
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "local-viewer" / "server.py")],
        cwd=str(ROOT / "local-viewer"),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_status(lambda s: "checkpoints" in s, timeout=20)

        status = req("GET", "/api/scraper/status")
        assert "checkpoints" in status, "API nova deveria expor checkpoints"
        print("OK status com checkpoints")

        # Inicia coleta curta (simple + uma categoria via API normal = todas categorias;
        # usamos start e paramos rápido só para validar stop/resume na API).
        started = req(
            "POST",
            "/api/scraper/start",
            {
                "stores": ["pichau"],
                "mode": "simple",
                "fresh": False,
                "resume": False,
                "workersPerStore": 1,
            },
        )
        assert started.get("ok"), started
        print("OK start:", started.get("message"))

        running = wait_status(lambda s: s.get("running") is True, timeout=25)
        assert running["jobs"][0]["running"] is True
        print("OK job running")

        stopped = req("POST", "/api/scraper/stop", {})
        assert stopped.get("ok"), stopped
        print("OK stop:", stopped.get("message"))

        idle = wait_status(lambda s: s.get("running") is False, timeout=30)
        assert idle["running"] is False
        print("OK parado")

        # Pode ou não haver checkpoint (depende se já salvou página);
        # o importante é o resume ser aceito pela API.
        resumed = req(
            "POST",
            "/api/scraper/start",
            {
                "stores": ["pichau"],
                "mode": "simple",
                "fresh": False,
                "resume": True,
                "workersPerStore": 1,
            },
        )
        assert resumed.get("ok"), resumed
        assert "Retomado" in resumed.get("message", "") or "retom" in resumed.get(
            "message", ""
        ).lower()
        print("OK resume start:", resumed.get("message"))

        wait_status(lambda s: s.get("running") is True, timeout=25)
        req("POST", "/api/scraper/stop", {})
        wait_status(lambda s: s.get("running") is False, timeout=30)
        print("OK stop após resume")

        # fresh + resume juntos deve falhar
        try:
            req(
                "POST",
                "/api/scraper/start",
                {
                    "stores": ["pichau"],
                    "mode": "simple",
                    "fresh": True,
                    "resume": True,
                },
            )
            print("FALHA: fresh+resume deveria retornar 400")
            return 1
        except urllib.error.HTTPError as e:
            assert e.code == 400
            print("OK rejeita fresh+resume")

        print("\nSMOKE RESUME API: PASS")
        return 0
    except Exception as e:
        print(f"\nSMOKE RESUME API: FAIL — {e}")
        if server.stdout:
            try:
                out = server.stdout.read()
                if out:
                    print(out.decode("utf-8", errors="replace")[-2000:])
            except Exception:
                pass
        return 1
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    raise SystemExit(main())
