"""项目级统计（069）：系统工程角色统计条的数据来源。

只读、不缓存：每次请求现算，口径与看板已有的判据字段一致，不新增状态字段。

- 版本：发布状态 ``released`` 取语义序最大者，``planned`` 只取语义序最大者（至多一个）；
- 独立需求（board@8）：开发状态 ``done`` 为已处理，``pending``/``doing``/``rejected`` 为未处理，
  ``dropped`` 不计数；
- 依赖需求（board@8）：开发状态 ``done`` 为已处理，``pending``/``doing``/``rejected`` 为未处理，
  ``dropped`` 不计数；
- 缺陷（board@8）：测试状态 ``passed``/``na`` 为闭环不计未解决，``pending``/``doing``/``failed``
  计入未解决（开发状态 done 但测试状态未闭环仍算未解决）；
- 旧契约 board@5/6/7：独立需求按验收状态（``accepted`` 已处理；``pending``/``rejected``
  未处理；``dropped`` 不计），依赖需求按回归状态（``passed`` 已处理；``todo``/``doing``/
  ``failed`` 未处理），缺陷按状态（非 ``closed`` 即未解决）；
- 同一表同时存在双状态字段与旧字段时只认双状态字段，旧字段值不参与统计；
- 用例：用例表行数，不按版本或执行状态过滤。

项目缺表、缺判据字段或未迁到 board@5 时按空集计（0 或 ``null``），不报错；只有项目本身
不存在才返回 ``None``，由路由转 404。四个需求计数的弹窗桶与计数共用同一判据字段/枚举，
保证弹窗条数与计数一致。
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import board_rules

# 契约语义键 -> 表 id 后缀（conventions.semantic_key：`<前缀>-<v|i|d|c|r|b>-<短名>`）。
TABLE_SUFFIXES = {
    "ver": "-ver",
    "indep": "-indep",
    "dep": "-dep",
    "case": "-case",
    "bug": "-bug",
}

VERSION_STATUS_FIELD = "发布状态"
# 旧契约 board@5/6/7 判据字段与枚举。
SPEC_ACCEPTANCE_FIELD = "验收状态"
CHANGE_REGRESS_FIELD = "回归状态"
BUG_STATUS_FIELD = "状态"
# board@8 双状态判据字段；存在时优先于旧字段。
DEV_STATUS_FIELD = "开发状态"
BUG_TEST_STATUS_FIELD = "测试状态"

PROCESSED_ACCEPTANCE = ("accepted",)
PENDING_ACCEPTANCE = ("pending", "rejected")
PROCESSED_REGRESS = ("passed",)
PENDING_REGRESS = ("todo", "doing", "failed")
UNRESOLVED_BUG_STATUSES = ("open", "fixing", "verifying")
PROCESSED_DEV = ("done",)
PENDING_DEV = ("pending", "doing", "rejected")
UNRESOLVED_TEST_STATUSES = ("pending", "doing", "failed")

# 069 修订：四个需求计数的弹窗明细。桶名即计数键，判据与计数共用同一组取值，
# 保证「弹窗条数 = 计数」不靠前端再算一遍；字段名与枚举按表实际字段自适应。
BUCKETS = {
    "specs_processed": ("indep", "processed", "处理的独立需求数"),
    "specs_pending": ("indep", "pending", "未处理独立需求数"),
    "changes_processed": ("dep", "processed", "处理的依赖需求数"),
    "changes_pending": ("dep", "pending", "未处理依赖需求数"),
}


def _project_exists(conn: sqlite3.Connection, project_id: str) -> bool:
    return (
        conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone()
        is not None
    )


def _table_id(conn: sqlite3.Connection, project_id: str, suffix: str) -> str | None:
    row = conn.execute(
        'SELECT id FROM tables WHERE project_id = ? AND id LIKE ? ORDER BY "order" LIMIT 1',
        (project_id, f"%{suffix}"),
    ).fetchone()
    return row["id"] if row else None


def _field_id(conn: sqlite3.Connection, table_id: str | None, name: str) -> str | None:
    if table_id is None:
        return None
    row = conn.execute(
        "SELECT id FROM fields WHERE table_id = ? AND name = ?", (table_id, name)
    ).fetchone()
    return row["id"] if row else None


def _load(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, str):
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _count(
    conn: sqlite3.Connection,
    table_id: str | None,
    field_id: str | None,
    values: tuple[str, ...],
) -> int:
    if table_id is None or field_id is None or not values:
        return 0
    marks = ",".join("?" for _ in values)
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM row_records "
        f"WHERE table_id = ? AND json_extract(data, ?) IN ({marks})",
        (table_id, f'$."{field_id}"', *values),
    ).fetchone()
    return int(row["n"]) if row else 0


def _total(conn: sqlite3.Connection, table_id: str | None) -> int:
    if table_id is None:
        return 0
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM row_records WHERE table_id = ?", (table_id,)
    ).fetchone()
    return int(row["n"]) if row else 0


def _dev_criteria(
    conn: sqlite3.Connection,
    table_id: str | None,
    old_field: str,
    old_processed: tuple[str, ...],
    old_pending: tuple[str, ...],
) -> tuple[str, str | None, tuple[str, ...], tuple[str, ...]]:
    """需求判据字段/枚举：存在 board@8 ``开发状态`` 时优先双状态，否则旧契约字段。"""
    if table_id is not None:
        dev_id = _field_id(conn, table_id, DEV_STATUS_FIELD)
        if dev_id is not None:
            return DEV_STATUS_FIELD, dev_id, PROCESSED_DEV, PENDING_DEV
        old_id = _field_id(conn, table_id, old_field)
        if old_id is not None:
            return old_field, old_id, old_processed, old_pending
    return old_field, None, old_processed, old_pending


def _bug_criteria(
    conn: sqlite3.Connection, table_id: str | None
) -> tuple[str | None, tuple[str, ...]]:
    """缺陷未解决判据：board@8 按测试状态闭环值，旧契约按旧 ``状态``。"""
    if table_id is None:
        return None, ()
    test_id = _field_id(conn, table_id, BUG_TEST_STATUS_FIELD)
    if test_id is not None:
        return test_id, UNRESOLVED_TEST_STATUSES
    # 表里已有 board@8 开发状态标记却缺测试状态字段时按缺判据字段降级，
    # 不回退读取可能残留的旧 ``状态`` 字段（冲突时只认双状态）。
    if _field_id(conn, table_id, DEV_STATUS_FIELD) is not None:
        return None, ()
    old_id = _field_id(conn, table_id, BUG_STATUS_FIELD)
    if old_id is not None:
        return old_id, UNRESOLVED_BUG_STATUSES
    return None, ()


def _version_sort_key(version_id: str) -> tuple[int, tuple[int, int, int], str]:
    """可解析的版本号排在不可解析之前；同段内按语义序，再按行 id 兜底保证稳定。"""
    key = board_rules.semver_key(version_id)
    return (1 if key else 0, key or (0, 0, 0), version_id)


def _version_states(
    conn: sqlite3.Connection, table_id: str | None, status_field: str | None
) -> list[tuple[str, Any]]:
    if table_id is None or status_field is None:
        return []
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
    ).fetchall()
    return [(row["id"], _load(row["data"]).get(status_field)) for row in rows]


def project_overview(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    """项目级八项统计；项目不存在返回 ``None``。"""
    if not _project_exists(conn, project_id):
        return None

    table_ids = {
        key: _table_id(conn, project_id, suffix) for key, suffix in TABLE_SUFFIXES.items()
    }
    states = _version_states(
        conn, table_ids["ver"], _field_id(conn, table_ids["ver"], VERSION_STATUS_FIELD)
    )
    released = sorted(
        (version_id for version_id, state in states if state == "released"),
        key=_version_sort_key,
    )
    planned = sorted(
        (version_id for version_id, state in states if state == "planned"),
        key=_version_sort_key,
    )

    _, spec_field, spec_processed, spec_pending = _dev_criteria(
        conn,
        table_ids["indep"],
        SPEC_ACCEPTANCE_FIELD,
        PROCESSED_ACCEPTANCE,
        PENDING_ACCEPTANCE,
    )
    _, change_field, change_processed, change_pending = _dev_criteria(
        conn,
        table_ids["dep"],
        CHANGE_REGRESS_FIELD,
        PROCESSED_REGRESS,
        PENDING_REGRESS,
    )
    bug_status, bug_unresolved = _bug_criteria(conn, table_ids["bug"])

    return {
        "project": project_id,
        "latest_released_version": released[-1] if released else None,
        "in_progress_version": planned[-1] if planned else None,
        "specs_processed": _count(
            conn, table_ids["indep"], spec_field, spec_processed
        ),
        "specs_pending": _count(conn, table_ids["indep"], spec_field, spec_pending),
        "changes_processed": _count(
            conn, table_ids["dep"], change_field, change_processed
        ),
        "changes_pending": _count(
            conn, table_ids["dep"], change_field, change_pending
        ),
        "cases_total": _total(conn, table_ids["case"]),
        "bugs_unresolved": _count(
            conn, table_ids["bug"], bug_status, bug_unresolved
        ),
    }


def _status_meta(conn: sqlite3.Connection, field_id: str) -> dict[str, tuple[str, str]]:
    """判据字段的取值 -> (显示名, 色调)，用于弹窗把枚举值渲染成标签。"""
    row = conn.execute("SELECT options FROM fields WHERE id = ?", (field_id,)).fetchone()
    if row is None:
        return {}
    raw = row["options"]
    if isinstance(raw, str):
        try:
            options: Any = json.loads(raw)
        except ValueError:
            return {}
    else:
        options = raw
    # 枚举 options 有两种存法：{"items": [...]} 或直接是数组，两种都要认。
    items = options.get("items") if isinstance(options, dict) else options
    if not isinstance(items, list):
        return {}
    meta: dict[str, tuple[str, str]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        if not isinstance(value, str):
            continue
        label = item.get("label") if isinstance(item.get("label"), str) else value
        tone = item.get("tone") if isinstance(item.get("tone"), str) else "neutral"
        meta[value] = (label, tone)
    return meta


def _natural_key(row_id: str) -> list[tuple[int, Any]]:
    """行 id 自然序：``DEP-9`` 排在 ``DEP-10`` 前，纯字符串序做不到。"""
    parts = re.split(r"(\d+)", row_id)
    return [(0, int(part)) if part.isdigit() else (1, part) for part in parts]


def bucket_rows(
    conn: sqlite3.Connection, project_id: str, bucket: str
) -> dict[str, Any] | None:
    """某个需求计数包含的行（069 修订：弹窗明细）。未知桶或项目不存在返回 ``None``。"""
    if bucket not in BUCKETS:
        return None
    if not _project_exists(conn, project_id):
        return None
    table_key, bucket_kind, label = BUCKETS[bucket]
    table_id = _table_id(conn, project_id, TABLE_SUFFIXES[table_key])
    if table_key == "indep":
        status_field_name, field_id, processed, pending = _dev_criteria(
            conn,
            table_id,
            SPEC_ACCEPTANCE_FIELD,
            PROCESSED_ACCEPTANCE,
            PENDING_ACCEPTANCE,
        )
    else:
        status_field_name, field_id, processed, pending = _dev_criteria(
            conn,
            table_id,
            CHANGE_REGRESS_FIELD,
            PROCESSED_REGRESS,
            PENDING_REGRESS,
        )
    statuses = processed if bucket_kind == "processed" else pending
    rows: list[dict[str, str]] = []
    if table_id is not None and field_id is not None:
        meta = _status_meta(conn, field_id)
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
        ).fetchall():
            status = _load(row["data"]).get(field_id)
            if status not in statuses:
                continue
            status_label, tone = meta.get(status, (status, "neutral"))
            rows.append(
                {"id": row["id"], "status": status, "label": status_label, "tone": tone}
            )
    rows.sort(key=lambda item: _natural_key(item["id"]))
    return {
        "project": project_id,
        "bucket": bucket,
        "label": label,
        "table_id": table_id,
        "status_field": status_field_name,
        "rows": rows,
    }
