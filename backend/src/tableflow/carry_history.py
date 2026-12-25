"""160-AR：来源版本首次结论快照与后续业务确认快照的只读读模型。

只读取既有 ``version_carryovers`` 账本与既有版本/对象业务行，不新增业务表、
必填字段、契约或第二套进度真源，也不在读侧缓存。历史账本按 ``id`` 只追加：

- 同一 ``(source_version, object_table, object_id)`` 最早一条记录保存来源版本
  首次结论快照（原始开发/测试结论、来源状态轮次、确认时间/操作者）；该快照
  为不可变历史视图，后续重新确认不覆盖/删除它，也不参与“最新业务确认”覆盖。
- 后续记录是重挂/重新确认产生的业务确认快照，记录目标版本关系、原因、
  确认时间/操作者、账本引用与当前生效/失效状态；来源原计划与历史完成率
  始终读取首次结论快照，当前有效交付范围按有效账本单独计算。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

RELATION_BY_KIND = {
    "indep": "独立需求管理",
    "dep": "依赖需求管理",
    "bug": "关联的已知bug",
}


def _hash(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def object_first_snapshot_id(
    source_version: str,
    table_id: str,
    object_id: str,
    dev_status: Any,
    test_status: Any,
) -> str:
    return "first-conclusion:" + _hash(
        {
            "source_version": source_version,
            "table_id": table_id,
            "object_id": object_id,
            "dev_status": dev_status,
            "test_status": test_status,
        }
    )


def version_first_snapshot_id(version_id: str, members: list[dict[str, Any]]) -> str:
    return "first-conclusion:" + _hash(
        {
            "version_id": version_id,
            "members": [
                {
                    "table_id": item.get("table_id"),
                    "row_id": item.get("row_id"),
                    "kind": item.get("kind"),
                    "dev_status": item.get("dev_status_original"),
                    "test_status": item.get("test_status_original"),
                }
                for item in members
            ],
        }
    )


def first_snapshot_from_row(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    """由最早账本记录构造不可变首次结论快照（不含可变 ledger status）。"""
    data = dict(row)
    source_version = str(data.get("source_version") or "")
    table_id = str(data.get("object_table") or "")
    object_id = str(data.get("object_id") or "")
    dev = data.get("source_dev_status")
    test = data.get("source_test_status")
    snapshot_id = object_first_snapshot_id(source_version, table_id, object_id, dev, test)
    # 首次结论快照只保留原始计划成员与首次结论内容；账本行 id/生效状态等
    # 可变元数据留在账本记录/业务确认快照，避免后续重挂/重新确认改写该快照。
    return {
        "snapshot_id": snapshot_id,
        "snapshot_type": "first_conclusion",
        "immutable": True,
        "source_version": source_version,
        "version_id": source_version,
        "object_table": table_id,
        "object_id": object_id,
        "object_kind": data.get("object_kind"),
        "source_dev_status": dev,
        "source_test_status": test,
        "dev_status": dev,
        "test_status": test,
        "status_at_creation": "active",
    }


def derived_first_snapshot(
    source_version: str,
    table_id: str,
    object_id: str,
    object_kind: str | None,
    dev_status: Any,
    test_status: Any,
) -> dict[str, Any]:
    """尚未重挂/顺延时由当前原计划成员与首次测试结论形成的只读快照视图。"""
    snapshot_id = object_first_snapshot_id(
        source_version, table_id, object_id, dev_status, test_status
    )
    return {
        "snapshot_id": snapshot_id,
        "snapshot_type": "first_conclusion",
        "immutable": True,
        "source_version": source_version,
        "version_id": source_version,
        "object_table": table_id,
        "object_id": object_id,
        "object_kind": object_kind,
        "source_dev_status": dev_status,
        "source_test_status": test_status,
        "dev_status": dev_status,
        "test_status": test_status,
        "status_at_creation": "active",
    }


def _all_rows(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    try:
        rows = conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id = ? ORDER BY id ASC",
            (project_id,),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(row) for row in rows]


def _target_mounts(conn: sqlite3.Connection, row: dict[str, Any]) -> bool:
    """目标版本当前是否仍通过范围关系挂载该对象（只读；不存在/结构不符返回否）。"""
    relation_name = RELATION_BY_KIND.get(str(row.get("object_kind") or ""))
    if relation_name is None:
        return False
    try:
        table = conn.execute(
            "SELECT id FROM tables WHERE project_id = ? AND name = '版本管理'",
            (row.get("project_id"),),
        ).fetchone()
        if table is None:
            return False
        version = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table["id"], row.get("target_version")),
        ).fetchone()
        if version is None:
            return False
        field = conn.execute(
            "SELECT id FROM fields WHERE table_id = ? AND name = ?",
            (table["id"], relation_name),
        ).fetchone()
        if field is None:
            return False
        data = json.loads(version["data"] or "{}")
        values = data.get(field["id"])
        return isinstance(values, list) and row.get("object_id") in values
    except (sqlite3.Error, ValueError, TypeError):
        return False


def business_snapshot_from_row(
    conn: sqlite3.Connection,
    row: sqlite3.Row | dict[str, Any],
    *,
    first_snapshot_id: str,
) -> dict[str, Any]:
    """后续业务确认快照：最新目标关系/有效范围成员/确认时间/操作者/账本引用。"""
    data = dict(row)
    mounted = _target_mounts(conn, data)
    active = data.get("status") == "active"
    return {
        "snapshot_id": f"business-confirmation:{data.get('id')}",
        "snapshot_type": "business_confirmation",
        "ledger_id": data.get("id"),
        "source_version": data.get("source_version"),
        "target_version": data.get("target_version"),
        "object_table": data.get("object_table"),
        "object_id": data.get("object_id"),
        "object_kind": data.get("object_kind"),
        "reason": data.get("reason"),
        "confirmation_time": data.get("created_at"),
        "confirmed_by": data.get("created_by"),
        "source_dev_status": data.get("source_dev_status"),
        "source_test_status": data.get("source_test_status"),
        "source_state_revision": data.get("source_state_revision"),
        "status": data.get("status"),
        "effective_status": data.get("status"),
        "active": active,
        "mounted_in_target": mounted,
        "target_relation_effective": bool(active and mounted),
        "effective_scope": {
            "source_version": data.get("source_version"),
            "target_version": data.get("target_version"),
            "object_id": data.get("object_id"),
            "member": data.get("object_id"),
            "excluded_from_source": bool(active and mounted),
            "status": data.get("status"),
        },
        "relations": {
            "source_version": data.get("source_version"),
            "target_version": data.get("target_version"),
            "object_table": data.get("object_table"),
            "object_id": data.get("object_id"),
        },
        "ledger_ref": {"table": "version_carryovers", "id": data.get("id")},
        "first_conclusion_snapshot_id": first_snapshot_id,
    }


def legacy_carry_snapshot(
    first_snapshot: dict[str, Any] | None,
    rows: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """保留既有 carry_snapshot 字段形状（含首条账本引用/状态），便于旧调用核对。"""
    if first_snapshot is None:
        return None
    out = dict(first_snapshot)
    if rows:
        first = rows[0]
        out.update(
            {
                "id": first.get("id"),
                "ledger_id": first.get("id"),
                "target_version": first.get("target_version"),
                "source_state_revision": first.get("source_state_revision"),
                "created_at": first.get("created_at"),
                "created_by": first.get("created_by"),
                "status": first.get("status"),
                "ledger_status": first.get("status"),
            }
        )
    return out


def grouped_rows(
    conn: sqlite3.Connection, project_id: str
) -> tuple[list[dict[str, Any]], dict[tuple[str, str, str], list[dict[str, Any]]]]:
    rows = _all_rows(conn, project_id)
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        key = (
            str(row.get("source_version") or ""),
            str(row.get("object_table") or ""),
            str(row.get("object_id") or ""),
        )
        groups.setdefault(key, []).append(row)
    return rows, groups


def rows_for_object(
    conn: sqlite3.Connection,
    project_id: str,
    source_version: str,
    table_id: str,
    object_id: str,
) -> list[dict[str, Any]]:
    rows, groups = grouped_rows(conn, project_id)
    return groups.get((source_version, table_id, object_id), [])


def first_row_for_object(
    groups: dict[tuple[str, str, str], list[dict[str, Any]]],
    source_version: str,
    table_id: str,
    object_id: str,
) -> dict[str, Any] | None:
    rows = groups.get((source_version, table_id, object_id))
    return rows[0] if rows else None


def object_first_snapshot_for(
    conn: sqlite3.Connection,
    project_id: str,
    source_version: str,
    table_id: str,
    object_id: str,
    *,
    fallback_dev: Any = None,
    fallback_test: Any = None,
    object_kind: str | None = None,
    dev_based: bool = False,
) -> dict[str, Any] | None:
    rows = rows_for_object(conn, project_id, source_version, table_id, object_id)
    if rows:
        return first_snapshot_from_row(rows[0])
    # BUG-v1.23.39-01：需求对象不再有测试结论，首次结论快照按开发状态是否已开始/完成派生
    # （历史测试状态仅只读，不用于触发或记录需求快照）。
    if dev_based:
        return derived_first_snapshot(
            source_version, table_id, object_id, object_kind, fallback_dev, None
        )
    if fallback_test in ("passed", "failed", "na", "doing"):
        return derived_first_snapshot(
            source_version, table_id, object_id, object_kind, fallback_dev, fallback_test
        )
    return None


def business_snapshots_for(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    *,
    role: str = "source",
) -> list[dict[str, Any]]:
    """返回版本相关的业务确认快照（source=源版本记录，target=目标版本接收记录）。"""
    rows, groups = grouped_rows(conn, project_id)
    out: list[dict[str, Any]] = []
    field = "source_version" if role == "source" else "target_version"
    for row in rows:
        if row.get(field) != version_id:
            continue
        key = (
            str(row.get("source_version") or ""),
            str(row.get("object_table") or ""),
            str(row.get("object_id") or ""),
        )
        first = (groups.get(key) or [row])[0]
        first_sid = first_snapshot_from_row(first)["snapshot_id"]
        out.append(business_snapshot_from_row(conn, row, first_snapshot_id=first_sid))
    return out


def active_ledger_ids(
    conn: sqlite3.Connection, project_id: str, source_version: str
) -> list[int]:
    rows, _groups = grouped_rows(conn, project_id)
    return [
        int(row["id"])
        for row in rows
        if row.get("source_version") == source_version and row.get("status") == "active"
    ]


def list_enriched(
    conn: sqlite3.Connection, project_id: str, version_id: str | None = None
) -> dict[str, Any]:
    """carry-overs 只读接口数据：保留原始账本字段并附加快照分类/引用。"""
    rows, groups = grouped_rows(conn, project_id)
    visible = [
        row for row in rows
        if not version_id
        or row.get("source_version") == version_id
        or row.get("target_version") == version_id
    ]
    enriched: list[dict[str, Any]] = []
    for row in visible:
        key = (
            str(row.get("source_version") or ""),
            str(row.get("object_table") or ""),
            str(row.get("object_id") or ""),
        )
        first = (groups.get(key) or [row])[0]
        first_snap = first_snapshot_from_row(first)
        is_first = row.get("id") == first.get("id")
        mounted = _target_mounts(conn, row)
        active = row.get("status") == "active"
        item = dict(row)
        item.update(
            {
                "snapshot_type": "first_conclusion" if is_first else "business_confirmation",
                "is_first_conclusion_snapshot": is_first,
                "snapshot_id": (
                    first_snap["snapshot_id"]
                    if is_first
                    else f"business-confirmation:{row.get('id')}"
                ),
                "first_conclusion_snapshot_id": first_snap["snapshot_id"],
                "ledger_status": row.get("status"),
                "active": active,
                "mounted_in_target": mounted,
                "target_relation_effective": bool(active and mounted),
                "effective_scope_status": row.get("status"),
                "effective_scope_excluded": bool(active and mounted),
            }
        )
        if is_first:
            item["first_conclusion_snapshot"] = first_snap
        item["business_confirmation_snapshot"] = business_snapshot_from_row(
            conn, row, first_snapshot_id=first_snap["snapshot_id"]
        )
        enriched.append(item)
    snapshot_keys: list[tuple[str, str, str]] = []
    for row in visible:
        key = (
            str(row.get("source_version") or ""),
            str(row.get("object_table") or ""),
            str(row.get("object_id") or ""),
        )
        if key not in snapshot_keys:
            snapshot_keys.append(key)
    first_snapshots = [
        first_snapshot_from_row((groups.get(key) or [None])[0])
        for key in snapshot_keys
        if groups.get(key)
    ]
    business = [
        business_snapshot_from_row(
            conn,
            row,
            first_snapshot_id=first_snapshot_from_row(
                (groups.get((
                    str(row.get("source_version") or ""),
                    str(row.get("object_table") or ""),
                    str(row.get("object_id") or ""),
                )) or [row])[0]
            )["snapshot_id"],
        )
        for row in visible
    ]
    return {
        "carry_overs": enriched,
        "first_conclusion_snapshots": first_snapshots,
        "business_confirmations": business,
        "business_confirmation_snapshots": business,
    }
