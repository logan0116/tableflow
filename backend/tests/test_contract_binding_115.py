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
