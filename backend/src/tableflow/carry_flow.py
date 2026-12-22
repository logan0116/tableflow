"""119-AR：跨版本显式顺延（未闭环双状态对象）。

记录源版本/目标版本/对象/原因/操作者与源状态，旧版本保留历史；
目标版本必须为 planned 且未封版/未发布/未关闭；重复幂等、环与无效目标拒绝。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import calculation, carry_history, contract_binding, dual_state, identity, version_alive, version_scope, version_stage, write_service
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
RELATION_BY_KIND = {"indep": "独立需求管理", "dep": "依赖需求管理", "bug": "关联的已知bug"}
OBJECT_TABLE_BY_KIND = {"indep": "独立规格需求", "dep": "依赖变更需求", "bug": "缺陷"}


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _version_row(conn: sqlite3.Connection, project_id: str, version_id: str) -> tuple[str, dict[str, sqlite3.Row], dict[str, Any]]:
    table = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? AND name = '版本管理'", (project_id,)
    ).fetchone()
    if table is None:
        raise WriteError("项目缺少表「版本管理」")
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table["id"], version_id)
    ).fetchone()
    if row is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    fields = {
        r["id"]: r for r in conn.execute(
            'SELECT id, name, type, options, "order" FROM fields WHERE table_id = ?', (table["id"],)
        ).fetchall()
    }
    try:
        data = json.loads(row["data"]) or {}
    except ValueError:
        data = {}
    return table["id"], fields, data


def _field(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    return next((f for f in fields.values() if f["name"] == name), None)


def _sealed(conn: sqlite3.Connection, project_id: str, version_id: str) -> bool:
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='deliveries'"
    ).fetchone()
    if table is None:
        return False
    row = conn.execute(
        "SELECT status FROM deliveries WHERE project_id = ? AND version_id = ?"
        " ORDER BY created_at DESC LIMIT 1",
        (project_id, version_id),
    ).fetchone()
    return row is not None and row["status"] in ("sealed", "released")


def _check_target_status(conn: sqlite3.Connection, project_id: str, version_id: str) -> None:
    _tid, fields, data = _version_row(conn, project_id, version_id)
    status_field = _field(fields, "发布状态")
    status = data.get(status_field["id"]) if status_field else None
    if status == "released":
        raise WriteError(
            f"目标版本 {version_id} 已发布（released），历史只读，不能接收顺延/重挂载对象",
            status=409,
        )
    if status == "dropped":
        raise WriteError(
            f"目标版本 {version_id} 已关闭（dropped），历史只读，不能接收顺延/重挂载对象",
            status=409,
        )
    if status != "planned":
        raise WriteError(f"目标版本 {version_id} 发布状态为 {status or '空'}，必须为 planned 且未关闭", status=409)
    if _sealed(conn, project_id, version_id):
        raise WriteError(f"目标版本 {version_id} 已封版/已发布，不能接收顺延对象", status=409)
    if not version_alive.is_alive(fields, data):
        raise WriteError(f"目标版本 {version_id} 的 alive=false（已完成/已关闭/已发布），不能接收顺延/重挂载对象", status=409)


def _target_mounts_object(
    conn: sqlite3.Connection, project_id: str, target_version: str, item: dict[str, Any]
) -> bool:
    _tid, fields, data = _version_row(conn, project_id, target_version)
    relation_name = RELATION_BY_KIND.get(item["kind"])
    if relation_name is None:
        return False
    relation_field = _field(fields, relation_name)
    if relation_field is None:
        return False
    value = data.get(relation_field["id"])
    return isinstance(value, list) and item["row_id"] in value


def object_state_revision(
    conn: sqlite3.Connection, item: dict[str, Any]
) -> int:
    """125：对象当前业务状态轮次 = 开发/测试状态字段的变更记录最新标识。"""
    pairs = dual_state.dual_field_ids(item.get("fields") or {})
    if pairs is None:
        return 0
    dev_fid, test_fid = pairs
    row = conn.execute(
        "SELECT COALESCE(MAX(id), 0) FROM business_changes"
        " WHERE table_id = ? AND row_id = ? AND field_id IN (?, ?)",
        (item["table_id"], item["row_id"], dev_fid, test_fid),
    ).fetchone()
    return int(row[0] or 0) if row is not None else 0


def _snapshot_matches(
    row: sqlite3.Row, item: dict[str, Any], revision: int
) -> bool:
    try:
        stored = row["source_state_revision"]
    except (IndexError, KeyError):
        stored = None
    if stored is None:
        return False
    return (
        bool(str(row["reason"] or "").strip())
        and row["source_dev_status"] == item["dev"]
        and row["source_test_status"] == item["test"]
        and int(stored) == int(revision)
    )


def _carry_target_valid(
    conn: sqlite3.Connection, project_id: str, target_version: str, item: dict[str, Any]
) -> bool:
    try:
        _check_target_status(conn, project_id, target_version)
    except WriteError:
        return False
    return _target_mounts_object(conn, project_id, target_version, item)


def valid_carryover_source(conn: sqlite3.Connection, project_id: str, source_version: str,
                           object_table: str, object_id: str) -> bool:
    """供发布/关闭门禁：该对象在源版本是否有当前有效、未过期的显式顺延。"""
    rows = conn.execute(
        "SELECT * FROM version_carryovers WHERE project_id = ? AND source_version = ?"
        " AND object_table = ? AND object_id = ? AND status = 'active'",
        (project_id, source_version, object_table, object_id),
    ).fetchall()
    if not rows:
        return False
    _vtid, source_fields, source_data = _version_row(conn, project_id, source_version)
    current = next(
        (
            item for item in dual_state.version_objects(conn, source_fields, source_data)
            if item["table_id"] == object_table and item["row_id"] == object_id
        ),
        None,
    )
    if current is None:
        return False
    if current["dev"] in dual_state.DEV_COMPLETE and current["test"] in dual_state.TEST_COMPLETE:
        return False
    revision = object_state_revision(conn, current)
    for row in rows:
        if not _target_mounts_object(conn, project_id, row["target_version"], current):
            # 141：目标版本已解除挂载 -> 旧记录永久失效，不能靠当前状态/后续挂载复活
            conn.execute(
                "UPDATE version_carryovers SET status = 'stale' WHERE id = ? AND status = 'active'",
                (row["id"],),
            )
            continue
        if not _snapshot_matches(row, current, revision):
            continue
        if not _carry_target_valid(conn, project_id, row["target_version"], current):
            continue
        return True
    return False


def _active_carries(conn: sqlite3.Connection, project_id: str, object_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM version_carryovers WHERE project_id = ? AND object_id = ? AND status = 'active'",
        (project_id, object_id),
    ).fetchall()


def _creates_cycle(conn: sqlite3.Connection, project_id: str, source: str, target: str, object_id: str) -> bool:
    if source == target:
        return True
    edges: dict[str, str] = {}
    for row in _active_carries(conn, project_id, object_id):
        edges[row["source_version"]] = row["target_version"]
    edges[source] = target
    seen = set()
    node = target
    while node in edges and node not in seen:
        seen.add(node)
        node = edges[node]
        if node == source:
            return True
    return False


def _caller_agent(conn: sqlite3.Connection, project_id: str, caller) -> dict[str, Any]:
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        raise WriteError("仅身份模型新契约项目支持显式顺延", status=403, code="forbidden")
    agent = identity.resolve_agent(conn, caller, project_id)
    if agent["role"] != "dev":
        raise WriteError("显式顺延仅开发 Agent 可执行（版本范围责任）", status=403, code="forbidden")
    return agent



def _begin_write_lock(conn: sqlite3.Connection, label: str) -> None:
    """取得写事务锁后再读取/追加账本，保证并发重复确认与失败回滚原子一致。"""
    if conn.in_transaction:
        return
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as exc:
        raise WriteError(f"{label}并发写入繁忙：{exc}", status=409) from exc


def carry_over(
    conn: sqlite3.Connection,
    project_id: str,
    source_version: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"target_version", "object_id", "reason", "object_table"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    target_version = str(body.get("target_version") or "").strip()
    object_id = str(body.get("object_id") or "").strip()
    reason = str(body.get("reason") or "").strip()
    if not target_version or not object_id or not reason:
        raise WriteError("显式顺延必须提供 target_version、object_id 与非空 reason")
    _begin_write_lock(conn, "显式顺延")
    agent = _caller_agent(conn, project_id, caller)
    if target_version == source_version:
        raise WriteError("顺延目标版本不能与源版本相同", status=409)
    vtable_id, vfields, source_data = _version_row(conn, project_id, source_version)
    status_field = _field(vfields, "发布状态")
    if source_data.get(status_field["id"]) != "planned":
        raise WriteError(f"源版本 {source_version} 发布状态不是 planned，不能顺延", status=409)
    if _sealed(conn, project_id, source_version):
        raise WriteError(f"源版本 {source_version} 已封版/已发布，不能再顺延", status=409)
    target_table_id, target_fields, target_data = _version_row(
        conn, project_id, target_version
    )
    target_nodes = version_stage.stage_nodes(target_fields)
    if target_nodes is None:
        raise WriteError("目标版本表缺少六节点结构")
    version_scope.validate_target_window(
        conn, project_id, target_version, target_fields, target_data, target_nodes
    )
    objects = dual_state.version_objects(conn, vfields, source_data)
    item = next((obj for obj in objects if obj["row_id"] == object_id), None)
    if item is None:
        raise WriteError(
            f"对象 {object_id} 不在源版本 {source_version} 范围内，或不是 board@8 双状态对象"
        )
    if item["dev"] in dual_state.DEV_COMPLETE and item["test"] in dual_state.TEST_COMPLETE:
        raise WriteError(f"对象 {object_id} 已闭环，无需顺延", status=409)
    if _creates_cycle(conn, project_id, source_version, target_version, object_id):
        raise WriteError(f"对象 {object_id} 顺延会形成跨版本循环或目标无效", status=409)
    revision = object_state_revision(conn, item)
    existing = _active_carries(conn, project_id, object_id)
    for row in existing:
        if row["source_version"] != source_version:
            continue
        if (
            row["target_version"] == target_version
            and _snapshot_matches(row, item, revision)
            and _carry_target_valid(conn, project_id, target_version, item)
        ):
            return {
                "already": True,
                "carry_over": {
                    "id": row["id"], "project_id": project_id,
                    "source_version": source_version, "target_version": target_version,
                    "object_table": row["object_table"], "object_id": object_id,
                    "object_kind": row["object_kind"], "reason": row["reason"],
                    "source_dev_status": row["source_dev_status"],
                    "source_test_status": row["source_test_status"],
                    "source_state_revision": row["source_state_revision"],
                    "status": row["status"], "created_at": row["created_at"],
                },
            }
        if (
            row["target_version"] != target_version
            and _snapshot_matches(row, item, revision)
            and _carry_target_valid(conn, project_id, row["target_version"], item)
        ):
            raise WriteError(
                f"对象 {object_id} 已顺延到 {row['target_version']}，不能重复顺延到其他目标",
                status=409,
            )
    kind = item["kind"] if item["kind"] in RELATION_BY_KIND else None
    if kind is None:
        raise WriteError(f"无法识别对象 {object_id} 的类型，不能顺延")
    version_alive.raise_mount_conflicts(
        conn, project_id, item["table_id"], object_id,
        exclude_versions={target_version},
    )
    relation_name = RELATION_BY_KIND[kind]
    relation_field = _field(target_fields, relation_name)
    if relation_field is None:
        raise WriteError(f"版本表缺少关系字段「{relation_name}」")
    current = target_data.get(relation_field["id"]) or []
    if not isinstance(current, list):
        current = []
    target_updates: dict[str, Any] = {}
    if object_id not in current:
        target_updates[relation_field["id"]] = [*current, object_id]
        by_key = {key: field for field, key in target_nodes if key is not None}
        for key in ("plan", "test_design", "dev", "dev_accept"):
            field = by_key.get(key)
            if field is not None and target_data.get(field["id"]) != "todo":
                target_updates[field["id"]] = "todo"
    if target_updates:
        write_service.update_row(
            conn, target_table_id, target_version,
            {"values": target_updates},
            actor=agent["name"], origin=origin, key_id=caller.key_id,
            subject=agent["id"], caller_project_id=project_id,
            allow_version_scope_update=True,
            recompute=False,
        )
    # 同一源版本/对象的旧活动记录在新快照建立后保留历史但失效。
    conn.execute(
        "UPDATE version_carryovers SET status = 'stale'"
        " WHERE project_id = ? AND object_id = ? AND source_version = ? AND status = 'active'",
        (project_id, object_id, source_version),
    )
    created_at = _now()
    cur = conn.execute(
        "INSERT INTO version_carryovers"
        " (project_id, source_version, target_version, object_table, object_id, object_kind,"
        "  reason, source_dev_status, source_test_status, source_state_revision,"
        "  status, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)",
        (
            project_id, source_version, target_version, item["table_id"], object_id, kind,
            reason, item["dev"], item["test"], revision, created_at, agent["id"],
        ),
    )
    # 132：账本与目标关系全部落定后再重算版本表（源/目标同一张表）并记本次写代次。
    calculation.recompute_for_write(conn, vtable_id, actor=agent["name"], origin=origin)
    contract_binding.record_write(conn, project_id)
    return {
        "already": False,
        "carry_over": {
            "id": cur.lastrowid, "project_id": project_id,
            "source_version": source_version, "target_version": target_version,
            "object_table": item["table_id"], "object_id": object_id,
            "object_kind": kind, "reason": reason,
            "source_dev_status": item["dev"], "source_test_status": item["test"],
            "source_state_revision": revision,
            "status": "active", "created_at": created_at, "created_by": agent["id"],
        },
    }


def remount(
    conn: sqlite3.Connection,
    project_id: str,
    target_version: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """133：显式把 alive=false 源版本的未通过对象重新挂载到后续 alive 版本。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"object_id", "reason", "source_version"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    object_id = str(body.get("object_id") or "").strip()
    reason = str(body.get("reason") or "").strip()
    source_version = str(body.get("source_version") or "").strip()
    if not object_id or not reason:
        raise WriteError("显式重挂载必须提供 object_id 与非空 reason")
    _begin_write_lock(conn, "显式重挂载")
    agent = _caller_agent(conn, project_id, caller)
    target_table_id, target_fields, target_data = _version_row(
        conn, project_id, target_version
    )
    nodes = version_stage.stage_nodes(target_fields)
    if nodes is None:
        raise WriteError("目标版本表缺少六节点结构")
    version_scope.validate_target_window(
        conn, project_id, target_version, target_fields, target_data, nodes
    )

    # 解析源版本：必须 alive=false 且当前挂载该对象
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ? ORDER BY id",
        (target_table_id,),
    ).fetchall()
    candidates: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    for row in rows:
        vid = str(row["id"])
        if vid == target_version:
            continue
        try:
            vdata = json.loads(row["data"]) or {}
        except ValueError:
            vdata = {}
        if not isinstance(vdata, dict) or version_alive.is_alive(target_fields, vdata):
            continue
        objects = dual_state.version_objects(conn, target_fields, vdata)
        item = next((obj for obj in objects if obj["row_id"] == object_id), None)
        if item is None:
            continue
        if source_version and vid != source_version:
            continue
        candidates.append((vid, vdata, item))
    if source_version:
        if not candidates:
            raise WriteError(
                f"源版本 {source_version} 不存在、仍为 alive=true 或未挂载对象 {object_id}",
                status=409,
            )
        source_version, _source_data, item = candidates[0]
    else:
        if not candidates:
            raise WriteError(
                f"未找到 alive=false 且挂载对象 {object_id} 的源版本；请提供 source_version",
                status=409,
            )
        unique_sources = {vid for vid, _data, _item in candidates}
        if len(unique_sources) > 1:
            raise WriteError(
                f"对象 {object_id} 存在多个 alive=false 来源版本："
                + "、".join(sorted(unique_sources))
                + "；请显式提供 source_version",
                status=409,
            )
        source_version, _source_data, item = candidates[0]
    if item["dev"] in dual_state.DEV_COMPLETE and item["test"] in dual_state.TEST_COMPLETE:
        raise WriteError(f"对象 {object_id} 已闭环，无需重新挂载", status=409)
    kind = item["kind"] if item["kind"] in RELATION_BY_KIND else None
    if kind is None:
        raise WriteError(f"无法识别对象 {object_id} 的类型，不能重新挂载")
    revision = object_state_revision(conn, item)
    existing = _active_carries(conn, project_id, object_id)
    for row in existing:
        if (
            row["source_version"] == source_version
            and row["target_version"] == target_version
            and row["reason"] == reason
            and _snapshot_matches(row, item, revision)
            and _target_mounts_object(conn, project_id, target_version, item)
        ):
            return {
                "already": True,
                "remount": {
                    "id": row["id"], "project_id": project_id,
                    "source_version": source_version, "target_version": target_version,
                    "object_table": row["object_table"], "object_id": object_id,
                    "object_kind": row["object_kind"], "reason": row["reason"],
                    "source_dev_status": row["source_dev_status"],
                    "source_test_status": row["source_test_status"],
                    "source_state_revision": row["source_state_revision"],
                    "status": row["status"], "created_at": row["created_at"],
                },
            }
    version_alive.raise_mount_conflicts(
        conn, project_id, item["table_id"], object_id,
        exclude_versions={target_version},
    )
    relation_name = RELATION_BY_KIND[kind]
    relation_field = _field(target_fields, relation_name)
    if relation_field is None:
        raise WriteError(f"版本表缺少关系字段「{relation_name}」")
    current = target_data.get(relation_field["id"]) or []
    if not isinstance(current, list):
        current = []
    updates: dict[str, Any] = {}
    if object_id not in current:
        updates[relation_field["id"]] = [*current, object_id]
        by_key = {key: field for field, key in nodes if key is not None}
        for key in ("plan", "test_design", "dev", "dev_accept"):
            field = by_key.get(key)
            if field is not None and target_data.get(field["id"]) != "todo":
                updates[field["id"]] = "todo"
    if updates:
        write_service.update_row(
            conn, target_table_id, target_version,
            {"values": updates},
            actor=agent["name"], origin=origin, key_id=caller.key_id,
            subject=agent["id"], caller_project_id=project_id,
            allow_version_scope_update=True, recompute=False,
        )
    conn.execute(
        "UPDATE version_carryovers SET status = 'stale'"
        " WHERE project_id = ? AND object_id = ? AND source_version = ? AND status = 'active'",
        (project_id, object_id, source_version),
    )
    created_at = _now()
    cur = conn.execute(
        "INSERT INTO version_carryovers"
        " (project_id, source_version, target_version, object_table, object_id, object_kind,"
        "  reason, source_dev_status, source_test_status, source_state_revision,"
        "  status, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)",
        (
            project_id, source_version, target_version, item["table_id"], object_id, kind,
            reason, item["dev"], item["test"], revision, created_at, agent["id"],
        ),
    )
    calculation.recompute_for_write(
        conn, target_table_id, actor=agent["name"], origin=origin
    )
    contract_binding.record_write(conn, project_id)
    return {
        "already": False,
        "remount": {
            "id": cur.lastrowid, "project_id": project_id,
            "source_version": source_version, "target_version": target_version,
            "object_table": item["table_id"], "object_id": object_id,
            "object_kind": kind, "reason": reason,
            "source_dev_status": item["dev"], "source_test_status": item["test"],
            "source_state_revision": revision,
            "status": "active", "created_at": created_at,
            "created_by": agent["id"],
        },
    }


def list_carry_overs(
    conn: sqlite3.Connection, project_id: str, version_id: str | None = None
) -> dict[str, Any]:
    """160-AR：账本只读返回并在读侧区分首次结论快照/后续业务确认快照。"""
    return {"project_id": project_id, **carry_history.list_enriched(conn, project_id, version_id)}
