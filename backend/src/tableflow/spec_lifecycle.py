"""独立需求生命周期校验（034）：拆分与放弃。

契约 `docs/rules/contracts/board@7.yaml` 的相关规则：

- `rules.spec_terminal_states` 终态只有 accepted 与 dropped；
- `rules.spec_drop` 放弃须同时给出理由与时间，且必须先摘除版本关联；
- `rules.spec_drop_immutable` dropped 不可回退，已放弃的规格不得新开依赖需求；
- `rules.spec_split` / `rules.spec_split_not_terminal` 拆分只在未 accepted 时允许，
  且不是终态。

识别口径与其它模块一致：不依赖表 id。独立需求表按 `验收状态` 的枚举值域识别
（board@5 前是三元域，迁移未完成的项目仍按三元识别）；版本表按 025 的六节点识别；
依赖需求表按「回归状态」枚举值域识别（与 board_rules 同口径），不按表 id。
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import version_alive, version_stage
from . import dual_state
from .errors import WriteError

# board@5 前是三元域，迁移未完成的项目仍按三元识别
ACCEPTANCE_DOMAINS = frozenset({
    frozenset({"pending", "accepted", "rejected", "dropped"}),
    frozenset({"pending", "accepted", "rejected"}),
})

# 依赖需求表的识别口径与 board_rules 一致：按「回归状态」枚举值域，不按表 id。
REGRESS_VALUES = frozenset({"todo", "doing", "passed", "failed"})

DROP_REASON_NAME = "放弃理由"
DROPPED_AT_NAME = "放弃时间"
SPLIT_LOG_NAME = "拆分记录"


def _loads(raw: Any) -> Any:
    import json

    if raw is None or not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _enum_values(field: sqlite3.Row) -> frozenset[str]:
    options = _loads(field["options"])
    items = options.get("items") if isinstance(options, dict) else options
    if not isinstance(items, list):
        return frozenset()
    return frozenset(
        item.get("value")
        for item in items
        if isinstance(item, dict) and isinstance(item.get("value"), str)
    )


def _table_fields(conn: sqlite3.Connection, table_id: str) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        'SELECT id, name, type, options, "order" FROM fields WHERE table_id = ?',
        (table_id,),
    ).fetchall()
    return {row["id"]: row for row in rows}


def _target_table_id(field: sqlite3.Row) -> str | None:
    options = _loads(field["options"])
    target = options.get("table_id") if isinstance(options, dict) else None
    return target if isinstance(target, str) else None


def _acceptance_field(fields: dict[str, sqlite3.Row]) -> sqlite3.Row | None:
    candidates = [
        field
        for field in fields.values()
        if field["type"] == "enum" and _enum_values(field) in ACCEPTANCE_DOMAINS
    ]
    if len(candidates) == 1:
        return candidates[0]
    if dual_state.object_kind(fields) == "indep":
        dev = _by_name(fields, "开发状态")
        if dev is not None:
            return dev
    return None


def _test_status_field(fields: dict[str, sqlite3.Row]) -> sqlite3.Row | None:
    return _by_name(fields, "测试状态")


def _by_name(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    return next((field for field in fields.values() if field["name"] == name), None)


def _project_of(conn: sqlite3.Connection, table_id: str) -> str | None:
    row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    return row["project_id"] if row else None


def _version_tables(
    conn: sqlite3.Connection, project_id: str | None = None
) -> list[tuple[str, dict[str, sqlite3.Row]]]:
    """版本表清单；给定项目时只看该项目——跨项目同编号需求不得互相干扰。"""
    out: list[tuple[str, dict[str, sqlite3.Row]]] = []
    if project_id:
        rows = conn.execute("SELECT id FROM tables WHERE project_id = ?", (project_id,)).fetchall()
    else:
        rows = conn.execute("SELECT id FROM tables").fetchall()
    for row in rows:
        table_id = row["id"]
        fields = _table_fields(conn, table_id)
        if version_stage.stage_nodes(fields) is not None:
            out.append((table_id, fields))
    return out


def _versions_holding(
    conn: sqlite3.Connection, spec_id: str, project_id: str | None = None
) -> list[str]:
    """该独立需求当前被哪些版本持有（限定本项目）。"""
    holders: list[str] = []
    for version_table_id, version_fields in _version_tables(conn, project_id):
        relation = next(
            (
                field
                for field in version_fields.values()
                if field["type"] == "relation"
                and _target_table_id(field)
                and _acceptance_field(_table_fields(conn, _target_table_id(field) or ""))
                is not None
            ),
            None,
        )
        if relation is None:
            continue
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (version_table_id,)
        ).fetchall():
            values = _loads(row["data"]) or {}
            if spec_id in (values.get(relation["id"]) or []):
                holders.append(row["id"])
    return sorted(set(holders))


def _validate_indep(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    merged: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    acceptance = _acceptance_field(fields)
    if acceptance is None:
        return
    old = previous.get(acceptance["id"])
    new = merged.get(acceptance["id"])

    if old == "dropped" and new != "dropped":
        raise WriteError(
            f"L1：dropped 是终态：独立需求 {row_id} 已放弃，不能改回 {new or '空'}；"
            "要重新做这项能力，请新建独立需求"
        )

    if new == "dropped" and old != "dropped":
        reason_field = _by_name(fields, DROP_REASON_NAME)
        at_field = _by_name(fields, DROPPED_AT_NAME)
        missing: list[str] = []
        if reason_field is None or not str(merged.get(reason_field["id"]) or "").strip():
            missing.append(DROP_REASON_NAME)
        if at_field is None or not merged.get(at_field["id"]):
            missing.append(DROPPED_AT_NAME)
        if missing:
            raise WriteError(
                f"L2：放弃独立需求 {row_id} 必须同时给出{'、'.join(missing)}；"
                "放弃要留下理由与时间，不能只改状态"
            )
        holders = _versions_holding(conn, row_id, _project_of(conn, table_id))
        if holders:
            raise WriteError(
                f"L3：放弃独立需求 {row_id} 前必须先摘除它与版本的关联：仍在 {'、'.join(holders)} 中"
            )

    split_field = _by_name(fields, SPLIT_LOG_NAME)
    if split_field is not None and split_field["id"] in merged:
        new_log = str(merged.get(split_field["id"]) or "")
        old_log = str(previous.get(split_field["id"]) or "")
        if new_log != old_log and new_log.strip():
            if merged.get(acceptance["id"]) == "accepted":
                raise WriteError(
                    f"L6：拆分只在独立需求尚未 accepted 时允许：{row_id} 已验收通过，"
                    "范围变化请开依赖需求，不要拆分"
                )


def _validate_version(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    merged: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    """已放弃的需求不得再挂到版本。"""
    relation = next(
        (
            field
            for field in fields.values()
            if field["type"] == "relation"
            and _target_table_id(field)
            and (target_fields := _table_fields(conn, _target_table_id(field) or ""))
            and _acceptance_field(target_fields) is not None
        ),
        None,
    )
    if relation is None:
        return
    added = [
        item
        for item in (merged.get(relation["id"]) or [])
        if item not in (previous.get(relation["id"]) or [])
    ]
    if not added:
        return
    acceptance = _acceptance_field(_table_fields(conn, _target_table_id(relation) or ""))
    if acceptance is None:
        return
    dropped: list[str] = []
    for spec_id in added:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (_target_table_id(relation), spec_id),
        ).fetchone()
        if row is None:
            continue
        if (_loads(row["data"]) or {}).get(acceptance["id"]) == "dropped":
            dropped.append(spec_id)
    if dropped:
        raise WriteError(
            f"L4：已放弃的独立需求不能再挂到版本 {row_id}：{'、'.join(dropped)}；"
            "要重新做这项能力，请新建独立需求"
        )


def _is_dep_table(fields: dict[str, sqlite3.Row]) -> bool:
    """只有依赖需求表才有「回归状态」；用例等表不适用 C4/L5。"""
    return any(
        field["type"] == "enum" and _enum_values(field) == REGRESS_VALUES
        for field in fields.values()
    )


def _validate_dep(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    merged: dict[str, Any],
) -> None:
    """已放弃的规格不得新开依赖需求（能力未建立，没有可修改的对象）。"""
    relation = next(
        (
            field
            for field in fields.values()
            if field["type"] == "relation"
            and _target_table_id(field)
            and _acceptance_field(_table_fields(conn, _target_table_id(field) or "")) is not None
        ),
        None,
    )
    if relation is None:
        return
    targets = merged.get(relation["id"]) or []
    if not targets:
        return
    acceptance = _acceptance_field(_table_fields(conn, _target_table_id(relation) or ""))
    if acceptance is None:
        return
    dropped: list[str] = []
    unaccepted: list[str] = []
    for spec_id in targets:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (_target_table_id(relation), spec_id),
        ).fetchone()
        if row is None:
            continue
        state = (_loads(row["data"]) or {}).get(acceptance["id"])
        if state == "dropped":
            dropped.append(spec_id)
        elif state != "accepted":
            unaccepted.append(f"{spec_id}={state}")
    if dropped:
        raise WriteError(
            f"L5：依赖需求 {row_id} 不能关联已放弃的规格：{'、'.join(dropped)}；"
            "该能力未建立，如要重做请新建独立需求"
        )
    if unaccepted:
        raise WriteError(
            f"C4：依赖需求 {row_id} 只能关联已验收的规格；以下尚未 accepted："
            + "、".join(unaccepted)
            + "。规格未验收时按 in_place 直接改规格，不开依赖需求"
        )


def validate_row_write(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    submitted: dict[str, Any] | None = None,
) -> None:
    """写侧校验入口。失败抛 WriteError，整请求零写入。"""
    if _acceptance_field(fields) is not None:
        _validate_indep(conn, table_id, fields, row_id, merged, previous)
        return
    if version_stage.stage_nodes(fields) is not None:
        _validate_version(conn, fields, row_id, merged, previous)
        return
    if not _is_dep_table(fields):
        return
    _validate_dep(conn, fields, row_id, merged)


SPLIT_LINE_RE = re.compile(r"^(\S+)\s+移交\s+(.+?)\s*->\s*(\S+)\s*$")
SPLIT_LOG_NAME = "拆分记录"
ABANDON_REASON_NAME = "放弃理由"
ABANDONED_AT_NAME = "放弃时间"


def drop_spec(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    *,
    reason: Any,
    at: Any,
) -> dict[str, Any]:
    """原子放弃：摘除本项目所有未发布版本的关系，再把需求置 dropped。

    在调用方的事务内执行——任一步失败，调用方回滚，版本关系与验收状态都不变。
    已发布版本仍持有时拒绝：发布历史不可回写。
    """
    fields = _table_fields(conn, table_id)
    acceptance = _acceptance_field(fields)
    if acceptance is None:
        raise WriteError(f"表 {table_id} 没有验收状态，不是独立需求表")
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        raise WriteError(f"独立需求 {row_id} 不存在")
    data = _loads(row["data"]) or {}
    if data.get(acceptance["id"]) == "dropped":
        return {"versions": [], "already": True, "changes": []}

    reason_text = str(reason or "").strip()
    at_text = str(at or "").strip()
    if not reason_text:
        raise WriteError(f"L2：放弃独立需求 {row_id} 必须给出理由")
    if not at_text:
        raise WriteError(f"L2：放弃独立需求 {row_id} 必须给出时间")

    project_id = _project_of(conn, table_id)
    plan: list[tuple[str, str, dict[str, Any], sqlite3.Row, list[str]]] = []
    readonly: list[tuple[str, list[str]]] = []
    for version_table_id, version_fields in _version_tables(conn, project_id):
        relation = next(
            (
                field for field in version_fields.values()
                if field["type"] == "relation" and _target_table_id(field) == table_id
            ),
            None,
        )
        if relation is None:
            continue
        for version_row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (version_table_id,)
        ).fetchall():
            version_values = _loads(version_row["data"]) or {}
            if row_id not in (version_values.get(relation["id"]) or []):
                continue
            reasons = version_alive.scope_readonly_reasons(
                conn, project_id, str(version_row["id"]), version_fields, version_values
            )
            if reasons:
                readonly.append((str(version_row["id"]), reasons))
                continue
            remaining = [item for item in version_values[relation["id"]] if item != row_id]
            plan.append((version_table_id, version_row["id"], version_values, relation, remaining))

    if readonly:
        released = [
            version_id for version_id, reasons in readonly
            if any("已发布" in reason for reason in reasons)
        ]
        if released:
            raise WriteError(
                f"L7：已发布版本 {'、'.join(released)} 仍持有 {row_id}，发布历史不可回写；"
                "放弃需在新版本里处理，不能改已发布版本的范围"
            )
        detail = "；".join(
            f"{version_id}（{'、'.join(reasons)}）"
            for version_id, reasons in readonly
        )
        raise WriteError(
            f"版本原计划/范围只读，{row_id} 仍被只读版本持有：{detail}；"
            "已验收/已闭合原计划/已封版/已发布/已关闭版本不得通过 drop 改写历史"
        )

    changes: list[dict[str, Any]] = []
    for version_table_id, version_id, version_values, relation, remaining in plan:
        old_relation = list(version_values[relation["id"]] or [])
        version_values[relation["id"]] = remaining
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(version_values, ensure_ascii=False), version_table_id, version_id),
        )
        changes.append(
            {
                "table_id": version_table_id,
                "row_id": version_id,
                "field_id": relation["id"],
                "field_name": relation["name"],
                "old": old_relation,
                "new": remaining,
            }
        )

    old_state = data.get(acceptance["id"])
    data[acceptance["id"]] = "dropped"
    changes.append(
        {
            "table_id": table_id,
            "row_id": row_id,
            "field_id": acceptance["id"],
            "field_name": acceptance["name"],
            "old": old_state,
            "new": "dropped",
        }
    )
    reason_field = _by_name(fields, DROP_REASON_NAME)
    at_field = _by_name(fields, DROPPED_AT_NAME)
    if reason_field is not None:
        changes.append(
            {
                "table_id": table_id,
                "row_id": row_id,
                "field_id": reason_field["id"],
                "field_name": reason_field["name"],
                "old": data.get(reason_field["id"]),
                "new": reason_text,
            }
        )
        data[reason_field["id"]] = reason_text
    if at_field is not None:
        changes.append(
            {
                "table_id": table_id,
                "row_id": row_id,
                "field_id": at_field["id"],
                "field_name": at_field["name"],
                "old": data.get(at_field["id"]),
                "new": at_text,
            }
        )
        data[at_field["id"]] = at_text
    conn.execute(
        "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
        (json.dumps(data, ensure_ascii=False), table_id, row_id),
    )
    return {"versions": [item[1] for item in plan], "already": False, "changes": changes}


def split_spec(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    *,
    target: Any,
    clauses: Any,
    at: Any,
    target_values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """原子拆分：新建承接需求 + 原需求写拆分记录（034）。调用方负责事务与重算。"""
    fields = _table_fields(conn, table_id)
    acceptance = _acceptance_field(fields)
    if acceptance is None:
        raise WriteError(f"表 {table_id} 没有验收状态，不是独立需求表")
    target_text = str(target or "").strip()
    clauses_text = str(clauses or "").strip()
    at_text = str(at or "").strip()
    if not target_text:
        raise WriteError("拆分必须给承接方编号")
    if not clauses_text:
        raise WriteError("拆分必须给移交条款：移交哪些条款或场景要写清楚")
    if not at_text:
        raise WriteError("拆分必须给时间")

    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        raise WriteError(f"独立需求 {row_id} 不存在")
    data = _loads(row["data"]) or {}
    state = data.get(acceptance["id"])
    if state == "accepted" or (acceptance["name"] == "开发状态" and state == "done"):
        raise WriteError(f"{row_id} 已验收通过，范围变化请开依赖需求，不要拆分（L6）")
    if conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (table_id, target_text)
    ).fetchone():
        raise WriteError(f"承接方 {target_text} 已存在，拆分不会复用既有行")

    record_field = _by_name(fields, SPLIT_LOG_NAME)
    old_log = data.get(record_field["id"]) if record_field is not None else None
    line = f"{at_text} 移交 {clauses_text} -> {target_text}"
    new_log = (str(old_log).rstrip("\n") + "\n" + line).strip() if old_log else line

    base_values: dict[str, Any] = {acceptance["id"]: "pending"}
    test_status_field = _test_status_field(fields)
    if test_status_field is not None and test_status_field["id"] in (target_values or {}):
        raise WriteError(
            "需求对象（独立需求/依赖需求）不再设测试状态；拆分承接需求不得写入测试状态"
        )
    id_field = _by_name(fields, "编号")
    clause_field = _by_name(fields, "条款")
    if id_field is not None:
        base_values[id_field["id"]] = target_text
    if clause_field is not None:
        base_values[clause_field["id"]] = f"承接 {row_id} 拆分移交：{clauses_text}"
    if target_values:
        for field_id in target_values:
            if field_id not in fields:
                raise WriteError(f"承接待需求含未知字段：{field_id}")
        base_values.update(target_values)
    if id_field is not None:
        base_values[id_field["id"]] = target_text
    conn.execute(
        "INSERT INTO row_records (id, table_id, data) VALUES (?, ?, ?)",
        (target_text, table_id, json.dumps(base_values, ensure_ascii=False)),
    )

    if record_field is not None:
        data[record_field["id"]] = new_log
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row_id),
        )

    changes: list[dict[str, Any]] = [
        {
            "kind": "create",
            "table_id": table_id,
            "row_id": target_text,
            "field_id": field_id,
            "field_name": fields[field_id]["name"],
            "old": None,
            "new": value,
        }
        for field_id, value in base_values.items()
    ]
    if record_field is not None:
        changes.append(
            {
                "kind": "update",
                "table_id": table_id,
                "row_id": row_id,
                "field_id": record_field["id"],
                "field_name": record_field["name"],
                "old": old_log,
                "new": new_log,
            }
        )
    return {"target": target_text, "changes": changes}


def _indep_table_of(
    conn: sqlite3.Connection, project_id: str
) -> tuple[str, dict[str, sqlite3.Row]] | None:
    for row in conn.execute(
        'SELECT id FROM tables WHERE project_id = ? ORDER BY "order" ASC, id ASC',
        (project_id,),
    ).fetchall():
        fields = _table_fields(conn, row["id"])
        if _acceptance_field(fields) is not None:
            return row["id"], fields
    return None


def _parse_split_log(text: Any) -> list[dict[str, str]]:
    if not isinstance(text, str):
        return []
    out: list[dict[str, str]] = []
    for line in text.splitlines():
        match = SPLIT_LINE_RE.match(line.strip())
        if match:
            out.append({"at": match.group(1), "clauses": match.group(2), "to": match.group(3)})
    return out


def lifecycle_report(
    conn: sqlite3.Connection, project_id: str, spec_id: str
) -> dict[str, Any] | None:
    """独立需求的生命周期视图：终态、放弃留痕、拆分链（034 T003）。

    拆分链双向可追：``split_out`` 是从本需求拆出去的，``split_in`` 是哪些需求拆到了本需求，
    ``chain`` 沿 ``split_out`` 继续向下展开（深度上限 10，防环）。
    """
    located = _indep_table_of(conn, project_id)
    if located is None:
        return None
    table_id, fields = located
    acceptance = _acceptance_field(fields)
    reason_field = _by_name(fields, ABANDON_REASON_NAME)
    at_field = _by_name(fields, ABANDONED_AT_NAME)
    log_field = _by_name(fields, SPLIT_LOG_NAME)

    def load(cid: str) -> dict[str, Any] | None:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, cid)
        ).fetchone()
        return None if row is None else (_loads(row["data"]) or {})

    values = load(spec_id)
    if values is None:
        return None

    split_out = _parse_split_log(values.get(log_field["id"])) if log_field else []
    split_in: list[dict[str, str]] = []
    if log_field is not None:
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
        ).fetchall():
            if row["id"] == spec_id:
                continue
            for entry in _parse_split_log((_loads(row["data"]) or {}).get(log_field["id"])):
                if entry["to"] == spec_id:
                    split_in.append({"from": row["id"], **entry})

    chain: list[dict[str, Any]] = []
    seen = {spec_id}
    frontier = [entry["to"] for entry in split_out]
    depth = 0
    while frontier and depth < 10:
        depth += 1
        nxt: list[str] = []
        for cid in frontier:
            if cid in seen:
                continue
            seen.add(cid)
            target = load(cid)
            entry: dict[str, Any] = {"spec": cid, "exists": target is not None}
            if target is not None:
                entry["acceptance"] = (
                    target.get(acceptance["id"]) if acceptance else None
                )
                out = _parse_split_log(target.get(log_field["id"])) if log_field else []
                entry["split_out"] = out
                nxt.extend(item["to"] for item in out)
            chain.append(entry)
        frontier = nxt

    return {
        "spec": spec_id,
        "acceptance": values.get(acceptance["id"]) if acceptance else None,
        "abandon_reason": values.get(reason_field["id"]) if reason_field else None,
        "abandoned_at": values.get(at_field["id"]) if at_field else None,
        "split_out": split_out,
        "split_in": split_in,
        "chain": chain,
    }
