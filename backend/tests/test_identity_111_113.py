"""111/113-AR：项目双 Agent 身份模型与服务端角色权限回归。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow import contract_binding, project_migration
from tableflow.app import app
from tableflow.db import connect_write, init_schema
from tableflow.errors import WriteError
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, SPEC_ID, skill_board

ADMIN = "admin-identity-111113"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "identity.db"
    write_seed(db, skill_board())
    conn = connect_write(db)
    try:
        contract_binding.bind_identity_project(conn, PROJECT)
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        yield client, db


def _admin_headers():
    return {"X-Admin-Token": ADMIN}


def _init_identity(client, project=PROJECT, body=None):
    resp = client.post(
        f"/api/admin/projects/{project}/identity/init",
        json=body if body is not None else {},
        headers=_admin_headers(),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    keys = {item["role"]: item["api_key"] for item in data["keys"]}
    return data, keys


def _key_headers(key):
    return {"X-API-Key": key, "X-Origin": "agent"}


def _field_ids(client, table_id):
    table = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def test_identity_init_creates_agents_and_keys_without_topology(env):
    client, db = env
    data, keys = _init_identity(client)
    assert data["contract"] == "board@8/protocol@5"
    assert sorted(a["role"] for a in data["agents"]) == ["dev", "test"]
    assert keys["dev"] and keys["test"] and keys["dev"] != keys["test"]
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    assert view["identity_model"] is True
    assert view["contract"] == "board@8/protocol@5"
    assert len(view["agents"]) == 2 and len(view["keys"]) == 2
    for agent in view["agents"]:
        assert "device_id" not in agent and "entry_id" not in agent
    for key in view["keys"]:
        assert "device_id" not in key and "entry_id" not in key
    assert view["connectivity_checks"] == []
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM project_inits").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM init_connectivity_checks").fetchone()[0] == 0
    finally:
        conn.close()
    caps = client.get(
        f"/api/agent/v3/projects/{PROJECT}/capabilities",
        headers=_key_headers(keys["dev"]),
    )
    assert caps.status_code == 200
    assert caps.json()["data"]["contract"] == "board@8"
    assert caps.json()["data"]["protocol"] == "protocol@5"
    assert caps.json()["data"]["managed"] is True


def test_identity_version_responsibility_uses_agents(env):
    client, db = env
    data, keys = _init_identity(client)
    dev = next(a for a in data["agents"] if a["role"] == "dev")
    test = next(a for a in data["agents"] if a["role"] == "test")
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.0.0"},
        headers=_key_headers(keys["dev"]),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dev_agent"] == dev["id"]
    assert body.get("dev_entry") is None
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM version_delegations WHERE project_id = ? AND version_id = 'v1.0.0'",
            (PROJECT,),
        ).fetchone()
    finally:
        conn.close()
    assert row["dev_agent"] == dev["id"]
    assert row["dev_entry"] is None and row["test_entry"] is None
    assert row["test_agent"] == test["id"]
    denied = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.0.1"},
        headers=_key_headers(keys["test"]),
    )
    assert denied.status_code == 403


def test_identity_role_matrix_case_bug_and_version_stage(env):
    client, _db = env
    _data, keys = _init_identity(client)
    fid = _field_ids(client, "t-case")
    case_values = {
        fid["用例号"]: "CASE-1", fid["用例名"]: "用例1",
        fid["来源独立需求"]: [SPEC_ID],
        fid["操作步骤"]: "步骤", fid["预期结果"]: "用例写入后回读用例号、来源、操作步骤与预期结果一致且版本表不变",
    }
    dev_case = client.post(
        "/api/agent/tables/t-case/rows/CASE-1",
        json={"values": case_values}, headers=_key_headers(keys["dev"]),
    )
    assert dev_case.status_code == 403
    test_case = client.post(
        "/api/agent/tables/t-case/rows/CASE-1",
        json={"values": case_values}, headers=_key_headers(keys["test"]),
    )
    assert test_case.status_code == 200, test_case.text

    bfid = _field_ids(client, "t-bug")
    bug_values = {
        bfid["编号"]: "BUG-1", bfid["标题"]: "缺陷", bfid["状态"]: "open",
        bfid["严重度"]: "major", bfid["来源"]: "manual",
        bfid["发现版本号"]: ["v0.8.3"], bfid["证据"]: "复现",
    }
    created = client.post(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": bug_values}, headers=_key_headers(keys["dev"]),
    )
    assert created.status_code == 200, created.text
    dev_close = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bfid["状态"]: "closed"}}, headers=_key_headers(keys["dev"]),
    )
    assert dev_close.status_code == 403, dev_close.text
    test_close = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bfid["状态"]: "closed"}}, headers=_key_headers(keys["test"]),
    )
    assert test_close.status_code == 200, test_close.text

    vfid = _field_ids(client, "t-ver")
    ver_resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.0.0"}, headers=_key_headers(keys["dev"]),
    )
    assert ver_resp.status_code == 200, ver_resp.text
    dev_test_stage = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试设计"]: "doing"}}, headers=_key_headers(keys["dev"]),
    )
    assert dev_test_stage.status_code == 403, dev_test_stage.text
    test_dev_stage = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["版本需求设计"]: "doing"}}, headers=_key_headers(keys["test"]),
    )
    assert test_dev_stage.status_code == 403, test_dev_stage.text


def test_identity_cross_project_revoked_invalid_and_legacy_identity(env):
    client, db = env
    _data, keys = _init_identity(client)
    _other, other_keys = _init_identity(
        client, project="other", body={"name": "其他项目"}
    )
    bfid = _field_ids(client, "t-bug")
    payload = {"values": {bfid["编号"]: "B-X", bfid["标题"]: "跨项目", bfid["状态"]: "open"}}
    cross = client.post(
        "/api/agent/tables/t-bug/rows/B-X",
        json=payload, headers=_key_headers(other_keys["dev"]),
    )
    assert cross.status_code == 403
    invalid = client.post(
        "/api/agent/tables/t-bug/rows/B-INV",
        json=payload, headers=_key_headers("tfk_invalid"),
    )
    assert invalid.status_code == 401
    legacy = client.post(
        "/api/agent/tables/t-bug/rows/B-LEGACY",
        json=payload, headers={"X-Agent-Id": "dev-tag", "X-Origin": "agent"},
    )
    assert legacy.status_code in (401, 403)
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    dev_key_id = next(k["id"] for k in view["keys"] if k["role"] == "dev")
    revoked_resp = client.post(
        f"/api/admin/projects/{PROJECT}/keys/{dev_key_id}/revoke",
        headers=_admin_headers(),
    )
    assert revoked_resp.status_code == 200, revoked_resp.text
    revoked = client.post(
        "/api/agent/tables/t-bug/rows/B-REV",
        json=payload, headers=_key_headers(keys["dev"]),
    )
    assert revoked.status_code == 401
    conn = sqlite3.connect(db)
    try:
        failed = conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE result='failed' AND action='row.create'"
        ).fetchone()[0]
        assert failed >= 3
    finally:
        conn.close()


def test_identity_first_call_connectivity_reissue_and_no_key_leak(env):
    client, db = env
    data, keys = _init_identity(client)
    dev = next(a for a in data["agents"] if a["role"] == "dev")
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    assert view["connectivity_checks"] == []
    # 首次成功调用身份/能力读接口也必须自动记录连通性
    caps = client.get(
        f"/api/agent/v3/projects/{PROJECT}/capabilities",
        headers=_key_headers(keys["dev"]),
    )
    assert caps.status_code == 200, caps.text
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    checks = view["connectivity_checks"]
    assert len(checks) == 1
    assert checks[0]["project_id"] == PROJECT
    assert checks[0]["agent_id"] == dev["id"]
    assert checks[0]["key_id"]
    assert checks[0]["action"] == "capabilities" and checks[0]["checked_at"]
    assert checks[0]["valid"] is True
    fid = _field_ids(client, "t-bug")
    payload = {"values": {fid["编号"]: "BUG-C1", fid["标题"]: "连通性", fid["状态"]: "open"}}
    first = client.post(
        "/api/agent/tables/t-bug/rows/BUG-C1",
        json=payload, headers=_key_headers(keys["dev"]),
    )
    assert first.status_code == 200, first.text
    # 同一 Agent/Key 后续写入不重复追加首调记录
    assert len(client.get(f"/api/projects/{PROJECT}/identity").json()["connectivity_checks"]) == 1
    # 换发 Key：旧 Key 失效、旧连通性记录 invalid，新 Key 首次调用重建记录
    reissued = client.post(
        f"/api/admin/projects/{PROJECT}/agents/{dev['id']}/reissue-key",
        headers=_admin_headers(),
    )
    assert reissued.status_code == 200, reissued.text
    new_key = reissued.json()["key"]["api_key"]
    old_call = client.post(
        "/api/agent/tables/t-bug/rows/BUG-C2",
        json={"values": {fid["编号"]: "BUG-C2", fid["标题"]: "旧key", fid["状态"]: "open"}},
        headers=_key_headers(keys["dev"]),
    )
    assert old_call.status_code == 401
    new_call = client.post(
        "/api/agent/tables/t-bug/rows/BUG-C3",
        json={"values": {fid["编号"]: "BUG-C3", fid["标题"]: "新key", fid["状态"]: "open"}},
        headers=_key_headers(new_key),
    )
    assert new_call.status_code == 200, new_call.text
    view = client.get(f"/api/projects/{PROJECT}/identity").json()
    checks = view["connectivity_checks"]
    assert len(checks) == 2
    assert [c["valid"] for c in checks] == [False, True]
    conn = sqlite3.connect(db)
    try:
        audit_blob = " ".join(
            str(row[0] or "") + " " + str(row[1] or "")
            for row in conn.execute("SELECT payload, error FROM write_audit").fetchall()
        )
        assert keys["dev"] not in audit_blob and new_key not in audit_blob
        for row in conn.execute("SELECT action, target, result FROM write_audit WHERE result='failed'"):
            assert row[2] == "failed"
    finally:
        conn.close()


def test_identity_legacy_migration_and_rollback(tmp_path):
    db = tmp_path / "legacy-migrate.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES ('legacy', '旧项目')")
    conn.execute(
        "INSERT INTO project_contracts"
        " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
        " VALUES ('legacy', ?, 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
        (contract_binding.NEW_CONTRACT,),
    )
    agents = [
        {"id": "agent-old-dev", "name": "旧开发", "role": "dev", "device_id": "dev-1"},
        {"id": "agent-old-test", "name": "旧测试", "role": "test", "device_id": "dev-1"},
    ]
    conn.execute(
        "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices, entries,"
        " isolation, defaults, settings, updated_at, updated_by)"
        " VALUES ('legacy', 1, 1, ?, ?, ?, '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
        (
            __import__("json").dumps(agents, ensure_ascii=False),
            '[{"id":"dev-1","name":"本机","ip":"127.0.0.1"}]',
            '[{"id":"e-a","agent_id":"agent-old-dev"},{"id":"e-b","agent_id":"agent-old-test"}]',
        ),
    )
    conn.commit()
    try:
        started = project_migration.begin_migration(
            conn, "legacy", contract_binding.IDENTITY_CONTRACT
        )
        applied = project_migration.apply_migration(conn, started["migration_id"])
        assert applied["to_contract"] == contract_binding.IDENTITY_CONTRACT
        assert contract_binding.binding(conn, "legacy")["contract"] == contract_binding.IDENTITY_CONTRACT
        # 旧拓扑记录保留只读，身份模型生成两个项目 Agent
        old = conn.execute("SELECT devices, entries FROM project_inits WHERE project_id='legacy'").fetchone()
        assert "dev-1" in old["devices"] and "e-a" in old["entries"]
        roles = [row["role"] for row in conn.execute("SELECT role FROM project_agents WHERE project_id='legacy'")]
        assert sorted(roles) == ["dev", "test"]
        # 无新写入可回退到旧契约并保留账本
        rolled = project_migration.rollback_migration(conn, started["migration_id"])
        assert rolled["state"] == "rolled_back"
        assert contract_binding.binding(conn, "legacy")["contract"] == contract_binding.NEW_CONTRACT
        # 再迁移并写入后拒绝回退
        started2 = project_migration.begin_migration(
            conn, "legacy", contract_binding.IDENTITY_CONTRACT
        )
        project_migration.apply_migration(conn, started2["migration_id"])
        contract_binding.record_write(conn, "legacy")
        try:
            project_migration.rollback_migration(conn, started2["migration_id"])
        except WriteError as exc:
            assert exc.code == "migration_new_writes"
        else:
            raise AssertionError("迁移后有新写入应拒绝回退")
    finally:
        conn.close()


def test_identity_init_rejects_unmigrated_contract_and_docs_exist(tmp_path, monkeypatch):
    db = tmp_path / "unmigrated.db"
    write_seed(db, skill_board())
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@6/protocol@3', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers=_admin_headers(),
        )
        assert resp.status_code == 409, resp.text
        assert resp.json().get("error_code") == "contract_mismatch"
        conn = sqlite3.connect(db)
        try:
            contract = conn.execute(
                "SELECT contract, write_epoch FROM project_contracts WHERE project_id=?",
                (PROJECT,),
            ).fetchone()
            ledgers = conn.execute(
                "SELECT COUNT(*) FROM project_migrations WHERE project_id=?", (PROJECT,)
            ).fetchone()[0]
            agents = conn.execute(
                "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
            ).fetchone()[0]
        finally:
            conn.close()
        assert contract == ("board@6/protocol@3", 0)
        assert ledgers == 0 and agents == 0
    # board@8/protocol@5 契约、协议与模板文件已落盘
    for rel in (
        "docs/rules/contracts/board@8.yaml",
        "docs/rules/contracts/protocol@5.md",
        "data/template_board8.py",
    ):
        assert (Path(__file__).resolve().parents[2] / rel).is_file(), rel
