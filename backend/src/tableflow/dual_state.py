"""117/118：board@8 三表双状态（开发状态/测试状态）结构与门禁辅助。"""

from __future__ import annotations

import json
import sqlite3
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


def validate_row_write(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, Any],
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    agent: dict[str, Any],
    creating: bool,
) -> bool:
    """若表为双状态对象表则校验开发/测试状态写入权限，返回是否已处理。"""
    pairs = dual_field_ids(fields)
    if pairs is None:
        return False
    dev_fid, test_fid = pairs
    role = agent["role"]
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


def _test_problems(
    conn: sqlite3.Connection,
    objects: list[dict[str, Any]],
    *,
    project_id: str | None = None,
    version_id: str | None = None,
) -> list[str]:
    problems = []
    for item in objects:
        if item["test"] == "na":
            missing = item.get("na_missing") or []
            if missing:
                problems.append(
                    f"{item['row_id']}(测试状态=na 缺少本次裁决字段：{'、'.join(missing)})"
                )
                continue
        complete = item["dev"] in DEV_COMPLETE and item["test"] in TEST_COMPLETE
        if not complete:
            if _carry_exempt(conn, project_id, version_id, item):
                continue
            carry_note = (
                "顺延已失效（状态轮次变化或目标失效）"
                if _has_active_carryover(conn, project_id, version_id, item)
                else "未显式顺延"
            )
            if item["test"] not in TEST_COMPLETE:
                problems.append(
                    f"{item['row_id']}(测试状态={item['test'] or '空'}，未闭环且{carry_note})"
                )
            else:
                problems.append(
                    f"{item['row_id']}(开发状态={item['dev'] or '空'}，未闭环且{carry_note})"
                )
    return problems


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
    for name, check in (("开发", "dev"), ("测试验收", "test")):
        field = by_name.get(name)
        if field is None:
            continue
        if merged.get(field["id"]) == "done" and previous.get(field["id"]) != "done":
            if check == "dev":
                bad = [
                    f"{item['row_id']}(开发状态={item['dev'] or '空'})"
                    for item in objects
                    if item["dev"] not in DEV_COMPLETE
                    and not _carry_exempt(conn, project_id, version_id, item)
                ]
                if bad:
                    problems.append("本版对象开发状态未完成：" + "、".join(bad))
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
