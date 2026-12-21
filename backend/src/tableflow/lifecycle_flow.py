"""范围调整与退回第2灯领域逻辑（093，场景13）。

- unlink：从版本独立需求管理摘除需求 + 测试设计/开发/开发验收/测试/测试验收退 todo；
- split：原需求拆分成功后，若活动版本持有原需求则退第2灯；
- drop：放弃需求后，受影响的活动版本退第2灯；cleanup 不在此处理；
只退节点，保留用例/清单/run/测试版本号/缺陷关联，不回滚三类状态。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import contract_binding, dual_state, identity, init_flow, version_stage
from .errors import WriteError

_BODY_KEYS = frozenset({"spec"})
_ROLLBACK_KEYS = ("test_design", "dev", "dev_accept", "test", "test_accept")
_ROLLBACK_NAMES = {
    "test_design": "测试设计", "dev": "开发", "dev_accept": "开发验收",
    "test": "测试", "test_accept": "测试验收",
}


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
        data = json.loads(row["data"])
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def _ids_at(data: dict[str, Any] | None, field: sqlite3.Row | None) -> list[str]:
    if data is None or field is None:
        return []
    value = data.get(field["id"])
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def _relation_target(field: sqlite3.Row) -> str | None:
    try:
        options = json.loads(field["options"]) if field["options"] else {}
    except ValueError:
        return None
    return options.get("table_id") if isinstance(options, dict) else None


def _version_table(conn: sqlite3.Connection, project_id: str) -> tuple[str, dict[str, sqlite3.Row]]:
    rows = conn.execute(
        'SELECT id FROM tables WHERE project_id = ? ORDER BY "order" ASC, id ASC',
        (project_id,),
    ).fetchall()
    for row in rows:
        from . import write_service

        fields = write_service._fields_map(conn, row["id"])
        if version_stage.stage_nodes(fields) is not None:
            return row["id"], fields
    raise WriteError("项目缺少六节点版本表")


def _indep_relation(conn: sqlite3.Connection, project_id: str, version_fields: dict[str, sqlite3.Row]):
    from . import write_service

    candidates = []
    for field in version_fields.values():
        if field["type"] != "relation":
            continue
        try:
            options = json.loads(field["options"]) if field["options"] else {}
        except ValueError:
            options = {}
        target_id = options.get("table_id") if isinstance(options, dict) else None
        if not target_id:
            continue
        target_row = conn.execute(
            "SELECT 1 FROM tables WHERE project_id = ? AND id = ?", (project_id, target_id)
        ).fetchone()
        if target_row is None:
            continue
        target_fields = write_service._fields_map(conn, target_id)
        if any(f["name"] == "验收状态" for f in target_fields.values()) or (
            dual_state.object_kind(target_fields) == "indep"
        ):
            candidates.append((field, target_id))
    if candidates:
        return candidates[0]
    raise WriteError("版本表缺少指向独立规格需求的关系字段")


def _rollback_state(conn: sqlite3.Connection, version_table_id: str, version_id: str):
    from . import write_service

    fields = write_service._fields_map(conn, version_table_id)
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        return None
    by_key = {key: field for field, key in nodes if key is not None}
    if any(key not in by_key for key in ("plan", *_ROLLBACK_KEYS)):
        return None
    data = _row(conn, version_table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    status_field = next((f for f in fields.values() if f["name"] == "发布状态"), None)
    if status_field is None:
        raise WriteError("版本表缺少「发布状态」字段")
    status = data.get(status_field["id"])
    if status != "planned":
        raise WriteError(f"版本 {version_id} 发布状态为 {status or '空'}，不能自动退第2灯")
    project_row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (version_table_id,)
    ).fetchone()
    if project_row is not None and conn.execute(
        "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
        (project_row["project_id"], version_id),
    ).fetchone() is not None:
        raise WriteError(f"版本 {version_id} 已封版，不能自动退第2灯")
    node_values = {key: data.get(by_key[key]["id"]) for key in ("plan", *_ROLLBACK_KEYS)}
    if node_values.get("dev_accept") == "done":
        raise WriteError(
            f"版本 {version_id} 开发验收已 done，不能自动退第2灯；请按追加/新版本处理"
        )
    if node_values.get("test") not in ("todo", None, "") or node_values.get("test_accept") not in ("todo", None, ""):
        raise WriteError(
            f"版本 {version_id} 已进入/完成测试阶段，不能自动退第2灯"
        )
    return fields, by_key, data


def rollback_version_to_light2(
    conn: sqlite3.Connection,
    version_table_id: str,
    version_id: str,
    *,
    actor: str,
    origin: str = "agent",
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
) -> dict[str, Any]:
    """把版本第2-6灯重置为 todo，保留第1灯/用例/清单/run/测试版本号/缺陷关联。"""
    state = _rollback_state(conn, version_table_id, version_id)
    if state is None:
        return {"version": version_id, "changed": False, "skipped": "版本表非六节点结构"}
    _fields, by_key, data = state
    values: dict[str, Any] = {}
    reset: list[str] = []
    for key in _ROLLBACK_KEYS:
        field = by_key[key]
        if data.get(field["id"]) != "todo":
            values[field["id"]] = "todo"
            reset.append(field["name"])
    if not values:
        return {"version": version_id, "changed": False, "reset_stages": []}
    from . import write_service

    write_service.update_row(
        conn, version_table_id, version_id, {"values": values},
        actor=actor, origin=origin, key_id=key_id, subject=subject,
        caller_project_id=caller_project_id, allow_version_scope_update=True,
    )
    return {"version": version_id, "changed": True, "reset_stages": reset}


def _caller_identity(conn: sqlite3.Connection, project_id: str, caller, purpose: str):
    if caller is None:
        raise WriteError(f"{purpose}需要有效身份", status=401)
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403)
    if contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT:
        from . import version_scope

        subject = version_scope._require_dev_owner(conn, project_id, caller)
        caller_subject = getattr(caller, "subject_id", None) or subject
        return (
            subject,
            getattr(caller, "key_id", None),
            getattr(caller, "actor", subject),
            caller_subject,
        )
    state = init_flow._load_state(conn, project_id)
    if state["exists"] and state["managed_pilot"]:
        from . import version_scope

        subject = version_scope._require_dev_owner(conn, project_id, caller)
    else:
        subject = caller.subject_id or caller.actor
    caller_subject = getattr(caller, "subject_id", None) or subject
    return (
        subject,
        getattr(caller, "key_id", None),
        getattr(caller, "actor", subject),
        caller_subject,
    )


def unlink_requirement(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """从版本独立需求管理摘除需求并退第2灯（原子）。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    spec_id = str(body.get("spec") or "").strip()
    if not spec_id:
        raise WriteError("unlink 必须给 spec（独立需求编号）")
    subject, key_id, actor, caller_subject = _caller_identity(conn, project_id, caller, "解除需求关联")
    version_table_id, fields = _version_table(conn, project_id)
    relation, indep_table_id = _indep_relation(conn, project_id, fields)
    data = _row(conn, version_table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    if _row(conn, indep_table_id, spec_id) is None:
        raise WriteError(f"独立需求不存在：{spec_id}")
    existing = _ids_at(data, relation)
    if spec_id not in existing:
        raise WriteError(f"版本 {version_id} 未持有独立需求 {spec_id}")
    state = _rollback_state(conn, version_table_id, version_id)
    values: dict[str, Any] = {
        relation["id"]: [item for item in existing if item != spec_id],
    }
    reset_fields: list[str] = []
    if state is not None:
        _fields, by_key, _data = state
        for key in _ROLLBACK_KEYS:
            field = by_key[key]
            values[field["id"]] = "todo"
            if data.get(field["id"]) != "todo":
                reset_fields.append(field["name"])
    from . import write_service

    write_service.update_row(
        conn, version_table_id, version_id, {"values": values},
        actor=actor, origin=origin, key_id=key_id, subject=caller_subject,
        caller_project_id=getattr(caller, "project_id", None),
        allow_version_scope_update=True,
    )
    return {
        "version": version_id, "spec": spec_id, "removed": True,
        "reset_stages": reset_fields,
    }


def cleanup_requirements(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """036/139：受管 cleanup 去重入口；仅摘除跨版本重复挂载，不退灯。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"specs"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    raw_specs = body.get("specs")
    if (
        not isinstance(raw_specs, list)
        or not raw_specs
        or any(not isinstance(item, str) or not item.strip() for item in raw_specs)
    ):
        raise WriteError("cleanup 必须提供非空的 specs 数组")
    specs = list(dict.fromkeys(item.strip() for item in raw_specs))
    subject, key_id, actor, caller_subject = _caller_identity(
        conn, project_id, caller, "范围去重清理"
    )
    version_table_id, fields = _version_table(conn, project_id)
    relation, indep_table_id = _indep_relation(conn, project_id, fields)
    data = _row(conn, version_table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    existing = _ids_at(data, relation)
    not_here = [spec for spec in specs if spec not in existing]
    if not_here:
        raise WriteError(
            f"版本 {version_id} 未持有独立需求：{'、'.join(not_here)}"
        )
    others: dict[str, list[str]] = {spec: [] for spec in specs}
    for row in conn.execute(
        "SELECT id FROM row_records WHERE table_id = ?", (version_table_id,)
    ).fetchall():
        other_id = str(row["id"])
        if other_id == version_id:
            continue
        other_data = _row(conn, version_table_id, other_id) or {}
        for spec in specs:
            if spec in _ids_at(other_data, relation):
                others[spec].append(other_id)
    orphaned = [spec for spec in specs if not others[spec]]
    if orphaned:
        raise WriteError(
            "cleanup 只允许摘除跨版本重复挂载；以下需求在其它版本无挂载，拒绝摘除："
            + "、".join(orphaned)
        )
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='version_carryovers'"
    ).fetchone() is not None:
        for spec in specs:
            if conn.execute(
                "SELECT 1 FROM version_carryovers WHERE project_id = ? AND object_id = ?"
                " AND status = 'active' AND (source_version = ? OR target_version = ?) LIMIT 1",
                (project_id, spec, version_id, version_id),
            ).fetchone() is not None:
                raise WriteError(
                    f"对象 {spec} 存在活动顺延账本，cleanup 不得摘除其挂载"
                )
    remaining = [item for item in existing if item not in set(specs)]
    from . import write_service

    write_service.update_row(
        conn, version_table_id, version_id,
        {"values": {relation["id"]: remaining}},
        actor=actor, origin=origin, key_id=key_id, subject=caller_subject,
        caller_project_id=getattr(caller, "project_id", None),
        allow_version_scope_update=True,
    )
    return {
        "version": version_id,
        "removed": specs,
        "remaining": remaining,
        "changed": True,
    }


def adjust_case_manifest(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """146：授权清单调整（独立权限/预期修订/原因/审计/历史，可增删改序）。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {
        "cases", "case_list", "manifest", "expected_revision", "revision", "reason",
    })
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    cases = body.get("cases")
    if cases is None:
        cases = body.get("case_list")
    if cases is None:
        cases = body.get("manifest")
    if (
        not isinstance(cases, list)
        or any(not isinstance(item, str) or not item.strip() for item in cases)
    ):
        raise WriteError("授权清单调整必须提供 cases（非空字符串数组）")
    if len(set(cases)) != len(cases):
        raise WriteError("授权清单调整 cases 不能包含重复成员")
    reason = str(body.get("reason") or "").strip()
    if not reason:
        raise WriteError("授权清单调整必须提供非空 reason")
    expected = body.get("expected_revision")
    if expected is None:
        expected = body.get("revision")
    if not isinstance(expected, int) or isinstance(expected, bool):
        raise WriteError("授权清单调整必须提供整数 expected_revision")
    if caller is None or not getattr(caller, "project_id", None) == project_id:
        raise WriteError("该 API Key 未绑定当前项目", status=403)
    if contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT:
        agent = identity.resolve_agent(conn, caller, project_id)
        if agent["role"] != "test":
            raise WriteError("授权清单调整仅测试 Agent 可执行", status=403, code="forbidden")
    version_table_id, fields = _version_table(conn, project_id)
    manifest_field = next(
        (field for field in fields.values() if field["name"] == "用例清单"), None
    )
    if manifest_field is None:
        raise WriteError("版本表缺少「用例清单」字段")
    data = _row(conn, version_table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    manifest_fid = manifest_field["id"]
    current_revision = int(conn.execute(
        "SELECT COUNT(*) FROM business_changes"
        " WHERE table_id = ? AND row_id = ? AND field_id = ?",
        (version_table_id, version_id, manifest_fid),
    ).fetchone()[0])
    if expected != current_revision:
        raise WriteError(
            f"清单修订冲突：当前修订 {current_revision}，请求基于 expected_revision={expected}；"
            "请重新读取当前清单与修订后再调整",
            status=409,
            code="revision_conflict",
        )
    current = data.get(manifest_fid)
    current_list = [str(item) for item in current] if isinstance(current, list) else []
    changed = current_list != cases
    if changed:
        from . import write_service

        write_service.update_row(
            conn, version_table_id, version_id,
            {"values": {manifest_fid: cases}},
            actor=getattr(caller, "actor", "agent"), origin=origin,
            key_id=getattr(caller, "key_id", None),
            subject=getattr(caller, "subject_id", None),
            caller_project_id=project_id,
            allow_version_manifest_replace=True,
            change_reason=reason,
        )
    return {
        "version": version_id,
        "revision": current_revision + 1 if changed else current_revision,
        "cases": cases,
        "reason": reason,
        "changed": changed,
    }


def rollback_after_split(
    conn: sqlite3.Connection,
    project_id: str,
    spec_id: str,
    *,
    indep_table_id: str | None = None,
    version_id: str | None,
    actor: str,
    origin: str = "agent",
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
    require_holder: bool = False,
) -> dict[str, Any]:
    """拆分后回退：指定版本或所有持有原需求的活动版本。"""
    version_table_id, fields = _version_table(conn, project_id)
    if indep_table_id:
        relation = next(
            (
                f for f in fields.values()
                if f["type"] == "relation" and _relation_target(f) == indep_table_id
            ),
            None,
        )
        if relation is None:
            raise WriteError("版本表缺少指向该需求表的关系字段")
        _indep_table_id = indep_table_id
    else:
        relation, _indep_table_id = _indep_relation(conn, project_id, fields)
    if version_id:
        if _row(conn, version_table_id, version_id) is None:
            raise WriteError(f"版本不存在：{version_id}", status=404)
        holder = spec_id in _ids_at(_row(conn, version_table_id, version_id), relation)
        if not holder:
            if require_holder:
                raise WriteError(f"版本 {version_id} 未持有独立需求 {spec_id}")
            return {"rolled_back": [], "skipped": [{"version": version_id, "reason": "未持有原需求"}]}
        targets = [version_id]
    else:
        targets = []
        for row in conn.execute(
            "SELECT id FROM row_records WHERE table_id = ?", (version_table_id,)
        ).fetchall():
            if spec_id in _ids_at(_row(conn, version_table_id, row["id"]), relation):
                targets.append(row["id"])
    results = []
    for target in targets:
        results.append(rollback_version_to_light2(
            conn, version_table_id, target,
            actor=actor, origin=origin, key_id=key_id, subject=subject,
            caller_project_id=caller_project_id,
        ))
    return {"rolled_back": results}


def rollback_after_drop(
    conn: sqlite3.Connection,
    project_id: str,
    version_ids: list[str],
    *,
    actor: str,
    origin: str = "agent",
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
) -> list[dict[str, Any]]:
    version_table_id, _fields = _version_table(conn, project_id)
    return [
        rollback_version_to_light2(
            conn, version_table_id, version_id,
            actor=actor, origin=origin, key_id=key_id, subject=subject,
            caller_project_id=caller_project_id,
        )
        for version_id in version_ids
    ]
