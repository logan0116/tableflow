"""127-AR：身份项目初始化时的 board@8 业务表引导与就绪检查。"""

from __future__ import annotations

import importlib
import importlib.resources
import json
import re
import sqlite3
from typing import Any


def _load_template8() -> list[dict[str, Any]]:
    """从 wheel/源码包内资源加载 board@8 模板（不依赖仓库根 data/）。"""
    package_root = importlib.resources.files("tableflow.templates")
    for resource_name in ("template_board8.py", "template_board5.py"):
        resource = package_root.joinpath(resource_name)
        if not resource.is_file():
            raise RuntimeError(
                f"缺少包内业务表模板资源：tableflow.templates/{resource_name}"
            )
    module = importlib.import_module("tableflow.templates.template_board8")
    return module.build_tables("p", "p")


def _safe_prefix(project_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "-", project_id).strip("-") or "proj"
    return cleaned[:32]


def _remap(value: Any, table_map: dict[str, str], field_map: dict[str, str]) -> Any:
    if isinstance(value, str):
        if value in table_map:
            return table_map[value]
        if value in field_map:
            return field_map[value]
        return value
    if isinstance(value, list):
        return [_remap(item, table_map, field_map) for item in value]
    if isinstance(value, dict):
        return {key: _remap(item, table_map, field_map) for key, item in value.items()}
    return value


def _unique_field_id(conn: sqlite3.Connection, preferred: str, table_id: str, semantic: str) -> str:
    candidates = [
        preferred,
        f"{table_id}-{semantic}",
        f"{table_id}-f-{semantic}",
    ]
    for candidate in candidates:
        if conn.execute("SELECT 1 FROM fields WHERE id = ?", (candidate,)).fetchone() is None:
            return candidate
    index = 2
    while True:
        candidate = f"{table_id}-f-{semantic}-{index}"
        if conn.execute("SELECT 1 FROM fields WHERE id = ?", (candidate,)).fetchone() is None:
            return candidate
        index += 1


def _unique_table_id(conn: sqlite3.Connection, preferred: str, project_id: str, key: str) -> str:
    if conn.execute("SELECT 1 FROM tables WHERE id = ?", (preferred,)).fetchone() is None:
        return preferred
    index = 2
    while True:
        candidate = f"{preferred}-{index}"
        if conn.execute("SELECT 1 FROM tables WHERE id = ?", (candidate,)).fetchone() is None:
            return candidate
        index += 1


def ensure_business_tables(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """为身份项目补齐/修复 board@8 六张业务表与字段；保留已有表、字段与行数据。"""
    template = _load_template8()
    prefix = _safe_prefix(project_id)
    existing_tables = {
        row["name"]: row
        for row in conn.execute(
            'SELECT id, name, "order", kind FROM tables WHERE project_id = ?', (project_id,)
        ).fetchall()
    }
    table_map: dict[str, str] = {}
    new_tables: list[tuple[dict[str, Any], str]] = []
    for table in template:
        key = str(table["id"]).split("-", 1)[1]
        existing = existing_tables.get(table["name"])
        if existing is not None:
            table_map[table["id"]] = existing["id"]
        else:
            table_id = _unique_table_id(conn, f"{prefix}-{key}", project_id, key)
            table_map[table["id"]] = table_id
            new_tables.append((table, table_id))
    existing_fields: dict[str, dict[str, str]] = {}
    for table in template:
        actual_tid = table_map[table["id"]]
        existing_fields[actual_tid] = {
            row["name"]: row["id"]
            for row in conn.execute(
                "SELECT id, name FROM fields WHERE table_id = ?", (actual_tid,)
            ).fetchall()
        }
    field_map: dict[str, str] = {}
    new_fields: list[tuple[str, str, str, str, Any, int]] = []
    for table in template:
        actual_tid = table_map[table["id"]]
        by_name = existing_fields.get(actual_tid, {})
        for order, item in enumerate(table["fields"], start=1):
            fid, name, ftype, options = item
            if name in by_name:
                field_map[fid] = by_name[name]
                continue
            semantic = str(fid).split("-", 1)[1]
            preferred = f"{prefix}-{semantic}"
            actual_fid = _unique_field_id(conn, preferred, actual_tid, semantic)
            field_map[fid] = actual_fid
            new_fields.append((actual_tid, actual_fid, name, ftype, options, order))
    created_tables: list[str] = []
    added_fields: dict[str, list[str]] = {}
    for table, table_id in new_tables:
        conn.execute(
            'INSERT INTO tables (id, project_id, name, "order", kind) VALUES (?, ?, ?, ?, ?)',
            (
                table_id,
                project_id,
                table["name"],
                int(table.get("order", 0)),
                table.get("kind", "board"),
            ),
        )
        created_tables.append(table["name"])
    computed_tables: set[str] = set()
    for table_id, field_id, name, ftype, options, order in new_fields:
        remapped = _remap(options, table_map, field_map) if options is not None else None
        conn.execute(
            'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
            " VALUES (?, ?, ?, ?, ?, ?, 1)",
            (
                field_id,
                table_id,
                name,
                ftype,
                json.dumps(remapped, ensure_ascii=False) if remapped is not None else None,
                order,
            ),
        )
        table_name = next(
            (t["name"] for t, tid in [(tb, table_map[tb["id"]]) for tb in template] if tid == table_id),
            table_id,
        )
        added_fields.setdefault(table_name, []).append(name)
        if ftype == "computed":
            computed_tables.add(table_id)
        if isinstance(remapped, dict) and "default" in remapped:
            default_value = remapped["default"]
            rows = conn.execute(
                "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
            ).fetchall()
            for row in rows:
                try:
                    data = json.loads(row["data"]) or {}
                except ValueError:
                    data = {}
                if not isinstance(data, dict) or field_id in data:
                    continue
                data[field_id] = default_value
                conn.execute(
                    "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                    (json.dumps(data, ensure_ascii=False), table_id, row["id"]),
                )
    if computed_tables:
        from . import calculation

        for table_id in sorted(computed_tables):
            calculation.recompute_for_write(
                conn, table_id, actor="admin", origin="human-request"
            )
    from . import version_alive

    version_alive.backfill_project(conn, project_id)
    return {
        "created_tables": created_tables,
        "added_fields": added_fields,
    }


def business_readiness(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    template = _load_template8()
    existing = {
        row["name"]: row["id"]
        for row in conn.execute(
            "SELECT id, name FROM tables WHERE project_id = ?", (project_id,)
        ).fetchall()
    }
    missing_tables: list[str] = []
    missing_fields: dict[str, list[str]] = {}
    for table in template:
        table_id = existing.get(table["name"])
        if table_id is None:
            missing_tables.append(table["name"])
            continue
        names = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM fields WHERE table_id = ?", (table_id,)
            ).fetchall()
        }
        expected = [item[1] for item in table["fields"]]
        absent = [name for name in expected if name not in names]
        if absent:
            missing_fields[table["name"]] = absent
    problems: list[str] = []
    if missing_tables:
        problems.append("缺少业务表：" + "、".join(missing_tables))
    if missing_fields:
        problems.append(
            "业务表缺少字段："
            + "；".join(f"{name}({ '、'.join(fields) })" for name, fields in missing_fields.items())
        )
    return {
        "tables_ready": not missing_tables and not missing_fields,
        "missing_tables": missing_tables,
        "missing_fields": missing_fields,
        "problems": problems,
    }
