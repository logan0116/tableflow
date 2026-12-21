"""127-AR：空白项目身份初始化建表、就绪检查、幂等与中断恢复。"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.db import connect_write, init_schema

ADMIN = "admin-bootstrap-127"
PROJECT = "fresh-127"
TABLE_NAMES = {"版本管理", "独立规格需求", "依赖变更需求", "测试用例", "用例执行情况", "缺陷"}


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def fresh_env(tmp_path, monkeypatch):
    db = tmp_path / "empty-127.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        yield client, db


def _init(client, project=PROJECT, body=None):
    return client.post(
        f"/api/admin/projects/{project}/identity/init",
        json=body if body is not None else {
            "name": "Fresh 127",
            "agents": [
                {"name": "开发 Agent", "role": "dev"},
                {"name": "测试 Agent", "role": "test"},
            ],
        },
        headers={"X-Admin-Token": ADMIN},
    )


def test_127_fresh_project_bootstrap_creates_tables_and_ready(fresh_env):
    client, db = fresh_env
    resp = _init(client)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["result"] == "success"
    assert data["contract"] == "board@8/protocol@5"
    assert data["ready"] is True, data.get("readiness")
    assert data["readiness"]["business_tables_ready"] is True
    assert data["readiness"]["problems"] == []
    assert set(data["business_tables"]["created_tables"]) == TABLE_NAMES
    tables = client.get(f"/api/projects/{PROJECT}/tables").json()["tables"]
    assert {t["name"] for t in tables} == TABLE_NAMES
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    assert view["identity_model"] is True
    assert view["business_tables_ready"] is True
    assert view["ready"] is True
    assert view["readiness"]["problems"] == []
    keys = {item["role"]: item["api_key"] for item in data["keys"]}
    assert keys["dev"] and keys["test"] and keys["dev"] != keys["test"]
    # 开发 Agent 无需额外建表/旧拓扑即可创建第一版
    created = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.0.0"},
        headers=_h(keys["dev"]),
    )
    assert created.status_code == 200, created.text
    agent_id = next(a["id"] for a in data["agents"] if a["role"] == "dev")
    assert created.json()["dev_agent"] == agent_id
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_inits WHERE project_id = ?", (PROJECT,)
        ).fetchone()[0] == 0
    finally:
        conn.close()


def test_127_repeat_init_reuses_keys_and_conflicts_are_transactional(fresh_env):
    client, db = fresh_env
    first = _init(client)
    assert first.status_code == 200, first.text
    first_data = first.json()
    first_agents = {a["role"]: a["id"] for a in first_data["agents"]}
    first_keys = {k["role"]: k["id"] for k in first_data["keys"]}
    first_secrets = {k["role"]: k["api_key"] for k in first_data["keys"]}
    conn = sqlite3.connect(db)
    try:
        tables_before = conn.execute("SELECT COUNT(*) FROM tables").fetchone()[0]
        fields_before = conn.execute("SELECT COUNT(*) FROM fields").fetchone()[0]
    finally:
        conn.close()
    second = _init(client)
    assert second.status_code == 200, second.text
    second_data = second.json()
    assert second_data["ready"] is True
    assert {a["role"]: a["id"] for a in second_data["agents"]} == first_agents
    assert {k["role"]: k["id"] for k in second_data["keys"]} == first_keys
    assert all(k.get("api_key") is None for k in second_data["keys"])
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM tables").fetchone()[0] == tables_before
        assert conn.execute("SELECT COUNT(*) FROM fields").fetchone()[0] == fields_before
        assert conn.execute(
            "SELECT COUNT(*) FROM project_agents WHERE project_id = ?", (PROJECT,)
        ).fetchone()[0] == 2
        assert conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE project_id = ? AND revoked_at IS NULL",
            (PROJECT,),
        ).fetchone()[0] == 2
    finally:
        conn.close()
    # 管理员受控取回仍返回同一把 Key（凭据复用）
    for role, key_id in first_keys.items():
        secret = client.get(
            f"/api/admin/projects/{PROJECT}/keys/{key_id}/secret",
            headers={"X-Admin-Token": ADMIN},
        )
        assert secret.status_code == 200, secret.text
        assert secret.json().get("secret") == first_secrets[role]
    # 同名 Agent 角色冲突拒绝且不改变现有数据
    conflict = _init(client, body={
        "agents": [
            {"name": "开发 Agent", "role": "test"},
            {"name": "测试 Agent", "role": "test"},
        ],
    })
    assert conflict.status_code in (400, 409), conflict.text
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    assert {a["role"] for a in view["agents"]} == {"dev", "test"}
    # 非法名册对不存在项目零残留
    failed = _init(client, project="bad-127", body={
        "name": "Bad",
        "agents": [{"name": "只有开发", "role": "dev"}],
    })
    assert failed.status_code in (400, 409), failed.text
    assert client.get("/api/projects/bad-127/tables").status_code == 404
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM projects WHERE id = 'bad-127'"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM project_agents WHERE project_id = 'bad-127'"
        ).fetchone()[0] == 0
    finally:
        conn.close()


def test_127_interruption_repair_completes_missing_tables_and_fields(fresh_env):
    client, db = fresh_env
    first = _init(client)
    assert first.status_code == 200, first.text
    keys = {item["role"]: item["api_key"] for item in first.json()["keys"]}
    created = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.0.0"},
        headers=_h(keys["dev"]),
    )
    assert created.status_code == 200, created.text
    tables = client.get(f"/api/projects/{PROJECT}/tables").json()["tables"]
    by_name = {t["name"]: t["id"] for t in tables}
    bug_table = by_name["缺陷"]
    ver_table = by_name["版本管理"]
    # 模拟中断/半初始化：删掉缺陷表与版本表一个字段
    conn = sqlite3.connect(db)
    try:
        conn.execute("DELETE FROM fields WHERE table_id = ?", (bug_table,))
        conn.execute("DELETE FROM row_records WHERE table_id = ?", (bug_table,))
        conn.execute("DELETE FROM tables WHERE id = ?", (bug_table,))
        changelog_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id = ? AND name = '变更说明'", (ver_table,)
        ).fetchone()[0]
        conn.execute("DELETE FROM fields WHERE id = ?", (changelog_fid,))
        conn.commit()
    finally:
        conn.close()
    broken = client.get(f"/api/projects/{PROJECT}/identity").json()
    assert broken["ready"] is False
    assert "缺陷" in broken["readiness"]["missing_tables"]
    assert "版本管理" in broken["readiness"]["missing_fields"]
    repaired = _init(client)
    assert repaired.status_code == 200, repaired.text
    assert repaired.json()["ready"] is True, repaired.json().get("readiness")
    tables_after = client.get(f"/api/projects/{PROJECT}/tables").json()["tables"]
    assert {t["name"] for t in tables_after} == TABLE_NAMES
    assert len(tables_after) == 6
    ver_fields = client.get(f"/api/tables/{ver_table}/table").json()["fields"]
    assert "变更说明" in {f["name"] for f in ver_fields}
    # 中断修复不破坏已有业务行
    row = client.get(f"/api/tables/{ver_table}/rows/v1.0.0")
    assert row.status_code == 200, row.text
