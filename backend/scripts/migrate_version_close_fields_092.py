#!/usr/bin/env python3
"""092：版本表补齐「关闭理由」「关闭时间」字段（幂等，直接 SQLite）。

只给版本管理表增加两个字段，不改存量行值：
- 关闭理由：text
- 关闭时间：datetime

用法：
    python3 backend/scripts/migrate_version_close_fields_092.py --db /data/tableflow.db --project tableflow2 --dry-run
    python3 backend/scripts/migrate_version_close_fields_092.py --db /data/tableflow.db --project tableflow2 --apply --backup-dir /data/backups
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=8))


def _fields(conn: sqlite3.Connection, table_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        'SELECT * FROM fields WHERE table_id = ? ORDER BY "order", id', (table_id,)
    ).fetchall()


def _backup(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"version-close-fields-092-{stamp}.db"
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def migrate(conn: sqlite3.Connection, project_id: str, *, dry_run: bool) -> dict:
    tables = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? AND name = '版本管理'", (project_id,)
    ).fetchall()
    if not tables:
        return {"project": project_id, "table": None, "added": [], "skipped": ["无版本管理表"]}
    table_id = tables[0]["id"]
    existing = {f["name"] for f in _fields(conn, table_id)}
    order = max([f["order"] or 0 for f in _fields(conn, table_id)] or [0])
    wanted = [
        ("close-reason", "关闭理由", "text", None),
        ("closed-at", "关闭时间", "datetime", None),
    ]
    prefix = table_id.rsplit("-", 1)[0]
    added = []
    for suffix, name, ftype, options in wanted:
        if name in existing:
            continue
        fid = f"{prefix}-v-{suffix}"
        order += 1
        added.append({"id": fid, "name": name, "type": ftype, "order": order})
        if not dry_run:
            conn.execute(
                "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
                " VALUES (?, ?, ?, ?, ?, ?, 1)",
                (fid, table_id, name, ftype, json.dumps(options, ensure_ascii=False), order),
            )
    return {"project": project_id, "table": table_id, "added": added, "skipped": []}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="092 版本关闭字段迁移")
    parser.add_argument("--db", default="/data/tableflow.db")
    parser.add_argument("--project", action="append", default=[])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup-dir", default=None)
    args = parser.parse_args(argv)
    db_path = Path(args.db)
    if not db_path.is_file():
        print(json.dumps({"result": "failed", "error": f"数据库不存在：{db_path}"}, ensure_ascii=False))
        return 1
    dry_run = args.dry_run or not args.apply
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        projects = args.project or [
            row["project_id"]
            for row in conn.execute("SELECT id AS project_id FROM projects ORDER BY id").fetchall()
        ]
        output = {"result": "success", "mode": "dry-run" if dry_run else "apply", "projects": []}
        if not dry_run:
            backup_dir = Path(args.backup_dir) if args.backup_dir else db_path.parent / "backups"
            output["backup"] = str(_backup(db_path, backup_dir))
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
        try:
            for project_id in projects:
                output["projects"].append(migrate(conn, project_id, dry_run=dry_run))
            if not dry_run:
                conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
