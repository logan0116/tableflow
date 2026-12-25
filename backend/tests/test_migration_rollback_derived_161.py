"""161-AR：连续迁移逐级回退恢复计算字段/派生数据、业务接口验证与失败零写入。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth, calculation, contract_binding, project_migration
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.errors import WriteError
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, VERSION, skill_board

ADMIN = "admin-migration-161"


def _legacy_board():
    board = skill_board(
        version_indep=["042-AR", "042-BR"],
        version_dep=["DEP-1", "DEP-2"],
        version_bugs=["BUG-1"],
        indep_accept="accepted",
    )
    project = board["projects"][0]
    tables = {t["id"]: t for t in project["tables"]}
    indep = tables["t-indep"]
    indep["rows"].append({
        "id": "042-BR",
        "values": {
            "i-id": "042-BR", "i-clause": "US", "i-dir": "specs/042",
            "i-scen": 1, "i-accept": "accepted", "i-constitution": "",
            "i-evidence": "", "i-plan": "todo", "i-task": "todo", "i-implement": "todo",
            **{f"i-stage-{i}": "todo" for i in range(5)},
        },
    })
    dep = tables["t-dep"]
    for idx, rid in enumerate(("DEP-1", "DEP-2"), start=1):
        dep["rows"].append({
            "id": rid,
            "values": {
                "d-id": rid, "d-clause": "条款", "d-specs": ["042-AR"],
                "d-regress": "passed", "d-evidence": "历史证据", "d-rest": "",
            },
        })
    bug = tables["t-bug"]
    bug["rows"].append({
        "id": "BUG-1",
        "values": {
            "b-id": "BUG-1", "b-title": "历史缺陷", "b-status": "closed",
            "b-evidence": "历史复现证据", "b-rest": "", "b-found": [VERSION],
            "b-severity": "major", "b-source": "test", "b-cases": [],
            "b-specs": [], "b-fixed-ver": [], "b-unit": "pass",
        },
    })
    # board@7/board@5 旧模板计算字段：按旧验收/回归/状态判定（1/1, true）
    ver_fields = tables["t-ver"]["fields"]
    extra = [
        ("v-spec-ratio", "独立需求已完成/总数", "computed", {
            "kind": "ratio", "source": "v-indep",
            "where": {"field_id": "i-accept", "equals": "accepted"},
        }),
        ("v-spec-done", "独立需求是否完成", "computed", {
            "kind": "rollup", "source": "v-indep", "field_id": "i-accept",
            "aggregate": "all", "equals": "accepted",
            "true_label": "是", "false_label": "否",
        }),
        ("v-change-ratio", "依赖需求已完成/总数", "computed", {
            "kind": "ratio", "source": "v-dep",
            "where": {"field_id": "d-regress", "equals": "passed"},
        }),
        ("v-change-done", "依赖需求是否完成", "computed", {
            "kind": "rollup", "source": "v-dep", "field_id": "d-regress",
            "aggregate": "all", "equals": "passed",
            "true_label": "是", "false_label": "否",
        }),
        ("v-bug-ratio", "Bug已修复/总数", "computed", {
            "kind": "ratio", "source": "v-bug",
            "where": {"field_id": "b-status", "equals": "closed"},
        }),
        ("v-bug-clear", "Bug是否清空", "computed", {
            "kind": "rollup", "source": "v-bug", "field_id": "b-status",
            "aggregate": "all", "equals": "closed",
            "true_label": "是", "false_label": "否",
        }),
    ]
    for offset, (fid, name, ftype, options) in enumerate(extra):
        ver_fields.append({
            "id": fid, "name": name, "type": ftype, "options": options,
            "order": 40 + offset, "visible": 1,
        })
    return board


def _prepare_db(db, monkeypatch=None):
    write_seed(db, _legacy_board())
    conn = connect_write(db)
    conn.execute(
        "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents,"
        " devices, entries, isolation, defaults, settings, updated_at, updated_by)"
        " VALUES (?,1,1,?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
        (PROJECT, json.dumps([
            {"id": "agent-dev-161", "name": "开发 Agent", "role": "dev"},
            {"id": "agent-test-161", "name": "测试 Agent", "role": "test"},
        ], ensure_ascii=False)),
    )
    conn.commit()
    calculation.recompute_for_write(conn, "t-ver", actor="admin", origin="human-request")
    conn.commit()
    return conn


def _row_data(conn, table_id, row_id):
    raw = conn.execute(
        "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
    ).fetchone()
    return json.loads(raw[0]) if raw else None


def _computed(conn, table_id, row_id):
    return {
        row["field_id"]: json.loads(row["value"]) if row["value"] is not None else None
        for row in conn.execute(
            "SELECT field_id, value FROM computed_values WHERE table_id=? AND row_id=?",
            (table_id, row_id),
        ).fetchall()
    }


def _snapshot(conn, project=PROJECT):
    return {
        "binding": dict(conn.execute(
            "SELECT * FROM project_contracts WHERE project_id=?", (project,)
        ).fetchone()) if conn.execute(
            "SELECT 1 FROM project_contracts WHERE project_id=?", (project,)
        ).fetchone() else None,
        "rows": [
            (r["table_id"], r["id"], json.loads(r["data"]))
            for r in conn.execute(
                "SELECT r.table_id, r.id, r.data FROM row_records r"
                " JOIN tables t ON t.id=r.table_id WHERE t.project_id=?"
                " ORDER BY r.table_id, r.id", (project,)
            ).fetchall()
        ],
        "fields": [
            (r["id"], r["name"], r["type"], r["options"], r["order"])
            for r in conn.execute(
                "SELECT f.id, f.name, f.type, f.options, f.\"order\" FROM fields f"
                " JOIN tables t ON t.id=f.table_id WHERE t.project_id=?"
                " ORDER BY f.id", (project,)
            ).fetchall()
        ],
        "computed": [
            (r["table_id"], r["row_id"], r["field_id"], r["value"])
            for r in conn.execute(
                "SELECT c.table_id, c.row_id, c.field_id, c.value FROM computed_values c"
                " JOIN tables t ON t.id=c.table_id WHERE t.project_id=?"
                " ORDER BY c.table_id, c.row_id, c.field_id", (project,)
            ).fetchall()
        ],
        "migrations": [
            tuple(r) for r in conn.execute(
                "SELECT id, state, from_contract, to_contract, backup_path, write_epoch"
                " FROM project_migrations WHERE project_id=? ORDER BY id", (project,)
            ).fetchall()
        ],
    }


def _migrate_to_8(conn, db, tmp_path):
    project_migration.preflight(conn, PROJECT, contract_binding.NEW_CONTRACT)
    b7 = project_migration.begin_migration(conn, PROJECT, contract_binding.NEW_CONTRACT)
    project_migration.apply_migration(
        conn, b7["migration_id"], backup_path=str(project_migration.backup_database(db, tmp_path / "b7.db"))
    )
    project_migration.preflight(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
    b8 = project_migration.begin_migration(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
    project_migration.apply_migration(
        conn, b8["migration_id"], backup_path=str(project_migration.backup_database(db, tmp_path / "b8.db"))
    )
    return b7["migration_id"], b8["migration_id"]


def test_161_continuous_5_7_8_7_5_rollback_restores_computed_fields_via_business_api(tmp_path, monkeypatch):
    db = tmp_path / "chain161.db"
    conn = _prepare_db(db)
    baseline_rows = _snapshot(conn)
    assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
    assert _computed(conn, "t-ver", VERSION)["v-spec-done"] is True
    assert _computed(conn, "t-ver", VERSION)["v-change-ratio"] == "2/2"
    assert _computed(conn, "t-ver", VERSION)["v-bug-ratio"] == "1/1"
    pm7, pm8 = _migrate_to_8(conn, db, tmp_path)
    # 7→8 迁移后：旧 accepted→开发 done（历史测试状态 na 只读保留）；BUG-v1.23.39-01 需求完成按开发 done，派生值保持 2/2
    assert contract_binding.binding(conn, PROJECT)["migration_id"] == pm8
    assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"].endswith("/2")
    assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
    assert _computed(conn, "t-ver", VERSION)["v-spec-done"] is True
    assert _computed(conn, "t-ver", VERSION)["v-change-ratio"] == "2/2"
    conn.close()

    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        # 迁移后通过业务读取接口看到 board@8 派生值
        row8 = client.get(f"/api/tables/t-ver/rows/{VERSION}").json()["row"]["values"]
        assert row8["v-spec-ratio"] == "2/2"
        assert row8["v-spec-done"] is True
        assert row8["v-change-ratio"] == "2/2"
        fields8 = {f["name"] for f in client.get("/api/tables/t-indep/table").json()["fields"]}
        assert "测试状态" in fields8 and "验收状态" not in fields8
        # 回退 8→7：绑定/原始值/计算字段全部恢复，账本保留并标记 rolled_back
        conn = connect_write(db)
        try:
            assert project_migration.rollback_migration(conn, pm8)["state"] == "rolled_back"
            assert contract_binding.binding(conn, PROJECT)["contract"] == contract_binding.NEW_CONTRACT
            assert contract_binding.binding(conn, PROJECT)["migration_id"] == pm7
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
            assert _computed(conn, "t-ver", VERSION)["v-spec-done"] is True
            assert _computed(conn, "t-ver", VERSION)["v-change-ratio"] == "2/2"
            assert _computed(conn, "t-ver", VERSION)["v-bug-ratio"] == "1/1"
            assert _row_data(conn, "t-indep", "042-AR")["i-accept"] == "accepted"
        finally:
            conn.close()
        row7 = client.get(f"/api/tables/t-ver/rows/{VERSION}").json()["row"]["values"]
        assert row7["v-spec-ratio"] == "2/2"
        assert row7["v-spec-done"] is True
        assert row7["v-change-ratio"] == "2/2"
        fields7 = {f["name"] for f in client.get("/api/tables/t-indep/table").json()["fields"]}
        assert "验收状态" in fields7 and "测试状态" not in fields7
        # 继续回退 7→5：旧契约绑定/原始字段/计算派生仍为初始真实值，旧契约读取正常
        conn = connect_write(db)
        try:
            assert project_migration.rollback_migration(conn, pm7)["state"] == "rolled_back"
            binding5 = contract_binding.binding(conn, PROJECT)
            assert binding5["contract"] == contract_binding.LEGACY_CONTRACT
            assert binding5["explicit"] is False
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
            assert _computed(conn, "t-ver", VERSION)["v-spec-done"] is True
            assert _computed(conn, "t-ver", VERSION)["v-change-ratio"] == "2/2"
            assert _computed(conn, "t-ver", VERSION)["v-bug-ratio"] == "1/1"
            states = {
                r["id"]: r["state"] for r in conn.execute(
                    "SELECT id, state FROM project_migrations WHERE project_id=?", (PROJECT,)
                ).fetchall()
            }
            assert states == {pm7: "rolled_back", pm8: "rolled_back"}
            assert _snapshot(conn)["rows"] == baseline_rows["rows"]
            assert _snapshot(conn)["fields"] == baseline_rows["fields"]
        finally:
            conn.close()
        row5 = client.get(f"/api/tables/t-ver/rows/{VERSION}").json()["row"]["values"]
        assert row5["v-spec-ratio"] == "2/2"
        assert row5["v-spec-done"] is True
        assert row5["v-change-ratio"] == "2/2"
        assert row5["v-bug-ratio"] == "1/1"
        row_indep = client.get("/api/tables/t-indep/rows/042-AR").json()["row"]["values"]
        assert row_indep["i-accept"] == "accepted"
        # 连续回退后重新向前迁移 5→7→8：每一步计算派生恢复/重算正确、账本历史保留
        conn = connect_write(db)
        try:
            pm7b, pm8b = _migrate_to_8(conn, db, tmp_path)
            assert contract_binding.binding(conn, PROJECT)["migration_id"] == pm8b
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
            assert _computed(conn, "t-ver", VERSION)["v-spec-done"] is True
            ledger = conn.execute(
                "SELECT id, state FROM project_migrations WHERE project_id=? ORDER BY id",
                (PROJECT,),
            ).fetchall()
            assert len(ledger) == 4
            states = {row["id"]: row["state"] for row in ledger}
            assert states[pm7] == states[pm8] == "rolled_back"
            assert states[pm7b] == states[pm8b] == "applied"
        finally:
            conn.close()
        row8b = client.get(f"/api/tables/t-ver/rows/{VERSION}").json()["row"]["values"]
        assert row8b["v-spec-ratio"] == "2/2"
        assert row8b["v-spec-done"] is True


def test_161_new_writes_reject_rollback_zero_write(tmp_path):
    db = tmp_path / "writes161.db"
    conn = _prepare_db(db)
    pm7, pm8 = _migrate_to_8(conn, db, tmp_path)
    try:
        # 迁移后发生真实业务写入：write_epoch 增加
        contract_binding.enforce_write(
            conn,
            auth.Caller(
                actor="agent-dev-161", key_id="k-test", auth_mode="key",
                subject_id="agent-dev-161", project_id=PROJECT, scope=["init", "work", "delivery"],
            ),
            "table.create", PROJECT,
        )
        conn.commit()
        before = _snapshot(conn)
        for mid in (pm8, pm7):
            with pytest.raises(WriteError) as exc:
                project_migration.rollback_migration(conn, mid)
            assert exc.value.code == "migration_new_writes"
            assert _snapshot(conn) == before
            # 计算字段/派生值保持迁移后现状，不先回退部分值
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
    finally:
        conn.close()


def test_161_failed_rollback_atomic_audit_and_retry(tmp_path, monkeypatch):
    db = tmp_path / "fail161.db"
    conn = _prepare_db(db)
    pm7, pm8 = _migrate_to_8(conn, db, tmp_path)
    before = _snapshot(conn)
    # 注入回退双状态字段删除阶段失败：核对整事务回滚（绑定/字段/行/计算值/账本全部不变）
    conn.execute(
        "CREATE TRIGGER fail_161 BEFORE DELETE ON fields"
        " WHEN OLD.name = '测试状态'"
        " BEGIN SELECT RAISE(ABORT, 'boom-161'); END"
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    headers = {"X-Admin-Token": ADMIN, "X-Origin": "human-request"}
    with TestClient(app) as client:
        audit_before = sqlite3.connect(db).execute("SELECT COUNT(*) FROM write_audit").fetchone()[0]
        failed = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/{pm8}/rollback",
            json={}, headers=headers,
        )
        assert failed.status_code == 409, failed.text
        assert failed.json()["result"] == "failed"
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            assert conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0] == audit_before + 1
            last = conn.execute(
                "SELECT * FROM write_audit ORDER BY id DESC LIMIT 1"
            ).fetchone()
            assert last["action"] == "contract.migration.rollback"
            assert last["result"] == "failed"
            blob = json.dumps(dict(last), ensure_ascii=False)
            assert "tfk_" not in blob and ADMIN not in blob
            after = _snapshot(conn)
            assert after["binding"] == before["binding"]
            assert after["rows"] == before["rows"]
            assert after["fields"] == before["fields"]
            assert after["computed"] == before["computed"]
            assert after["migrations"] == before["migrations"]
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
            conn.execute("DROP TRIGGER fail_161")
            conn.commit()
        finally:
            conn.close()
        ok = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/{pm8}/rollback",
            json={}, headers=headers,
        )
        assert ok.status_code == 200, ok.text
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
            assert _computed(conn, "t-ver", VERSION)["v-spec-done"] is True
        finally:
            conn.close()
        repeated = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/{pm8}/rollback",
            json={}, headers=headers,
        )
        assert repeated.status_code == 409, repeated.text
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
            snap = _snapshot(conn)
            states = {row[0]: row[1] for row in snap["migrations"]}
            assert states[pm8] == "rolled_back"
            assert states[pm7] == "applied"
        finally:
            conn.close()


def test_161_missing_corrupt_snapshot_and_mismatch_reject_zero_write(tmp_path):
    db = tmp_path / "snap161.db"
    conn = _prepare_db(db)
    pm7, pm8 = _migrate_to_8(conn, db, tmp_path)
    try:
        raw = conn.execute(
            "SELECT preflight FROM project_migrations WHERE id=?", (pm8,)
        ).fetchone()["preflight"]
        before = _snapshot(conn)
        # 来源快照损坏（JSON 非法/缺失）拒绝回退、零写入
        for bad in ("{not-json", "{}", json.dumps({"source_binding": {}})):
            conn.execute("UPDATE project_migrations SET preflight=? WHERE id=?", (bad, pm8))
            conn.commit()
            before = _snapshot(conn)
            with pytest.raises(WriteError) as exc:
                project_migration.rollback_migration(conn, pm8)
            assert exc.value.code == "migration_snapshot_invalid"
            assert _snapshot(conn) == before
            assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
        conn.execute("UPDATE project_migrations SET preflight=? WHERE id=?", (raw, pm8))
        conn.commit()
        # 身份错配：拒绝且零写入
        conn.execute("UPDATE project_contracts SET migration_id='PM-other' WHERE project_id=?", (PROJECT,))
        conn.commit()
        before = _snapshot(conn)
        with pytest.raises(WriteError) as exc2:
            project_migration.rollback_migration(conn, pm8)
        assert exc2.value.code == "migration_identity_mismatch"
        assert _snapshot(conn) == before
        conn.execute("UPDATE project_contracts SET migration_id=? WHERE project_id=?", (pm8, PROJECT))
        conn.commit()
        # 跨级回退：先请求仍 applied 的 pm7 被拒绝且零写入
        before = _snapshot(conn)
        with pytest.raises(WriteError) as exc3:
            project_migration.rollback_migration(conn, pm7)
        assert exc3.value.status == 409
        assert _snapshot(conn) == before
        # 正常回退后重复回退已 rolled_back 记录严格拒绝零写入
        assert project_migration.rollback_migration(conn, pm8)["state"] == "rolled_back"
        before2 = _snapshot(conn)
        with pytest.raises(WriteError) as exc4:
            project_migration.rollback_migration(conn, pm8)
        assert exc4.value.status == 409
        assert _snapshot(conn) == before2
        assert _computed(conn, "t-ver", VERSION)["v-spec-ratio"] == "2/2"
    finally:
        conn.close()
