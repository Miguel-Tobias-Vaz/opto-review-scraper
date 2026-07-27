"""Testes do fluxo Parar / Retomar (checkpoint + flag --resume)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from scraper.main import _parse_args, _resolve_resume


ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT / "local-viewer" / "server.py"


def _load_server():
    spec = importlib.util.spec_from_file_location("opto_local_server", SERVER_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["opto_local_server"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_resolve_resume_flag_true():
    assert _resolve_resume({"store_name": "pichau"}, fresh=False, resume=True) is True


def test_resolve_resume_fresh_wins():
    assert _resolve_resume({"store_name": "pichau"}, fresh=True, resume=True) is False


def test_resolve_resume_without_checkpoint():
    assert _resolve_resume(None, fresh=False, resume=True) is False


def test_resolve_resume_non_tty_without_flag_skips():
    with patch("scraper.main.sys.stdin") as stdin:
        stdin.isatty.return_value = False
        assert _resolve_resume({"store_name": "pichau"}, fresh=False, resume=False) is False


def test_cli_has_resume_flag():
    with patch("sys.argv", ["scraper", "--store", "pichau", "--mode", "simple", "--resume"]):
        args = _parse_args()
    assert args.resume is True
    assert args.fresh is False


def test_list_checkpoints_reads_disk(tmp_path, monkeypatch):
    server = _load_server()
    ck_dir = tmp_path / "checkpoints"
    ck_dir.mkdir()
    monkeypatch.setattr(server, "CHECKPOINT_DIR", ck_dir)

    payload = {
        "updated_at": "2026-07-25T20:00:00",
        "store_name": "pichau",
        "category_name": "mouse",
        "mode": "incremental",
        "page_no": 7,
        "scroll_pass": None,
        "collected_count": 120,
    }
    (ck_dir / "checkpoint_pichau.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (ck_dir / "checkpoint_pichau_w1.json").write_text(
        json.dumps({**payload, "page_no": 3}), encoding="utf-8"
    )
    (ck_dir / "checkpoint_lixo.json").write_text(
        json.dumps({"store_name": "outra"}), encoding="utf-8"
    )

    items = server._list_checkpoints()
    assert len(items) == 2
    by_suffix = {i["suffix"]: i for i in items}
    assert by_suffix[""]["category"] == "mouse"
    assert by_suffix[""]["page"] == 7
    assert by_suffix["w1"]["page"] == 3


def test_spawn_adds_resume_flag(tmp_path, monkeypatch):
    server = _load_server()
    monkeypatch.setattr(server, "LOG_DIR", tmp_path / "logs")

    class FakeProc:
        def __init__(self, *a, **k):
            self.pid = 1
            self.args = a
            self.kwargs = k

        def poll(self):
            return 0

        def kill(self):
            pass

    with patch.object(server.subprocess, "Popen", side_effect=FakeProc) as popen:
        job = server._spawn(
            "pichau", "incremental", False, None, "", resume=True
        )

    assert job["resume"] is True
    cmd = popen.call_args.args[0]
    assert "--resume" in cmd
    assert "--fresh" not in cmd


def test_spawn_fresh_not_resume(tmp_path, monkeypatch):
    server = _load_server()
    monkeypatch.setattr(server, "LOG_DIR", tmp_path / "logs")

    class FakeProc:
        def __init__(self, *a, **k):
            self.pid = 1

        def poll(self):
            return 0

        def kill(self):
            pass

    with patch.object(server.subprocess, "Popen", side_effect=FakeProc) as popen:
        job = server._spawn("pichau", "incremental", True, None, "", resume=True)

    cmd = popen.call_args.args[0]
    assert "--fresh" in cmd
    assert "--resume" not in cmd
    assert job["resume"] is False


def test_start_rejects_fresh_and_resume_together():
    server = _load_server()
    code, body = server._start(
        {
            "stores": ["pichau"],
            "mode": "incremental",
            "fresh": True,
            "resume": True,
        }
    )
    assert code == 400
    assert "fresh" in body["message"].lower() or "resume" in body["message"].lower()
