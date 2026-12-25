"""117/118：board@8 三表双状态（开发状态/测试状态）结构与门禁辅助。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from .errors import WriteError

DEV_STATUS_VALUES = ("pending", "doing", "done", "rejected", "dropped")
TEST_STATUS_VALUES = ("pending", "doing", "passed", "failed", "na")
DEV_COMPLETE = {"done", "rejected", "dropped"}
TEST_COMPLETE = {"passed", "na"}


def object_closed(item: dict[str, Any]) -> bool:
    """对象是否已闭环（BUG-v1.23.39-01）。

    需求对象（独立需求/依赖需求）不再设测试状态，开发状态 done 即闭环；
    缺陷对象仍须开发 done 且测试状态 passed/na 才视为闭环。
    """
    if item.get("dev") not in DEV_COMPLETE:
        return False
    if item.get("kind") == "bug":
        return item.get("test") in TEST_COMPLETE
    return True
REASON_FIELDS = ("证据", "阶段证据", "剩余事项", "放弃理由", "理由", "备注", "迁移说明")
NA_REASON_FIELD = "测试不适用理由"
NA_ADJUDICATOR_FIELD = "测试裁决人"
NA_EVIDENCE_FIELD = "测试证据"
NA_REQUIRED_FIELDS = (NA_REASON_FIELD, NA_ADJUDICATOR_FIELD, NA_EVIDENCE_FIELD)


def _field_name_map(fields: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for fid, field in fields.items():
        try:
            name = field["name"]
        except Exception:
            name = getattr(field, "get", lambda _k, _d=None: None)("name")
        if name:
            out[fid] = name
    return out


def object_kind(fields: dict[str, Any]) -> str | None:
    """按字段名识别双状态对象类型；旧契约表返回 None。"""
    names = set(_field_name_map(fields).values())
    if "开发状态" not in names or "测试状态" not in names:
        return None
    if names & {"规格目录", "阶段证据"}:
        return "indep"
    if names & {"关联的独立规格需求", "影响面"}:
        return "dep"
    if names & {"严重度", "发现版本号", "标题"}:
        return "bug"
    return "object"


def dual_field_ids(fields: dict[str, Any]) -> tuple[str, str] | None:
    dev = test = None
    for fid, name in _field_name_map(fields).items():
        if name == "开发状态":
            dev = fid
        elif name == "测试状态":
            test = fid
    if dev and test:
        return dev, test
    return None


def _has_reason(fields: dict[str, Any], values: dict[str, Any]) -> bool:
    for fid, name in _field_name_map(fields).items():
        if name in REASON_FIELDS:
            value = values.get(fid)
            if isinstance(value, str) and value.strip():
                return True
            if isinstance(value, list) and value:
                return True
    return False


def _nonempty_text(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(isinstance(item, str) and item.strip() for item in value)
    return value not in (None, "")


def na_missing_fields(fields: dict[str, Any], values: dict[str, Any]) -> list[str]:
    """124：na 裁决只认本次三字段，历史证据/剩余事项等不得充数。"""
    by_name = {name: fid for fid, name in _field_name_map(fields).items()}
    missing: list[str] = []
    for name in NA_REQUIRED_FIELDS:
        fid = by_name.get(name)
        if fid is None or not _nonempty_text(values.get(fid)):
            missing.append(name)
    return missing


NA_ADJUDICATION_TABLE = "na_adjudications"


def _ensure_na_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS na_adjudications ("
        " table_id TEXT NOT NULL, row_id TEXT NOT NULL,"
        " round_valid INTEGER NOT NULL DEFAULT 0,"
        " staged_mask INTEGER NOT NULL DEFAULT 0,"
        " ever_na INTEGER NOT NULL DEFAULT 0,"
        " updated_at TEXT, PRIMARY KEY (table_id, row_id))"
    )


def _na_state(
    conn: sqlite3.Connection, table_id: str, row_id: str
) -> sqlite3.Row | None:
    try:
        return conn.execute(
            "SELECT round_valid, staged_mask, ever_na FROM na_adjudications"
            " WHERE table_id = ? AND row_id = ?",
            (table_id, row_id),
        ).fetchone()
    except sqlite3.OperationalError:
        return None


def na_round_is_valid(
    conn: sqlite3.Connection, table_id: str, row_id: str, fields: dict[str, Any], values: dict[str, Any]
) -> bool:
    pairs = dual_field_ids(fields)
    if pairs is None or values.get(pairs[1]) != "na":
        return True
    if na_missing_fields(fields, values):
        return False
    state = _na_state(conn, table_id, row_id)
    if state is None:
        return True  # 迁移/历史记录：当前未离开 na 且三字段完整
    return bool(int(state["round_valid"]))


def _na_field_ids(fields: dict[str, Any]) -> list[str | None]:
    by_name = {name: fid for fid, name in _field_name_map(fields).items()}
    return [by_name.get(name) for name in NA_REQUIRED_FIELDS]


def _na_submitted_mask(
    fields: dict[str, Any], submitted: dict[str, Any] | None
) -> int:
    mask = 0
    if not submitted:
        return 0
    for bit, fid in enumerate(_na_field_ids(fields)):
        if fid and _nonempty_text(submitted.get(fid)):
            mask |= 1 << bit
    return mask


def _object_test_agents(
    conn: sqlite3.Connection, table_id: str, row_id: str
) -> tuple[bool, set[str]]:
    try:
        table = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (table_id,)
        ).fetchone()
        if table is None:
            return False, set()
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='version_delegations'"
        ).fetchone() is None:
            return False, set()
        project_id = table["project_id"]
        version_ids: set[str] = set()
        for vtable in conn.execute(
            "SELECT id FROM tables WHERE project_id = ?", (project_id,)
        ).fetchall():
            for field in conn.execute(
                "SELECT id, name, options FROM fields WHERE table_id = ?",
                (vtable["id"],),
            ).fetchall():
                if field["name"] not in ("独立需求管理", "依赖需求管理", "关联的已知bug"):
                    continue
                try:
                    opts = json.loads(field["options"]) if field["options"] else {}
                except ValueError:
                    continue
                if not isinstance(opts, dict) or opts.get("table_id") != table_id:
                    continue
                for row in conn.execute(
                    "SELECT id, data FROM row_records WHERE table_id = ?",
                    (vtable["id"],),
                ).fetchall():
                    try:
                        data = json.loads(row["data"]) or {}
                    except ValueError:
                        continue
                    raw = data.get(field["id"]) if isinstance(data, dict) else None
                    ids = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
                    if row_id in [str(item) for item in ids]:
                        version_ids.add(str(row["id"]))
        agents: set[str] = set()
        has_delegation = False
        for version_id in version_ids:
            delegation = conn.execute(
                "SELECT test_agent FROM version_delegations"
                " WHERE project_id = ? AND version_id = ?"
                " ORDER BY revision DESC LIMIT 1",
                (project_id, version_id),
            ).fetchone()
            if delegation is not None:
                has_delegation = True
                if delegation["test_agent"]:
                    agents.add(str(delegation["test_agent"]))
        return has_delegation, agents
    except sqlite3.OperationalError:
        return False, set()


def _mount_relation_fields(
    conn: sqlite3.Connection, project_id: str, table_id: str
) -> tuple[str, dict[str, Any], list[Any]] | None:
    from . import version_stage, write_service

    tables = conn.execute(
        'SELECT id FROM tables WHERE project_id = ? ORDER BY "order" ASC, id ASC',
        (project_id,),
    ).fetchall()
    version_table_id = None
    version_fields: dict[str, Any] = {}
    for table in tables:
        fields = write_service._fields_map(conn, table["id"])
        if version_stage.stage_nodes(fields) is not None:
            version_table_id = str(table["id"])
            version_fields = fields
            break
    if version_table_id is None:
        return None
    relation_fields = []
    for field in version_fields.values():
        if field["type"] != "relation":
            continue
        if field["name"] not in (
            "独立需求管理", "依赖需求管理", "关联的已知bug", "Bug管理"
        ):
            continue
        options = _parse_json_field(field["options"])
        if isinstance(options, dict) and options.get("table_id") == table_id:
            relation_fields.append(field)
    return version_table_id, version_fields, relation_fields


def _parse_json_field(raw: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except ValueError:
            return None
    return None


def _relation_contains(raw: Any, row_id: str) -> bool:
    if isinstance(raw, list):
        return row_id in [str(item) for item in raw if item is not None]
    if isinstance(raw, str):
        return raw == row_id
    return False


def _object_mount_versions(
    conn: sqlite3.Connection, project_id: str, table_id: str, row_id: str
) -> tuple[list[str], list[Any], str | None] | None:
    bundle = _mount_relation_fields(conn, project_id, table_id)
    if bundle is None:
        return None
    version_table_id, _version_fields, relation_fields = bundle
    if not relation_fields:
        return [], [], None
    mounts: list[str] = []
    for row in conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (version_table_id,)
    ).fetchall():
        data = _parse_json_field(row["data"]) or {}
        if not isinstance(data, dict):
            continue
        if any(
            _relation_contains(data.get(field["id"]), row_id)
            for field in relation_fields
        ):
            mounts.append(str(row["id"]))
    return list(dict.fromkeys(mounts)), relation_fields, version_table_id


def _active_carryovers_for_object(
    conn: sqlite3.Connection, project_id: str, table_id: str, row_id: str
) -> list[dict[str, Any]]:
    try:
        rows = conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id = ?"
            " AND object_id = ? AND status = 'active' ORDER BY id",
            (project_id, row_id),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    out = []
    for row in rows:
        value = dict(row)
        object_table = value.get("object_table")
        if object_table and str(object_table) != table_id:
            # 兼容旧数据以表名写入 object_table 的情况
            table = conn.execute(
                "SELECT name FROM tables WHERE id = ?", (table_id,)
            ).fetchone()
            if table is None or str(object_table) != str(table["name"]):
                continue
        out.append(value)
    return out


def resolve_current_effective_mount(
    conn: sqlite3.Connection, table_id: str, row_id: str
) -> dict[str, Any]:
    """158：按当前范围挂载与有效顺延/重挂载账本确定对象当前有效挂载版本。"""
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if row is None:
        return {"ok": False, "fallback": True, "reason": "对象表不存在"}
    project_id = str(row["project_id"])
    info = _object_mount_versions(conn, project_id, table_id, row_id)
    if info is None or not info[1]:
        return {"ok": False, "fallback": True, "reason": "项目缺少版本范围关系字段"}
    mounts, _relation_fields, _vtable = info
    active = _active_carryovers_for_object(conn, project_id, table_id, row_id)
    if active:
        edges: dict[str, str] = {}
        nodes: set[str] = set()
        for item in active:
            source = str(item.get("source_version") or "")
            target = str(item.get("target_version") or "")
            if not source or not target or source == target:
                return {
                    "ok": False,
                    "active": active,
                    "mounts": mounts,
                    "reason": (
                        f"对象当前有效挂载账本不完整/自环（{source or '空'}→{target or '空'}）；"
                        "无法唯一确定有效挂载版本"
                    ),
                }
            if source in edges and edges[source] != target:
                return {
                    "ok": False,
                    "active": active,
                    "mounts": mounts,
                    "reason": (
                        f"对象 {row_id} 存在冲突的活动挂载账本（{source}→{edges[source]} "
                        f"与 {source}→{target}）；候选版本：{'、'.join(sorted(mounts))}"
                    ),
                }
            edges[source] = target
            nodes.update((source, target))
        outside = sorted(set(mounts) - nodes)
        missing_mounts = sorted(nodes - set(mounts))
        if outside or missing_mounts:
            return {
                "ok": False,
                "active": active,
                "mounts": mounts,
                "reason": (
                    "对象当前有效挂载账本与版本范围挂载不一致"
                    + (f"：账本外挂载候选 {'、'.join(outside)}" if outside else "")
                    + (f"：账本指向未挂载版本 {'、'.join(missing_mounts)}" if missing_mounts else "")
                ),
            }
        terminals = [node for node in nodes if node not in edges]
        if len(terminals) != 1:
            return {
                "ok": False,
                "active": active,
                "mounts": mounts,
                "reason": (
                    f"对象 {row_id} 存在多个等价有效挂载候选："
                    f"{'、'.join(sorted(terminals)) or '、'.join(sorted(nodes))}"
                ),
            }
        effective = terminals[0]
        # 检测环：从有效终点反向必须能覆盖所有节点
        seen = {effective}
        changed = True
        while changed:
            changed = False
            for source, target in edges.items():
                if target in seen and source not in seen:
                    seen.add(source)
                    changed = True
        if seen != nodes:
            return {
                "ok": False,
                "active": active,
                "mounts": mounts,
                "reason": (
                    f"对象 {row_id} 的活动挂载账本存在环或不可达候选："
                    f"{'、'.join(sorted(nodes - seen))}"
                ),
            }
        return {
            "ok": True,
            "version": effective,
            "mounts": mounts,
            "active": active,
            "history_versions": sorted(nodes - {effective}),
        }
    if len(mounts) == 1:
        return {
            "ok": True,
            "version": mounts[0],
            "mounts": mounts,
            "active": [],
            "history_versions": [],
        }
    if not mounts:
        return {
            "ok": False,
            "mounts": [],
            "reason": f"对象 {row_id} 未挂载到任何版本，无法确定当前有效挂载版本",
        }
    return {
        "ok": False,
        "mounts": mounts,
        "reason": (
            f"对象 {row_id} 同时挂载于多个版本且无有效顺延/重挂载账本；"
            f"候选版本：{'、'.join(sorted(mounts))}，无法唯一确定当前有效挂载"
        ),
    }


def resolve_test_responsibility(
    conn: sqlite3.Connection, table_id: str, row_id: str
) -> dict[str, Any]:
    """158：对象测试状态/裁决只由当前有效挂载版本的最新有效测试委派写入。"""
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    project_id = str(row["project_id"]) if row is not None else ""
    mount = resolve_current_effective_mount(conn, table_id, row_id)
    if mount.get("fallback"):
        return {"enforced": False}
    if not mount.get("ok"):
        # 历史/测试夹具兼容：全项目没有任何委派记录且无活动账本时，保持既有
        # 117/118/129/133/142 夹具语义；只要存在任一派生责任或账本就严格判定。
        mount_versions = list(mount.get("mounts") or [])
        if mount_versions:
            has_mount_delegation = any(
                conn.execute(
                    "SELECT 1 FROM version_delegations"
                    " WHERE project_id = ? AND version_id = ? LIMIT 1",
                    (project_id, version_id),
                ).fetchone() is not None
                for version_id in mount_versions
            )
        else:
            has_mount_delegation = conn.execute(
                "SELECT 1 FROM version_delegations WHERE project_id = ? LIMIT 1",
                (project_id,),
            ).fetchone() is not None
        if not has_mount_delegation and not mount.get("active"):
            return {"enforced": False, "mount": mount}
        return {
            "enforced": True,
            "error": str(mount.get("reason") or "当前有效挂载版本无法唯一确定"),
            "status": 409,
            "code": "test_mount_conflict",
            "mount": mount,
        }
    version_id = str(mount["version"])
    try:
        delegations = conn.execute(
            "SELECT * FROM version_delegations WHERE project_id = ? AND version_id = ?"
            " ORDER BY revision DESC, id DESC",
            (project_id, version_id),
        ).fetchall()
    except sqlite3.OperationalError:
        delegations = []
    if delegations:
        latest = delegations[0]
        test_agent = str(latest["test_agent"] or "").strip()
        status = str(latest["status"] or "").strip()
        revision = latest["revision"]
        if not test_agent:
            return {
                "enforced": True,
                "error": (
                    f"当前有效挂载版本 {version_id} 尚未建立有效测试责任"
                    f"（最新委派 revision={revision} test_agent=空 status={status or '空'}）；"
                    "拒绝写入，不回退到来源版本 Agent 或默认委派"
                ),
                "status": 403,
                "code": "test_responsibility_missing",
                "version": version_id,
                "mount": mount,
            }
        if status not in ("effective", "incomplete", ""):
            return {
                "enforced": True,
                "error": (
                    f"当前有效挂载版本 {version_id} 的最新测试委派未生效"
                    f"（revision={revision} status={status}）；拒绝写入且不回退来源版本 Agent"
                ),
                "status": 403,
                "code": "test_responsibility_missing",
                "version": version_id,
                "mount": mount,
            }
        if status != "effective" and mount.get("active"):
            return {
                "enforced": True,
                "error": (
                    f"当前有效挂载版本 {version_id} 的最新测试委派未生效"
                    f"（revision={revision} status={status or '空'}）；"
                    "重挂对象必须有最新有效测试委派，拒绝写入且不回退来源版本 Agent"
                ),
                "status": 403,
                "code": "test_responsibility_missing",
                "version": version_id,
                "mount": mount,
            }
        return {
            "enforced": True,
            "agent_id": test_agent,
            "version": version_id,
            "mount": mount,
            "revision": revision,
        }
    # 历史/测试夹具兼容：全项目没有任何委派记录、无活动账本且唯一挂载时，
    # 保持 117/118/142 既有夹具语义；只要存在任一派生责任或账本就必须严格。
    if not mount.get("active") and len(mount.get("mounts") or []) == 1:
        return {"enforced": False, "version": version_id, "mount": mount}
    return {
        "enforced": True,
        "error": (
            f"当前有效挂载版本 {version_id} 尚未建立有效测试责任；"
            "拒绝写入，不回退到来源版本 Agent 或默认委派"
        ),
        "status": 403,
        "code": "test_responsibility_missing",
        "version": version_id,
        "mount": mount,
    }
def update_na_round_after_write(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, Any],
    old_values: dict[str, Any],
    merged: dict[str, Any],
    *,
    submitted: dict[str, Any] | None = None,
) -> None:
    """142：维护当前 na 裁决轮次有效性（离开 na 即失效，重新进入需新当轮裁决）。"""
    pairs = dual_field_ids(fields)
    if pairs is None:
        return
    _ensure_na_table(conn)
    dev_fid, test_fid = pairs
    old_test = old_values.get(test_fid)
    new_test = merged.get(test_fid)
    state = _na_state(conn, table_id, row_id)
    ever = int(state["ever_na"]) if state is not None else 0
    now = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    if old_test == "na" and new_test != "na":
        conn.execute(
            "INSERT INTO na_adjudications (table_id, row_id, round_valid, staged_mask, ever_na, updated_at)"
            " VALUES (?, ?, 0, 0, 1, ?)"
            " ON CONFLICT(table_id, row_id) DO UPDATE SET round_valid = 0, staged_mask = 0,"
            " ever_na = 1, updated_at = excluded.updated_at",
            (table_id, row_id, now),
        )
        return
    if new_test == "na":
        if old_test == "na" and state is not None and int(state["round_valid"]) == 1:
            conn.execute(
                "UPDATE na_adjudications SET ever_na = 1, updated_at = ?"
                " WHERE table_id = ? AND row_id = ?",
                (now, table_id, row_id),
            )
            return
        if not na_missing_fields(fields, merged):
            conn.execute(
                "INSERT INTO na_adjudications (table_id, row_id, round_valid, staged_mask, ever_na, updated_at)"
                " VALUES (?, ?, 1, 0, 1, ?)"
                " ON CONFLICT(table_id, row_id) DO UPDATE SET round_valid = 1, staged_mask = 0,"
                " ever_na = 1, updated_at = excluded.updated_at",
                (table_id, row_id, now),
            )
        else:
            conn.execute(
                "INSERT INTO na_adjudications (table_id, row_id, round_valid, staged_mask, ever_na, updated_at)"
                " VALUES (?, ?, 0, 0, 1, ?)"
                " ON CONFLICT(table_id, row_id) DO UPDATE SET round_valid = 0, staged_mask = 0,"
                " ever_na = 1, updated_at = excluded.updated_at",
                (table_id, row_id, now),
            )
        return
    mask = _na_submitted_mask(fields, submitted)
    prev_mask = int(state["staged_mask"]) if state is not None else 0
    new_mask = prev_mask | mask
    if state is None and not new_mask:
        return
    conn.execute(
        "INSERT INTO na_adjudications (table_id, row_id, round_valid, staged_mask, ever_na, updated_at)"
        " VALUES (?, ?, 0, ?, ?, ?)"
        " ON CONFLICT(table_id, row_id) DO UPDATE SET round_valid = 0,"
        " staged_mask = excluded.staged_mask, ever_na = excluded.ever_na,"
        " updated_at = excluded.updated_at",
        (table_id, row_id, new_mask, max(ever, 1 if old_test == "na" else 0), now),
    )


def validate_row_write(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, Any],
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    agent: dict[str, Any],
    creating: bool,
    submitted: dict[str, Any] | None = None,
    row_id: str | None = None,
) -> bool:
    """若表为双状态对象表则校验开发/测试状态写入权限，返回是否已处理。"""
    pairs = dual_field_ids(fields)
    if pairs is None:
        return False
    dev_fid, test_fid = pairs
    role = agent["role"]
    na_ids = [fid for fid in _na_field_ids(fields) if fid]
    na_set = set(na_ids)
    submitted_values = submitted or {}
    kind = object_kind(fields)
    if kind in ("indep", "dep"):
        # BUG-v1.23.39-01：需求对象不再具有测试通过/不通过与不适用裁决语义；
        # 测试结论只落在用例/缺陷。字段保留用于历史读取/旧契约兼容，禁止新写入。
        blocked = [test_fid, *na_ids]
        if creating:
            explicit = [
                fid for fid in blocked
                if fid != test_fid and merged.get(fid) not in (None, "", [])
            ]
            if merged.get(test_fid) not in (None, "", "pending"):
                explicit.append(test_fid)
            if explicit:
                raise WriteError(
                    "需求对象（独立需求/依赖需求）不再设测试状态/不适用裁决；"
                    "测试结论只落在用例/缺陷，历史值只读保留",
                    status=400,
                )
        else:
            changed = any(
                merged.get(fid) != previous.get(fid) for fid in blocked
            )
            touched = any(
                fid in submitted_values
                and submitted_values.get(fid) != previous.get(fid)
                for fid in blocked
            )
            if changed or touched:
                raise WriteError(
                    "需求对象（独立需求/依赖需求）不再设测试状态/不适用裁决；"
                    "测试状态写入已停用，测试结论只落在用例/缺陷，历史值只读保留",
                    status=400,
                )
    if creating:
        if role == "dev" and merged.get(test_fid) not in (None, "", "pending"):
            raise WriteError("开发 Agent 不能创建时直接写非 pending 的测试状态", status=403, code="forbidden")
        if role == "test" and merged.get(dev_fid) not in (None, "", "pending"):
            raise WriteError("测试 Agent 不能创建时直接写非 pending 的开发状态", status=403, code="forbidden")
    else:
        dev_changed = merged.get(dev_fid) != previous.get(dev_fid)
        test_changed = merged.get(test_fid) != previous.get(test_fid)
        if dev_changed and role != "dev":
            raise WriteError("开发状态仅开发 Agent 可写；测试 Agent 不可修改", status=403, code="forbidden")
        if test_changed and role != "test":
            raise WriteError("测试状态仅测试 Agent 可写；开发 Agent 不可修改/关闭", status=403, code="forbidden")
    # 142：na 裁决三字段仅测试角色可写；开发 Agent 即使不动测试状态也不得改写
    if role != "test" and any(fid in submitted_values for fid in na_set):
        raise WriteError(
            "测试不适用裁决字段（测试不适用理由/测试裁决人/测试证据）仅测试 Agent 可写；"
            "开发 Agent 不得修改测试裁决",
            status=403, code="forbidden",
        )
    test_changed = merged.get(test_fid) != previous.get(test_fid)
    na_changed = any(merged.get(fid) != previous.get(fid) for fid in na_set)
    if role == "test" and not creating and (test_changed or na_changed):
        responsibility = resolve_test_responsibility(conn, table_id, row_id or "")
        if responsibility.get("enforced") and responsibility.get("error"):
            raise WriteError(
                responsibility["error"],
                status=int(responsibility.get("status", 403)),
                code=responsibility.get("code", "forbidden"),
            )
        if (
            responsibility.get("enforced")
            and responsibility.get("agent_id") != agent["id"]
        ):
            owner_id = str(responsibility.get("agent_id") or "")
            owner_name = ""
            project_row = conn.execute(
                "SELECT project_id FROM tables WHERE id = ?", (table_id,)
            ).fetchone()
            owner_project = str(project_row["project_id"]) if project_row is not None else ""
            owner_row = conn.execute(
                "SELECT name FROM project_agents WHERE project_id = ? AND id = ?",
                (owner_project, owner_id),
            ).fetchone() if owner_project else None
            if owner_row is not None:
                owner_name = str(owner_row["name"] or "")
            owner_label = f"{owner_id}（{owner_name}）" if owner_name else owner_id
            raise WriteError(
                "测试状态/测试不适用裁决仅当前有效挂载版本 "
                f"{responsibility.get('version')} 的最新有效测试责任 Agent "
                f"{owner_label} 可写；{agent['id']} 不是该对象的当前测试责任主体，"
                "来源版本历史责任只读",
                status=403, code="forbidden",
            )
    # 旧字段兼容：兼容夹具可能同时保留旧「状态」字段，开发仍不得把缺陷置 closed。
    legacy_status = {
        name: fid for fid, name in _field_name_map(fields).items()
    }.get("状态")
    if (
        legacy_status
        and role == "dev"
        and merged.get(legacy_status) != previous.get(legacy_status)
        and merged.get(legacy_status) == "closed"
    ):
        raise WriteError("缺陷只能由测试 Agent 关闭；开发 Agent 只能标记修复/待验", status=403, code="forbidden")
    test_value = merged.get(test_fid)
    if test_value == "na":
        missing = na_missing_fields(fields, merged)
        if missing:
            raise WriteError(
                "测试状态为 na 时必须填写本次不适用裁决字段，缺少："
                + "、".join(missing)
                + "；历史复现证据/开发证据/剩余事项/阶段证据不得替代"
            )
        if not creating and previous.get(test_fid) != "na":
            state = _na_state(conn, table_id, row_id or "")
            ever_na = bool(state is not None and int(state["ever_na"]))
            submitted_mask = _na_submitted_mask(fields, submitted_values)
            staged_mask = int(state["staged_mask"]) if state is not None else 0
            if ever_na:
                if submitted_mask != 0b111:
                    raise WriteError(
                        "重新进入测试状态 na 必须在本次写入重新提供当轮有效的"
                        "「测试不适用理由」「测试裁决人」「测试证据」；历史裁决不得复用"
                    )
            elif submitted_mask != 0b111 and staged_mask != 0b111 and state is not None:
                raise WriteError(
                    "进入测试状态 na 必须提供当轮有效的"
                    "「测试不适用理由」「测试裁决人」「测试证据」"
                )
    return True


def _parse_options(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}
    return {}


def version_objects(
    conn: sqlite3.Connection, version_fields: dict[str, Any], version_data: dict[str, Any]
) -> list[dict[str, Any]]:
    """读取版本范围关联且使用双状态字段的对象行。"""
    out: list[dict[str, Any]] = []
    for fid, field in version_fields.items():
        name = field["name"]
        if name not in ("独立需求管理", "依赖需求管理", "关联的已知bug"):
            continue
        options = _parse_options(field["options"])
        target_table = options.get("table_id")
        if not target_table:
            continue
        ids = version_data.get(fid) or []
        if not isinstance(ids, list):
            ids = []
        table_row = conn.execute(
            "SELECT id, name FROM tables WHERE id = ?", (target_table,)
        ).fetchone()
        if table_row is None:
            continue
        field_rows = conn.execute(
            'SELECT id, name, type, options, "order" FROM fields WHERE table_id = ?',
            (target_table,),
        ).fetchall()
        tfields = {row["id"]: row for row in field_rows}
        if dual_field_ids(tfields) is None:
            continue
        kind = object_kind(tfields) or "object"
        pairs = dual_field_ids(tfields)
        assert pairs is not None
        dev_fid, test_fid = pairs
        for row_id in ids:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
                (target_table, str(row_id)),
            ).fetchone()
            if row is None:
                continue
            try:
                data = json.loads(row["data"]) or {}
            except ValueError:
                data = {}
            # BUG-v1.23.39-01：需求对象不再设测试状态/na 裁决；历史值只读保留但不参与
            # 双状态语义、顺延快照、门禁或进度判定（仅缺陷读取测试状态）。
            raw_test = data.get(test_fid)
            semantic_test = raw_test if kind == "bug" else None
            missing = na_missing_fields(tfields, data) if kind == "bug" else []
            out.append({
                "table_id": target_table,
                "table_name": table_row["name"],
                "row_id": str(row_id),
                "kind": kind,
                "dev": data.get(dev_fid),
                "test": semantic_test,
                "na_missing": missing,
                "test_reason_ok": not missing,
                "fields": tfields,
                "values": data,
            })
    return out


def _carry_exempt(
    conn: sqlite3.Connection, project_id: str | None, version_id: str | None, item: dict[str, Any]
) -> bool:
    if not project_id or not version_id:
        return False
    from . import carry_flow

    return carry_flow.valid_carryover_source(
        conn, project_id, version_id, item["table_id"], item["row_id"]
    )


def carry_exempt(
    conn: sqlite3.Connection, project_id: str | None, version_id: str | None, item: dict[str, Any]
) -> bool:
    """131：对象在源版本是否具备当前有效显式顺延/重挂载快照，可从有效交付范围排除。"""
    return _carry_exempt(conn, project_id, version_id, item)


def _has_active_carryover(
    conn: sqlite3.Connection, project_id: str | None, version_id: str | None, item: dict[str, Any]
) -> bool:
    if not project_id or not version_id:
        return False
    try:
        row = conn.execute(
            "SELECT 1 FROM version_carryovers WHERE project_id = ? AND source_version = ?"
            " AND object_table = ? AND object_id = ? AND status = 'active' LIMIT 1",
            (project_id, version_id, item["table_id"], item["row_id"]),
        ).fetchone()
    except sqlite3.OperationalError:
        return False
    return row is not None


def _scope_problems(
    conn: sqlite3.Connection,
    objects: list[dict[str, Any]],
    *,
    project_id: str | None = None,
    version_id: str | None = None,
    require_dev: bool = True,
    require_test: bool = True,
) -> list[str]:
    problems = []
    for item in objects:
        if require_test and item["test"] == "na":
            missing = item.get("na_missing") or []
            if missing:
                problems.append(
                    f"{item['row_id']}(测试状态=na 缺少本次裁决字段：{'、'.join(missing)})"
                )
                continue
            if not na_round_is_valid(
                conn, item["table_id"], item["row_id"], item["fields"], item["values"]
            ):
                problems.append(
                    f"{item['row_id']}(测试状态=na 的当轮裁决已失效，需重新提交当轮有效裁决)"
                )
                continue
        dev_ok = item["dev"] in DEV_COMPLETE
        test_ok = item["test"] in TEST_COMPLETE
        complete = (not require_dev or dev_ok) and (not require_test or test_ok)
        exempt = _carry_exempt(conn, project_id, version_id, item)
        active_carry = _has_active_carryover(conn, project_id, version_id, item)
        if active_carry and not exempt:
            problems.append(
                f"{item['row_id']}(顺延已失效（状态轮次变化或目标失效），有效范围/对象状态需重新核对)"
            )
            continue
        if complete or exempt:
            continue
        if not complete:
            carry_note = (
                "顺延已失效（状态轮次变化或目标失效）"
                if active_carry
                else "未显式顺延"
            )
            if require_test and not test_ok:
                problems.append(
                    f"{item['row_id']}(测试状态={item['test'] or '空'}，未闭环且{carry_note})"
                )
            else:
                problems.append(
                    f"{item['row_id']}(开发状态={item['dev'] or '空'}，未闭环且{carry_note})"
                )
    return problems


def _test_problems(
    conn: sqlite3.Connection,
    objects: list[dict[str, Any]],
    *,
    project_id: str | None = None,
    version_id: str | None = None,
) -> list[str]:
    # BUG-v1.23.39-01：⑤⑥测试验收与发布只校验缺陷（真实测试对象）的测试状态；
    # 独立需求/依赖需求不再设测试状态，不参与⑥对象测试闭环门禁。
    test_objects = [item for item in objects if item.get("kind") == "bug"]
    return _scope_problems(
        conn, test_objects, project_id=project_id, version_id=version_id,
        require_dev=True, require_test=True,
    )


def version_stage_problems(
    conn: sqlite3.Connection,
    version_fields: dict[str, Any],
    version_data: dict[str, Any],
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    project_id: str | None = None,
    version_id: str | None = None,
) -> list[str]:
    by_name = {field["name"]: field for field in version_fields.values()}
    objects = version_objects(conn, version_fields, merged)
    problems: list[str] = []
    from . import version_stage

    table_id = None
    for field in version_fields.values():
        try:
            table_id = field["table_id"]
        except (KeyError, IndexError):
            table_id = None
        if table_id:
            break
    if table_id is None and version_fields:
        first = next(iter(version_fields.values()))
        row = conn.execute(
            "SELECT table_id FROM fields WHERE id = ?", (first["id"],)
        ).fetchone()
        table_id = row["table_id"] if row is not None else None
    stage_touched = any(
        field["id"] in merged
        and merged.get(field["id"]) != previous.get(field["id"])
        and merged.get(field["id"]) in ("doing", "done", "failed")
        for name, field in by_name.items()
        if name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")
    )
    if table_id and stage_touched:
        dangling = version_stage.dangling_reference_problems(
            conn, table_id, version_id or "", version_fields, merged
        )
        if dangling:
            problems.append(
                "版本范围/本版发现存在悬空引用：" + "；".join(dangling)
            )
    for name, check in (
        ("开发", "dev"), ("开发验收", "dev_accept"),
        ("测试", "test"), ("测试验收", "test_accept"),
    ):
        field = by_name.get(name)
        if field is None:
            continue
        if merged.get(field["id"]) == "done" and previous.get(field["id"]) != "done":
            if check in ("dev", "dev_accept", "test"):
                bad = _scope_problems(
                    conn, objects, project_id=project_id, version_id=version_id,
                    require_dev=True, require_test=False,
                )
                if bad:
                    prefix = (
                        "本版对象开发状态未完成："
                        if check == "dev"
                        else "本版对象有效范围/对象状态不满足："
                    )
                    problems.append(prefix + "、".join(bad))
            else:
                bad = _test_problems(
                    conn, objects, project_id=project_id, version_id=version_id
                )
                if bad:
                    problems.append("本版对象测试状态未闭环：" + "、".join(bad))
    return problems


def version_release_problems(
    conn: sqlite3.Connection,
    version_fields: dict[str, Any],
    version_data: dict[str, Any],
    *,
    project_id: str | None = None,
    version_id: str | None = None,
) -> list[str]:
    objects = version_objects(conn, version_fields, version_data)
    problems: list[str] = []
    from . import version_stage

    table_id = None
    for field in version_fields.values():
        try:
            table_id = field["table_id"]
        except (KeyError, IndexError):
            table_id = None
        if table_id:
            break
    if table_id is None and version_fields:
        first = next(iter(version_fields.values()))
        row = conn.execute(
            "SELECT table_id FROM fields WHERE id = ?", (first["id"],)
        ).fetchone()
        table_id = row["table_id"] if row is not None else None
    if table_id:
        dangling = version_stage.dangling_reference_problems(
            conn, table_id, version_id or "", version_fields, version_data
        )
        if dangling:
            problems.append(
                "版本范围/本版发现存在悬空引用：" + "；".join(dangling)
            )
    bad = _test_problems(conn, objects, project_id=project_id, version_id=version_id)
    if bad:
        problems.append("本版对象测试状态未闭环：" + "、".join(bad))
    return problems


def raise_if_problems(problems: list[str]) -> None:
    if problems:
        raise WriteError("；".join(problems), status=400)
