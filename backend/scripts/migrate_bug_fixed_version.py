#!/usr/bin/env python3
"""046：给缺陷表补「解决版本号」字段（幂等）。

用法：
    python backend/scripts/migrate_bug_fixed_version.py            # 预览
    python backend/scripts/migrate_bug_fixed_version.py --apply    # 执行

幂等：已有该字段的项目跳过。新字段 order 紧随「发现版本号」，其后的字段统一后移一位。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tableflow.config import db_path  # noqa: E402
from tableflow.db import connect_write  # noqa: E402

FIELD_NAME = "解决版本号"
ANCHOR_NAME = "发现版本号"


def plan(conn: sqlite3.Connection) -> list[dict]:
    steps: list[dict] = []
    for table_id, _project_id in conn.execute(
        "SELECT id, project_id FROM tables WHERE id LIKE '%-bug' ORDER BY id"
    ).fetchall():
        if conn.execute(
            "SELECT 1 FROM fields WHERE table_id = ? AND name = ?", (table_id, FIELD_NAME)
        ).fetchone():
            continue
        anchor = conn.execute(
            'SELECT id, "order" FROM fields WHERE table_id = ? AND name = ?',
            (table_id, ANCHOR_NAME),
        ).fetchone()
        if anchor is None:
            steps.append({"table": table_id, "skip": f"没有「{ANCHOR_NAME}」字段"})
            continue
        new_order = anchor[1] + 1
        steps.append(
            {
                "table": table_id,
                "field_id": anchor[0].replace("found", "fixed"),
                "order": new_order,
                "shift": new_order,
            }
        )
    return steps


def apply(conn: sqlite3.Connection, steps: list[dict]) -> list[str]:
    added: list[str] = []
    for step in steps:
        if "skip" in step:
            continue
        table_id = step["table"]
        conn.execute(
            'UPDATE fields SET "order" = "order" + 1 WHERE table_id = ? AND "order" >= ?',
            (table_id, step["shift"]),
        )
        conn.execute(
            'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
            " VALUES (?, ?, ?, 'text', NULL, ?, 1)",
            (step["field_id"], table_id, FIELD_NAME, step["order"]),
        )
        added.append(step["field_id"])
    conn.commit()
    return added


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="缺陷表补「解决版本号」字段（046）")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    target = args.db or db_path()
    conn = connect_write(target)
    try:
        steps = plan(conn)
        if not args.apply:
            print(json.dumps({"mode": "dry-run", "steps": steps}, ensure_ascii=False, indent=1))
            return 0
        added = apply(conn, steps)
        print(json.dumps({"mode": "apply", "added": added}, ensure_ascii=False, indent=1))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
