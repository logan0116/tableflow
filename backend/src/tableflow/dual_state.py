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
        has_delegation, agents = _object_test_agents(conn, table_id, row_id or "")
        if has_delegation and agent["id"] not in agents:
            raise WriteError(
                "测试状态/测试不适用裁决仅当前测试责任 Agent 可写；"
                f"{agent['id']} 不是该对象的当前测试责任主体",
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
            out.append({
                "table_id": target_table,
                "table_name": table_row["name"],
                "row_id": str(row_id),
                "kind": kind,
                "dev": data.get(dev_fid),
                "test": data.get(test_fid),
                "na_missing": na_missing_fields(tfields, data),
                "test_reason_ok": not na_missing_fields(tfields, data),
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
    return _scope_problems(
        conn, objects, project_id=project_id, version_id=version_id,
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
    bad = _test_problems(conn, objects, project_id=project_id, version_id=version_id)
    return ["本版对象测试状态未闭环：" + "、".join(bad)] if bad else []


def raise_if_problems(problems: list[str]) -> None:
    if problems:
        raise WriteError("；".join(problems), status=400)
