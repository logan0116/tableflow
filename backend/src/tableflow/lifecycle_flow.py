"""范围调整与退回第2灯领域逻辑（093，场景13）。

- unlink：从版本独立需求管理摘除需求 + 测试设计/开发/开发验收/测试/测试验收退 todo；
- split：原需求拆分成功后，若活动版本持有原需求则退第2灯；
- drop：放弃需求后，受影响的活动版本退第2灯；cleanup 不在此处理；
只退节点，保留用例/清单/run/测试版本号/缺陷关联，不回滚三类状态。
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from . import contract_binding, dual_state, identity, init_flow, version_alive, version_stage
from .errors import WriteError

_BODY_KEYS = frozenset({"spec"})
_CLEANUP_BODY_KEYS = frozenset({
    "specs", "preview", "dry_run", "dryRun", "mode", "action", "operation_id",
    "reason", "expected_revision", "expected", "expected_digest",
    "baseline_digest", "confirm", "confirmation_id", "preview_id",
    "keep_version", "target_version", "targets", "versions", "candidate",
    "candidates", "force", "cleanup_summary", "objects",
})
_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
TZ = timezone(timedelta(hours=8))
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


def _now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _cleanup_semver(value: str) -> tuple[int, int, int] | None:
    match = _SEMVER_RE.match(str(value or "").strip())
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def _cleanup_specs(raw: Any, *, required: bool = True) -> list[str]:
    if raw is None:
        if required:
            raise WriteError("cleanup 必须提供非空的 specs 数组")
        return []
    if (
        not isinstance(raw, list)
        or any(not isinstance(item, str) or not item.strip() for item in raw)
        or (required and not raw)
    ):
        raise WriteError("cleanup 的 specs 必须是非空字符串数组")
    return list(dict.fromkeys(item.strip() for item in raw))


def _cleanup_rows_for_version(
    conn: sqlite3.Connection, version_table_id: str, relation: sqlite3.Row
) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    for row in conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (version_table_id,)
    ).fetchall():
        try:
            data = json.loads(row["data"]) if row["data"] else {}
        except ValueError:
            data = {}
        out.append((str(row["id"]), data if isinstance(data, dict) else {}))
    return out


def _cleanup_holders(
    rows: list[tuple[str, dict[str, Any]]],
    relation: sqlite3.Row,
    specs: list[str],
) -> dict[str, list[str]]:
    holders: dict[str, list[str]] = {spec: [] for spec in specs}
    for version_id, data in rows:
        ids = _ids_at(data, relation)
        for spec in specs:
            if spec in ids:
                holders[spec].append(version_id)
    return holders


def _cleanup_version_snapshot(
    conn: sqlite3.Connection,
    project_id: str,
    version_table_id: str,
    fields: dict[str, sqlite3.Row],
    version_id: str,
    relation: sqlite3.Row,
    data: dict[str, Any],
    specs: list[str],
) -> dict[str, Any]:
    computed: dict[str, Any] = {}
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='computed_values'"
    ).fetchone() is not None:
        names = {fid: field["name"] for fid, field in fields.items()}
        for row in conn.execute(
            "SELECT field_id, value, override_value FROM computed_values"
            " WHERE table_id = ? AND row_id = ?",
            (version_table_id, version_id),
        ).fetchall():
            raw = row["override_value"] if row["override_value"] is not None else row["value"]
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except ValueError:
                    pass
            computed[names.get(row["field_id"], row["field_id"])] = raw
    versions = {version_id: {"data": data, "computed": computed}}
    return {
        "version": version_id,
        "relation_field": {"id": relation["id"], "name": relation["name"]},
        "relations": _ids_at(data, relation),
        "target_specs": list(specs),
        "versions": versions,
    }


def _cleanup_baseline(
    conn: sqlite3.Connection,
    project_id: str,
    version_table_id: str,
    fields: dict[str, sqlite3.Row],
    relation: sqlite3.Row,
    target_version: str,
    specs: list[str],
    rows: list[tuple[str, dict[str, Any]]],
    *,
    epoch_offset: int = 0,
) -> tuple[str, int]:
    versions = {}
    for version_id, data in rows:
        snap = _cleanup_version_snapshot(
            conn, project_id, version_table_id, fields, version_id, relation, data, specs
        )
        versions[version_id] = snap
    object_rows = {}
    indep_table_id = None
    options = json.loads(relation["options"]) if relation["options"] else {}
    if isinstance(options, dict):
        indep_table_id = options.get("table_id")
    if isinstance(indep_table_id, str):
        for spec in specs:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
                (indep_table_id, spec),
            ).fetchone()
            if row is not None:
                object_rows[spec] = row["data"]
    ledger: list[dict[str, Any]] = []
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='version_carryovers'"
    ).fetchone() is not None:
        ledger = [
            dict(row)
            for row in conn.execute(
                "SELECT * FROM version_carryovers WHERE project_id = ?"
                " AND object_id IN (" + ",".join("?" for _ in specs) + ")",
                (project_id, *specs),
            ).fetchall()
        ] if specs else []
    epoch_row = conn.execute(
        "SELECT write_epoch FROM project_contracts WHERE project_id = ?",
        (project_id,),
    ).fetchone()
    write_epoch = int(epoch_row["write_epoch"]) if epoch_row is not None else 0
    payload = {
        "project_id": project_id,
        "target_version": target_version,
        "specs": specs,
        # 应用请求本身的 enforce_write 会递增一次写代次；扣除本次请求的固定增量，
        # 使“预览基线 == 应用内重校验基线”，同时仍能发现外部修订/状态变化。
        "write_epoch": write_epoch - epoch_offset,
        "business_changes": [
            dict(row)
            for row in conn.execute(
                "SELECT id, occurred_at, table_id, row_id, field_id, field_name,"
                " old_value, new_value, change_kind, reason FROM business_changes"
                " WHERE table_id = ? ORDER BY id",
                (version_table_id,),
            ).fetchall()
        ],
        "versions": {
            vid: {
                "data": snap["versions"][vid]["data"],
                "computed": snap["versions"][vid]["computed"],
                "relations": snap["relations"],
            }
            for vid, snap in versions.items()
        },
        "objects": object_rows,
        "carryovers": ledger,
    }
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return digest, int(digest[:8], 16)


def _cleanup_plan_context(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any],
    *,
    allow_empty_specs: bool = False,
    epoch_offset: int = 0,
) -> dict[str, Any]:
    version_table_id, fields = _version_table(conn, project_id)
    relation, indep_table_id = _indep_relation(conn, project_id, fields)
    target_data = _row(conn, version_table_id, version_id)
    if target_data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    target_existing = _ids_at(target_data, relation)
    raw_specs = body.get("specs")
    if raw_specs is None and allow_empty_specs:
        specs = []
    else:
        specs = _cleanup_specs(raw_specs, required=not allow_empty_specs)
    if not specs and allow_empty_specs:
        specs = list(target_existing)
    rows = _cleanup_rows_for_version(conn, version_table_id, relation)
    holders = _cleanup_holders(rows, relation, specs)
    target_readonly = version_alive.scope_readonly_reasons(
        conn, project_id, version_id, fields, target_data
    )
    rejections: list[str] = []
    ambiguity: list[dict[str, Any]] = []
    keep_versions: dict[str, str] = {}
    candidate_specs: list[str] = []
    noop_specs: list[str] = []
    unique_specs: list[str] = []
    requested_keep = str(body.get("keep_version") or "").strip() or None
    requested_target = str(body.get("target_version") or "").strip() or None
    raw_candidate = body.get("candidate")
    if raw_candidate is None:
        raw_candidate = body.get("candidates")
    candidate_values: list[str] = []
    if isinstance(raw_candidate, str) and raw_candidate.strip():
        candidate_values = [raw_candidate.strip()]
    elif isinstance(raw_candidate, list):
        candidate_values = [
            str(item).strip() for item in raw_candidate
            if isinstance(item, str) and item.strip()
        ]
    known_specs = {
        str(row["id"])
        for row in conn.execute(
            "SELECT id FROM row_records WHERE table_id = ?", (indep_table_id,)
        ).fetchall()
    }
    version_number_field = next(
        (field for field in fields.values() if field["name"] == "版本号"), None
    )
    row_by_id = {vid: data for vid, data in rows}
    for spec in specs:
        spec_holders = sorted(holders.get(spec, []))
        if not spec_holders:
            rejections.append(f"独立需求 {spec} 不存在或未被任何版本持有")
            continue
        keys = {vid: _cleanup_semver(vid) for vid in spec_holders}
        bad = [vid for vid, key in keys.items() if key is None]
        key_values = [key for key in keys.values() if key is not None]
        duplicates = len(key_values) != len(set(key_values))
        if version_number_field is not None:
            declared = [
                str(row_by_id.get(vid, {}).get(version_number_field["id"]) or "").strip()
                for vid in spec_holders
            ]
            declared = [value for value in declared if value]
            if len(declared) != len(set(declared)):
                duplicates = True
        if bad or duplicates:
            ambiguity.append({
                "spec": spec,
                "candidates": spec_holders,
                "reason": "无法按版本语义序唯一确定最早持有版本"
                + ("：版本号不可解析" if bad else "：存在语义序等价候选")
                + f"（{'、'.join(spec_holders)}）",
            })
            continue
        ordered = sorted(spec_holders, key=lambda vid: keys[vid])
        keep = ordered[0]
        keep_versions[spec] = keep
        if requested_target is not None and requested_target != version_id:
            rejections.append(
                f"目标版本必须是当前受管请求的 {version_id}，不能指定为 {requested_target}"
            )
        if requested_keep is not None and requested_keep != keep:
            rejections.append(
                f"需求 {spec} 的保留版本必须是 {keep}（最早持有/最早版本），"
                f"不能指定为 {requested_keep}；不得以清理范围或完成率更换保留对象"
            )
        if candidate_values:
            if keep not in candidate_values:
                rejections.append(
                    f"显式候选 {candidate_values} 未包含最早持有/保留版本 {keep}，"
                    "不得以显式候选更换保留对象"
                )
            elif len(candidate_values) == 1 and candidate_values[0] != keep:
                rejections.append(
                    f"显式候选 {candidate_values[0]} 不能替换最早持有版本 {keep}"
                )
        if spec not in target_existing:
            if spec not in known_specs:
                rejections.append(f"独立需求 {spec} 不存在")
            elif len(spec_holders) == 1 and spec_holders[0] == version_id:
                rejections.append(
                    f"cleanup 只允许摘除跨版本重复挂载；{spec} 仅在 {version_id} 挂载"
                )
            else:
                # 目标版本已无该挂载：幂等无变化（不重复创建备份/审计）。
                noop_specs.append(spec)
            continue
        if len(ordered) == 1:
            unique_specs.append(spec)
            continue
        if version_id == keep:
            rejections.append(
                f"版本 {version_id} 是需求 {spec} 的最早持有/保留版本；"
                "保留版本原计划只读，只允许从后续重复版本清理重复挂载"
            )
            continue
        if target_readonly:
            rejections.append(
                f"版本 {version_id} 为只读边界（{'；'.join(target_readonly)}），"
                "即使属于后续重复版本也不得作为 cleanup 目标"
            )
            continue
        if conn.execute(
            "SELECT 1 FROM version_carryovers WHERE project_id = ? AND object_id = ?"
            " AND status = 'active' AND (source_version = ? OR target_version = ?) LIMIT 1",
            (project_id, spec, version_id, version_id),
        ).fetchone() is not None:
            rejections.append(
                f"对象 {spec} 存在活动顺延账本，cleanup 不得摘除其挂载"
            )
            continue
        candidate_specs.append(spec)
    if target_readonly and specs and not any("只读边界" in item for item in rejections):
        # 只读目标即使没有可摘除项也明确报告只读拒绝
        rejections.append(
            f"版本 {version_id} 为只读边界（{'；'.join(target_readonly)}），"
            "不得作为 cleanup 目标"
        )
    # 目标版本未持有请求项且其余为已清理项：幂等无变化
    held_requested = [spec for spec in specs if spec in target_existing]
    noop = (
        (not held_requested and bool(noop_specs) and not rejections and not ambiguity)
        or (bool(unique_specs) and not candidate_specs and not rejections and not ambiguity)
    )
    if held_requested and not candidate_specs and not rejections and not ambiguity:
        # 已有重复但全部由活动账本保护等已在上面转成拒绝；此处保持无候选无变化
        noop = True
    ok = not rejections and not ambiguity and bool(candidate_specs)
    digest, revision = _cleanup_baseline(
        conn, project_id, version_table_id, fields, relation, version_id, specs, rows,
        epoch_offset=epoch_offset,
    )
    keep_unique = sorted(set(keep_versions.values()))
    keep_display: Any
    if len(keep_unique) == 1:
        keep_display = keep_unique[0]
    elif keep_unique:
        keep_display = keep_unique
    else:
        keep_display = None
    return {
        "project_id": project_id,
        "version_table_id": version_table_id,
        "fields": fields,
        "relation": relation,
        "indep_table_id": indep_table_id,
        "version_id": version_id,
        "target_data": target_data,
        "target_existing": target_existing,
        "specs": specs,
        "specs_requested": list(dict.fromkeys(specs)),
        "holders": holders,
        "keep_versions": keep_versions,
        "keep_version": keep_display,
        "keep_basis": "最早持有/最早版本（版本语义序最小）",
        "target_readonly": target_readonly,
        "candidate_specs": candidate_specs,
        "noop_specs": noop_specs,
        "unique_specs": unique_specs,
        "rejections": rejections,
        "rejected": bool(rejections or ambiguity),
        "ambiguity": ambiguity,
        "ok": ok,
        "noop": noop,
        "changed": bool(ok and candidate_specs),
        "removed": candidate_specs if ok else [],
        "planned_removed": candidate_specs,
        "remaining": [
            item for item in target_existing if item not in set(candidate_specs if ok else [])
        ],
        "impact": {
            "target_version": version_id,
            "keep_version": keep_display,
            "objects": candidate_specs,
            "relations_removed": candidate_specs,
            "remaining": [
                item for item in target_existing
                if item not in set(candidate_specs)
            ],
        },
        "baseline_digest": digest,
        "confirmation_id": digest[:24],
        "expected_revision": revision,
    }


def cleanup_preview_context(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller=None,
) -> dict[str, Any]:
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _CLEANUP_BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    if caller is not None:
        _caller_identity(conn, project_id, caller, "范围去重清理")
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        return _legacy_cleanup_preview(conn, project_id, version_id, body)
    ctx = _cleanup_plan_context(
        conn, project_id, version_id, body, allow_empty_specs=True
    )
    preview_ok = bool(
        ctx["ok"] or (ctx["noop"] and not ctx["rejections"] and not ctx["ambiguity"])
    )
    return {
        "version": version_id,
        "target_version": version_id,
        "keep_version": ctx["keep_version"],
        "kept_version": ctx["keep_version"],
        "kept_versions": ctx["keep_versions"],
        "keep_basis": ctx["keep_basis"],
        "objects": ctx["specs"] or ctx["candidate_specs"],
        "removable_objects": ctx["candidate_specs"],
        "specs": ctx["specs"],
        "holders": ctx["holders"],
        "removed": ctx["planned_removed"],
        "remaining": ctx["impact"]["remaining"],
        "impact": ctx["impact"],
        "rejections": ctx["rejections"],
        "rejected": ctx["rejected"],
        "ambiguity": ctx["ambiguity"],
        "ok": preview_ok,
        "allowed": preview_ok,
        "noop": ctx["noop"],
        "changed": False,
        "preview": True,
        "confirmation_id": ctx["confirmation_id"],
        "expected_revision": ctx["expected_revision"],
        "baseline_digest": ctx["baseline_digest"],
        "retained_version": ctx["keep_version"],
        "retain_version": ctx["keep_version"],
        "retained_versions": sorted(set(ctx["keep_versions"].values())),
        "retain_basis": ctx["keep_basis"],
        "retained_basis": ctx["keep_basis"],
        "target_versions": [version_id],
        "scope_impact": {
            "target_version": version_id,
            "objects": ctx["candidate_specs"],
            "removed": ctx["planned_removed"],
            "remaining": ctx["impact"]["remaining"],
        },
        "target_before": {
            "version": version_id,
            "relations": ctx["target_existing"],
        },
        "target_after": {
            "version": version_id,
            "relations": ctx["impact"]["remaining"],
        },
        "keep_scope": {
            "versions": sorted(set(ctx["keep_versions"].values())),
            "specs": ctx["specs"],
            "holders": ctx["holders"],
        },
        "reject_reasons": ctx["rejections"],
        "conflicts": ctx["ambiguity"],
        "dry_run": True,
        "unique_specs": ctx.get("unique_specs") or [],
    }


def _legacy_cleanup_preview(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    """旧契约兼容：按 036/139 原有 cleanup 语义做只读预检，不套 board@8 新字段。"""
    version_table_id, fields = _version_table(conn, project_id)
    relation, _indep_table_id = _indep_relation(conn, project_id, fields)
    data = _row(conn, version_table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    raw_specs = body.get("specs")
    specs = (
        list(dict.fromkeys(item.strip() for item in raw_specs if isinstance(item, str) and item.strip()))
        if isinstance(raw_specs, list) else []
    )
    existing = _ids_at(data, relation)
    rejections: list[str] = []
    if not specs:
        rejections.append("cleanup 必须提供非空的 specs 数组")
    not_here = [spec for spec in specs if spec not in existing]
    if not_here:
        rejections.append(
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
    orphaned = [spec for spec in specs if not others.get(spec)]
    if orphaned and specs:
        rejections.append(
            "cleanup 只允许摘除跨版本重复挂载；以下需求在其它版本无挂载，拒绝摘除："
            + "、".join(orphaned)
        )
    for spec in specs:
        if conn.execute(
            "SELECT 1 FROM version_carryovers WHERE project_id = ? AND object_id = ?"
            " AND status = 'active' AND (source_version = ? OR target_version = ?) LIMIT 1",
            (project_id, spec, version_id, version_id),
        ).fetchone() is not None:
            rejections.append(f"对象 {spec} 存在活动顺延账本，cleanup 不得摘除其挂载")
    remaining = [item for item in existing if item not in set(specs)]
    ok = not rejections and bool(specs)
    return {
        "version": version_id,
        "target_version": version_id,
        "keep_version": None,
        "retained_version": None,
        "kept_version": None,
        "kept_versions": {},
        "keep_basis": "旧契约兼容：按原有 cleanup 语义（不套 board@8 新字段）",
        "objects": specs if ok else [],
        "specs": specs,
        "removed": specs if ok else [],
        "remaining": remaining,
        "impact": {
            "target_version": version_id,
            "objects": specs if ok else [],
            "removed": specs if ok else [],
            "remaining": remaining,
        },
        "rejections": rejections,
        "rejected": bool(rejections),
        "ambiguity": [],
        "ok": ok,
        "allowed": ok,
        "changed": False,
        "noop": not specs and not rejections,
        "preview": True,
        "legacy_contract": True,
    }


def _legacy_cleanup_requirements(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any],
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """旧契约兼容：保留 036/139 原有 cleanup 行为，不引入 board@8 清理边界。"""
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
    relation, _indep_table_id = _indep_relation(conn, project_id, fields)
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
        "target_version": version_id,
        "removed": specs,
        "remaining": remaining,
        "changed": True,
        "legacy_contract": True,
    }


def _check_cleanup_expectation(ctx: dict[str, Any], body: dict[str, Any]) -> None:
    expected_digest = (
        body.get("expected_digest")
        or body.get("baseline_digest")
        or body.get("confirmation_id")
        or body.get("confirm")
        or body.get("preview_id")
    )
    if expected_digest is not None:
        if str(expected_digest) not in (
            ctx["baseline_digest"], ctx["confirmation_id"]
        ):
            raise WriteError(
                "cleanup 预览基线已变化（摘要/确认号不一致）：请重新预览确认后应用，零写入",
                status=409,
                code="cleanup_conflict",
            )
    expected_revision = body.get("expected_revision")
    if expected_revision is not None:
        if (
            not isinstance(expected_revision, int)
            or isinstance(expected_revision, bool)
            or expected_revision != ctx["expected_revision"]
        ):
            raise WriteError(
                f"cleanup 修订冲突：当前基线修订 {ctx['expected_revision']}，"
                f"请求基于 {expected_revision!r}；请重新预览确认，零写入",
                status=409,
                code="cleanup_conflict",
            )
    expected = body.get("expected")
    if isinstance(expected, dict):
        if "revision" in expected and expected.get("revision") != ctx["expected_revision"]:
            raise WriteError(
                "cleanup 修订冲突：预览后状态已变化，请重新预览确认，零写入",
                status=409,
                code="cleanup_conflict",
            )
        for key in ("confirmation_id", "baseline_digest"):
            if key in expected and str(expected[key]) not in (
                ctx["baseline_digest"], ctx["confirmation_id"]
            ):
                raise WriteError(
                    "cleanup 预览基线已变化，请重新预览确认，零写入",
                    status=409,
                    code="cleanup_conflict",
                )
        if "keep_version" in expected and expected["keep_version"] != ctx["keep_version"]:
            raise WriteError(
                "cleanup 保留版本与当前最早持有版本不一致，请重新预览确认，零写入",
                status=409,
                code="cleanup_conflict",
            )


def _cleanup_backup_snapshot(
    conn: sqlite3.Connection, ctx: dict[str, Any], specs: list[str]
) -> dict[str, Any]:
    version_id = ctx["version_id"]
    fields = ctx["fields"]
    relation = ctx["relation"]
    rows = _cleanup_rows_for_version(conn, ctx["version_table_id"], relation)
    versions = {}
    for vid, data in rows:
        snap = _cleanup_version_snapshot(
            conn, ctx["project_id"], ctx["version_table_id"], fields, vid,
            relation, data, specs,
        )
        versions[vid] = snap
    objects = {}
    for spec in specs:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (ctx["indep_table_id"], spec),
        ).fetchone()
        objects[spec] = row["data"] if row is not None else None
    computed = {}
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='computed_values'"
    ).fetchone() is not None:
        for row in conn.execute(
            "SELECT row_id, field_id, value, override_value FROM computed_values"
            " WHERE table_id = ?",
            (ctx["version_table_id"],),
        ).fetchall():
            computed[f"{row['row_id']}:{row['field_id']}"] = (
                row["override_value"]
                if row["override_value"] is not None else row["value"]
            )
    ledger = [
        dict(row)
        for row in conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id = ?"
            " AND object_id IN (" + ",".join("?" for _ in specs) + ")",
            (ctx["project_id"], *specs),
        ).fetchall()
    ] if specs else []
    return {
        "captured_at": _now_iso(),
        "target_version": version_id,
        "keep_version": ctx["keep_version"],
        "keep_versions": ctx["keep_versions"],
        "objects": objects,
        "versions": versions,
        "computed_values": computed,
        "carryovers": ledger,
        "relation_field": {"id": relation["id"], "name": relation["name"]},
    }


def _persist_cleanup_backup(
    conn: sqlite3.Connection,
    ctx: dict[str, Any],
    *,
    specs: list[str],
    operation_id: str,
    reason: str,
    actor: str,
) -> dict[str, Any]:
    snapshot = _cleanup_backup_snapshot(conn, ctx, specs)
    now = _now_iso()
    keep = ctx["keep_version"]
    keep_text = json.dumps(keep, ensure_ascii=False) if not isinstance(keep, str) else keep
    cur = conn.execute(
        "INSERT INTO cleanup_backups"
        " (project_id, version_id, keep_version, target_version, objects, operation_id,"
        "  reason, snapshot, created_by, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ctx["project_id"], ctx["version_id"], keep_text, ctx["version_id"],
            json.dumps(specs, ensure_ascii=False), operation_id, reason,
            json.dumps(snapshot, ensure_ascii=False), actor, now,
        ),
    )
    backup_id = int(cur.lastrowid)
    return {
        "id": backup_id,
        "backup_id": backup_id,
        "project_id": ctx["project_id"],
        "version_id": ctx["version_id"],
        "target_version": ctx["version_id"],
        "keep_version": keep,
        "objects": specs,
        "operation_id": operation_id,
        "reason": reason,
        "snapshot": snapshot,
        "created_by": actor,
        "created_at": now,
    }


def _persist_cleanup_audit(
    conn: sqlite3.Connection,
    ctx: dict[str, Any],
    *,
    specs: list[str],
    operation_id: str,
    reason: str,
    actor: str,
    backup_id: int | None,
) -> dict[str, Any]:
    now = _now_iso()
    keep = ctx["keep_version"]
    keep_text = json.dumps(keep, ensure_ascii=False) if not isinstance(keep, str) else keep
    cur = conn.execute(
        "INSERT INTO cleanup_audits"
        " (project_id, version_id, keep_version, target_version, objects, operation_id,"
        "  actor, reason, backup_id, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ctx["project_id"], ctx["version_id"], keep_text, ctx["version_id"],
            json.dumps(specs, ensure_ascii=False), operation_id, actor, reason,
            backup_id, now,
        ),
    )
    return {
        "id": int(cur.lastrowid),
        "audit_id": int(cur.lastrowid),
        "project_id": ctx["project_id"],
        "version_id": ctx["version_id"],
        "target_version": ctx["version_id"],
        "keep_version": keep,
        "objects": specs,
        "operation_id": operation_id,
        "actor": actor,
        "reason": reason,
        "backup_id": backup_id,
        "created_at": now,
    }


def _apply_cleanup_targets(
    conn: sqlite3.Connection,
    project_id: str,
    targets: list[tuple[str, dict[str, Any]]],
    *,
    caller,
    origin: str,
) -> dict[str, Any]:
    subject, key_id, actor, caller_subject = _caller_identity(
        conn, project_id, caller, "范围去重清理"
    )
    contexts: list[tuple[dict[str, Any], dict[str, Any], list[str]]] = []
    rejections: list[str] = []
    ambiguity: list[dict[str, Any]] = []
    for version_id, body in targets:
        ctx = _cleanup_plan_context(
            conn, project_id, version_id, body, epoch_offset=1
        )
        _check_cleanup_expectation(ctx, body)
        rejections.extend(
            f"{version_id}：{item}" for item in ctx["rejections"]
        )
        ambiguity.extend(
            {"version": version_id, **item} for item in ctx["ambiguity"]
        )
        contexts.append((ctx, body, ctx["candidate_specs"]))
    if rejections or ambiguity:
        parts = rejections + [
            f"{item.get('version')}：{item.get('reason')}" for item in ambiguity
        ]
        raise WriteError(
            "cleanup 预检未通过（整批零写入）：" + "；".join(parts),
            status=409 if ambiguity else 400,
            code="cleanup_rejected",
        )
    active = [item for item in contexts if item[0]["candidate_specs"]]
    if not active:
        version_id = targets[0][0] if targets else ""
        return {
            "version": version_id,
            "target_version": version_id,
            "changed": False,
            "noop": True,
            "removed": [],
            "remaining": contexts[0][0]["target_existing"] if contexts else [],
            "keep_version": contexts[0][0]["keep_version"] if contexts else None,
            "objects": [],
            "results": [],
            "operation_id": None,
            "backups": [],
            "audits": [],
        }
    operation_id = None
    reason = None
    for _ctx, body, _specs in active:
        if body.get("operation_id") and operation_id is None:
            operation_id = str(body.get("operation_id"))
        if body.get("reason") and reason is None:
            reason = str(body.get("reason"))
    operation_id = operation_id or f"cleanup-{uuid.uuid4().hex[:12]}"
    reason = (reason or "清理后续重复挂载（保留最早版本原计划）").strip()
    results = []
    backups = []
    audits = []
    from . import write_service

    for ctx, body, specs in active:
        backup = _persist_cleanup_backup(
            conn, ctx, specs=specs, operation_id=operation_id, reason=reason, actor=actor
        )
        audit = _persist_cleanup_audit(
            conn, ctx, specs=specs, operation_id=operation_id, reason=reason,
            actor=actor, backup_id=backup["id"],
        )
        remaining = [item for item in ctx["target_existing"] if item not in set(specs)]
        write_service.update_row(
            conn, ctx["version_table_id"], ctx["version_id"],
            {"values": {ctx["relation"]["id"]: remaining}},
            actor=actor, origin=origin, key_id=key_id, subject=caller_subject,
            caller_project_id=getattr(caller, "project_id", None),
            allow_version_scope_update=True, change_reason=reason,
        )
        backups.append(backup)
        audits.append(audit)
        results.append({
            "version": ctx["version_id"],
            "target_version": ctx["version_id"],
            "keep_version": ctx["keep_version"],
            "objects": specs,
            "removed": specs,
            "remaining": remaining,
            "changed": True,
            "impact": ctx["impact"],
            "backup_id": backup["id"],
            "audit_id": audit["id"],
            "confirmation_id": ctx["confirmation_id"],
            "expected_revision": ctx["expected_revision"],
        })
    if len(results) == 1:
        first = results[0]
        return {
            **first,
            "operation_id": operation_id,
            "reason": reason,
            "actor": actor,
            "backup": backups[0],
            "backups": backups,
            "audit": audits[0],
            "audits": audits,
            "audit_id": audits[0]["id"],
            "results": results,
        }
    return {
        "version": results[0]["version"],
        "target_version": results[0]["target_version"],
        "keep_version": results[0]["keep_version"],
        "keep_versions": {r["version"]: r["keep_version"] for r in results},
        "objects": [obj for r in results for obj in r["objects"]],
        "removed": [obj for r in results for obj in r["objects"]],
        "changed": True,
        "operation_id": operation_id,
        "reason": reason,
        "actor": actor,
        "backup": backups[0],
        "backups": backups,
        "audit": audits[0],
        "audits": audits,
        "results": results,
    }


def cleanup_preview_noop(
    conn: sqlite3.Connection, project_id: str, version_id: str, body: Any
) -> dict[str, Any] | None:
    """154：应用入口的只读 no-op 预判（供路由在写审计前短路幂等清理）。"""
    if not isinstance(body, dict) or body.get("preview"):
        return None
    if body.get("targets") or body.get("versions"):
        return None
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        return None
    try:
        ctx = _cleanup_plan_context(
            conn, project_id, version_id, body, allow_empty_specs=False
        )
    except WriteError:
        return None
    if ctx["noop"] and not ctx["rejections"] and not ctx["ambiguity"]:
        return {
            "version": version_id,
            "target_version": version_id,
            "keep_version": ctx["keep_version"],
            "objects": ctx["noop_specs"],
            "removed": [],
            "remaining": ctx["target_existing"],
            "changed": False,
            "noop": True,
        }
    return None


def cleanup_batch_requirements(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
    preview: bool = False,
) -> dict[str, Any]:
    """154：项目级批量 cleanup（显式目标列表；任一目标非法整批零写入）。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _CLEANUP_BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    raw_targets = body.get("targets")
    if raw_targets is None:
        raw_targets = body.get("versions")
    if raw_targets is None:
        single_version = (
            body.get("version") or body.get("version_id") or body.get("target_version")
        )
        if isinstance(single_version, str) and single_version.strip():
            raw_targets = [{
                "version": single_version.strip(),
                "specs": body.get("specs"),
            }]
    if isinstance(raw_targets, dict):
        raw_targets = [
            {"version": vid, "specs": specs} for vid, specs in raw_targets.items()
        ]
    if not isinstance(raw_targets, list) or not raw_targets:
        raise WriteError("批量 cleanup 必须提供非空的 targets 数组")
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        # 旧契约兼容：按原有逐目标清理语义处理（不套 board@8 新边界）。
        if preview:
            results = []
            for item in raw_targets:
                if isinstance(item, str):
                    item = {"version": item, "specs": body.get("specs")}
                if not isinstance(item, dict):
                    raise WriteError("cleanup 目标必须是对象")
                vid = item.get("version") or item.get("version_id") or item.get("target_version")
                target_body = {
                    key: value for key, value in body.items()
                    if key in _CLEANUP_BODY_KEYS and key not in ("targets", "versions")
                }
                target_body.update({
                    key: value for key, value in item.items()
                    if key in _CLEANUP_BODY_KEYS and key not in ("targets", "versions")
                })
                target_body["preview"] = True
                results.append(cleanup_preview_context(
                    conn, project_id, str(vid or ""), target_body
                ))
            return {
                "preview": True,
                "targets": results,
                "rejections": [],
                "ambiguity": [],
                "ok": all(x.get("ok") for x in results),
                "changed": False,
                "noop": all(x.get("noop") for x in results),
                "legacy_contract": True,
            }
        results = []
        for item in raw_targets:
            if isinstance(item, str):
                item = {"version": item, "specs": body.get("specs")}
            if not isinstance(item, dict):
                raise WriteError("cleanup 目标必须是对象")
            vid = item.get("version") or item.get("version_id") or item.get("target_version")
            target_body = {
                key: value for key, value in body.items()
                if key not in ("targets", "versions")
            }
            target_body.update(item)
            result = _legacy_cleanup_requirements(
                conn, project_id, str(vid or ""), target_body,
                caller=caller, origin=origin,
            )
            results.append(result)
        return {
            "version": results[0]["version"] if results else "",
            "changed": any(item.get("changed") for item in results),
            "results": results,
            "legacy_contract": True,
        }
    top_specs = body.get("specs")
    targets: list[tuple[str, dict[str, Any]]] = []
    for index, item in enumerate(raw_targets, start=1):
        if isinstance(item, str):
            item = {"version": item, "specs": top_specs}
        if not isinstance(item, dict):
            raise WriteError(f"第 {index} 个 cleanup 目标必须是对象")
        version_id = (
            item.get("version") or item.get("version_id") or item.get("target_version")
        )
        if not isinstance(version_id, str) or not version_id.strip():
            raise WriteError(f"第 {index} 个 cleanup 目标缺少 version")
        target_body = {
            key: value for key, value in body.items()
            if key not in ("targets", "versions")
        }
        target_body.update({
            key: value for key, value in item.items()
            if key in _CLEANUP_BODY_KEYS
        })
        if "specs" not in target_body and top_specs is not None:
            target_body["specs"] = top_specs
        targets.append((version_id.strip(), target_body))
    if preview:
        if caller is not None:
            _caller_identity(conn, project_id, caller, "范围去重清理")
        previews = []
        rejections: list[str] = []
        ambiguity = []
        for version_id, target_body in targets:
            target_body = dict(target_body)
            target_body["preview"] = True
            pv = cleanup_preview_context(conn, project_id, version_id, target_body)
            previews.append(pv)
            rejections.extend(f"{version_id}：{item}" for item in pv["rejections"])
            ambiguity.extend({"version": version_id, **item} for item in pv["ambiguity"])
        merged_holds: dict[str, str] = {}
        for pv in previews:
            merged_holds.update(pv.get("kept_versions") or {})
        unique_keeps = sorted(set(merged_holds.values()))
        batch_keep: Any = (
            unique_keeps[0] if len(unique_keeps) == 1
            else unique_keeps if unique_keeps else None
        )
        return {
            "preview": True,
            "targets": previews,
            "rejections": rejections,
            "ambiguity": ambiguity,
            "ok": all(item["ok"] for item in previews) and not rejections and not ambiguity,
            "allowed": all(item["ok"] for item in previews) and not rejections and not ambiguity,
            "rejected": bool(rejections or ambiguity),
            "keep_version": batch_keep,
            "kept_version": batch_keep,
            "keep_versions": merged_holds,
            "keep_basis": "最早持有/最早版本（版本语义序最小）",
            "target_versions": [item["target_version"] for item in previews],
            "objects": [obj for item in previews for obj in item["objects"]],
            "impact": {
                "targets": [item.get("impact") or {} for item in previews],
                "objects": [obj for item in previews for obj in item["objects"]],
            },
            "changed": False,
            "noop": all(item["noop"] for item in previews),
        }
    return _apply_cleanup_targets(
        conn, project_id, targets, caller=caller, origin=origin
    )


