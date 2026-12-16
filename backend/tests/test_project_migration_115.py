"""v1.15.0：项目契约迁移账本、冻结窗口与回退。"""

from __future__ import annotations

import pytest

from tableflow import auth, contract_binding, management_flow, project_migration
from tableflow.db import connect_write, init_schema
from tableflow.errors import WriteError


def _db(tmp_path, name: str = "migration.db"):
    db = tmp_path / name
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES ('p', '旧项目')")
    conn.commit()
    return conn, db


def _caller(project_id: str | None, *, key: bool = True, scope=None):
    return auth.Caller(
        actor="agent-a", key_id="k-test" if key else None,
        auth_mode="key" if key else "agent-id", subject_id="agent-a",
        project_id=project_id, scope=scope,
    )


def test_migration_freezes_old_project_and_blocks_all_writes(tmp_path):
    conn, _ = _db(tmp_path)
    try:
        started = project_migration.begin_migration(conn, "p")
        with pytest.raises(WriteError) as exc:
            contract_binding.enforce_write(
                conn, _caller(None, key=False), "table.create", "p"
            )
        assert exc.value.code == "migration_frozen"
        with pytest.raises(WriteError) as again:
            project_migration.begin_migration(conn, "p")
        assert again.value.status == 409
        with pytest.raises(WriteError) as management:
            management_flow.create_device(
                conn, "p", {"name": "新设备", "ip": "10.0.0.1"}
            )
        assert management.value.code == "migration_frozen"
        project_migration.abort_migration(conn, started["migration_id"], "测试中止")
        assert contract_binding.binding(conn, "p")["contract"] == project_migration.SOURCE
    finally:
        conn.close()


def test_apply_and_rollback_without_new_writes(tmp_path):
    conn, _ = _db(tmp_path, "apply.db")
    try:
        started = project_migration.begin_migration(conn, "p")
        backup = project_migration.backup_database(tmp_path / "apply.db", tmp_path / "apply-backup.db")
        assert backup.is_file()
        applied = project_migration.apply_migration(
            conn, started["migration_id"], backup_path=str(backup)
        )
        assert applied["state"] == "applied"
        assert contract_binding.binding(conn, "p")["contract"] == project_migration.TARGET
        assert contract_binding.binding(conn, "p")["write_epoch"] == 0
        rolled = project_migration.rollback_migration(conn, started["migration_id"])
        assert rolled["state"] == "rolled_back"
        assert contract_binding.binding(conn, "p")["contract"] == project_migration.SOURCE
        state = conn.execute(
            "SELECT state, backup_path FROM project_migrations WHERE id = ?",
            (started["migration_id"],),
        ).fetchone()
        assert state["state"] == "rolled_back"
        assert state["backup_path"] == str(backup)
    finally:
        conn.close()


def test_rollback_rejected_after_new_write(tmp_path):
    conn, _ = _db(tmp_path, "writes.db")
    try:
        started = project_migration.begin_migration(conn, "p")
        project_migration.apply_migration(conn, started["migration_id"])
        # 迁移完成后产生一笔合法的新契约写入：代次累加。
        contract_binding.enforce_write(conn, _caller("p"), "table.create", "p")
        conn.commit()
        assert contract_binding.binding(conn, "p")["write_epoch"] == 1
        with pytest.raises(WriteError) as exc:
            project_migration.rollback_migration(conn, started["migration_id"])
        assert exc.value.code == "migration_new_writes"
        assert contract_binding.binding(conn, "p")["contract"] == project_migration.TARGET
    finally:
        conn.close()
