"""128-AR：全新/迁移身份项目去除旧拓扑/联测依赖，旧契约保持兼容。"""

from __future__ import annotations

import json
import sqlite3

from fastapi.testclient import TestClient

from tableflow import auth, contract_binding, project_migration
from tableflow.app import app
from tableflow.db import connect_write, init_schema
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT as LEGACY_PROJECT, SPEC_ID, skill_board

ADMIN = "admin-scope-128"


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _create_indep_row(client, project, key, spec_id):
    tables = client.get(f"/api/projects/{project}/tables").json()["tables"]
    table_id = next(t["id"] for t in tables if t["name"] == "独立规格需求")
    data = client.get(f"/api/tables/{table_id}/table").json()
    values = {}
    for field in data["fields"]:
        opts = field.get("options") or {}
        constraints = opts.get("constraints") or {} if isinstance(opts, dict) else {}
        if not constraints.get("required"):
            continue
        if field["name"] == "编号":
            values[field["id"]] = spec_id
        elif field["type"] == "text":
            values[field["id"]] = f"{field['name']}-值"
        elif field["type"] == "number":
            values[field["id"]] = 1
        elif field["type"] == "enum":
            items = opts.get("items") or []
            values[field["id"]] = opts.get("default") or (items[0]["value"] if items else "pending")
        elif field["type"] == "relation":
            values[field["id"]] = []
        elif field["type"] == "datetime":
            values[field["id"]] = "2026-12-21"
    resp = client.post(
        f"/api/agent/tables/{table_id}/rows/{spec_id}",
        json={"values": values}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text
    return table_id


def test_128_fresh_identity_project_without_topology_can_version_and_append_scope(tmp_path, monkeypatch):
    db = tmp_path / "fresh-128.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    project = "fresh-128"
    with TestClient(app) as client:
        init = client.post(
            f"/api/admin/projects/{project}/identity/init",
            json={
                "name": "Fresh 128",
                "agents": [
                    {"name": "开发 Agent", "role": "dev"},
                    {"name": "测试 Agent", "role": "test"},
                ],
            },
            headers={"X-Admin-Token": ADMIN},
        )
        assert init.status_code == 200, init.text
        keys = {item["role"]: item["api_key"] for item in init.json()["keys"]}
        _create_indep_row(client, project, keys["dev"], "128-AR")
        created = client.post(
            f"/api/agent/projects/{project}/versions",
            json={"version": "v1.0.0"},
            headers=_h(keys["dev"]),
        )
        assert created.status_code == 200, created.text
        scope = client.post(
            f"/api/agent/projects/{project}/versions/v1.0.0/scope",
            json={"requirements": ["128-AR"]},
            headers=_h(keys["dev"]),
        )
        assert scope.status_code == 200, scope.text
        assert scope.json()["added"]["requirements"] == ["128-AR"]
        # 角色/鉴权 fail-closed：测试 Key 与无效 Key 均拒绝且零写入
        denied = client.post(
            f"/api/agent/projects/{project}/versions/v1.0.0/scope",
            json={"requirements": ["128-AR"]},
            headers=_h(keys["test"]),
        )
        assert denied.status_code == 403, denied.text
        bad_key = client.post(
            f"/api/agent/projects/{project}/versions",
            json={"version": "v1.0.1"},
            headers=_h("tfk_invalid"),
        )
        assert bad_key.status_code == 401, bad_key.text
        assert client.get("/api/tables/" + client.get(
            f"/api/projects/{project}/tables"
        ).json()["tables"][0]["id"] + "/table").status_code == 200
        conn = sqlite3.connect(db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM project_inits WHERE project_id = ?", (project,)
            ).fetchone()[0] == 0
        finally:
            conn.close()


def test_128_migrated_identity_project_ignores_legacy_delegation_and_p5(tmp_path, monkeypatch):
    db = tmp_path / "migrated-128.db"
    board = skill_board()
    # 源版本 ⑥ 已失败 -> 迁移回填 alive=false，可把历史未通过需求重新挂到新版本
    board["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-5"] = "failed"
    write_seed(db, board)
    conn = connect_write(db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (
                LEGACY_PROJECT,
                json.dumps(
                    [
                        {"id": "agent-dev", "name": "开发 Agent", "role": "dev"},
                        {"id": "agent-test", "name": "测试 Agent", "role": "test"},
                    ],
                    ensure_ascii=False,
                ),
            ),
        )
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@6/protocol@3', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (LEGACY_PROJECT,),
        )
        _, dev_key = auth.issue_key(
            conn, "dev", subject_id="agent-dev", project_id=LEGACY_PROJECT,
            scope=["init", "work", "delivery"],
        )
        conn.commit()
        started = project_migration.begin_migration(
            conn, LEGACY_PROJECT, contract_binding.IDENTITY_CONTRACT
        )
        project_migration.apply_migration(conn, started["migration_id"])
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        caps = client.get(
            f"/api/agent/v3/projects/{LEGACY_PROJECT}/capabilities",
            headers=_h(dev_key),
        )
        assert caps.status_code == 200, caps.text
        assert caps.json()["data"]["contract"] == "board@8"
        assert caps.json()["data"]["protocol"] == "protocol@5"
        created = client.post(
            f"/api/agent/projects/{LEGACY_PROJECT}/versions",
            json={"version": "v1.0.0"},
            headers=_h(dev_key),
        )
        assert created.status_code == 200, created.text
        scope = client.post(
            f"/api/agent/projects/{LEGACY_PROJECT}/versions/v1.0.0/scope",
            json={"requirements": [SPEC_ID]},
            headers=_h(dev_key),
        )
        # 140-AR：历史未通过对象不得经普通追加绕过，必须显式重挂载并入账
        assert scope.status_code == 409, scope.text
        assert "显式重挂载" in scope.text or "remount" in scope.text
        assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"].get("v-indep") == []
        remount = client.post(
            f"/api/agent/projects/{LEGACY_PROJECT}/versions/v1.0.0/remount",
            json={"object_id": SPEC_ID, "reason": "迁移后历史未通过重新挂载",
                  "source_version": "v0.8.3"},
            headers=_h(dev_key),
        )
        assert remount.status_code == 200, remount.text
        assert remount.json()["already"] is False
        assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"].get("v-indep") == [SPEC_ID]
        ledgers = client.get(
            f"/api/projects/{LEGACY_PROJECT}/versions/v1.0.0/carry-overs"
        ).json()["data"]["carry_overs"]
        assert any(x["source_version"] == "v0.8.3" and x["target_version"] == "v1.0.0"
                   and x["object_id"] == SPEC_ID and x["status"] == "active" for x in ledgers)
        # 迁移后旧 project_inits 行只读保留
        conn = sqlite3.connect(db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM project_inits WHERE project_id = ?", (LEGACY_PROJECT,)
            ).fetchone()[0] == 1
            assert conn.execute(
                "SELECT contract FROM project_contracts WHERE project_id = ?", (LEGACY_PROJECT,)
            ).fetchone()[0] == "board@8/protocol@5"
        finally:
            conn.close()


def test_128_legacy_contract_still_requires_managed_pilot_and_connectivity(tmp_path, monkeypatch):
    db = tmp_path / "legacy-128.db"
    write_seed(db, skill_board())
    conn = connect_write(db)
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 0, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (
                LEGACY_PROJECT,
                json.dumps([{"id": "agent-dev", "name": "开发 Agent", "role": "dev"}]),
            ),
        )
        _, dev_key = auth.issue_key(
            conn, "dev", subject_id="agent-dev", project_id=LEGACY_PROJECT,
            scope=["init", "work", "delivery"],
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        denied = client.post(
            f"/api/agent/projects/{LEGACY_PROJECT}/versions",
            json={"version": "v1.0.0"},
            headers=_h(dev_key),
        )
        assert denied.status_code == 403, denied.text
        assert "受管试点" in denied.text or "联测" in denied.text
