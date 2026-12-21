"""受管版本范围追加领域命令（084，场景4）。

向已有版本追加需求/历史bug：只允许在进入测试阶段前、开发验收未通过时进行。
有实际新增时，需求/bug 关系与退灯在同一事务内完成：版本需求设计、测试设计、
开发、开发验收重置为 todo；测试/测试验收必须已是 todo，测试用例和 run 行保留。
第一灯由 tf-dev-plan 在同一次调用中重新校验推进。
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import contract_binding, identity, init_flow, version_alive, version_numbering, version_stage, write_service
from .errors import WriteError

_BODY_KEYS = frozenset({"requirements", "bugs"})
_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_DEV_STAGE_KEYS = ("plan", "test_design", "dev", "dev_accept")
_REQUIRED_STAGE_LABELS = {
    "plan": "版本需求设计",
    "test_design": "测试设计",
    "dev": "开发",
    "dev_accept": "开发验收",
    "test": "测试",
    "test_accept": "测试验收",
}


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


def _ids_at(row: dict[str, Any] | None, field: sqlite3.Row | None) -> list[str]:
    if field is None or row is None:
        return []
    value = row.get(field["id"])
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def _semver(value: str) -> tuple[int, int, int] | None:
    match = _SEMVER_RE.match(value.strip())
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def _require_version_table(
    conn: sqlite3.Connection, project_id: str
) -> tuple[str, dict[str, sqlite3.Row]]:
    row = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? ORDER BY \"order\" ASC, id ASC",
        (project_id,),
    ).fetchall()
    for item in row:
        fields = write_service._fields_map(conn, item["id"])
        if version_stage.stage_nodes(fields) is not None:
            return item["id"], fields
    raise WriteError("项目缺少版本表")


def _require_dev_owner(conn: sqlite3.Connection, project_id: str, caller) -> str:
    if caller is None or caller.auth_mode != "key" or not caller.key_id:
        raise WriteError("版本范围追加必须使用有效的项目 API Key", status=401, code="auth_required")
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403, code="forbidden")
    if contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT:
        agent = identity.resolve_agent(conn, caller, project_id)
        if agent["role"] != "dev":
            raise WriteError(
                f"只有开发 Agent 可以追加版本范围；{agent['id']} 不是开发 Agent",
                status=403,
                code="forbidden",
            )
        return agent["id"]
    state = init_flow._load_state(conn, project_id)
    if not state["exists"] or not state["managed_pilot"]:
        raise WriteError("项目未启用受管试点，不能追加版本范围", status=403)
    subject = caller.subject_id or caller.actor
    agent = next((item for item in state["agents"] if item.get("id") == subject), None)
    if agent is None or agent.get("role") != "dev":
        raise WriteError(f"只有开发 Agent 可以追加版本范围；{subject} 不是开发 Agent", status=403)
    active_entries = [
        entry for entry in state["entries"]
        if entry.get("agent_id") == subject and entry.get("active", True)
    ]
    if len(active_entries) != 1:
        raise WriteError(
            f"开发 Agent {subject} 必须有且只有一个有效入口（当前 {len(active_entries)} 个）",
            status=400,
        )
    if not init_flow._agent_has_connectivity_proof(
        conn, project_id, state, subject, include_legacy_drills=False
    ):
        raise WriteError("P5：当前开发 Agent 未完成到 TF 平台的连通性校验，不得追加版本范围", status=400)
    return subject


def _validate_state(  # P11：追加窗口门禁
    version_values: dict[str, Any],
    fields: dict[str, sqlite3.Row],
    nodes: list[tuple[sqlite3.Row, str | None]],
) -> tuple[dict[str, str], list[str]]:
    by_key = {key: field for field, key in nodes if key is not None}
    for key in ("plan", "test_design", "dev", "dev_accept", "test", "test_accept"):
        if key not in by_key:
            raise WriteError(f"版本表缺少节点「{_REQUIRED_STAGE_LABELS[key]}」")
    status_field = _field(fields, "发布状态")
    if status_field is None:
        raise WriteError("版本表缺少「发布状态」字段")
    status = version_values.get(status_field["id"])
    if status != "planned":
        raise WriteError(f"只有发布状态为 planned 的版本可以追加范围；当前是 {status or '空'}")
    stage_values = {key: version_values.get(field["id"]) for key, field in by_key.items()}
    for key in ("test", "test_accept"):
        if stage_values[key] != "todo":
            raise WriteError(
                f"版本已进入测试阶段（「{_REQUIRED_STAGE_LABELS[key]}」={stage_values[key] or '空'}），"
                "不能再追加需求/bug 或接收顺延/重挂载对象"
            )
    if stage_values["dev_accept"] == "done":
        raise WriteError(
            "开发验收已通过（清单已冻结），不能再向版本追加需求/bug，"
            "也不能接收顺延/重挂载对象"
        )
    if stage_values["dev_accept"] not in ("todo", "doing", "failed"):
        raise WriteError(
            f"开发验收状态 {stage_values['dev_accept'] or '空'} 不允许追加；只允许 todo/doing/failed"
        )
    reset_fields = [by_key[key]["name"] for key in _DEV_STAGE_KEYS]
    return stage_values, reset_fields


def validate_target_window(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    fields: dict[str, sqlite3.Row],
    version_values: dict[str, Any],
    nodes: list[tuple[sqlite3.Row, str | None]],
) -> tuple[dict[str, str], list[str]]:
    """134：普通追加/顺延/重挂载共用的目标接收窗口与统一退灯判定。"""
    status_field = _field(fields, "发布状态")
    if status_field is None:
        raise WriteError("版本表缺少「发布状态」字段")
    status = version_values.get(status_field["id"])
    if status == "released":
        raise WriteError(
            f"版本 {version_id} 已发布（released），历史只读，"
            "不能追加范围或接收顺延/重挂载对象",
            status=400,
        )
    if status == "dropped":
        raise WriteError(
            f"版本 {version_id} 已关闭（dropped），历史只读，"
            "不能追加范围或接收顺延/重挂载对象",
            status=409,
        )
    if status != "planned":
        raise WriteError(
            f"版本 {version_id} 发布状态为 {status or '空'}，必须为 planned 且未关闭/未发布",
            status=409,
        )
    if conn.execute(
        "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
        (project_id, version_id),
    ).fetchone() is not None:
        raise WriteError(
            f"版本 {version_id} 已封版/已发布，不能追加范围或接收顺延/重挂载对象",
            status=409,
        )
    problems: list[str] = []
    alive_blocked = (
        contract_binding.binding(conn, project_id)["contract"]
        == contract_binding.IDENTITY_CONTRACT
        and not version_alive.is_alive(fields, version_values)
    )
    if alive_blocked:
        problems.append(
            "alive=false（已完成/已关闭/已发布），历史只读"
        )
    result: tuple[dict[str, str], list[str]] | None = None
    try:
        result = _validate_state(version_values, fields, nodes)
    except WriteError as exc:
        stage_problem = str(exc)
        if stage_problem:
            problems.append(stage_problem)
    if problems:
        raise WriteError(
            f"版本 {version_id} 不可接收范围对象：" + "；".join(problems),
            status=409 if alive_blocked else 400,
        )
    assert result is not None
    return result


def append_scope(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any],
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """向已有版本追加需求/历史bug；有新增时关系与退灯同一事务，无新增时幂等。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    requirements = _as_id_list(body.get("requirements"), "requirements")
    bugs = _as_id_list(body.get("bugs"), "bugs")
    subject = _require_dev_owner(conn, project_id, caller)

    version_table_id, fields = _require_version_table(conn, project_id)
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        raise WriteError("版本表缺少六节点结构")
    version_values = _row(conn, version_table_id, version_id)
    if version_values is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    identity_project = (
        contract_binding.binding(conn, project_id)["contract"]
        == contract_binding.IDENTITY_CONTRACT
    )
    _, reset_fields = validate_target_window(
        conn, project_id, version_id, fields, version_values, nodes
    )
    latest = init_flow._latest_delegation(conn, project_id, version_id)
    if latest is None:
        raise WriteError(f"版本 {version_id} 尚未写入开发责任，不能追加范围")
    if latest.get("dev_agent") != subject:
        raise WriteError(
            f"当前执行主体 {subject} 不是版本 {version_id} 的开发责任主体"
        )
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        state = init_flow._load_state(conn, project_id)
        entry = next(
            (item for item in state["entries"] if item.get("id") == latest.get("dev_entry")),
            None,
        )
        if entry is None or entry.get("agent_id") != subject or not entry.get("active", True):
            raise WriteError("版本开发责任入口无效或已停用，不能追加范围")

    indep_field = _field(fields, "独立需求管理")
    dep_field = _field(fields, "依赖需求管理")
    bug_field = _field(fields, "关联的已知bug")
    if indep_field is None or dep_field is None or bug_field is None:
        raise WriteError("版本表缺少需求/bug 关联字段")
    indep_table_id = _table_id(conn, project_id, "独立规格需求")
    dep_table_id = _table_id(conn, project_id, "依赖变更需求")
    bug_table_id = _table_id(conn, project_id, "缺陷")
    bug_fields = write_service._fields_map(conn, bug_table_id)

    existing_indep = _ids_at(version_values, indep_field)
    existing_dep = _ids_at(version_values, dep_field)
    existing_bugs = _ids_at(version_values, bug_field)
    added_indep: list[str] = []
    added_dep: list[str] = []
    added_bugs: list[str] = []
    already_requirements: list[str] = []
    already_bugs: list[str] = []

    for requirement_id in requirements:
        if requirement_id in existing_indep or requirement_id in existing_dep:
            already_requirements.append(requirement_id)
            continue
        in_indep = _row(conn, indep_table_id, requirement_id) is not None
        in_dep = _row(conn, dep_table_id, requirement_id) is not None
        if in_indep and in_dep:
            raise WriteError(f"需求ID同时存在于独立需求和依赖需求表：{requirement_id}")
        if not in_indep and not in_dep:
            raise WriteError(f"需求不存在：{requirement_id}")
        (added_indep if in_indep else added_dep).append(requirement_id)

    already_set = set(existing_bugs) | set(already_bugs)
    new_bugs = [bug_id for bug_id in bugs if bug_id not in already_set]
    for bug_id in bugs:
        if bug_id in existing_bugs:
            already_bugs.append(bug_id)
    if new_bugs:
        bug_fields = write_service._fields_map(conn, bug_table_id)
        version_numbering.validate_historical_bugs(
            conn,
            version_id=version_id,
            bug_ids=new_bugs,
            bug_table_id=bug_table_id,
            version_table_id=version_table_id,
            bug_fields=bug_fields,
        )
        added_bugs.extend(new_bugs)

    if not added_indep and not added_dep and not added_bugs:
        return {
            "version": version_id,
            "changed": False,
            "added": {"requirements": [], "bugs": []},
            "already": {"requirements": already_requirements, "bugs": already_bugs},
            "reset_stages": [],
        }
    if identity_project:
        ownership_entry = "范围追加"
        for requirement_id in added_indep:
            version_alive.raise_mount_conflicts(
                conn, project_id, indep_table_id, requirement_id,
                exclude_versions={version_id},
            )
            version_alive.guard_ordinary_scope_ownership(
                conn, project_id, indep_table_id, requirement_id,
                exclude_versions={version_id}, entry=ownership_entry,
            )
        for requirement_id in added_dep:
            version_alive.raise_mount_conflicts(
                conn, project_id, dep_table_id, requirement_id,
                exclude_versions={version_id},
            )
            version_alive.guard_ordinary_scope_ownership(
                conn, project_id, dep_table_id, requirement_id,
                exclude_versions={version_id}, entry=ownership_entry,
            )
        for bug_id in added_bugs:
            version_alive.raise_mount_conflicts(
                conn, project_id, bug_table_id, bug_id,
                exclude_versions={version_id},
            )
            version_alive.guard_ordinary_scope_ownership(
                conn, project_id, bug_table_id, bug_id,
                exclude_versions={version_id}, entry=ownership_entry,
            )

    # P12：追加有新增时退回第一灯并保留用例/run；P13：历史bug校验
    values: dict[str, Any] = {}
    if added_indep:
        values[indep_field["id"]] = [*existing_indep, *added_indep]
    if added_dep:
        values[dep_field["id"]] = [*existing_dep, *added_dep]
    if added_bugs:
        values[bug_field["id"]] = [*existing_bugs, *added_bugs]
    for field, key in nodes:
        if key in _DEV_STAGE_KEYS:
            values[field["id"]] = "todo"
    write_service.update_row(
        conn,
        version_table_id,
        version_id,
        {"values": values},
        actor=caller.actor,
        origin=origin,
        key_id=caller.key_id,
        subject=subject,
        caller_project_id=caller.project_id,
        allow_version_scope_update=True,
    )
    return {
        "version": version_id,
        "changed": True,
        "added": {
            "requirements": [*added_indep, *added_dep],
            "bugs": added_bugs,
        },
        "already": {"requirements": already_requirements, "bugs": already_bugs},
        "reset_stages": reset_fields,
    }
