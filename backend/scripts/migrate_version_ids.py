#!/usr/bin/env python3
"""E6：把不合规范的版本行 id 统一成 vX.Y.Z 形态（2026-12-02）。

背景：4 个项目共 20 个版本不带 v 前缀、用下划线后缀或四段号，技能按
`<版本号>--<用例号>` 拼执行记录 id，这些版本用不了技能。

改动范围：
1. 版本行 id 与「版本号」字段值
2. 执行记录行 id 的前缀
3. 版本行「测试用例」里指向执行记录的 id
4. 缺陷的「发现版本号」「解决版本号」关联值

用法：
    python3 backend/scripts/migrate_version_ids.py --dry-run
    python3 backend/scripts/migrate_version_ids.py --apply --db /data/tableflow.db
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

MAPPING: dict[str, dict[str, str]] = {
    "fd_system": {
        "7.0.0": "v7.0.0",
        "7.0.1": "v7.0.1",
        "7.0.2": "v7.0.2",
        "7.1.0": "v7.1.0",
    },
    "cnc_nexus": {
        "3.0.0_011": "v3.0.0-011",
        "3.0.0_012": "v3.0.0-012",
        "4.0.0_001": "v4.0.0-001",
        "4.0.1": "v4.0.1",
    },
    "im_kg_desktop": {
        "0.1.0": "v0.1.0",
        "0.1.1": "v0.1.1",
        "0.1.2": "v0.1.2",
        "0.1.3": "v0.1.3",
        "0.1.3.1": "v0.1.3.1",
        "0.1.3.2": "v0.1.3.2",
        "0.1.3.3": "v0.1.3.3",
        "0.1.4.1": "v0.1.4.1",
        "0.1.4.2": "v0.1.4.2",
    },
    "jishu_cloud": {
        # 这三个已经带 v 前缀，只是后缀与四段号不被旧正则接受，这里不改 id。
        "v1.1.128-2": "v1.1.128-2",
        "v1.1.131-1": "v1.1.131-1",
        "v1.1.132-13006": "v1.1.132-13006",
    },
}


def table_id(conn: sqlite3.Connection, project: str, kind: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? AND id LIKE ?", (project, f"%-{kind}")
    ).fetchone()
    return row["id"] if row else None


def field_id(conn: sqlite3.Connection, table: str, name: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM fields WHERE table_id = ? AND name = ?", (table, name)
    ).fetchone()
    return row["id"] if row else None


def plan(conn: sqlite3.Connection) -> list[tuple[str, str, str, str, int, int]]:
    """返回 (项目, 表, 旧 id, 新 id, 执行记录数, 缺陷引用数)。"""
    out = []
    for project, mapping in MAPPING.items():
        ver = table_id(conn, project, "ver")
        if ver is None:
            continue
        run = table_id(conn, project, "run")
        bug = table_id(conn, project, "bug")
        for old, new in mapping.items():
            if new == old:
                continue
            if conn.execute(
                "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (ver, old)
            ).fetchone() is None:
                continue
            runs = 0
            if run:
                runs = sum(
                    1
                    for row in conn.execute(
                        "SELECT id FROM row_records WHERE table_id = ?", (run,)
                    )
                    if row["id"].startswith(old + "--")
                )
            refs = 0
            if bug:
                for name in ("发现版本号", "解决版本号"):
                    fid = field_id(conn, bug, name)
                    if fid is None:
                        continue
                    for row in conn.execute(
                        "SELECT data FROM row_records WHERE table_id = ?", (bug,)
                    ):
                        data = json.loads(row["data"]) if row["data"] else {}
                        if old in (data.get(fid) or []):
                            refs += 1
            out.append((project, ver, old, new, runs, refs))
    return out


def apply_(conn: sqlite3.Connection) -> tuple[int, int, int]:
    versions = runs = refs = 0
    for project, mapping in MAPPING.items():
        ver = table_id(conn, project, "ver")
        if ver is None:
            continue
        run = table_id(conn, project, "run")
        bug = table_id(conn, project, "bug")
        ver_no = field_id(conn, ver, "版本号")
        ver_cases = field_id(conn, ver, "测试用例")

        for old, new in mapping.items():
            if new == old:
                continue
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (ver, old)
            ).fetchone()
            if row is None:
                continue
            data = json.loads(row["data"]) if row["data"] else {}
            if ver_no:
                data[ver_no] = new
            if ver_cases and isinstance(data.get(ver_cases), list):
                data[ver_cases] = [
                    new + item[len(old):] if isinstance(item, str) and item.startswith(old + "--") else item
                    for item in data[ver_cases]
                ]
            conn.execute(
                "UPDATE row_records SET id = ?, data = ? WHERE table_id = ? AND id = ?",
                (new, json.dumps(data, ensure_ascii=False), ver, old),
            )
            versions += 1

            if run:
                for item in conn.execute(
                    "SELECT id FROM row_records WHERE table_id = ?", (run,)
                ).fetchall():
                    if not item["id"].startswith(old + "--"):
                        continue
                    conn.execute(
                        "UPDATE row_records SET id = ? WHERE table_id = ? AND id = ?",
                        (new + item["id"][len(old):], run, item["id"]),
                    )
                    runs += 1

            if bug:
                for name in ("发现版本号", "解决版本号"):
                    fid = field_id(conn, bug, name)
                    if fid is None:
                        continue
                    for item in conn.execute(
                        "SELECT id, data FROM row_records WHERE table_id = ?", (bug,)
                    ).fetchall():
                        bdata = json.loads(item["data"]) if item["data"] else {}
                        values = bdata.get(fid) or []
                        if old not in values:
                            continue
                        bdata[fid] = [new if value == old else value for value in values]
                        conn.execute(
                            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                            (json.dumps(bdata, ensure_ascii=False), bug, item["id"]),
                        )
                        refs += 1
    return versions, runs, refs


def main() -> int:
    parser = argparse.ArgumentParser(description="统一版本行 id 形态")
    parser.add_argument("--db", default="/data/tableflow.db")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    db = Path(args.db)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = plan(conn)
        if not rows:
            print("没有需要迁移的版本")
            return 0
        print(f"{'项目':<16}{'旧 id':<16}{'新 id':<18}{'执行记录':>6}{'缺陷引用':>8}")
        for project, _ver, old, new, runs, refs in rows:
            print(f"{project:<16}{old:<16}{new:<18}{runs:>6}{refs:>8}")
        total_runs = sum(r[4] for r in rows)
        total_refs = sum(r[5] for r in rows)
        print(f"\n共 {len(rows)} 个版本，执行记录 {total_runs} 条，缺陷引用 {total_refs} 处")
        if not args.apply:
            print("dry-run：未写")
            return 0

        backup = db.with_name(f"{db.name}.bak-e6-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(db, backup)
        print(f"已备份到 {backup}")

        versions, runs, refs = apply_(conn)
        conn.commit()
        print(f"已迁移：版本 {versions} 个，执行记录 {runs} 条，缺陷引用 {refs} 处")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
