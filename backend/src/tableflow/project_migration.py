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



DUAL_DEV_ENUM = ["pending", "doing", "done", "rejected", "dropped"]
DUAL_TEST_ENUM = ["pending", "doing", "passed", "failed", "na"]
DUAL_TABLE_SPECS = {
    "独立规格需求": {
        "old_name": "验收状态",
        "dev_name": "开发状态",
        "old_key_guess": "i-acceptance",
        "mapping": {
            "pending": ("pending", "pending"),
            "accepted": ("done", "na"),
            "rejected": ("rejected", "pending"),
            "dropped": ("dropped", "pending"),
        },
    },
    "依赖变更需求": {
        "old_name": "回归状态",
        "dev_name": "开发状态",
        "old_key_guess": "d-regress",
        "mapping": {
            "todo": ("pending", "pending"),
            "doing": ("doing", "pending"),
            "passed": ("done", "na"),
            "failed": ("doing", "pending"),
        },
    },
    "缺陷": {
        "old_name": "状态",
        "dev_name": "开发状态",
        "old_key_guess": "b-status",
        "mapping": {
            "open": ("pending", "pending"),
            "fixing": ("doing", "pending"),
            "verifying": ("done", "pending"),
            "closed": ("done", "passed"),
        },
    },
}
DUAL_REASON_FIELDS = ("证据", "阶段证据", "剩余事项", "放弃理由", "理由", "备注")
NA_ADJUDICATION_FIELDS = (
    ("na-reason", "测试不适用理由"),
    ("na-adjudicator", "测试裁决人"),
    ("na-evidence", "测试证据"),
)


def _dual_options(items: list[str]) -> str:
    return json.dumps(
        {
            "items": [
                {"value": value, "label": value}
                for value in items
            ],
            "constraints": {"required": True},
            "default": "pending",
        },
        ensure_ascii=False,
    )


def _dual_migration_plan(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """117：识别旧三表状态字段并给出确定性迁移计划；未知值拒绝预检。"""
    plan: list[dict[str, Any]] = []
    problems: list[str] = []
    for table in conn.execute(
        "SELECT id, name FROM tables WHERE project_id = ?", (project_id,)
    ).fetchall():
        spec = DUAL_TABLE_SPECS.get(table["name"])
        if spec is None:
            continue
        field_rows = conn.execute(
            'SELECT id, name, type, options, "order" FROM fields WHERE table_id = ? ORDER BY "order"',
            (table["id"],),
        ).fetchall()
        by_name = {row["name"]: row for row in field_rows}
        if "开发状态" in by_name and "测试状态" in by_name:
            continue
        old_field = by_name.get(spec["old_name"])
        if old_field is None:
            continue
        rows_plan = []
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ? ORDER BY id",
            (table["id"],),
        ).fetchall():
            try:
                data = json.loads(row["data"]) or {}
            except ValueError:
                data = {}
            old_value = data.get(old_field["id"])
            if old_value not in spec["mapping"]:
                problems.append(
                    f"{table['name']}/{row['id']} 旧{spec['old_name']}值不可迁移：{old_value!r}"
                )
                continue
            dev_value, test_value = spec["mapping"][old_value]
            rows_plan.append({
                "row_id": row["id"],
                "old_value": old_value,
                "dev": dev_value,
                "test": test_value,
                "old_data": data,
            })
        test_field_id = f"{table['id']}-test-status"
        existing = conn.execute(
            "SELECT 1 FROM fields WHERE id = ?", (test_field_id,)
        ).fetchone()
        if existing is not None:
            problems.append(f"{table['name']} 测试状态字段 id 冲突：{test_field_id}")
        na_fields = []
        for suffix, name in NA_ADJUDICATION_FIELDS:
            field_id = f"{table['id']}-{suffix}"
            if conn.execute("SELECT 1 FROM fields WHERE id = ?", (field_id,)).fetchone() is not None:
                problems.append(f"{table['name']} 字段 id 冲突：{field_id}")
                continue
            na_fields.append({"id": field_id, "name": name})
        plan.append({
            "table_id": table["id"],
            "table_name": table["name"],
            "old_field_id": old_field["id"],
            "old_field_name": spec["old_name"],
            "old_field_options": old_field["options"],
            "dev_field_id": old_field["id"],
            "test_field_id": test_field_id,
            "test_field_order": int(old_field["order"] or 0) + 1,
            "na_fields": na_fields,
            "rows": rows_plan,
        })
    return {"tables": plan, "problems": problems}


