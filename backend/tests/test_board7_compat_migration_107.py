"""107-AR：board@6 兼容与 board@6→board@7 迁移回归。"""

from __future__ import annotations

import pytest

from tableflow import auth, contract_binding, management_flow, project_migration
from tableflow.db import connect_write, init_schema
from tableflow.errors import WriteError


def _db(tmp_path, contract: str = "board@6/protocol@3"):
    db = tmp_path / "board7-107.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES ('p', '项目')")
    conn.execute(
        "INSERT INTO project_contracts"
        " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
        " VALUES ('p', ?, 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
        (contract,),
    )
    conn.commit()
    return conn


def _caller(project_id: str | None = "p", *, key: bool = True, scope=None):
    return auth.Caller(
        actor="开发 Agent", key_id="k-dev" if key else None,
        auth_mode="key" if key else "agent-id", subject_id="agent-dev",
        project_id=project_id, scope=scope or ["init", "work", "delivery"],
    )


def test_107_board6_capabilities_remain_managed(tmp_path):
    conn = _db(tmp_path)
    try:
        caps = contract_binding.capabilities(conn, "p")
        assert caps["contract"] == "board@6"
        assert caps["protocol"] == "protocol@3"
        assert caps["managed"] is True
        assert "work" in caps["actions"]
    finally:
        conn.close()


def test_107_board6_valid_key_write_and_audit_epoch(tmp_path):
    conn = _db(tmp_path)
    try:
        contract_binding.enforce_write(conn, _caller(), "table.create", "p")
        conn.commit()
        assert contract_binding.binding(conn, "p")["write_epoch"] == 1
    finally:
        conn.close()


def test_107_board6_rejects_legacy_identity_and_cross_project_key(tmp_path):
    conn = _db(tmp_path)
    try:
        with pytest.raises(WriteError) as exc:
            contract_binding.enforce_write(conn, _caller(key=False), "table.create", "p")
        assert exc.value.code == "old_write_rejected"
        with pytest.raises(WriteError) as exc2:
            contract_binding.enforce_write(conn, _caller(project_id="other"), "table.create", "p")
        assert exc2.value.code == "forbidden"
        assert contract_binding.binding(conn, "p")["write_epoch"] == 0
    finally:
        conn.close()


def test_107_board6_generic_release_write_rejected(tmp_path):
    conn = _db(tmp_path)
    try:
        conn.execute(
            "INSERT INTO tables (id, project_id, name, \"order\", kind)"
            " VALUES ('p-ver', 'p', '版本管理', 1, 'board')"
        )
        fields = {"f-status": {"id": "f-status", "name": "发布状态"}}
        with pytest.raises(WriteError) as exc:
            contract_binding.reject_generic_release(
                conn, "p-ver", fields, {"f-status": "released"}, {"f-status": "planned"}
            )
        assert exc.value.code == "old_write_rejected"
    finally:
        conn.close()


def test_107_board6_to_board7_migration_capabilities_and_ledger(tmp_path):
    conn = _db(tmp_path)
    try:
        started = project_migration.begin_migration(conn, "p")
        assert started["from_contract"] == "board@6/protocol@3"
        assert started["to_contract"] == "board@7/protocol@4"
        applied = project_migration.apply_migration(conn, started["migration_id"])
        assert applied["state"] == "applied"
        binding = contract_binding.binding(conn, "p")
        assert binding["contract"] == "board@7/protocol@4"
        caps = contract_binding.capabilities(conn, "p")
        assert caps["contract"] == "board@7"
        assert caps["protocol"] == "protocol@4"
        assert caps["managed"] is True
        row = conn.execute(
            "SELECT from_contract, to_contract, state FROM project_migrations WHERE id = ?",
            (started["migration_id"],),
        ).fetchone()
        assert tuple(row) == ("board@6/protocol@3", "board@7/protocol@4", "applied")
    finally:
        conn.close()


def test_107_migration_freeze_blocks_business_and_management_writes(tmp_path):
    conn = _db(tmp_path)
    try:
        project_migration.begin_migration(conn, "p")
        with pytest.raises(WriteError) as exc:
            contract_binding.enforce_write(conn, _caller(), "table.create", "p")
        assert exc.value.code == "migration_frozen"
        with pytest.raises(WriteError) as exc2:
            management_flow.create_device(conn, "p", {"name": "新设备", "ip": "10.0.0.1"})
        assert exc2.value.code == "migration_frozen"
        assert contract_binding.binding(conn, "p")["contract"] == "board@6/protocol@3"
    finally:
        conn.close()


def test_107_rollback_without_new_writes_restores_board6(tmp_path):
    conn = _db(tmp_path)
    try:
        started = project_migration.begin_migration(conn, "p")
        project_migration.apply_migration(conn, started["migration_id"])
        rolled = project_migration.rollback_migration(conn, started["migration_id"])
        assert rolled["state"] == "rolled_back"
        binding = contract_binding.binding(conn, "p")
        assert binding["contract"] == "board@6/protocol@3"
        assert binding["explicit"] is True
    finally:
        conn.close()


def test_107_rollback_rejected_after_new_write(tmp_path):
    conn = _db(tmp_path)
    try:
        started = project_migration.begin_migration(conn, "p")
        project_migration.apply_migration(conn, started["migration_id"])
        contract_binding.enforce_write(conn, _caller(), "table.create", "p")
        conn.commit()
        with pytest.raises(WriteError) as exc:
            project_migration.rollback_migration(conn, started["migration_id"])
        assert exc.value.code == "migration_new_writes"
        assert contract_binding.binding(conn, "p")["contract"] == "board@7/protocol@4"
    finally:
        conn.close()
