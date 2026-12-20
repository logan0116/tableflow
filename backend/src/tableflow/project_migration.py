"""项目契约迁移：冻结、备份、应用、回退账本（v1.15.0 / DEP-20-BR）。

迁移发生在旧契约 → board@7/protocol@4 的版本边界（来源支持 board@5/protocol@2 与
board@6/protocol@3）。CLI 在写入冻结
后备份并改绑；服务端写守卫在冻结窗口拒绝该项目写入。应用后的新写入会累加
project_contracts.write_epoch；epoch 已变化时拒绝回退，只能用新的迁移向前修复。
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import contract_binding
from .errors import WriteError

TARGET = contract_binding.NEW_CONTRACT
SOURCE = contract_binding.LEGACY_CONTRACT
TARGETS = {contract_binding.NEW_CONTRACT, contract_binding.IDENTITY_CONTRACT}
MIGRATABLE_SOURCES = {
    contract_binding.LEGACY_CONTRACT,
    contract_binding.PREVIOUS_NEW_CONTRACT,
}
IDENTITY_SOURCES = MIGRATABLE_SOURCES | {contract_binding.NEW_CONTRACT}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _project(conn: sqlite3.Connection, project_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT id, name FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise WriteError(f"项目不存在：{project_id}", status=404)
    return row


def _count(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> int:
    return int(conn.execute(sql, params).fetchone()[0])


def preflight(
    conn: sqlite3.Connection, project_id: str, target: str = TARGET
) -> dict[str, Any]:
    """只读预检与切换前清点；不写账本、不改绑定。"""
    project = _project(conn, project_id)
    current = contract_binding.binding(conn, project_id)
    if current["contract"] == target:
        raise WriteError(f"项目 {project_id} 已经绑定 {target}，无需迁移", status=409)
    if target not in TARGETS:
        raise WriteError(f"不支持的迁移目标契约：{target}；允许 {sorted(TARGETS)}", status=409)
    allowed_sources = IDENTITY_SOURCES if target == contract_binding.IDENTITY_CONTRACT else MIGRATABLE_SOURCES
    if current["contract"] not in allowed_sources:
        raise WriteError(
            f"只支持从 {sorted(allowed_sources)} 迁移到 {target}；"
            f"当前为 {current['contract']}",
            status=409,
        )
    active = conn.execute(
        "SELECT id FROM project_migrations"
        " WHERE project_id = ? AND state = 'frozen' ORDER BY created_at DESC LIMIT 1",
        (project_id,),
    ).fetchone()
    if active is not None:
        raise WriteError(f"项目 {project_id} 已有进行中的迁移：{active['id']}", status=409)
    counts = {
        "tables": _count(conn, "SELECT COUNT(*) FROM tables WHERE project_id = ?", (project_id,)),
        "rows": _count(
            conn,
            "SELECT COUNT(*) FROM row_records r JOIN tables t ON t.id = r.table_id"
            " WHERE t.project_id = ?",
            (project_id,),
        ),
        "open_work": _count(
            conn,
            "SELECT COUNT(*) FROM work_items WHERE project_id = ? AND status != 'done'",
            (project_id,),
        ),
        "sealed_deliveries": _count(
            conn,
            "SELECT COUNT(*) FROM deliveries WHERE project_id = ? AND status = 'sealed'",
            (project_id,),
        ),
    }
    schema = [
        dict(row)
        for row in conn.execute(
            "SELECT version, name, applied_at FROM schema_migrations ORDER BY version"
        ).fetchall()
    ]
    identity_agents: list[dict[str, Any]] = []
    if target == contract_binding.IDENTITY_CONTRACT:
        from . import init_flow

        state = init_flow._load_state(conn, project_id)
        problems: list[str] = []
        for agent in state.get("agents") or []:
            role = agent.get("role")
            if role not in ("dev", "test"):
                roles = agent.get("capabilities") or []
                role = next((r for r in roles if r in ("dev", "test")), None)
            if role not in ("dev", "test"):
                problems.append(f"Agent {agent.get('id')} 缺少可识别角色")
            elif not agent.get("id"):
                problems.append("存在缺少 id 的 Agent")
            else:
                identity_agents.append({"id": agent["id"], "name": agent.get("name") or agent["id"], "role": role})
        if problems:
            raise WriteError(
                "迁移到身份契约预检失败，未自动伪造默认 Agent：" + "；".join(problems),
                status=409,
            )
    return {
        "project": {"id": project["id"], "name": project["name"]},
        "from_contract": current["contract"],
        "to_contract": target,
        "write_epoch": current["write_epoch"],
        "counts": counts,
        "schema_versions": schema,
        "identity_agents": identity_agents,
        "checked_at": now(),
    }


def begin_migration(conn: sqlite3.Connection, project_id: str, target: str = TARGET) -> dict[str, Any]:
    """在版本边界冻结项目并写迁移账本；冻结后服务端拒绝该项目写入。"""
    checked = preflight(conn, project_id, target)
    migration_id = "PM-" + secrets.token_hex(8)
    conn.execute(
        "INSERT INTO project_migrations"
        " (id, project_id, from_contract, to_contract, state, backup_path, write_epoch,"
        "  preflight, created_at)"
        " VALUES (?, ?, ?, ?, 'frozen', NULL, 0, ?, ?)",
        (
            migration_id,
            project_id,
            checked["from_contract"],
            target,
            json.dumps(checked, ensure_ascii=False, sort_keys=True),
            now(),
        ),
    )
    conn.commit()
    return {"migration_id": migration_id, "state": "frozen", **checked}


def apply_migration(
    conn: sqlite3.Connection, migration_id: str, *, backup_path: str | None = None
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM project_migrations WHERE id = ?", (migration_id,)
    ).fetchone()
    if row is None:
        raise WriteError(f"迁移不存在：{migration_id}", status=404)
    if row["state"] != "frozen":
        raise WriteError(f"迁移 {migration_id} 当前为 {row['state']}，不能应用", status=409)
    project_id = row["project_id"]
    _project(conn, project_id)
    current = contract_binding.binding(conn, project_id)
    if current["contract"] != row["from_contract"]:
        raise WriteError(
            f"项目契约已变化：期望 {row['from_contract']}，实际 {current['contract']}",
            status=409,
        )
    timestamp = now()
    if current["explicit"]:
        conn.execute(
            "UPDATE project_contracts SET contract = ?, contract_revision = 1,"
            " contract_digest = '', bound_at = ?, migration_id = ?, write_epoch = 0"
            " WHERE project_id = ?",
            (row["to_contract"], timestamp, migration_id, project_id),
        )
    else:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at,"
            "  migration_id, write_epoch)"
            " VALUES (?, ?, 1, '', ?, ?, 0)",
            (project_id, row["to_contract"], timestamp, migration_id),
        )
    if row["to_contract"] == contract_binding.IDENTITY_CONTRACT:
        from . import init_flow

        state = init_flow._load_state(conn, project_id)
        for agent in state.get("agents") or []:
            role = agent.get("role")
            if role not in ("dev", "test"):
                roles = agent.get("capabilities") or []
                role = next((r for r in roles if r in ("dev", "test")), None)
            if role not in ("dev", "test") or not agent.get("id"):
                raise WriteError(
                    f"迁移到身份契约失败：Agent {agent.get('id')} 角色不明确", status=409
                )
            conn.execute(
                "INSERT OR IGNORE INTO project_agents"
                " (id, project_id, name, role, status, created_at)"
                " VALUES (?, ?, ?, ?, 'active', ?)",
                (agent["id"], project_id, agent.get("name") or agent["id"], role, timestamp),
            )
    conn.execute(
        "UPDATE project_migrations SET state = 'applied', applied_at = ?,"
        " backup_path = ?, write_epoch = 0 WHERE id = ?",
        (timestamp, backup_path, migration_id),
    )
    conn.commit()
    return {
        "migration_id": migration_id,
        "state": "applied",
        "project_id": project_id,
        "from_contract": row["from_contract"],
        "to_contract": row["to_contract"],
        "backup_path": backup_path,
        "write_epoch": 0,
    }


def abort_migration(conn: sqlite3.Connection, migration_id: str, reason: str) -> dict[str, Any]:
    """冻结后备份/应用失败时解除冻结并留失败账本。"""
    row = conn.execute(
        "SELECT state, project_id FROM project_migrations WHERE id = ?", (migration_id,)
    ).fetchone()
    if row is None:
        raise WriteError(f"迁移不存在：{migration_id}", status=404)
    if row["state"] != "frozen":
        raise WriteError(f"迁移 {migration_id} 当前为 {row['state']}，不能中止", status=409)
    conn.execute(
        "UPDATE project_migrations SET state = 'failed', note = ? WHERE id = ?",
        (reason, migration_id),
    )
    conn.commit()
    return {"migration_id": migration_id, "state": "failed", "project_id": row["project_id"]}


def rollback_migration(conn: sqlite3.Connection, migration_id: str) -> dict[str, Any]:
    """无新写入时回退到旧契约；有新写入时拒绝，要求向前修复。"""
    row = conn.execute(
        "SELECT * FROM project_migrations WHERE id = ?", (migration_id,)
    ).fetchone()
    if row is None:
        raise WriteError(f"迁移不存在：{migration_id}", status=404)
    if row["state"] != "applied":
        raise WriteError(f"迁移 {migration_id} 当前为 {row['state']}，不能回退", status=409)
    project_id = row["project_id"]
    current = contract_binding.binding(conn, project_id)
    if current["contract"] != row["to_contract"]:
        raise WriteError(
            f"项目契约已不是这次迁移的目标：{current['contract']}", status=409
        )
    if int(current["write_epoch"]) != int(row["write_epoch"]):
        raise WriteError(
            f"项目迁移后已有新写入（epoch {current['write_epoch']}）："
            "不能回退到旧契约，请停止写入、对账后向前修复",
            status=409,
            code="migration_new_writes",
        )
    timestamp = now()
    if current["contract"] == contract_binding.IDENTITY_CONTRACT:
        conn.execute("DELETE FROM project_agents WHERE project_id = ?", (project_id,))
    if row["from_contract"] == SOURCE:
        conn.execute("DELETE FROM project_contracts WHERE project_id = ?", (project_id,))
    else:
        conn.execute(
            "UPDATE project_contracts SET contract = ?, contract_revision = 1,"
            " contract_digest = '', bound_at = ?, migration_id = NULL, write_epoch = 0"
            " WHERE project_id = ?",
            (row["from_contract"], timestamp, project_id),
        )
    conn.execute(
        "UPDATE project_migrations SET state = 'rolled_back', rolled_back_at = ? WHERE id = ?",
        (timestamp, migration_id),
    )
    conn.commit()
    return {
        "migration_id": migration_id,
        "state": "rolled_back",
        "project_id": project_id,
        "contract": row["from_contract"],
    }


def backup_database(db_path: Path, backup_path: Path) -> Path:
    """SQLite 在线备份；调用方必须在冻结窗口内调用。"""
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(db_path)
    destination = sqlite3.connect(backup_path)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    return backup_path
