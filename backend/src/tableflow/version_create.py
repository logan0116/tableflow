"""受管版本创建领域命令（083 / 128 / 171）。

版本只能由开发 Agent 通过受管版本入口创建。board@8/protocol@5 身份模型项目仅按
有效 API Key+项目+active 开发角色+版本窗口校验，不要求旧 project_inits/设备/入口/
联测；旧契约受管试点保留 managed_pilot、唯一有效入口与当前有效联测校验。
版本行、开发责任、范围关系与初始开发工作在同一写事务内完成；身份模型唯一 active
测试 Agent 默认绑定 effective（多测试 Agent 待显式选版），旧契约测试责任留待后续场景
的测试 Agent 选择。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import contract_binding, identity, init_flow, version_alive, version_numbering, version_stage, work_flow, write_service
from .errors import WriteError

_BODY_KEYS = frozenset({"version", "requirements", "bugs", "note"})


def _as_id_list(value: object, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise WriteError(f"{name} 必须是字符串数组")
    items = [item.strip() for item in value]
    if len(set(items)) != len(items):
        raise WriteError(f"{name} 不能包含重复项")
    return items


def _field(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    return next((field for field in fields.values() if field["name"] == name), None)


def _table_id(conn: sqlite3.Connection, project_id: str, name: str) -> str:
    row = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? AND name = ?", (project_id, name)
    ).fetchone()
    if row is None:
        raise WriteError(f"项目缺少表「{name}」")
    return row["id"]


def _row(conn: sqlite3.Connection, table_id: str, row_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        return None
    try:
        values = json.loads(row["data"])
    except ValueError:
        values = {}
    return values if isinstance(values, dict) else {}


def _ids_at(row: dict[str, Any] | None, field_name: str, fields: dict[str, sqlite3.Row]) -> list[str]:
    field = _field(fields, field_name)
    if field is None or row is None:
        return []
    value = row.get(field["id"])
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def create_version(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any],
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """创建受管版本；调用方必须使用项目绑定 API Key 的开发 Agent。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    version_id = body.get("version")
    if not isinstance(version_id, str) or not version_id.strip():
        raise WriteError("缺少版本号；请先向用户确认版本号")
    version_id = version_id.strip()
    if version_numbering.version_key(version_id) is None:
        raise WriteError(
            f"版本号格式无效：{version_id}；需 v主.次.修（至少三段数字），允许四段数字或后缀"
        )
    requirements = _as_id_list(body.get("requirements"), "requirements")
    bugs = _as_id_list(body.get("bugs"), "bugs")

    if caller is None or caller.auth_mode != "key" or not caller.key_id:
        raise WriteError("版本创建必须使用有效的项目 API Key", status=401, code="auth_required")
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403, code="forbidden")
    identity_mode = (
        contract_binding.binding(conn, project_id)["contract"]
        == contract_binding.IDENTITY_CONTRACT
    )
    if identity_mode:
        agent_record = identity.resolve_agent(conn, caller, project_id)
        if agent_record["role"] != "dev":
            raise WriteError(
                f"只有开发 Agent 可以创建版本；{agent_record['id']} 角色为 {agent_record['role']}",
                status=403, code="forbidden",
            )
        subject = agent_record["id"]
        active_test_agents = [
            item for item in identity.list_agents(conn, project_id)
            if item["role"] == "test" and item["status"] == "active"
        ]
        test_agent_id = active_test_agents[0]["id"] if len(active_test_agents) == 1 else None
        entry_id = None
        state = {"config_revision": 0}
    else:
        state = init_flow._load_state(conn, project_id)
        if not state["exists"] or not state["managed_pilot"]:
            raise WriteError("项目未启用受管试点，不能创建版本", status=403)
        subject = caller.subject_id or caller.actor
        agent = next((item for item in state["agents"] if item.get("id") == subject), None)
        if agent is None:
            raise WriteError(f"执行主体 {subject} 不在项目名册内", status=403)
        if agent.get("role") != "dev":
            raise WriteError(f"只有开发 Agent 可以创建版本；{subject} 不是开发 Agent", status=403)
        active_entries = [
            entry for entry in state["entries"]
            if entry.get("agent_id") == subject and entry.get("active", True)
        ]
        if len(active_entries) != 1:
            raise WriteError(
                f"开发 Agent {subject} 必须有且只有一个有效入口（当前 {len(active_entries)} 个）",
                status=400,
            )
        entry_id = active_entries[0]["id"]
        if not init_flow._agent_has_connectivity_proof(
            conn, project_id, state, subject, include_legacy_drills=False
        ):
            raise WriteError(
                "P5：当前开发 Agent 未完成到 TF 平台的连通性校验，不得创建版本",
                status=400,
            )
        test_agent_id = None

    version_table_id = _table_id(conn, project_id, "版本管理")
    version_fields = write_service._fields_map(conn, version_table_id)
    nodes = version_stage.stage_nodes(version_fields)
    if nodes is None:
        raise WriteError("版本表缺少六节点结构，不能创建版本")
    version_no_field = _field(version_fields, "版本号")
    status_field = _field(version_fields, "发布状态")
    if version_no_field is None or status_field is None:
        raise WriteError("版本表缺少「版本号」或「发布状态」字段")
    indep_field = _field(version_fields, "独立需求管理")
    dep_field = _field(version_fields, "依赖需求管理")
    bug_field = _field(version_fields, "关联的已知bug")
    if indep_field is None or dep_field is None or bug_field is None:
        raise WriteError("版本表缺少需求/bug 关联字段")

    indep_table_id = _table_id(conn, project_id, "独立规格需求")
    dep_table_id = _table_id(conn, project_id, "依赖变更需求")
    bug_table_id = _table_id(conn, project_id, "缺陷")
    bug_fields = write_service._fields_map(conn, bug_table_id)
    indep_ids: list[str] = []
    dep_ids: list[str] = []
    for requirement_id in requirements:
        in_indep = _row(conn, indep_table_id, requirement_id) is not None
        in_dep = _row(conn, dep_table_id, requirement_id) is not None
        if in_indep and in_dep:
            raise WriteError(f"需求ID同时存在于独立需求和依赖需求表：{requirement_id}")
        if not in_indep and not in_dep:
            raise WriteError(f"需求不存在：{requirement_id}")
        (indep_ids if in_indep else dep_ids).append(requirement_id)
    version_numbering.validate_historical_bugs(
        conn,
        version_id=version_id,
        bug_ids=bugs,
        bug_table_id=bug_table_id,
        version_table_id=version_table_id,
        bug_fields=bug_fields,
    )
    if identity_mode:
        for requirement_id in indep_ids:
            version_alive.raise_mount_conflicts(
                conn, project_id, indep_table_id, requirement_id
            )
            version_alive.guard_ordinary_scope_ownership(
                conn, project_id, indep_table_id, requirement_id, entry="建版"
            )
        for requirement_id in dep_ids:
            version_alive.raise_mount_conflicts(
                conn, project_id, dep_table_id, requirement_id
            )
            version_alive.guard_ordinary_scope_ownership(
                conn, project_id, dep_table_id, requirement_id, entry="建版"
            )
        for bug_id in bugs:
            version_alive.raise_mount_conflicts(
                conn, project_id, bug_table_id, bug_id
            )
            version_alive.guard_ordinary_scope_ownership(
                conn, project_id, bug_table_id, bug_id, entry="建版"
            )

    values: dict[str, Any] = {
        version_no_field["id"]: version_id,
        status_field["id"]: "planned",
        indep_field["id"]: indep_ids,
        dep_field["id"]: dep_ids,
        bug_field["id"]: bugs,
    }
    for field, _key in nodes:
        values[field["id"]] = "todo"
    note_field = _field(version_fields, "变更说明")
    note = body.get("note")
    if note_field is not None and isinstance(note, str) and note.strip():
        values[note_field["id"]] = note.strip()

    write_service.create_row(
        conn,
        version_table_id,
        version_id,
        {"values": values},
        actor=caller.actor,
        origin=origin,
        key_id=caller.key_id,
        subject=subject,
        caller_project_id=caller.project_id,
        autofill_owner_by=caller.actor,
        allow_version_create=True,
    )
    revision = 1
    existing = conn.execute(
        "SELECT MAX(revision) AS max_rev FROM version_delegations"
        " WHERE project_id = ? AND version_id = ?",
        (project_id, version_id),
    ).fetchone()
    if existing is not None and existing["max_rev"] is not None:
        revision = int(existing["max_rev"]) + 1
    conn.execute(
        "INSERT INTO version_delegations"
        " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
        "  project_revision, source, status, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, NULL, ?, 'creator', ?, ?, ?)",
        (project_id, version_id, revision, subject, entry_id, test_agent_id,
         state["config_revision"], "effective" if identity_mode and test_agent_id else "dev_ready",
         init_flow._now(), caller.actor),
    )
    # 171-AR：建版成功在同一事务内按有效/可开工委派幂等生成初始开发工作；
    # 已存在不重复创建，后续任何失败由受管写事务整体回滚，不留孤儿工作。
    work_flow.ensure_initial_work(conn, project_id, version_id)
    return {
        "version": version_id,
        "dev_agent": subject,
        "dev_entry": entry_id,
        "requirements": {"indep": indep_ids, "dep": dep_ids},
        "bugs": list(bugs),
    }
