"""133-AR：版本 alive 状态、历史回填与单活版本挂载辅助。"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .errors import WriteError

ALIVE_FIELD_NAME = "alive"
MOUNT_FIELD_NAMES = ("独立需求管理", "依赖需求管理", "关联的已知bug", "Bug管理")


def alive_field(fields: dict[str, sqlite3.Row]) -> sqlite3.Row | None:
    return next(
        (field for field in fields.values() if field["name"] == ALIVE_FIELD_NAME), None
    )


def _field_by_name(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    return next((field for field in fields.values() if field["name"] == name), None)


def _parse_options(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def _terminal(data: dict[str, Any], fields: dict[str, sqlite3.Row]) -> bool:
    from . import version_stage

    nodes = version_stage.stage_nodes(fields) or []
    by_key = {key: field for field, key in nodes if key is not None}
    accept = by_key.get("test_accept")
    if accept is not None and data.get(accept["id"]) in ("done", "failed"):
        return True
    status = _field_by_name(fields, "发布状态")
    if status is not None and data.get(status["id"]) in ("released", "dropped"):
        return True
    return False


def alive_value(
    fields: dict[str, sqlite3.Row], data: dict[str, Any]
) -> bool | None:
    """显式 alive 值；字段缺失时返回 None。"""
    field = alive_field(fields)
    if field is None:
        return None
    raw = data.get(field["id"])
    return raw if isinstance(raw, bool) else None


def is_alive(fields: dict[str, sqlite3.Row], data: dict[str, Any]) -> bool:
    """有效进行中语义：终态已结束一律非 alive；缺省/未回填按保守规则推导。"""
    if _terminal(data, fields):
        return False
    value = alive_value(fields, data)
    if value is not None:
        return value
    return True


def scope_readonly_reasons(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    fields: dict[str, sqlite3.Row],
    data: dict[str, Any],
) -> list[str]:
    """154：版本原计划/范围只读边界原因（已验收、闭合、封版、发布、关闭）。"""
    reasons: list[str] = []
    status_field = _field_by_name(fields, "发布状态")
    status = data.get(status_field["id"]) if status_field is not None else None
    if status == "released":
        reasons.append("已发布（released），历史只读")
    elif status == "dropped":
        reasons.append("已关闭（dropped），历史只读")
    elif status == "sealed":
        reasons.append("已封版（sealed），历史只读")
    elif status != "planned":
        reasons.append(f"发布状态={status or '空'}，非 planned 历史只读")
    try:
        deliveries = conn.execute(
            "SELECT status FROM deliveries WHERE project_id = ? AND version_id = ?",
            (project_id, version_id),
        ).fetchall()
    except sqlite3.OperationalError:
        deliveries = []
    for row in deliveries:
        delivery_status = row["status"] if isinstance(row, sqlite3.Row) else row[0]
        if delivery_status == "sealed":
            reasons.append("已封版（存在 sealed 交付记录），历史只读")
            break
        if delivery_status == "released":
            reasons.append("已发布（存在 released 交付记录），历史只读")
            break
    nodes = {}
    from . import version_stage

    for field, key in version_stage.stage_nodes(fields) or []:
        if key is not None:
            nodes[key] = data.get(field["id"])
    if nodes.get("dev_accept") == "done":
        reasons.append("开发验收已 done（已验收/原计划已闭合），历史只读")
    if nodes.get("test_accept") in ("done", "failed"):
        reasons.append(
            f"测试验收={nodes.get('test_accept')}（已验收/终态），历史只读"
        )
    if alive_value(fields, data) is False and not any(
        "历史只读" in reason for reason in reasons
    ):
        reasons.append("alive=false（已完成/已关闭），历史只读")
    return reasons


def version_table(
    conn: sqlite3.Connection, project_id: str
) -> tuple[str, dict[str, sqlite3.Row]] | None:
    from . import version_stage
    from . import write_service

    rows = conn.execute(
        'SELECT id FROM tables WHERE project_id = ? ORDER BY "order" ASC, id ASC',
        (project_id,),
    ).fetchall()
    for row in rows:
        fields = write_service._fields_map(conn, row["id"])
        if version_stage.stage_nodes(fields) is not None:
            return row["id"], fields
    return None


def load_version(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> tuple[str, dict[str, sqlite3.Row], dict[str, Any]] | None:
    found = version_table(conn, project_id)
    if found is None:
        return None
    table_id, fields = found
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
        (table_id, version_id),
    ).fetchone()
    if row is None:
        return None
    try:
        data = json.loads(row["data"]) or {}
    except ValueError:
        data = {}
    return table_id, fields, data if isinstance(data, dict) else {}


def ensure_alive_field(conn: sqlite3.Connection, project_id: str) -> str | None:
    found = version_table(conn, project_id)
    if found is None:
        return None
    table_id, fields = found
    existing = alive_field(fields)
    if existing is not None:
        return existing["id"]
    candidate = f"{table_id}-alive"
    index = 2
    while conn.execute("SELECT 1 FROM fields WHERE id = ?", (candidate,)).fetchone():
        candidate = f"{table_id}-alive-{index}"
        index += 1
    order = conn.execute(
        'SELECT COALESCE(MAX("order"), 0) + 1 FROM fields WHERE table_id = ?',
        (table_id,),
    ).fetchone()[0]
    conn.execute(
        'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
        " VALUES (?, ?, ?, 'boolean', ?, ?, 1)",
        (
            candidate,
            table_id,
            ALIVE_FIELD_NAME,
            json.dumps(
                {"default": True, "constraints": {"required": True}},
                ensure_ascii=False,
            ),
            order,
        ),
    )
    return candidate


def backfill_project(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """幂等补齐 alive 字段并按终态保守回填；不改写已有非终态显式值。"""
    found = version_table(conn, project_id)
    if found is None:
        return {"updated": 0, "field_id": None}
    table_id, fields = found
    ensured = ensure_alive_field(conn, project_id)
    assert ensured is not None
    fields = _fields_map_after(conn, table_id)
    alive = alive_field(fields)
    assert alive is not None
    updated = 0
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
    ).fetchall()
    for row in rows:
        try:
            data = json.loads(row["data"]) or {}
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        raw = data.get(alive["id"])
        if _terminal(data, fields):
            desired = False
        elif isinstance(raw, bool):
            desired = raw
        else:
            desired = True
        if raw is desired:
            continue
        data[alive["id"]] = desired
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row["id"]),
        )
        updated += 1
    return {"updated": updated, "field_id": alive["id"]}


def _fields_map_after(
    conn: sqlite3.Connection, table_id: str
) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        'SELECT id, name, type, options, "order" FROM fields WHERE table_id = ?',
        (table_id,),
    ).fetchall()
    return {row["id"]: row for row in rows}


def remove_alive_field(conn: sqlite3.Connection, project_id: str) -> None:
    found = version_table(conn, project_id)
    if found is None:
        return
    table_id, fields = found
    field = alive_field(fields)
    if field is None:
        return
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
    ).fetchall()
    for row in rows:
        try:
            data = json.loads(row["data"]) or {}
        except ValueError:
            continue
        if not isinstance(data, dict) or field["id"] not in data:
            continue
        data.pop(field["id"], None)
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row["id"]),
        )
    conn.execute("DELETE FROM fields WHERE id = ?", (field["id"],))


def mount_fields(
    fields: dict[str, sqlite3.Row],
) -> list[tuple[sqlite3.Row, str]]:
    out: list[tuple[sqlite3.Row, str]] = []
    for field in fields.values():
        if field["name"] not in MOUNT_FIELD_NAMES:
            continue
        target = _parse_options(field["options"]).get("table_id")
        if isinstance(target, str) and target:
            out.append((field, target))
    return out


def mount_conflicts(
    conn: sqlite3.Connection,
    project_id: str,
    object_table: str,
    object_id: str,
    *,
    exclude_versions: set[str] | None = None,
) -> list[str]:
    """返回其他 alive 版本中已有该对象范围挂载的版本号。"""
    excluded = exclude_versions or set()
    found = version_table(conn, project_id)
    if found is None:
        return []
    table_id, fields = found
    mounts = [
        (field, target)
        for field, target in mount_fields(fields)
        if target == object_table
    ]
    if not mounts:
        return []
    conflicts: list[str] = []
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ? ORDER BY id", (table_id,)
    ).fetchall()
    for row in rows:
        version_id = str(row["id"])
        if version_id in excluded:
            continue
        try:
            data = json.loads(row["data"]) or {}
        except ValueError:
            data = {}
        if not isinstance(data, dict) or not is_alive(fields, data):
            continue
        for field, _target in mounts:
            raw = data.get(field["id"])
            values = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
            if object_id in [str(item) for item in values]:
                conflicts.append(version_id)
                break
    return conflicts


def raise_mount_conflicts(
    conn: sqlite3.Connection,
    project_id: str,
    object_table: str,
    object_id: str,
    *,
    exclude_versions: set[str] | None = None,
) -> None:
    conflicts = mount_conflicts(
        conn, project_id, object_table, object_id, exclude_versions=exclude_versions
    )
    if conflicts:
        raise WriteError(
            f"对象 {object_id} 已挂载到进行中版本 {'、'.join(conflicts)}；"
            "同一需求/Bug 不能同时挂载到多个 alive 版本",
            status=409,
        )


def historical_scope_versions(
    conn: sqlite3.Connection,
    project_id: str,
    object_table: str,
    object_id: str,
    *,
    exclude_versions: set[str] | None = None,
) -> list[str]:
    """140：返回历史上曾把该对象挂在版本范围（非发现/解决引用）中的版本号。"""
    found = version_table(conn, project_id)
    if found is None:
        return []
    table_id, fields = found
    mounts = [
        field
        for field, target in mount_fields(fields)
        if target == object_table
    ]
    if not mounts:
        return []
    excluded = exclude_versions or set()
    hits: list[str] = []
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ? ORDER BY id",
        (table_id,),
    ).fetchall()
    for row in rows:
        version_id = str(row["id"])
        if version_id in excluded:
            continue
        try:
            data = json.loads(row["data"]) or {}
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            continue
        for field in mounts:
            raw = data.get(field["id"])
            values = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
            if object_id in [str(item) for item in values]:
                hits.append(version_id)
                break
    return hits


def guard_ordinary_scope_ownership(
    conn: sqlite3.Connection,
    project_id: str,
    object_table: str,
    object_id: str,
    *,
    exclude_versions: set[str] | None = None,
    entry: str = "范围追加",
) -> None:
    """140：历史范围成员（未通过或已完成）禁止经普通建版/追加再次挂载。"""
    prior = historical_scope_versions(
        conn, project_id, object_table, object_id, exclude_versions=exclude_versions
    )
    if not prior:
        return
    from . import dual_state

    fields = _fields_map_after(conn, object_table)
    pairs = dual_state.dual_field_ids(fields)
    data: dict[str, Any] = {}
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
        (object_table, object_id),
    ).fetchone()
    if row is not None:
        try:
            parsed = json.loads(row["data"]) or {}
            data = parsed if isinstance(parsed, dict) else {}
        except ValueError:
            data = {}
    complete = False
    if pairs is not None:
        dev_fid, test_fid = pairs
        # BUG-v1.23.39-01：需求对象开发 done 即闭环；缺陷仍需测试状态 passed/na
        kind = dual_state.object_kind(fields)
        complete = data.get(dev_fid) in dual_state.DEV_COMPLETE and (
            kind != "bug" or data.get(test_fid) in dual_state.TEST_COMPLETE
        )
    history = "、".join(prior)
    if complete:
        raise WriteError(
            f"对象 {object_id} 已在历史版本 {history} 完成/测试通过，"
            "已完成对象不得通过普通建版或范围追加重复挂载、重复计入交付",
            status=409,
        )
    raise WriteError(
        f"对象 {object_id} 已在历史版本 {history} 的范围中且未通过/未闭环，"
        f"普通{entry}不得绕过；必须使用显式重挂载（version.remount）"
        "或适用窗口内的显式顺延（version.carry_over）并写入账本",
        status=409,
    )
