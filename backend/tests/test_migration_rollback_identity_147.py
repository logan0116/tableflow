"""147-AR：连续迁移逐级回退原样恢复来源绑定身份与历史。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth, contract_binding, project_migration
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.errors import WriteError
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, skill_board

ADMIN = "admin-migration-147"


def _legacy_db(db):
    board = skill_board(
        version_indep=["042-AR"], version_dep=[], version_bugs=[],
        indep_accept="accepted",
    )
    write_seed(db, board)
    conn = connect_write(db)
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents,"
            " devices, entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?,1,1,?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps([
                {"id": "agent-dev-147", "name": "开发 Agent", "role": "dev"},
                {"id": "agent-test-147", "name": "测试 Agent", "role": "test"},
            ], ensure_ascii=False)),
        )
        conn.commit()
        conn.close()
    except Exception:
        conn.close()
        raise


def _row_snapshot(conn, project=PROJECT):
    out = []
    for row in conn.execute(
        "SELECT r.table_id, r.id, r.data FROM row_records r"
        " JOIN tables t ON t.id=r.table_id WHERE t.project_id=?"
        " ORDER BY r.table_id, r.id",
        (project,),
    ).fetchall():
        out.append((row[0], row[1], json.loads(row[2])))
    return out


def _field_names(conn, project=PROJECT):
    return {
        (r["table_id"], r["name"])
        for r in conn.execute(
            "SELECT f.table_id, f.name FROM fields f JOIN tables t ON t.id=f.table_id"
            " WHERE t.project_id=?", (project,)
        ).fetchall()
    }


def _migrate_to_8(db, tmp_path):
    conn = connect_write(db)
    try:
        p7 = project_migration.preflight(conn, PROJECT, contract_binding.NEW_CONTRACT)
        assert p7["from_contract"] == contract_binding.LEGACY_CONTRACT
        b7 = project_migration.begin_migration(conn, PROJECT, contract_binding.NEW_CONTRACT)
        project_migration.apply_migration(
            conn, b7["migration_id"],
            backup_path=str(project_migration.backup_database(db, tmp_path / "b7.db")),
        )
        binding7 = contract_binding.binding(conn, PROJECT)
        p8 = project_migration.preflight(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
        b8 = project_migration.begin_migration(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
        project_migration.apply_migration(
            conn, b8["migration_id"],
            backup_path=str(project_migration.backup_database(db, tmp_path / "b8.db")),
        )
        return conn, p7, p8, b7["migration_id"], b8["migration_id"], binding7
    except Exception:
        conn.close()
        raise


def test_147_real_5_to_7_to_8_to_7_to_5_restores_source_identity_and_history(tmp_path):
    db = tmp_path / "chain147.db"
    _legacy_db(db)
    conn = connect_write(db)
    old_rows = _row_snapshot(conn)
    old_fields = _field_names(conn)
    conn.close()
    conn, p7, p8, pm7, pm8, binding7 = _migrate_to_8(db, tmp_path)
    try:
        # 每次迁移记录保存直接来源完整绑定快照
        assert p7["source_binding"]["contract"] == contract_binding.LEGACY_CONTRACT
        assert p7["source_binding"]["explicit"] is False
        assert p7["source_contract_revision"] == 0
        assert p7["source_bound_at"] is None
        assert p7["source_migration_id"] is None
        assert p7["source_write_epoch"] == 0
        assert p8["source_binding"]["contract"] == contract_binding.NEW_CONTRACT
        assert p8["source_binding"]["explicit"] is True
        assert p8["source_binding"]["contract_revision"] == binding7["revision"]
        assert p8["source_binding"]["contract_digest"] == binding7["digest"]
        assert p8["source_binding"]["bound_at"] == binding7["bound_at"]
        assert p8["source_binding"]["migration_id"] == pm7
        assert p8["source_binding"]["write_epoch"] == binding7["write_epoch"]
        for mid, expected in ((pm7, contract_binding.LEGACY_CONTRACT),
                              (pm8, contract_binding.NEW_CONTRACT)):
            raw = conn.execute(
                "SELECT preflight FROM project_migrations WHERE id = ?", (mid,)
            ).fetchone()["preflight"]
            pre = json.loads(raw)
            assert pre["source_binding"]["contract"] == expected
            assert pre["source_binding"]["contract_revision"] is not None
            assert "contract_digest" in pre["source_binding"]
            assert "bound_at" in pre["source_binding"]
            assert "migration_id" in pre["source_binding"]
            assert "write_epoch" in pre["source_binding"]
        assert contract_binding.binding(conn, PROJECT)["migration_id"] == pm8
        # 回退 8 -> 7：原样恢复来源绑定完整身份
        rolled8 = project_migration.rollback_migration(conn, pm8)
        assert rolled8["state"] == "rolled_back"
        restored7 = contract_binding.binding(conn, PROJECT)
        assert restored7["contract"] == contract_binding.NEW_CONTRACT
        assert restored7["explicit"] is True
        assert restored7["revision"] == binding7["revision"]
        assert restored7["digest"] == binding7["digest"]
        assert restored7["bound_at"] == binding7["bound_at"]
        assert restored7["migration_id"] == pm7
        assert restored7["write_epoch"] == binding7["write_epoch"]
        assert _row_snapshot(conn) == old_rows
        assert _field_names(conn) == old_fields
        states = {
            r["id"]: (r["state"], r["rolled_back_at"])
            for r in conn.execute(
                "SELECT id, state, rolled_back_at FROM project_migrations"
                " WHERE project_id=? ORDER BY id", (PROJECT,)
            ).fetchall()
        }
        assert states[pm8][0] == "rolled_back" and states[pm8][1] is not None
        assert states[pm7][0] == "applied"
        # 继续回退 7 -> 5：原样恢复原始隐式 board@5 绑定
        rolled7 = project_migration.rollback_migration(conn, pm7)
        assert rolled7["state"] == "rolled_back"
        restored5 = contract_binding.binding(conn, PROJECT)
        assert restored5["contract"] == contract_binding.LEGACY_CONTRACT
        assert restored5["explicit"] is False
        assert restored5["revision"] == 0
        assert restored5["bound_at"] is None
        assert restored5["migration_id"] is None
        assert restored5["write_epoch"] == 0
        assert _row_snapshot(conn) == old_rows
        assert _field_names(conn) == old_fields
        rows = conn.execute(
            "SELECT id, state FROM project_migrations WHERE project_id=? ORDER BY id",
            (PROJECT,),
        ).fetchall()
        assert len(rows) == 2 and {r["state"] for r in rows} == {"rolled_back"}
    finally:
        conn.close()


def test_147_new_writes_reject_all_rollbacks_zero_write(tmp_path):
    db = tmp_path / "writes147.db"
    _legacy_db(db)
    conn, _p7, _p8, pm7, pm8, _binding7 = _migrate_to_8(db, tmp_path)
    try:
        # 迁移后发生一次真实业务写入（代次增加）
        contract_binding.enforce_write(
            conn,
            auth.Caller(
                actor="agent-dev-147", key_id="k-test", auth_mode="key",
                subject_id="agent-dev-147", project_id=PROJECT,
                scope=["init", "work", "delivery"],
            ),
            "table.create",
            PROJECT,
        )
        conn.commit()
        binding = contract_binding.binding(conn, PROJECT)
        assert binding["write_epoch"] >= 1
        before = {
            "binding": dict(conn.execute(
                "SELECT * FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()),
            "rows": _row_snapshot(conn),
            "fields": _field_names(conn),
            "migrations": [tuple(r) for r in conn.execute(
                "SELECT id, state, from_contract, to_contract FROM project_migrations"
                " WHERE project_id=? ORDER BY id", (PROJECT,)
            ).fetchall()],
        }
        for mid in (pm8, pm7):
            with pytest.raises(WriteError) as exc:
                project_migration.rollback_migration(conn, mid)
            assert exc.value.code == "migration_new_writes"
        after = {
            "binding": dict(conn.execute(
                "SELECT * FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()),
            "rows": _row_snapshot(conn),
            "fields": _field_names(conn),
            "migrations": [tuple(r) for r in conn.execute(
                "SELECT id, state, from_contract, to_contract FROM project_migrations"
                " WHERE project_id=? ORDER BY id", (PROJECT,)
            ).fetchall()],
        }
        assert after == before
    finally:
        conn.close()


def test_147_identity_mismatch_missing_repeat_and_atomic_and_audit(tmp_path, monkeypatch):
    db = tmp_path / "errors147.db"
    _legacy_db(db)
    conn, _p7, _p8, pm7, pm8, _binding7 = _migrate_to_8(db, tmp_path)
    # 事务失败回滚：模拟更新迁移记录状态失败
    conn.execute(
        "CREATE TRIGGER fail_rollback BEFORE UPDATE ON project_migrations"
        " WHEN NEW.state = 'rolled_back' BEGIN SELECT RAISE(ABORT, 'boom-147'); END"
    )
    conn.commit()
    binding_before = dict(conn.execute(
        "SELECT * FROM project_contracts WHERE project_id=?", (PROJECT,)
    ).fetchone())
    rows_before = _row_snapshot(conn)
    fields_before = _field_names(conn)
    with pytest.raises(sqlite3.Error):
        project_migration.rollback_migration(conn, pm8)
    assert dict(conn.execute(
        "SELECT * FROM project_contracts WHERE project_id=?", (PROJECT,)
    ).fetchone()) == binding_before
    assert _row_snapshot(conn) == rows_before
    assert _field_names(conn) == fields_before
    assert conn.execute(
        "SELECT state FROM project_migrations WHERE id=?", (pm8,)
    ).fetchone()["state"] == "applied"
    conn.execute("DROP TRIGGER fail_rollback")
    conn.commit()
    conn.close()

    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    headers = {"X-Admin-Token": ADMIN, "X-Origin": "human-request"}

    def snap():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        try:
            return {
                "binding": dict(c.execute(
                    "SELECT * FROM project_contracts WHERE project_id=?", (PROJECT,)
                ).fetchone()),
                "rows": _row_snapshot(c),
                "fields": _field_names(c),
                "migrations": [tuple(r) for r in c.execute(
                    "SELECT id, state, from_contract, to_contract, applied_at, rolled_back_at"
                    " FROM project_migrations WHERE project_id=? ORDER BY id", (PROJECT,)
                ).fetchall()],
                "audit": c.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0],
            }
        finally:
            c.close()

    with TestClient(app) as client:
        # 身份错配
        c = sqlite3.connect(db)
        c.execute(
            "UPDATE project_contracts SET migration_id='PM-other' WHERE project_id=?",
            (PROJECT,),
        )
        c.commit()
        c.close()
        before = snap()
        bad = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/{pm8}/rollback",
            json={}, headers=headers,
        )
        assert bad.status_code == 409, bad.text
        assert bad.json()["error_code"] == "migration_identity_mismatch"
        after = snap()
        assert after["binding"] == before["binding"]
        assert after["rows"] == before["rows"] and after["fields"] == before["fields"]
        assert after["migrations"] == before["migrations"]
        assert after["audit"] == before["audit"] + 1
        c = sqlite3.connect(db)
        c.execute(
            "UPDATE project_contracts SET migration_id=? WHERE project_id=?",
            (pm8, PROJECT),
        )
        c.commit()
        c.close()
        # 不存在迁移
        before = snap()
        missing = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/PM-missing-147/rollback",
            json={}, headers=headers,
        )
        assert missing.status_code == 404, missing.text
        after = snap()
        assert after["binding"] == before["binding"]
        assert after["migrations"] == before["migrations"]
        assert after["audit"] == before["audit"] + 1
        # 重复回退已 rolled_back 记录
        ok = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/{pm8}/rollback",
            json={}, headers=headers,
        )
        assert ok.status_code == 200, ok.text
        before = snap()
        repeated = client.post(
            f"/api/admin/projects/{PROJECT}/contract-migration/{pm8}/rollback",
            json={}, headers=headers,
        )
        assert repeated.status_code == 409, repeated.text
        after = snap()
        assert after["binding"] == before["binding"]
        assert after["rows"] == before["rows"] and after["fields"] == before["fields"]
        assert after["migrations"] == before["migrations"]
        assert after["audit"] == before["audit"] + 1
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        try:
            audits = [dict(r) for r in c.execute(
                "SELECT * FROM write_audit ORDER BY id DESC LIMIT 3"
            ).fetchall()]
            for item in audits:
                blob = json.dumps(item, ensure_ascii=False)
                assert "tfk_" not in blob and ADMIN not in blob
                assert "X-Admin-Token" not in blob and "Authorization" not in blob
        finally:
            c.close()


def test_147_repeat_init_preserves_migration_identity_epoch_ledger_and_rows(tmp_path, monkeypatch):
    db = tmp_path / "repeat147.db"
    _legacy_db(db)
    conn, _p7, _p8, pm7, pm8, _binding7 = _migrate_to_8(db, tmp_path)
    binding_before = contract_binding.binding(conn, PROJECT)
    ledger_before = [tuple(r) for r in conn.execute(
        "SELECT id, state, from_contract, to_contract FROM project_migrations"
        " WHERE project_id=? ORDER BY id", (PROJECT,)
    ).fetchall()]
    rows_before = _row_snapshot(conn)
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    headers = {"X-Admin-Token": ADMIN}
    with TestClient(app) as client:
        # 连续迁移到 board@8 后重复初始化：保留身份/代次/账本/业务行，补齐/复用 Agent/Key
        for _ in range(2):
            resp = client.post(
                f"/api/admin/projects/{PROJECT}/identity/init",
                json={}, headers=headers,
            )
            assert resp.status_code == 200, resp.text
            c = sqlite3.connect(db)
            c.row_factory = sqlite3.Row
            try:
                binding = contract_binding.binding(c, PROJECT)
                assert binding["contract"] == contract_binding.IDENTITY_CONTRACT
                assert binding["migration_id"] == pm8
                assert binding["write_epoch"] == binding_before["write_epoch"]
                ledger = [tuple(r) for r in c.execute(
                    "SELECT id, state, from_contract, to_contract FROM project_migrations"
                    " WHERE project_id=? ORDER BY id", (PROJECT,)
                ).fetchall()]
                assert ledger == ledger_before
                assert _row_snapshot(c) == rows_before
                assert c.execute(
                    "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
                ).fetchone()[0] == 2
                assert c.execute(
                    "SELECT COUNT(*) FROM api_keys WHERE project_id=?", (PROJECT,)
                ).fetchone()[0] == 2
            finally:
                c.close()
        # 回退到 board@7 后重复初始化被旧项目保护拒绝，身份/账本/字段/行保持
        c = connect_write(db)
        try:
            project_migration.rollback_migration(c, pm8)
            binding7 = contract_binding.binding(c, PROJECT)
            rows7 = _row_snapshot(c)
            ledger7 = [tuple(r) for r in c.execute(
                "SELECT id, state FROM project_migrations WHERE project_id=? ORDER BY id",
                (PROJECT,),
            ).fetchall()]
        finally:
            c.close()
        for _ in range(2):
            resp = client.post(
                f"/api/admin/projects/{PROJECT}/identity/init",
                json={}, headers=headers,
            )
            assert resp.status_code == 409, resp.text
            assert resp.json().get("error_code") == "contract_mismatch"
            c = sqlite3.connect(db)
            c.row_factory = sqlite3.Row
            try:
                assert contract_binding.binding(c, PROJECT) == binding7
                assert _row_snapshot(c) == rows7
                assert [tuple(r) for r in c.execute(
                    "SELECT id, state FROM project_migrations WHERE project_id=? ORDER BY id",
                    (PROJECT,),
                ).fetchall()] == ledger7
            finally:
                c.close()
        # 继续回退到 board@5 后重复初始化仍拒绝且保留隐式旧绑定与全部历史
        c = connect_write(db)
        try:
            project_migration.rollback_migration(c, pm7)
            binding5 = contract_binding.binding(c, PROJECT)
            rows5 = _row_snapshot(c)
            ledger5 = [tuple(r) for r in c.execute(
                "SELECT id, state FROM project_migrations WHERE project_id=? ORDER BY id",
                (PROJECT,),
            ).fetchall()]
        finally:
            c.close()
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers=headers,
        )
        assert resp.status_code == 409, resp.text
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        try:
            assert contract_binding.binding(c, PROJECT) == binding5
            assert binding5["explicit"] is False
            assert _row_snapshot(c) == rows5
            assert [tuple(r) for r in c.execute(
                "SELECT id, state FROM project_migrations WHERE project_id=? ORDER BY id",
                (PROJECT,),
            ).fetchall()] == ledger5
            assert len(ledger5) == 2 and {row[1] for row in ledger5} == {"rolled_back"}
        finally:
            c.close()
