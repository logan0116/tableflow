"""v1.15.0 / DEP-20 项目契约绑定与 capabilities 的基础回归。"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write, init_schema


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "contract.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES ('p-old', '旧项目')")
    record, raw = auth.issue_key(
        conn, "global-agent", subject_id="agent-global",
        project_id=None, scope=["init", "work", "delivery"],
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    return {"db": db, "key": raw, "key_id": record["id"]}


def _headers(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


def _issue(env, label: str, *, project_id: str | None, scope=None) -> str:
    conn = connect_write(env["db"])
    try:
        _record, raw = auth.issue_key(
            conn, label, subject_id=f"subject-{label}",
            project_id=project_id, scope=scope,
        )
        return raw
    finally:
        conn.close()


def test_new_project_defaults_to_board6_and_old_project_stays_board5(env):
    with TestClient(app) as client:
        created = client.post(
            "/api/agent/projects",
            json={"id": "p-new", "name": "新项目"},
            headers=_headers(env["key"]),
        )
        assert created.status_code == 200
        assert created.json()["result"] == "success"

        with sqlite3.connect(env["db"]) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT contract, contract_revision FROM project_contracts WHERE project_id = ?",
                ("p-new",),
            ).fetchone()
            assert row["contract"] == "board@6/protocol@3"
            assert row["contract_revision"] == 1

        new_caps = client.get(
            "/api/agent/v3/projects/p-new/capabilities",
            headers=_headers(env["key"]),
        )
        assert new_caps.status_code == 200
        assert new_caps.json()["data"]["contract"] == "board@6"
        assert new_caps.json()["data"]["protocol"] == "protocol@3"
        assert new_caps.json()["data"]["managed"] is True
        assert "work" in new_caps.json()["data"]["actions"]

        old_caps = client.get(
            "/api/agent/v3/projects/p-old/capabilities",
            headers=_headers(env["key"]),
        )
        assert old_caps.status_code == 200
        assert old_caps.json()["data"]["contract"] == "board@5"
        assert old_caps.json()["data"]["protocol"] == "protocol@2"
        assert old_caps.json()["data"]["managed"] is False
        assert old_caps.json()["data"]["actions"] == []


def test_capabilities_requires_key_and_project_scope(env):
    with TestClient(app) as client:
        no_key = client.get("/api/agent/v3/projects/p-old/capabilities")
        assert no_key.status_code == 401
        assert no_key.json()["error_code"] == "auth_required"

        assert client.post(
            "/api/agent/projects",
            json={"id": "p-scoped", "name": "范围项目"},
            headers=_headers(env["key"]),
        ).status_code == 200
        conn = connect_write(env["db"])
        try:
            _record, scoped = auth.issue_key(
                conn, "scoped-agent", subject_id="agent-scoped",
                project_id="p-scoped", scope=["work"],
            )
        finally:
            conn.close()
        wrong = client.get(
            "/api/agent/v3/projects/p-old/capabilities",
            headers=_headers(scoped),
        )
        assert wrong.status_code == 403
        assert wrong.json()["error_code"] == "forbidden"
        missing = client.get(
            "/api/agent/v3/projects/p-missing/capabilities",
            headers=_headers(env["key"]),
        )
        assert missing.status_code == 404
        assert missing.json()["error_code"] == "not_found"


def test_managed_project_rejects_legacy_global_and_wrong_project_writers(env):
    with TestClient(app) as client:
        # 旧的 X-Agent-Id 创建项目仍可发生；项目建立后按新契约默认绑定。
        created = client.post(
            "/api/agent/projects",
            json={"id": "p-new", "name": "新项目"},
            headers={"X-Agent-Id": "legacy-creator"},
        )
        assert created.json()["result"] == "success"
        new_key = _issue(env, "new-unrestricted", project_id="p-new")
        new_work_key = _issue(env, "new-work", project_id="p-new", scope=["work"])
        old_key = _issue(env, "old-init", project_id="p-old", scope=["init"])

        # 旧项目继续接受旧客户端写。
        old_created = client.post(
            "/api/agent/projects/p-old/tables",
            json={"id": "t-old", "name": "旧表"},
            headers={"X-Agent-Id": "legacy-writer"},
        )
        assert old_created.json()["result"] == "success"

        attempts = [
            ({"X-Agent-Id": "legacy-writer"}, "t-new-legacy", 403, "old_write_rejected"),
            (_headers(env["key"]), "t-new-global", 403, "forbidden"),
            (_headers(old_key), "t-new-cross", 403, "forbidden"),
            (_headers(new_work_key), "t-new-scope", 403, "forbidden"),
        ]
        for headers, table_id, expected, code in attempts:
            response = client.post(
                "/api/agent/projects/p-new/tables",
                json={"id": table_id, "name": table_id},
                headers=headers,
            )
            assert response.status_code == expected, response.json()
            assert response.json()["result"] == "failed"
            assert response.json()["error_code"] == code

        # 同一路径由绑定项目的 Key 写入成功。
        good = client.post(
            "/api/agent/projects/p-new/tables",
            json={"id": "t-new-good", "name": "新表"},
            headers=_headers(new_key),
        )
        assert good.json()["result"] == "success"

        with sqlite3.connect(env["db"]) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT id FROM tables WHERE project_id = 'p-new'"
                )
            }
            failed = conn.execute(
                "SELECT COUNT(*) FROM write_audit"
                " WHERE action = 'table.create' AND target = 'p-new' AND result = 'failed'"
            ).fetchone()[0]
        assert tables == {"t-new-good"}
        assert failed >= 4


def test_managed_project_delete_requires_project_bound_key(env):
    with TestClient(app) as client:
        assert client.post(
            "/api/agent/projects",
            json={"id": "p-del", "name": "待删项目"},
            headers={"X-Agent-Id": "legacy-creator"},
        ).json()["result"] == "success"
        legacy = client.delete(
            "/api/agent/projects/p-del",
            headers={"X-Agent-Id": "legacy-writer"},
        )
        assert legacy.status_code == 403
        assert legacy.json()["error_code"] == "old_write_rejected"
        key = _issue(env, "p-del-init", project_id="p-del", scope=["init"])
        deleted = client.delete(
            "/api/agent/projects/p-del",
            headers=_headers(key),
        )
        assert deleted.json()["result"] == "success"
        with sqlite3.connect(env["db"]) as conn:
            assert conn.execute(
                "SELECT 1 FROM project_contracts WHERE project_id = 'p-del'"
            ).fetchone() is None
