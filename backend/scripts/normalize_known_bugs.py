#!/usr/bin/env python3
"""068：待清缺陷集合改名并剔除本版发现成员（2026-12-04）。

两件事：
1. 把各项目版本表的「Bug管理」字段显示名改为「关联的已知bug」，字段标识不动。
2. 逐版本检查待清集合，剔除「发现版本等于本版」的成员——这类缺陷已经由
   「本版发现」聚合，留在待清集合里会让已修复比与是否清空重复计数。

默认只订正仍在 planned 的版本；已发布或已终止的历史版本只报告、不改写，
避免事后改写历史结论。需要回溯历史时显式加 --include-released。

可重复执行：改过的字段跳过，剔除过的成员不再出现。

用法：
    python3 backend/scripts/normalize_known_bugs.py --dry-run
    python3 backend/scripts/normalize_known_bugs.py --apply --db /data/tableflow.db
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

OLD_NAME = "Bug管理"
NEW_NAME = "关联的已知bug"
FOUND_FIELD_NAME = "发现版本号"


def _loads(value: object) -> dict:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value:
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _as_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    if isinstance(value, str) and value:
        return [value]
    return []


def rename_fields(conn: sqlite3.Connection, *, apply: bool, report: dict) -> None:
    rows = conn.execute(
        "SELECT id, table_id, name FROM fields WHERE name = ?", (OLD_NAME,)
    ).fetchall()
    report["rename_candidates"] = [
        {"field": row["id"], "table": row["table_id"]} for row in rows
    ]
    if not apply:
        return
    for row in rows:
        conn.execute("UPDATE fields SET name = ? WHERE id = ?", (NEW_NAME, row["id"]))
        conn.execute(
            "INSERT INTO write_audit(agent_id, origin, action, target, payload, result, error, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "agent-tf-normalize-068",
                "human-request",
                "field.update",
                f"{row['table_id']}/{row['id']}",
                json.dumps({"name": NEW_NAME}, ensure_ascii=False),
                "success",
                None,
                datetime.now().astimezone().isoformat(timespec="seconds"),
            ),
        )
    report["renamed_fields"] = len(rows)


def drop_found_members(
    conn: sqlite3.Connection, *, apply: bool, report: dict, include_released: bool
) -> None:
    ver_tables = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM tables WHERE id LIKE '%-ver' ORDER BY id"
        ).fetchall()
    ]
    fixed: list[dict] = []
    archived: list[dict] = []
    for table_id in ver_tables:
        fields = conn.execute(
            "SELECT id, name, type, options FROM fields WHERE table_id = ?", (table_id,)
        ).fetchall()
        bug_field = next(
            (
                field
                for field in fields
                if field["type"] == "relation"
                and (field["name"] in (NEW_NAME, OLD_NAME))
            ),
            None,
        )
        if bug_field is None:
            continue
        options = _loads(bug_field["options"])
        bug_table = options.get("table_id")
        if not isinstance(bug_table, str):
            continue
        found_field = conn.execute(
            'SELECT id FROM fields WHERE table_id = ? AND name = ? ORDER BY "order" LIMIT 1',
            (bug_table, FOUND_FIELD_NAME),
        ).fetchone()
        if found_field is None:
            continue
        status_field = conn.execute(
            'SELECT id FROM fields WHERE table_id = ? AND name = ? ORDER BY "order" LIMIT 1',
            (table_id, "发布状态"),
        ).fetchone()
        bugs = {
            row["id"]: _loads(row["data"])
            for row in conn.execute(
                "SELECT id, data FROM row_records WHERE table_id = ?", (bug_table,)
            ).fetchall()
        }
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
        ).fetchall():
            data = _loads(row["data"])
            members = _as_list(data.get(bug_field["id"]))
            if not members:
                continue
            kept = [
                bug_id
                for bug_id in members
                if row["id"] not in _as_list(bugs.get(bug_id, {}).get(found_field["id"]))
            ]
            if len(kept) == len(members):
                continue
            removed = [bug_id for bug_id in members if bug_id not in kept]
            status = data.get(status_field["id"]) if status_field else None
            if status not in (None, "planned") and not include_released:
                archived.append(
                    {"version": row["id"], "status": status, "would_remove": removed}
                )
                continue
            fixed.append(
                {
                    "version": row["id"],
                    "removed": removed,
                    "kept": kept,
                }
            )
            if not apply:
                continue
            data[bug_field["id"]] = kept
            conn.execute(
                "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                (json.dumps(data, ensure_ascii=False), table_id, row["id"]),
            )
            conn.execute(
                "INSERT INTO write_audit(agent_id, origin, action, target, payload, result, error, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "agent-tf-normalize-068",
                    "human-request",
                    "row.update",
                    f"{table_id}/{row['id']}",
                    json.dumps(
                        {"values": {bug_field["id"]: kept}}, ensure_ascii=False
                    ),
                    "success",
                    None,
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                ),
            )
    report["dropped_members"] = fixed
    report["archived_untouched"] = archived


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="/data/tableflow.db")
    parser.add_argument("--apply", action="store_true", help="真正写入；缺省只读")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-backup", action="store_true", help="跳过备份（不建议）")
    parser.add_argument(
        "--include-released",
        action="store_true",
        help="连已发布/已终止版本一起订正（会改写历史展示值）",
    )
    args = parser.parse_args()
    apply = args.apply and not args.dry_run
    path = Path(args.db)
    if not path.exists():
        print(json.dumps({"result": "failed", "error": f"库不存在：{path}"}, ensure_ascii=False))
        return 1
    if apply and not args.no_backup:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = path.with_name(f"{path.name}.bak-068-{stamp}")
        shutil.copy2(path, backup)
        print(json.dumps({"backup": str(backup)}, ensure_ascii=False))

    report: dict = {"result": "success", "mode": "apply" if apply else "dry-run"}
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            rename_fields(conn, apply=apply, report=report)
            drop_found_members(
                conn, apply=apply, report=report,
                include_released=args.include_released,
            )
    finally:
        conn.close()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
