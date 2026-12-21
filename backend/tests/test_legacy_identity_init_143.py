"""143-AR：已有业务数据旧项目身份初始化保护与合法初始化/恢复。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow import contract_binding, project_migration
from tableflow.app import app
from tableflow.db import connect_write, init_schema
from tableflow.seed import write_seed
from test_dual_state_117_118 import PROJECT, _dual_seed
from test_skill_e2e_083 import skill_board

ADMIN = "admin-init-143"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "init143.db"
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    opened: list[TestClient] = []

    def open_client():
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        return client

    yield db, open_client
    for client in opened:
        client.__exit__(None, None, None)


def _init(client, endpoint="admin", project=PROJECT, body=None):
    prefix = "admin" if endpoint == "admin" else "agent"
    return client.post(
        f"/api/{prefix}/projects/{project}/identity/init",
        json=body if body is not None else {},
        headers={"X-Admin-Token": ADMIN},
    )


def _snapshot(db: Path, project: str):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        data = {
            "contracts": [dict(r) for r in conn.execute(
                "SELECT * FROM project_contracts WHERE project_id=? ORDER BY project_id", (project,)
            ).fetchall()],
            "tables": [dict(r) for r in conn.execute(
                "SELECT * FROM tables WHERE project_id=? ORDER BY id", (project,)
            ).fetchall()],
            "fields": [dict(r) for r in conn.execute(
                "SELECT f.* FROM fields f JOIN tables t ON t.id=f.table_id"
                " WHERE t.project_id=? ORDER BY f.id", (project,)
            ).fetchall()],
            "rows": [dict(r) for r in conn.execute(
                "SELECT r.* FROM row_records r JOIN tables t ON t.id=r.table_id"
                " WHERE t.project_id=? ORDER BY r.table_id, r.id", (project,)
            ).fetchall()],
            "migrations": [dict(r) for r in conn.execute(
                "SELECT * FROM project_migrations WHERE project_id=? ORDER BY id", (project,)
            ).fetchall()],
            "inits": [dict(r) for r in conn.execute(
                "SELECT * FROM project_inits WHERE project_id=?", (project,)
            ).fetchall()],
            "agents": [dict(r) for r in conn.execute(
                "SELECT * FROM project_agents WHERE project_id=? ORDER BY id", (project,)
            ).fetchall()],
            "keys": [dict(r) for r in conn.execute(
                "SELECT id, subject_id, project_id, revoked_at FROM api_keys"
                " WHERE project_id=? ORDER BY id", (project,)
            ).fetchall()],
            "audit_count": conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0],
        }
        return data
    finally:
        conn.close()


def _legacy_seed(mutate=None):
    seed = skill_board(
        version_indep=["042-AR"], version_dep=[], version_bugs=[],
        indep_accept="accepted",
    )
    if mutate is not None:
        mutate(seed)
    return seed


def test_143_blank_init_repeat_and_board8_interrupted_recovery(env, tmp_path):
    db, open_client = env
    conn = connect_write(db)
    init_schema(conn)
    conn.close()
    client = open_client()
    resp = _init(client, body={
        "name": "全新空白项目",
        "agents": [
            {"name": "开发 Agent", "role": "dev"},
            {"name": "测试 Agent", "role": "test"},
        ],
    }, project="blank-143")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["contract"] == "board@8/protocol@5"
    assert body["ready"] is True
    keys = {item["role"]: item["api_key"] for item in body["keys"]}
    assert keys["dev"] and keys["test"] and keys["dev"] != keys["test"]
    tables = client.get("/api/projects/blank-143/tables").json()["tables"]
    assert {t["name"] for t in tables} == {
        "版本管理", "独立规格需求", "依赖变更需求", "测试用例", "用例执行情况", "缺陷",
    }
    created = client.post(
        "/api/agent/projects/blank-143/versions",
        json={"version": "v1.0.0"},
        headers={"X-API-Key": keys["dev"], "X-Origin": "agent"},
    )
    assert created.status_code == 200, created.text
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_migrations WHERE project_id='blank-143'"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM project_agents WHERE project_id='blank-143'"
        ).fetchone()[0] == 2
        key_count = conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE project_id='blank-143'"
        ).fetchone()[0]
        assert key_count == 2
        binding_before = dict(conn.execute(
            "SELECT * FROM project_contracts WHERE project_id='blank-143'"
        ).fetchone())
    finally:
        conn.close()
    repeat = _init(client, body={}, project="blank-143")
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["ready"] is True
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_agents WHERE project_id='blank-143'"
        ).fetchone()[0] == 2
        assert conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE project_id='blank-143'"
        ).fetchone()[0] == key_count
        binding_after = dict(conn.execute(
            "SELECT * FROM project_contracts WHERE project_id='blank-143'"
        ).fetchone())
        assert binding_after == binding_before
        assert conn.execute(
            "SELECT COUNT(*) FROM row_records r JOIN tables t ON t.id=r.table_id"
            " WHERE t.project_id='blank-143' AND r.id='v1.0.0'"
        ).fetchone()[0] == 1
    finally:
        conn.close()

    # 已绑定 board@8 的中断恢复：保留 migration_id/write_epoch/账本/业务行，补齐缺失 Agent/Key
    recovery_db = tmp_path / "recovery143.db"
    seed = _dual_seed()
    seed.pop("field_ids")
    seed["projects"][0]["contract"] = {
        "contract": "board@8/protocol@5",
        "contract_revision": 2,
        "contract_digest": "digest-143",
        "bound_at": "2026-12-21T01:02:03+08:00",
        "migration_id": "PM-RECOVERY-143",
        "write_epoch": 7,
    }
    write_seed(recovery_db, seed)
    conn = sqlite3.connect(recovery_db)
    try:
        conn.execute(
            "INSERT INTO project_migrations"
            " (id, project_id, from_contract, to_contract, state, write_epoch, preflight, created_at)"
            " VALUES ('PM-RECOVERY-143', ?, 'board@7/protocol@4', 'board@8/protocol@5',"
            " 'applied', 0, '{}', '2026-12-21T01:00:00+08:00')",
            (PROJECT,),
        )
        conn.commit()
        rows_before = [tuple(r) for r in conn.execute(
            "SELECT r.id, r.data FROM row_records r JOIN tables t ON t.id=r.table_id"
            " WHERE t.project_id=? ORDER BY r.table_id, r.id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()
    monkeypatch_db = recovery_db
    # 直接切换环境变量使用新的临时库
    import os
    old_db = os.environ.get("TABLEFLOW_DB")
    os.environ["TABLEFLOW_DB"] = str(monkeypatch_db)
    try:
        client2 = open_client()
        recovered = _init(client2, project=PROJECT)
        assert recovered.status_code == 200, recovered.text
        assert recovered.json()["ready"] is True
        conn = sqlite3.connect(recovery_db)
        conn.row_factory = sqlite3.Row
        try:
            binding = dict(conn.execute(
                "SELECT * FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone())
            assert binding["contract"] == "board@8/protocol@5"
            assert binding["contract_revision"] == 2
            assert binding["contract_digest"] == "digest-143"
            assert binding["bound_at"] == "2026-12-21T01:02:03+08:00"
            assert binding["migration_id"] == "PM-RECOVERY-143"
            assert binding["write_epoch"] == 7
            assert conn.execute(
                "SELECT COUNT(*) FROM project_migrations WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == 1
            rows_after = [tuple(r) for r in conn.execute(
                "SELECT r.id, r.data FROM row_records r JOIN tables t ON t.id=r.table_id"
                " WHERE t.project_id=? ORDER BY r.table_id, r.id", (PROJECT,)
            ).fetchall()]
            assert rows_after == rows_before
            agent_count = conn.execute(
                "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
            ).fetchone()[0]
            assert agent_count == 2
        finally:
            conn.close()
        again = _init(client2, project=PROJECT)
        assert again.status_code == 200, again.text
        conn = sqlite3.connect(recovery_db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == agent_count
            assert conn.execute(
                "SELECT COUNT(*) FROM api_keys WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == 2
        finally:
            conn.close()
    finally:
        if old_db is None:
            os.environ.pop("TABLEFLOW_DB", None)
        else:
            os.environ["TABLEFLOW_DB"] = old_db


def test_143_legacy_business_old_project_rejected_both_endpoints_zero_write(env):
    db, open_client = env
    write_seed(db, _legacy_seed())
    client = open_client()
    before = _snapshot(db, PROJECT)
    binding_conn = sqlite3.connect(db)
    try:
        binding_before = contract_binding.binding(binding_conn, PROJECT)
    finally:
        binding_conn.close()
    for endpoint in ("admin", "agent"):
        resp = _init(client, endpoint=endpoint)
        assert resp.status_code in (400, 409), resp.text
        assert resp.json()["result"] == "failed"
        assert "迁移" in resp.json()["error"]
        assert resp.json().get("error_code") == "contract_mismatch"
    after = _snapshot(db, PROJECT)
    assert after["contracts"] == before["contracts"] == []
    assert after["tables"] == before["tables"]
    assert after["fields"] == before["fields"]
    assert after["rows"] == before["rows"]
    assert after["migrations"] == before["migrations"]
    assert after["inits"] == before["inits"]
    assert after["agents"] == before["agents"] == []
    assert after["keys"] == before["keys"] == []
    assert after["audit_count"] == before["audit_count"] + 2
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        binding = contract_binding.binding(conn, PROJECT)
        assert binding["explicit"] is False
        assert binding["contract"] == "board@5/protocol@2"
        assert binding["contract"] == binding_before["contract"]
        names = {r["name"] for r in conn.execute(
            "SELECT f.name FROM fields f JOIN tables t ON t.id=f.table_id"
            " WHERE t.project_id=?", (PROJECT,)
        ).fetchall()}
        assert "验收状态" in names
        assert "开发状态" not in names and "测试状态" not in names
        row = json.loads(conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-indep' AND id='042-AR'"
        ).fetchone()[0])
        assert row["i-accept"] == "accepted"
        audits = [dict(r) for r in conn.execute(
            "SELECT * FROM write_audit ORDER BY id DESC LIMIT 2"
        ).fetchall()]
        for item in audits:
            blob = json.dumps(item, ensure_ascii=False)
            assert item["result"] == "failed"
            assert "tfk_" not in blob and "X-API-Key" not in blob
            assert "Authorization" not in blob and ADMIN not in blob
    finally:
        conn.close()


def test_143_explicit_old_binding_empty_shell_rejected_but_blank_shell_completes(env, tmp_path):
    db, open_client = env
    # 无业务数据且无旧绑定的空壳：安全补齐并幂等
    def empty_rows(seed):
        for table in seed["projects"][0]["tables"]:
            table["rows"] = []
    write_seed(db, _legacy_seed(empty_rows))
    client = open_client()
    ok = _init(client)
    assert ok.status_code == 200, ok.text
    assert ok.json()["ready"] is True
    keys = {item["role"]: item["api_key"] for item in ok.json()["keys"]}
    again = _init(client)
    assert again.status_code == 200, again.text
    again_keys = {item["role"]: item["api_key"] for item in again.json()["keys"]}
    assert set(again_keys) == {"dev", "test"}
    assert keys.keys() == again_keys.keys()
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == 2
        assert conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == 2
    finally:
        conn.close()

    # 显式绑定 board@5/6/7 的空壳与有数据项目均拒绝
    import os
    for contract in (
        "board@5/protocol@2", "board@6/protocol@3", "board@7/protocol@4",
    ):
        case_db = tmp_path / f"explicit-{contract.split('/')[0]}.db"
        write_seed(case_db, _legacy_seed(empty_rows))
        conn = sqlite3.connect(case_db)
        try:
            conn.execute(
                "INSERT INTO project_contracts"
                " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
                " VALUES (?, ?, 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
                (PROJECT, contract),
            )
            conn.commit()
        finally:
            conn.close()
        old = os.environ.get("TABLEFLOW_DB")
        os.environ["TABLEFLOW_DB"] = str(case_db)
        try:
            c2 = open_client()
            r = _init(c2)
            assert r.status_code == 409, (contract, r.text)
            assert r.json().get("error_code") == "contract_mismatch"
            conn = sqlite3.connect(case_db)
            try:
                assert conn.execute(
                    "SELECT contract FROM project_contracts WHERE project_id=?", (PROJECT,)
                ).fetchone()[0] == contract
                assert conn.execute(
                    "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
                ).fetchone()[0] == 0
                assert conn.execute(
                    "SELECT COUNT(*) FROM project_migrations WHERE project_id=?", (PROJECT,)
                ).fetchone()[0] == 0
            finally:
                conn.close()
        finally:
            if old is None:
                os.environ.pop("TABLEFLOW_DB", None)
            else:
                os.environ["TABLEFLOW_DB"] = old

    # 存在 project_inits 且带旧业务数据、无显式绑定：仍拒绝
    init_db = tmp_path / "with-inits-143.db"
    write_seed(init_db, _legacy_seed())
    conn = sqlite3.connect(init_db)
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents,"
            " devices, entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?,1,1,?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps([
                {"id": "dev-old", "name": "开发", "role": "dev"},
                {"id": "test-old", "name": "测试", "role": "test"},
            ], ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()
    old = os.environ.get("TABLEFLOW_DB")
    os.environ["TABLEFLOW_DB"] = str(init_db)
    try:
        c3 = open_client()
        r = _init(c3)
        assert r.status_code == 409, r.text
        assert r.json().get("error_code") == "contract_mismatch"
        conn = sqlite3.connect(init_db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == 0
            assert conn.execute(
                "SELECT COUNT(*) FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == 0
        finally:
            conn.close()
    finally:
        if old is None:
            os.environ.pop("TABLEFLOW_DB", None)
        else:
            os.environ["TABLEFLOW_DB"] = old


def test_143_explicit_migration_then_repeat_init_preserves_identity_epoch_ledger_data(env):
    db, open_client = env
    write_seed(db, _legacy_seed())
    client = open_client()
    # 未迁移前旧契约读取兼容
    table = client.get("/api/tables/t-indep/table").json()
    field_names = {f["name"] for f in table["fields"]}
    assert "验收状态" in field_names and "开发状态" not in field_names
    conn = connect_write(db)
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents,"
            " devices, entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?,1,1,?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps([
                {"id": "agent-dev-143", "name": "开发 Agent", "role": "dev"},
                {"id": "agent-test-143", "name": "测试 Agent", "role": "test"},
            ], ensure_ascii=False)),
        )
        conn.commit()
        started = project_migration.begin_migration(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
        mig = started["migration_id"]
        backup = project_migration.backup_database(db, db.with_suffix(".backup.db"))
        project_migration.apply_migration(conn, mig, backup_path=str(backup))
        binding = contract_binding.binding(conn, PROJECT)
        assert binding["contract"] == contract_binding.IDENTITY_CONTRACT
        assert binding["migration_id"] == mig
        epoch_before = binding["write_epoch"]
        ledger_before = [tuple(r) for r in conn.execute(
            "SELECT id, state, from_contract, to_contract FROM project_migrations"
            " WHERE project_id=? ORDER BY id", (PROJECT,)
        ).fetchall()]
        rows_before = [tuple(r) for r in conn.execute(
            "SELECT r.id, r.data FROM row_records r JOIN tables t ON t.id=r.table_id"
            " WHERE t.project_id=? ORDER BY r.table_id, r.id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()
    for _ in range(2):
        resp = _init(client)
        assert resp.status_code == 200, resp.text
        assert resp.json()["ready"] is True
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            binding = contract_binding.binding(conn, PROJECT)
            assert binding["contract"] == contract_binding.IDENTITY_CONTRACT
            assert binding["migration_id"] == mig
            assert binding["write_epoch"] == epoch_before
            ledger_after = [tuple(r) for r in conn.execute(
                "SELECT id, state, from_contract, to_contract FROM project_migrations"
                " WHERE project_id=? ORDER BY id", (PROJECT,)
            ).fetchall()]
            assert ledger_after == ledger_before
            rows_after = [tuple(r) for r in conn.execute(
                "SELECT r.id, r.data FROM row_records r JOIN tables t ON t.id=r.table_id"
                " WHERE t.project_id=? ORDER BY r.table_id, r.id", (PROJECT,)
            ).fetchall()]
            assert rows_after == rows_before
            assert conn.execute(
                "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == 2
            assert conn.execute(
                "SELECT COUNT(*) FROM api_keys WHERE project_id=?", (PROJECT,)
            ).fetchone()[0] == 2
        finally:
            conn.close()