def _replace_option(value: Any, old_id: str, new_id: str) -> Any:
    if isinstance(value, str):
        return new_id if value == old_id else value
    if isinstance(value, list):
        return [_replace_option(item, old_id, new_id) for item in value]
    if isinstance(value, dict):
        return {key: _replace_option(item, old_id, new_id) for key, item in value.items()}
    return value


def _apply_dual_migration(
    conn: sqlite3.Connection, project_id: str, migration_id: str = ""
) -> dict[str, Any]:
    """117：应用双状态字段与历史值映射；由迁移事务统一提交/失败回滚。"""
    plan = _dual_migration_plan(conn, project_id)
    if plan["problems"]:
        raise WriteError("迁移到 board@8 双状态预检失败：" + "；".join(plan["problems"]), status=409)
    table_ids = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM tables WHERE project_id = ?", (project_id,)).fetchall()
    }
    for table in plan["tables"]:
        table_id = table["table_id"]
        old_fid = table["old_field_id"]
        test_fid = table["test_field_id"]
        conn.execute(
            "UPDATE fields SET name = '开发状态', options = ? WHERE id = ?",
            (_dual_options(DUAL_DEV_ENUM), old_fid),
        )
        order_value = table["test_field_order"]
        na_fields = table.get("na_fields") or []
        shift = 1 + len(na_fields)
        conn.execute(
            'UPDATE fields SET "order" = "order" + ? WHERE table_id = ? AND "order" >= ?',
            (shift, table_id, order_value),
        )
        conn.execute(
            'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
            " VALUES (?, ?, '测试状态', 'enum', ?, ?, 1)",
            (test_fid, table_id, _dual_options(DUAL_TEST_ENUM), order_value),
        )
        for offset, na_field in enumerate(na_fields, start=1):
            conn.execute(
                'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
                " VALUES (?, ?, ?, 'text', NULL, ?, 1)",
                (na_field["id"], table_id, na_field["name"], order_value + offset),
            )
        for row_plan in table["rows"]:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
                (table_id, row_plan["row_id"]),
            ).fetchone()
            data = json.loads(row["data"]) or {}
            data[old_fid] = row_plan["dev"]
            data[test_fid] = row_plan["test"]
            if row_plan["test"] == "na":
                text_fields = {
                    f["name"]: f["id"]
                    for f in conn.execute(
                        'SELECT id, name FROM fields WHERE table_id = ?', (table_id,)
                    ).fetchall()
                }
                note = (
                    f"迁移说明：历史未记录测试状态，旧{table['old_field_name']}="
                    f"{row_plan['old_value']}，按 110-AR 映射为 na"
                    + (f"（迁移 {migration_id}）" if migration_id else "")
                )
                placed = False
                for name in DUAL_REASON_FIELDS:
                    fid = text_fields.get(name)
                    if fid:
                        current = str(data.get(fid) or "").strip()
                        data[fid] = (current + "\n" + note).strip() if current else note
                        placed = True
                        break
                if not placed:
                    data["迁移说明"] = note
                na_values = {
                    "测试不适用理由": note,
                    "测试裁决人": "迁移映射（历史记录）",
                    "测试证据": f"旧{table['old_field_name']}={row_plan['old_value']}（迁移前历史状态）",
                }
                for na_field in na_fields:
                    fid = text_fields.get(na_field["name"])
                    if fid:
                        data[fid] = na_values.get(na_field["name"], note)
            conn.execute(
                "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                (json.dumps(data, ensure_ascii=False), table_id, row_plan["row_id"]),
            )
    # 更新项目内对其他表字段 options 的引用（计算/关联状态字段）
    plans_by_name = {table["table_name"]: table for table in plan["tables"]}
    for field in conn.execute(
        "SELECT f.id, f.table_id, f.name, f.options, t.name AS table_name FROM fields f"
        " JOIN tables t ON t.id = f.table_id WHERE t.project_id = ?",
        (project_id,),
    ).fetchall():
        if not field["options"]:
            continue
        try:
            options = json.loads(field["options"])
        except ValueError:
            continue
        if not isinstance(options, dict):
            continue
        changed = False
        for table in plan["tables"]:
            old_fid = table["old_field_id"]
            test_fid = table["test_field_id"]
            if field["name"] in (
                "独立需求已完成/总数", "独立需求是否完成",
                "依赖需求已完成/总数", "依赖需求是否完成",
            ):
                key_name = "独立需求" if field["name"].startswith("独立需求") else "依赖需求"
                source_plan = plans_by_name.get(
                    "独立规格需求" if key_name == "独立需求" else "依赖变更需求"
                )
                if source_plan is not None:
                    dev_fid = source_plan["dev_field_id"]
                    test_fid = source_plan["test_field_id"]
                    base_opts = _replace_option(options, old_fid, old_fid)
                    new_opts = {
                        "kind": base_opts.get("kind", "ratio"),
                        "source": base_opts.get("source"),
                        "progress": {
                            "mode": "original_plan",
                            "dev_field_id": dev_fid,
                            "test_field_id": test_fid,
                            "dev_done_values": ["done"],
                            "test_passed": "passed",
                            "test_resolved": ["passed", "failed", "na"],
                        },
                    }
                    if field["name"].endswith("是否完成"):
                        new_opts.update({
                            "kind": "rollup",
                            "field_id": test_fid,
                            "aggregate": base_opts.get("aggregate", "all"),
                            "equals": "passed",
                        })
                        for label_key in ("true_label", "false_label"):
                            if label_key in base_opts:
                                new_opts[label_key] = base_opts[label_key]
                    else:
                        new_opts.update({
                            "kind": "ratio",
                            "where": {"field_id": test_fid, "equals": "passed"},
                        })
                    options = new_opts
                    changed = True
            elif field["name"] in ("Bug已修复/总数", "Bug是否清空"):
                options = _replace_option(options, old_fid, test_fid)
                if options.get("equals") == "closed":
                    options["equals"] = "passed"
                if isinstance(options.get("where"), dict) and options["where"].get("equals") == "closed":
                    options["where"]["equals"] = "passed"
                changed = True
            elif options.get("table_id") == table_ids.get("缺陷"):
                if options.get("status_field") == old_fid:
                    options["status_field"] = test_fid
                    changed = True
        if changed:
            conn.execute(
                "UPDATE fields SET options = ? WHERE id = ?",
                (json.dumps(options, ensure_ascii=False), field["id"]),
            )
    version_tid = table_ids.get("版本管理")
    if version_tid:
        from . import calculation

        calculation.recompute_for_write(
            conn, version_tid, actor="admin", origin="human-request"
        )
    return {"tables": [t["table_name"] for t in plan["tables"]], "rows": sum(len(t["rows"]) for t in plan["tables"])}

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
    dual_state_plan = None
    if target == contract_binding.IDENTITY_CONTRACT:
        dual_state_plan = _dual_migration_plan(conn, project_id)
        if dual_state_plan["problems"]:
            raise WriteError(
                "迁移到 board@8 双状态预检失败：" + "；".join(dual_state_plan["problems"]),
                status=409,
            )
    detailed_mapping: list[dict[str, Any]] = []
    field_options_backup: dict[str, Any] = {}
    field_order_backup: dict[str, Any] = {}
    if dual_state_plan is not None:
        for table in dual_state_plan["tables"]:
            spec = DUAL_TABLE_SPECS[table["table_name"]]
            detailed_mapping.append({
                "table": table["table_name"],
                "table_id": table["table_id"],
                "old_field_id": table["old_field_id"],
                "old_field_name": table["old_field_name"],
                "old_field_options": table["old_field_options"],
                "dev_field_id": table["dev_field_id"],
                "test_field_id": table["test_field_id"],
                "test_field_order": table["test_field_order"],
                "na_fields": table.get("na_fields", []),
                "mapping_rule": {
                    old: {"dev_status": pairs[0], "test_status": pairs[1]}
                    for old, pairs in spec["mapping"].items()
                },
                "mapping_note": (
                    "旧状态映射遵循 110-AR；旧完成项的测试状态映射为 na 并保留历史说明，"
                    "旧 bug closed 映射为开发 done/测试 passed（旧版测试验收事实）"
                ),
                "rows": [
                    {
                        "row_id": row["row_id"],
                        "old_status": row["old_value"],
                        "dev_status": row["dev"],
                        "test_status": row["test"],
                        "old_data": row["old_data"],
                    }
                    for row in table["rows"]
                ],
            })
        for field in conn.execute(
            'SELECT f.id, f.options, f."order" FROM fields f'
            " JOIN tables t ON t.id = f.table_id WHERE t.project_id = ?",
            (project_id,),
        ).fetchall():
            field_options_backup[field["id"]] = field["options"]
            field_order_backup[field["id"]] = field["order"]
    source_binding = {
        "explicit": bool(current["explicit"]),
        "contract": current["contract"],
        "board": current["board"],
        "protocol": current["protocol"],
        "contract_revision": current["revision"],
        "revision": current["revision"],
        "contract_digest": current["digest"],
        "digest": current["digest"],
        "bound_at": current["bound_at"],
        "migration_id": current["migration_id"],
        "write_epoch": current["write_epoch"],
    }
    return {
        "project": {"id": project["id"], "name": project["name"]},
        "from_contract": current["contract"],
        "to_contract": target,
        "source_binding": source_binding,
        "source_contract_revision": current["revision"],
        "source_contract_digest": current["digest"],
        "source_bound_at": current["bound_at"],
        "source_migration_id": current["migration_id"],
        "source_write_epoch": current["write_epoch"],
        "contract_revision": current["revision"],
        "contract_digest": current["digest"],
        "bound_at": current["bound_at"],
        "from_contract_revision": current["revision"],
        "from_contract_digest": current["digest"],
        "from_bound_at": current["bound_at"],
        "from_migration_id": current["migration_id"],
        "from_write_epoch": current["write_epoch"],
        "dual_state_mapping": detailed_mapping,
        "dual_state_field_options": field_options_backup,
        "dual_state_field_order": field_order_backup,
        "dual_state_field_ids": sorted(field_options_backup.keys()),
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
        dual_summary = _apply_dual_migration(conn, project_id, migration_id)
        from . import version_alive

        version_alive.ensure_alive_field(conn, project_id)
        version_alive.backfill_project(conn, project_id)
        _recompute_project_computed(
            conn, project_id, actor="admin", origin="human-request"
        )
    else:
        dual_summary = {}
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
        "dual_state_mapping": dual_summary,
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



def _rollback_dual_migration(
    conn: sqlite3.Connection, project_id: str, preflight_data: dict[str, Any]
) -> None:
    """117 回退：按预检账本还原三表字段名/旧选项/旧行值并删除测试状态字段。"""
    mapping = preflight_data.get("dual_state_mapping") or []
    if not isinstance(mapping, list) or not mapping:
        return
    for table in mapping:
        if not isinstance(table, dict) or not table.get("table_id"):
            continue
        table_id = table["table_id"]
        old_fid = table.get("old_field_id")
        test_fid = table.get("test_field_id")
        if test_fid:
            conn.execute("DELETE FROM fields WHERE id = ?", (test_fid,))
        for na_field in table.get("na_fields") or []:
            na_fid = na_field.get("id") if isinstance(na_field, dict) else None
            if na_fid:
                conn.execute("DELETE FROM fields WHERE id = ?", (na_fid,))
        if old_fid:
            conn.execute(
                "UPDATE fields SET name = ?, options = ? WHERE id = ?",
                (
                    table.get("old_field_name"),
                    table.get("old_field_options"),
                    old_fid,
                ),
            )
        for row in table.get("rows") or []:
            if not isinstance(row, dict) or row.get("old_data") is None:
                continue
            conn.execute(
                "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                (
                    json.dumps(row["old_data"], ensure_ascii=False),
                    table_id,
                    row.get("row_id"),
                ),
            )
    for fid, options in (preflight_data.get("dual_state_field_options") or {}).items():
        conn.execute("UPDATE fields SET options = ? WHERE id = ?", (options, fid))
    for fid, order in (preflight_data.get("dual_state_field_order") or {}).items():
        conn.execute('UPDATE fields SET "order" = ? WHERE id = ?', (order, fid))

