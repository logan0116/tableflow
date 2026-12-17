"""099：A4项目配置仅管理口令；Agent Key不能改名册；create_agent显式scope。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, skill_board

ADMIN_TOKEN = "a4-admin-token-099"


def _payload(**overrides):
    payload = {
        "agents": [{"id": "agent-a", "name": "开发A", "role": "dev",
                    "capabilities": ["dev"], "device_id": "dev-local"}],
        "devices": [{"id": "dev-local", "name": "本机"}],
        "entries": [{"id": "e-a", "device_id": "dev-local", "agent_id": "agent-a",
                     "receive_mode": "manual", "credential_ref": "key-ref-a",
                     "capabilities": ["dev"]}],
        "isolation": [{"entry_id": "e-a", "credential": "unverified",
                       "process": "shared", "data": "user_declared", "basis": "测试"}],
        "managed_pilot": True,
    }
    payload.update(overrides)
    return payload


def _env(tmp_path, monkeypatch, *, admin_token: str | None = ADMIN_TOKEN):
    db = tmp_path / "audit-099.db"
    write_seed(db, skill_board())
    conn = connect_write(db)
    try:
        _rec, raw_scoped = auth.issue_key(
            conn, "agent-scoped", subject_id="agent-dev", project_id=PROJECT, scope=["init"],
        )
        _rec2, raw_none = auth.issue_key(
            conn, "agent-none", subject_id="agent-dev", project_id=PROJECT, scope=None,
        )
    finally:
        conn.close()
    if admin_token is not None:
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", admin_token)
    else:
        monkeypatch.delenv("TABLEFLOW_ADMIN_TOKEN", raising=False)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    return db, raw_scoped, raw_none


def _init_count(db) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM project_inits").fetchone()[0]
    finally:
        conn.close()


def test_agent_key_cannot_write_init_project(tmp_path, monkeypatch) -> None:
    db, raw_scoped, _raw_none = _env(tmp_path, monkeypatch)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=_payload(), headers={"X-API-Key": raw_scoped},
        )
        assert resp.status_code == 403, resp.text
        assert "管理" in resp.json()["error"] or "Agent" in resp.json()["error"]
    assert _init_count(db) == 0


def test_scope_none_agent_key_cannot_write_init_project(tmp_path, monkeypatch) -> None:
    db, _raw_scoped, raw_none = _env(tmp_path, monkeypatch)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=_payload(), headers={"X-API-Key": raw_none},
        )
        assert resp.status_code == 403, resp.text
    assert _init_count(db) == 0


def test_admin_token_writes_init_project(tmp_path, monkeypatch) -> None:
    db, _raw_scoped, _raw_none = _env(tmp_path, monkeypatch)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=_payload(), headers={"X-Admin-Token": ADMIN_TOKEN},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["result"] == "success"
        assert resp.json()["revision"] == 1
        view = client.get(f"/api/projects/{PROJECT}/init").json()
        assert view["initialized"] is True
        assert view["managed_pilot"] is True
    assert _init_count(db) == 1


def test_admin_token_missing_or_wrong_is_fail_closed(tmp_path, monkeypatch) -> None:
    _db, _raw_scoped, _raw_none = _env(tmp_path, monkeypatch, admin_token=None)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=_payload(), headers={"X-Admin-Token": "wrong-token"},
        )
        assert resp.status_code == 503, resp.text
    _db, _raw_scoped, _raw_none = _env(tmp_path / "b", monkeypatch)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=_payload(), headers={"X-Admin-Token": "wrong-token"},
        )
        assert resp.status_code == 401, resp.text


def test_create_agent_issues_explicit_scope(tmp_path, monkeypatch) -> None:
    _db, _raw_scoped, _raw_none = _env(tmp_path, monkeypatch)
    with TestClient(app) as client:
        device = client.post(
            f"/api/admin/projects/{PROJECT}/devices",
            json={"name": "设备A", "ip": "192.168.1.201"},
            headers={"X-Admin-Token": ADMIN_TOKEN},
        )
        assert device.status_code == 200, device.text
        device_id = device.json()["device"]["id"]
        created = client.post(
            f"/api/admin/projects/{PROJECT}/agents",
            json={"name": "测试Agent", "role": "test", "device_id": device_id},
            headers={"X-Admin-Token": ADMIN_TOKEN},
        )
        assert created.status_code == 200, created.text
        key = created.json()["key"]
        assert key["scope"] is not None and key["scope"]
        assert {"init", "work", "delivery"} <= set(key["scope"])