def cleanup_requirements(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """036/139/154：受管 cleanup 去重入口；保留最早版本计划，支持预览/备份/审计。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _CLEANUP_BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    want_preview = bool(
        body.get("preview") or body.get("dry_run") or body.get("dryRun")
        or str(body.get("mode") or "").lower() == "preview"
        or str(body.get("action") or "").lower() == "preview"
    )
    if body.get("targets") or body.get("versions"):
        return cleanup_batch_requirements(
            conn, project_id, body, caller=caller, origin=origin, preview=want_preview
        )
    if want_preview:
        return cleanup_preview_context(
            conn, project_id, version_id, body, caller=caller
        )
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        return _legacy_cleanup_requirements(
            conn, project_id, version_id, body, caller=caller, origin=origin
        )
    subject, key_id, actor, caller_subject = _caller_identity(
        conn, project_id, caller, "范围去重清理"
    )
    ctx = _cleanup_plan_context(
        conn, project_id, version_id, body, epoch_offset=1
    )
    _check_cleanup_expectation(ctx, body)
    if ctx["rejections"] or ctx["ambiguity"]:
        parts = ctx["rejections"] + [
            f"{item.get('reason')}（候选：{'、'.join(item.get('candidates') or [])}）"
            for item in ctx["ambiguity"]
        ]
        raise WriteError(
            "cleanup 预检未通过："
            + "；".join(parts)
            + "（整批零写入，请修正目标或重新预览确认）",
            status=409 if ctx["ambiguity"] else 400,
            code="cleanup_rejected",
        )
    if not ctx["ok"]:
        if ctx["noop"]:
            return {
                "version": version_id,
                "target_version": version_id,
                "keep_version": ctx["keep_version"],
                "keep_versions": ctx["keep_versions"],
                "objects": ctx["noop_specs"],
                "removed": [],
                "remaining": ctx["target_existing"],
                "changed": False,
                "noop": True,
                "confirmation_id": ctx["confirmation_id"],
                "expected_revision": ctx["expected_revision"],
                "impact": ctx["impact"],
            }
        raise WriteError(
            "cleanup 预检未通过：目标版本需存在可清理的后续重复挂载",
            status=400,
            code="cleanup_rejected",
        )
    return _apply_cleanup_targets(
        conn, project_id, [(version_id, body)], caller=caller, origin=origin
    )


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
    status_field = next(
        (field for field in fields.values() if field["name"] == "发布状态"), None
    )
    status = data.get(status_field["id"]) if status_field is not None else None
    if status != "planned":
        raise WriteError(
            f"版本 {version_id} 发布状态为 {status or '空'}：已发布/已关闭历史版本默认拒绝清单调整，"
            "原清单、执行记录、验收事实与发布/交付记录必须保留",
            status=409,
            code="manifest_frozen",
        )
    delivery_exists = False
    try:
        delivery_exists = conn.execute(
            "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
            (project_id, version_id),
        ).fetchone() is not None
    except sqlite3.OperationalError:
        delivery_exists = False
    if delivery_exists:
        raise WriteError(
            f"版本 {version_id} 已封版（存在交付记录）：默认拒绝清单调整，"
            "原清单、执行记录、封版/交付记录与验收事实必须保留",
            status=409,
            code="manifest_frozen",
        )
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
