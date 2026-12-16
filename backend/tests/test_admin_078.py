"""078 项目拓扑管理：设备、Agent、一次性 Key 与审计。

管理写只改项目级名册与凭据；配置与密钥同事务，失败不留半成品。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow import auth, init_flow
from tableflow.admin import ADMIN_TOKEN_ENV
from tableflow.app import app
from tableflow.db import connect_write, init_schema
from tableflow.seed import write_seed
from tableflow.errors import WriteError

TOKEN = "admin-token-for-078"
BASE = {
    "projects": [
        {
            "id": "p78",
            "name": "078 项目拓扑管理",
            "tables": [
                {
                    "id": "t-ver",
                    "name": "版本",
                    "order": 1,
                    "fields": [
                        {
                            "id": "v-name",
                            "name": "版本",
                            "type": "text",
                            "options": None,
                            "order": 1,
                            "visible": 1,
                        }
                    ],
                    "rows": [],
                }
            ],
        }
    ]
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "admin-078.db"
    write_seed(db, BASE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    monkeypatch.setenv(ADMIN_TOKEN_ENV, TOKEN)
    with TestClient(app) as test_client:
        yield test_client, db


def _headers(token: str | None = TOKEN) -> dict[str, str]:
    return {"X-Admin-Token": token} if token is not None else {}


def _count(db: Path, sql: str, params: tuple = ()) -> int:
    conn = connect_write(db)
    try:
        init_schema(conn)
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def _create_device(client: TestClient, name="测试台 118", ip="192.168.1.118"):
    return client.post(
        "/api/admin/projects/p78/devices",
        json={"name": name, "ip": ip},
        headers=_headers(),
    )


def test_admin_management_fail_closed_without_token(client, monkeypatch):
    test_client, _ = client
    monkeypatch.delenv(ADMIN_TOKEN_ENV)
    assert test_client.post("/api/admin/projects/p78/devices", json={"name": "A", "ip": "192.168.1.118"}).status_code == 503
    assert test_client.post("/api/admin/projects/p78/agents", json={}).status_code == 503
    monkeypatch.setenv(ADMIN_TOKEN_ENV, TOKEN)
    assert test_client.post("/api/admin/projects/p78/devices", json={"name": "A", "ip": "192.168.1.118"}, headers=_headers("wrong")).status_code == 401


def test_create_device_with_ip_and_duplicate_rejected(client):
    test_client, db = client
    response = _create_device(test_client)
    assert response.status_code == 200, response.text
    device = response.json()["device"]
    assert device["id"].startswith("dev-")
    assert device["ip"] == "192.168.1.118"
    init = test_client.get("/api/projects/p78/init").json()
    assert [(item["name"], item["ip"]) for item in init["devices"]] == [("测试台 118", "192.168.1.118")]
    before = _count(db, "SELECT COUNT(*) FROM project_inits")
    duplicate = _create_device(test_client, name="重复 IP", ip="192.168.1.118")
    assert duplicate.status_code == 400
    assert "重复" in duplicate.json()["error"]
    assert _count(db, "SELECT COUNT(*) FROM project_inits") == before


def test_create_agent_issues_scoped_one_time_key_without_version_assignment(client):
    test_client, db = client
    device = _create_device(test_client).json()["device"]
    response = test_client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "测试 Agent", "role": "test", "device_id": device["id"]},
        headers=_headers(),
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    agent, entry, key = payload["agent"], payload["entry"], payload["key"]
    plaintext = payload["plaintext"]
    assert plaintext.startswith(auth.KEY_PREFIX)
    assert agent["role"] == "test"
    assert agent["device_id"] == device["id"]
    assert entry["agent_id"] == agent["id"]
    assert entry["credential_ref"] == key["id"]
    assert key["subject_id"] == agent["id"]
    assert key["project_id"] == "p78"
    conn = connect_write(db)
    try:
        init_schema(conn)
        caller = auth.resolve_caller(conn, api_key=plaintext, allow_legacy=False)
        assert caller.subject_id == agent["id"]
        assert caller.project_id == "p78"
    finally:
        conn.close()

    init = test_client.get("/api/projects/p78/init").json()
    assert any(item["id"] == agent["id"] and item.get("role") == "test" for item in init["agents"])
    assert not init["defaults"].get("dev")
    assert not init["defaults"].get("test")
    assert _count(db, "SELECT COUNT(*) FROM version_delegations") == 0

    listed = test_client.get("/api/admin/keys", headers=_headers()).json()["keys"]
    row = next(item for item in listed if item["id"] == key["id"])
    assert plaintext not in str(row)
    assert "key_hash" not in row
    # 明文只在创建响应出现；重读项目初始化与 Key 列表都不回显
    assert plaintext not in test_client.get("/api/projects/p78/init").text
    assert plaintext not in test_client.get("/api/admin/keys", headers=_headers()).text


def test_agent_creation_rejects_bad_role_or_missing_device_without_key(client):
    test_client, db = client
    device = _create_device(test_client).json()["device"]
    before_keys = _count(db, "SELECT COUNT(*) FROM api_keys")
    bad_role = test_client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "C", "role": "验收", "device_id": device["id"]},
        headers=_headers(),
    )
    assert bad_role.status_code == 400
    missing = test_client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "C", "role": "dev", "device_id": "missing"},
        headers=_headers(),
    )
    assert missing.status_code == 400
    assert _count(db, "SELECT COUNT(*) FROM api_keys") == before_keys
    assert _count(db, "SELECT COUNT(*) FROM project_inits") == 1


def test_agent_creation_is_atomic_and_audited(client, monkeypatch):
    test_client, db = client
    device = _create_device(test_client).json()["device"]
    before_keys = _count(db, "SELECT COUNT(*) FROM api_keys")

    def fail(*args, **kwargs):
        raise WriteError("模拟配置写入失败")

    monkeypatch.setattr(init_flow, "save_project_init", fail)
    response = test_client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "C", "role": "dev", "device_id": device["id"]},
        headers=_headers(),
    )
    assert response.status_code == 400
    assert _count(db, "SELECT COUNT(*) FROM api_keys") == before_keys
    conn = connect_write(db)
    try:
        init_schema(conn)
        init = conn.execute("SELECT agents FROM project_inits WHERE project_id='p78'").fetchone()
        assert init is not None
        assert "C" not in init["agents"]
        audits = conn.execute(
            "SELECT origin, result, target FROM write_audit"
            " WHERE action='agent.create' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert audits is not None
        assert audits["origin"] == "human-request"
        assert audits["result"] == "failed"
        assert "/agents" in audits["target"]
    finally:
        conn.close()


def test_admin_management_audit_has_no_secret(client):
    test_client, db = client
    device = _create_device(test_client).json()["device"]
    response = test_client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "审计 Agent", "role": "dev", "device_id": device["id"]},
        headers=_headers(),
    )
    assert response.status_code == 200
    plaintext = response.json()["plaintext"]
    conn = connect_write(db)
    try:
        init_schema(conn)
        rows = conn.execute(
            "SELECT agent_id, origin, action, result, payload FROM write_audit"
            " WHERE action IN ('key.issue', 'agent.create') ORDER BY id"
        ).fetchall()
        assert {row["agent_id"] for row in rows} == {"admin"}
        assert {row["origin"] for row in rows} == {"human-request"}
        assert {row["action"] for row in rows} >= {"key.issue", "agent.create"}
        assert all(row["result"] == "success" for row in rows)
        assert plaintext not in " ".join((row["payload"] or "") for row in rows)
    finally:
        conn.close()


def test_invalid_management_inputs_are_audited(client):
    """非法 IP、空 Agent 名等校验失败也必须留下 failed 管理审计。"""
    test_client, db = client
    device = _create_device(test_client).json()["device"]
    bad_ip = test_client.post(
        "/api/admin/projects/p78/devices",
        json={"name": "坏 IP 台", "ip": "not-an-ip"},
        headers=_headers(),
    )
    assert bad_ip.status_code == 400
    empty_name = test_client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "  ", "role": "dev", "device_id": device["id"]},
        headers=_headers(),
    )
    assert empty_name.status_code == 400
    conn = connect_write(db)
    try:
        init_schema(conn)
        device_failed = conn.execute(
            "SELECT COUNT(*) FROM write_audit"
            " WHERE action='device.create' AND result='failed'"
            " AND origin='human-request' AND agent_id='admin'"
        ).fetchone()[0]
        agent_failed = conn.execute(
            "SELECT COUNT(*) FROM write_audit"
            " WHERE action='agent.create' AND result='failed'"
            " AND origin='human-request' AND agent_id='admin'"
        ).fetchone()[0]
        assert device_failed >= 1
        assert agent_failed >= 1
    finally:
        conn.close()


def test_failed_key_revoke_is_audited(client):
    test_client, db = client
    response = test_client.post(
        "/api/admin/keys/k-deadbeef/revoke",
        headers=_headers(),
    )
    assert response.status_code == 400
    conn = connect_write(db)
    try:
        init_schema(conn)
        row = conn.execute(
            "SELECT origin, result FROM write_audit"
            " WHERE action='key.revoke' AND agent_id='admin' AND target='k-deadbeef'"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        assert row["origin"] == "human-request"
        assert row["result"] == "failed"
    finally:
        conn.close()
