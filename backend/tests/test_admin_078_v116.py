"""v1.16.0 / DEP-22：项目内 Key 管理、重复复制与 Agent 删除。"""

from __future__ import annotations

import json
import sqlite3

from fastapi.testclient import TestClient

from tableflow import auth, key_vault
from tableflow.admin import ADMIN_TOKEN_ENV
from tableflow.db import connect_write, init_schema
from tableflow.seed import write_seed

TOKEN = "admin-token-for-v116"
BASE = {
    "projects": [
        {
            "id": "p78",
            "name": "拓扑管理",
            "tables": [
                {
                    "id": "t-ver",
                    "name": "版本",
                    "order": 1,
                    "fields": [
                        {"id": "v-name", "name": "版本", "type": "text", "options": None,
                         "order": 1, "visible": 1}
                    ],
                    "rows": [],
                }
            ],
        }
    ]
}


def _headers() -> dict[str, str]:
    return {"X-Admin-Token": TOKEN}


def _setup(tmp_path, monkeypatch):
    db = tmp_path / "v116-admin.db"
    write_seed(db, BASE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv(ADMIN_TOKEN_ENV, TOKEN)
    return db


def _create_agent(client: TestClient):
    device = client.post(
        "/api/admin/projects/p78/devices",
        json={"name": "测试台", "ip": "192.168.1.118"},
        headers=_headers(),
    )
    assert device.status_code == 200, device.text
    agent = client.post(
        "/api/admin/projects/p78/agents",
        json={"name": "测试 Agent", "role": "test", "device_id": device.json()["device"]["id"]},
        headers=_headers(),
    )
    assert agent.status_code == 200, agent.text
    return agent.json()


def test_project_key_list_reveal_repeat_and_cross_project_scope(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    with TestClient(__import__("tableflow.app", fromlist=["app"]).app) as client:
        created = _create_agent(client)
        key_id = created["key"]["id"]
        plaintext = created["plaintext"]

        conn = connect_write(db)
        try:
            init_schema(conn)
            conn.execute("INSERT INTO projects (id, name) VALUES ('other', '另一个项目')")
            _other_record, other_plain = auth.issue_key(
                conn, "other-agent", subject_id="agent-other", project_id="other",
                vault_token=TOKEN,
            )
            conn.commit()
        finally:
            conn.close()

        listed = client.get("/api/admin/projects/p78/keys", headers=_headers())
        assert listed.status_code == 200
        records = listed.json()["keys"]
        assert [item["id"] for item in records] == [key_id]
        assert records[0]["secret_available"] is True
        assert plaintext not in json.dumps(records)

        first = client.get(
            f"/api/admin/projects/p78/keys/{key_id}/secret", headers=_headers()
        )
        second = client.get(
            f"/api/admin/projects/p78/keys/{key_id}/secret", headers=_headers()
        )
        assert first.json()["secret"] == plaintext
        assert second.json()["secret"] == plaintext

        # 另一个项目的 Key 不出现在本项目列表中，项目内也不能取回或吊销。
        other_key = conn_key = None
        check = connect_write(db)
        try:
            other_key = check.execute(
                "SELECT id FROM api_keys WHERE project_id = 'other'"
            ).fetchone()["id"]
        finally:
            check.close()
        assert other_key not in {item["id"] for item in records}
        reveal = client.get(
            f"/api/admin/projects/p78/keys/{other_key}/secret", headers=_headers()
        )
        assert reveal.status_code == 404
        revoke = client.post(
            f"/api/admin/projects/p78/keys/{other_key}/revoke", headers=_headers()
        )
        assert revoke.status_code == 400
        still = connect_write(db)
        try:
            assert still.execute(
                "SELECT revoked_at FROM api_keys WHERE id = ?", (other_key,)
            ).fetchone()["revoked_at"] is None
        finally:
            still.close()


def test_agent_delete_removes_entry_and_revokes_key(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    with TestClient(__import__("tableflow.app", fromlist=["app"]).app) as client:
        created = _create_agent(client)
        agent_id = created["agent"]["id"]
        key_id = created["key"]["id"]
        deleted = client.delete(
            f"/api/admin/projects/p78/agents/{agent_id}", headers=_headers()
        )
        assert deleted.status_code == 200, deleted.text
        assert deleted.json()["revoked_keys"] == [key_id]

        init = client.get("/api/projects/p78/init").json()
        assert all(item["id"] != agent_id for item in init["agents"])
        assert all(item["agent_id"] != agent_id for item in init["entries"])
        conn = connect_write(db)
        try:
            row = conn.execute(
                "SELECT revoked_at FROM api_keys WHERE id = ?", (key_id,)
            ).fetchone()
            audits = conn.execute(
                "SELECT action, result FROM write_audit WHERE action = 'agent.delete'"
            ).fetchall()
        finally:
            conn.close()
        assert row["revoked_at"] is not None
        assert any(a["result"] == "success" for a in audits)


def test_agent_delete_blocks_default_or_version_delegation(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    with TestClient(__import__("tableflow.app", fromlist=["app"]).app) as client:
        created = _create_agent(client)
        agent_id = created["agent"]["id"]
        entry_id = created["entry"]["id"]
        conn = connect_write(db)
        try:
            current = json.loads(
                conn.execute("SELECT defaults FROM project_inits WHERE project_id='p78'").fetchone()[0]
            )
            current["dev"] = {"agent_id": agent_id, "entry_id": entry_id}
            conn.execute(
                "UPDATE project_inits SET defaults = ? WHERE project_id = 'p78'",
                (json.dumps(current),),
            )
            conn.commit()
        finally:
            conn.close()
        blocked = client.delete(
            f"/api/admin/projects/p78/agents/{agent_id}", headers=_headers()
        )
        assert blocked.status_code == 409
        assert "默认" in blocked.json()["error"]

        conn = connect_write(db)
        try:
            conn.execute("UPDATE project_inits SET defaults = '{}' WHERE project_id = 'p78'")
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent,"
                "  test_entry, project_revision, source, status, created_at, created_by)"
                " VALUES ('p78', 'v1.0.0', 1, ?, NULL, NULL, NULL, 0, 'explicit', 'incomplete',"
                "         '2026-12-16T00:00:00+00:00', 'test')",
                (agent_id,),
            )
            conn.commit()
        finally:
            conn.close()
        blocked = client.delete(
            f"/api/admin/projects/p78/agents/{agent_id}", headers=_headers()
        )
        assert blocked.status_code == 409
        assert "版本委派" in blocked.json()["error"]


def test_key_vault_roundtrip_and_wrong_token():
    sealed = key_vault.seal("admin-token", "k-secret")
    assert sealed != "k-secret"
    assert key_vault.unseal("admin-token", sealed) == "k-secret"
    try:
        key_vault.unseal("wrong-token", sealed)
    except key_vault.KeyVaultError:
        pass
    else:  # pragma: no cover
        raise AssertionError("wrong token must not decrypt")


def test_admin_project_write_frozen_returns_migration_frozen(tmp_path, monkeypatch):
    """v1.19 / BUG-v1.15.0-01：冻结窗口的管理写保留 409 + error_code。"""
    from tableflow import project_migration

    db = _setup(tmp_path, monkeypatch)
    conn = connect_write(db)
    try:
        init_schema(conn)
        project_migration.begin_migration(conn, "p78")
    finally:
        conn.close()
    with TestClient(__import__("tableflow.app", fromlist=["app"]).app) as client:
        device = client.post(
            "/api/admin/projects/p78/devices",
            json={"name": "冻结期间设备", "ip": "192.168.1.118"},
            headers=_headers(),
        )
        assert device.status_code == 409, device.text
        assert device.json()["error_code"] == "migration_frozen"
        agent = client.post(
            "/api/admin/projects/p78/agents",
            json={"name": "冻结期间 Agent", "role": "test", "device_id": "dev-x"},
            headers=_headers(),
        )
        assert agent.status_code == 409, agent.text
        assert agent.json()["error_code"] == "migration_frozen"
    conn = connect_write(db)
    try:
        init = conn.execute("SELECT agents FROM project_inits WHERE project_id='p78'").fetchone()
    finally:
        conn.close()
    assert init is None or init["agents"] in (None, "[]")
