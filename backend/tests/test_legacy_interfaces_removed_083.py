"""083：旧非受管入口与旧认证回退清退回归。"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow import auth, init_flow
from tableflow.app import app
from tableflow.db import connect_write, init_schema
from tableflow.errors import AuthError

ROOT = Path(__file__).resolve().parents[2]
INIT_SCRIPT = ROOT / "skills" / "tf-init" / "scripts" / "tf_init.py"


def test_old_init_routes_are_removed() -> None:
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/api/agent/projects/{project_id}/init/version" not in paths
    assert "/api/agent/projects/{project_id}/init/drills" not in paths
    assert "/api/agent/projects/{project_id}/init/drills/{drill_id}/claim" not in paths
    assert "/api/agent/projects/{project_id}/init/drills/{drill_id}/respond" not in paths
    assert "/api/agent/projects/{project_id}/init/drills/{drill_id}/ack" not in paths
    assert "/api/projects/{project_id}/init/drills" not in paths


def test_old_internal_init_writers_are_removed() -> None:
    for name in ("save_version_init", "send_drill", "claim_drill", "respond_drill",
                 "ack_drill", "list_drills"):
        assert not hasattr(init_flow, name), name


def test_old_tf_init_cli_actions_are_removed() -> None:
    for action in ("project", "version", "drill"):
        proc = subprocess.run(
            [sys.executable, str(INIT_SCRIPT), action],
            capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode != 0
        assert "invalid choice" in (proc.stderr + proc.stdout)


def test_legacy_auth_mode_and_agent_id_fallback_are_removed(tmp_path, monkeypatch) -> None:
    db = tmp_path / "legacy-removed.db"
    write = connect_write(db)
    try:
        init_schema(write)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        with pytest.raises(AuthError):
            auth.resolve_caller(write, agent_id="agent-legacy", allow_legacy=True)
    finally:
        write.close()
    monkeypatch.setenv("TABLEFLOW_AUTH_MODE", "legacy")
    with pytest.raises(RuntimeError):
        auth.auth_mode()
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/agent/projects/p/tables",
            json={"id": "t-x", "name": "X"},
            headers={"X-Agent-Id": "agent-legacy"},
        )
        assert response.status_code == 401
        assert "X-API-Key" in response.json()["error"]