def _recompute_project_computed(
    conn: sqlite3.Connection, project_id: str, *, actor: str, origin: str
) -> None:
    """161：回退/迁移后按恢复后的字段与绑定重算全部计算字段与派生数据。"""
    from . import calculation

    tables = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? ORDER BY id", (project_id,)
    ).fetchall()
    seen: set[str] = set()
    for table in tables:
        table_id = str(table["id"])
        if table_id in seen:
            continue
        if conn.execute(
            "SELECT 1 FROM fields WHERE table_id = ? AND type = 'computed' LIMIT 1",
            (table_id,),
        ).fetchone() is None:
            continue
        affected = calculation.recompute_for_write(
            conn, table_id, actor=actor, origin=origin
        )
        seen.update(calculation.affected_tables(conn, table_id))
        _ = affected


def _require_rollback_preflight(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """161：回退必须基于完整可核对的迁移来源快照，缺失/损坏/不匹配一律拒绝，不猜默认值。"""
    raw = row["preflight"]
    if not raw:
        raise WriteError(
            f"迁移 {row['id']} 缺少来源快照/预检账本，拒绝猜测默认值回退",
            status=409,
            code="migration_snapshot_invalid",
        )
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise WriteError(
            f"迁移 {row['id']} 的来源快照损坏，无法回退",
            status=409,
            code="migration_snapshot_invalid",
        ) from exc
    if not isinstance(parsed, dict):
        raise WriteError(
            f"迁移 {row['id']} 的来源快照格式非法，无法回退",
            status=409,
            code="migration_snapshot_invalid",
        )
    source = parsed.get("source_binding")
    if not isinstance(source, dict) or source.get("contract") != row["from_contract"]:
        raise WriteError(
            f"迁移 {row['id']} 的来源绑定快照缺失或与迁移来源 {row['from_contract']} 不匹配，"
            "拒绝猜测回退",
            status=409,
            code="migration_snapshot_invalid",
        )
    if row["to_contract"] == contract_binding.IDENTITY_CONTRACT:
        mapping = parsed.get("dual_state_mapping")
        if not isinstance(mapping, list):
            raise WriteError(
                f"迁移 {row['id']} 缺少双状态字段/对象来源快照，无法恢复计算字段与派生数据",
                status=409,
                code="migration_snapshot_invalid",
            )
        # 空项目/没有双状态对象表的历史迁移可以映射为空；但只要当前库存在双状态对象表，
        # 迁移账本缺少对应来源快照就视为损坏，拒绝猜测回退。
        if not mapping:
            has_dual_tables = any(
                name in ("开发状态", "测试状态")
                for (name,) in conn.execute(
                    "SELECT f.name FROM fields f JOIN tables t ON t.id = f.table_id"
                    " WHERE t.project_id = ?", (row["project_id"],)
                ).fetchall()
            )
            if has_dual_tables:
                raise WriteError(
                    f"迁移 {row['id']} 缺少双状态字段/对象来源快照，无法恢复计算字段与派生数据",
                    status=409,
                    code="migration_snapshot_invalid",
                )
        for table in mapping:
            if not isinstance(table, dict):
                raise WriteError(
                    f"迁移 {row['id']} 的双状态对象快照损坏，无法回退",
                    status=409,
                    code="migration_snapshot_invalid",
                )
            for key in ("table_id", "old_field_id", "old_field_name", "old_field_options"):
                if key not in table or (key != "old_field_options" and not table.get(key)):
                    raise WriteError(
                        f"迁移 {row['id']} 的双状态对象快照缺少 {key}，无法回退",
                        status=409,
                        code="migration_snapshot_invalid",
                    )
            rows = table.get("rows")
            if not isinstance(rows, list):
                raise WriteError(
                    f"迁移 {row['id']} 的双状态行快照缺失或损坏，无法回退",
                    status=409,
                    code="migration_snapshot_invalid",
                )
            seen_rows: set[str] = set()
            for item in rows:
                if not isinstance(item, dict) or not item.get("row_id") or not isinstance(item.get("old_data"), dict):
                    raise WriteError(
                        f"迁移 {row['id']} 的双状态行快照缺少原始数据，无法回退",
                        status=409,
                        code="migration_snapshot_invalid",
                    )
                if table["old_field_id"] not in item["old_data"]:
                    raise WriteError(
                        f"迁移 {row['id']} 的双状态行快照缺少来源状态字段 "
                        f"{table['old_field_id']} 原始值，拒绝猜测/伪造回退",
                        status=409,
                        code="migration_snapshot_invalid",
                    )
                if str(item["row_id"]) in seen_rows:
                    raise WriteError(
                        f"迁移 {row['id']} 的双状态行快照存在重复对象，无法回退",
                        status=409,
                        code="migration_snapshot_invalid",
                    )
                seen_rows.add(str(item["row_id"]))
            current_rows = {
                str(r["id"]) for r in conn.execute(
                    "SELECT id FROM row_records WHERE table_id = ?", (table["table_id"],)
                ).fetchall()
            }
            if current_rows != seen_rows:
                raise WriteError(
                    f"迁移 {row['id']} 的双状态行快照与当前对象集合不一致，无法完整恢复，拒绝猜测回退",
                    status=409,
                    code="migration_snapshot_invalid",
                )
        options_backup = parsed.get("dual_state_field_options")
        order_backup = parsed.get("dual_state_field_order")
        stored_field_ids = parsed.get("dual_state_field_ids")
        current_fields = {
            str(r["id"]): str(r["name"])
            for r in conn.execute(
                "SELECT f.id, f.name FROM fields f JOIN tables t ON t.id = f.table_id"
                " WHERE t.project_id = ?", (row["project_id"],)
            ).fetchall()
        }
        new_field_ids: set[str] = {
            fid for fid, name in current_fields.items() if name == "alive"
        }
        for table in mapping:
            if table.get("test_field_id"):
                new_field_ids.add(str(table["test_field_id"]))
            for na_field in table.get("na_fields") or []:
                if isinstance(na_field, dict) and na_field.get("id"):
                    new_field_ids.add(str(na_field["id"]))
        if not isinstance(options_backup, dict) or not isinstance(order_backup, dict):
            raise WriteError(
                f"迁移 {row['id']} 缺少字段配置来源快照，无法恢复计算字段配置",
                status=409,
                code="migration_snapshot_invalid",
            )
        if not isinstance(stored_field_ids, list) or any(
            not isinstance(fid, str) for fid in stored_field_ids
        ):
            raise WriteError(
                f"迁移 {row['id']} 缺少字段定义来源清单，无法核对计算字段配置快照",
                status=409,
                code="migration_snapshot_invalid",
            )
        expected_source_ids = set(stored_field_ids) - new_field_ids
        if expected_source_ids and (
            not expected_source_ids.issubset(options_backup.keys())
            or not expected_source_ids.issubset(order_backup.keys())
        ):
            raise WriteError(
                f"迁移 {row['id']} 字段配置/顺序来源快照不完整，无法恢复计算字段配置",
                status=409,
                code="migration_snapshot_invalid",
            )
        if stored_field_ids and not set(stored_field_ids).issubset(current_fields.keys()):
            raise WriteError(
                f"迁移 {row['id']} 字段定义来源快照与当前字段结构不匹配，拒绝猜测回退",
                status=409,
                code="migration_snapshot_invalid",
            )
        # 当前双状态迁移产生的 test 字段必须存在，否则快照与当前结构错配。
        for table in mapping:
            old_fid = table.get("old_field_id")
            row_field = conn.execute(
                "SELECT 1 FROM fields WHERE id = ?", (old_fid,)
            ).fetchone()
            if row_field is None:
                raise WriteError(
                    f"迁移 {row['id']} 的来源字段 {old_fid} 已不存在，拒绝猜测回退",
                    status=409,
                    code="migration_snapshot_invalid",
                )
    return parsed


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
    if int(current["write_epoch"]) != int(row["write_epoch"]):
        raise WriteError(
            f"项目迁移后已有新写入（epoch {current['write_epoch']}）："
            "不能回退到旧契约，请停止写入、对账后向前修复",
            status=409,
            code="migration_new_writes",
        )
    if current["contract"] != row["to_contract"]:
        raise WriteError(
            f"项目契约已不是这次迁移的目标：{current['contract']}", status=409
        )
    if str(current.get("migration_id") or "") != str(migration_id):
        raise WriteError(
            f"项目绑定迁移身份与回退目标不一致：当前 {current.get('migration_id')}，请求 {migration_id}",
            status=409,
            code="migration_identity_mismatch",
        )
    timestamp = now()
    preflight_data = _require_rollback_preflight(conn, row)
    source = preflight_data["source_binding"]
    try:
        if current["contract"] == contract_binding.IDENTITY_CONTRACT:
            _rollback_dual_migration(conn, project_id, preflight_data)
            from . import version_alive

            version_alive.remove_alive_field(conn, project_id)
            conn.execute("DELETE FROM project_agents WHERE project_id = ?", (project_id,))
        if source.get("explicit"):
            conn.execute(
                "UPDATE project_contracts SET contract = ?, contract_revision = ?,"
                " contract_digest = ?, bound_at = ?, migration_id = ?, write_epoch = ?"
                " WHERE project_id = ?",
                (
                    source["contract"],
                    int(source.get("contract_revision", source.get("revision", 1)) or 1),
                    source.get("contract_digest", source.get("digest", "")) or "",
                    source.get("bound_at") or timestamp,
                    source.get("migration_id"),
                    int(source.get("write_epoch", 0) or 0),
                    project_id,
                ),
            )
        else:
            conn.execute("DELETE FROM project_contracts WHERE project_id = ?", (project_id,))
        _recompute_project_computed(
            conn, project_id, actor="admin", origin="human-request"
        )
        conn.execute(
            "UPDATE project_migrations SET state = 'rolled_back', rolled_back_at = ? WHERE id = ?",
            (timestamp, migration_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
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
