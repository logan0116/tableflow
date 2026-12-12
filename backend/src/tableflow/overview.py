"""项目级统计（069）：系统工程角色统计条的数据来源。

只读、不缓存：每次请求现算，口径与看板已有的判据字段一致，不新增状态字段。

- 版本：发布状态 ``released`` 取语义序最大者，``planned`` 全量列出（语义序升序）；
- 独立需求：验收状态 ``accepted`` 为已处理，``pending``/``rejected`` 为未处理，``dropped`` 不计数；
- 依赖需求：回归状态 ``passed`` 为已处理，``todo``/``doing``/``failed`` 为未处理；
- 缺陷：状态不为 ``closed`` 即未解决；
- 用例：用例表行数，不按版本或执行状态过滤。

项目缺表、缺字段或未迁到 board@5 时按空集计（0 或 ``null``），不报错；只有项目本身
不存在才返回 ``None``，由路由转 404。
"""

from __future__ import annotations

import json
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
SPEC_ACCEPTANCE_FIELD = "验收状态"
CHANGE_REGRESS_FIELD = "回归状态"
BUG_STATUS_FIELD = "状态"

PROCESSED_ACCEPTANCE = ("accepted",)
PENDING_ACCEPTANCE = ("pending", "rejected")
PROCESSED_REGRESS = ("passed",)
PENDING_REGRESS = ("todo", "doing", "failed")
UNRESOLVED_BUG_STATUSES = ("open", "fixing", "verifying")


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

    spec_acceptance = _field_id(conn, table_ids["indep"], SPEC_ACCEPTANCE_FIELD)
    change_regress = _field_id(conn, table_ids["dep"], CHANGE_REGRESS_FIELD)
    bug_status = _field_id(conn, table_ids["bug"], BUG_STATUS_FIELD)

    return {
        "project": project_id,
        "latest_released_version": released[-1] if released else None,
        "in_progress_versions": planned,
        "specs_processed": _count(conn, table_ids["indep"], spec_acceptance, PROCESSED_ACCEPTANCE),
        "specs_pending": _count(conn, table_ids["indep"], spec_acceptance, PENDING_ACCEPTANCE),
        "changes_processed": _count(
            conn, table_ids["dep"], change_regress, PROCESSED_REGRESS
        ),
        "changes_pending": _count(conn, table_ids["dep"], change_regress, PENDING_REGRESS),
        "cases_total": _total(conn, table_ids["case"]),
        "bugs_unresolved": _count(conn, table_ids["bug"], bug_status, UNRESOLVED_BUG_STATUSES),
    }
