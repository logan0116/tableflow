#!/usr/bin/env python3
"""领队只读看板状态：输出项目、版本六灯、待闭环对象，不写任何数据、不读取Key。

用法：
    TF_BASE=http://127.0.0.1:8090 TF_PROJECT=<项目ID> python3 scripts/lead_status.py
    python3 scripts/lead_status.py --base http://127.0.0.1:8090 --project <项目ID>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

NODES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")
OBJECT_TABLES = (
    ("独立规格需求", "indep"),
    ("依赖变更需求", "dep"),
    ("缺陷", "bug"),
)


def get(base: str, path: str) -> dict:
    with urllib.request.urlopen(base.rstrip("/") + path, timeout=20) as resp:
        return json.load(resp)


def by_name(table: dict, row: dict) -> dict:
    names = {field["id"]: field["name"] for field in table.get("fields", [])}
    return {names[k]: v for k, v in row.get("values", {}).items() if k in names}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=os.environ.get("TF_BASE"))
    parser.add_argument("--project", default=os.environ.get("TF_PROJECT"))
    args = parser.parse_args(argv)
    if not args.base or not args.project:
        print("缺少 --base/TF_BASE 或 --project/TF_PROJECT", file=sys.stderr)
        return 2
    base, project = args.base, args.project
    overview = get(base, f"/api/projects/{project}/overview")
    tables = {item["name"]: item["id"] for item in get(base, f"/api/projects/{project}/tables")["tables"]}
    version_table = get(base, f"/api/tables/{tables['版本管理']}/table")
    versions = []
    for row in version_table.get("rows", []):
        values = by_name(version_table, row)
        versions.append({
            "version": row["id"],
            "nodes": {name: values.get(name) for name in NODES},
            "release_status": values.get("发布状态"),
            "release_condition": values.get("发布条件"),
            "found_count": values.get("本版发现数"),
            "test_version": values.get("测试版本号"),
            "case_list": values.get("用例清单") or [],
        })
    pending = {}
    for table_name, key in OBJECT_TABLES:
        table = get(base, f"/api/tables/{tables[table_name]}/table")
        pending[key] = []
        for row in table.get("rows", []):
            values = by_name(table, row)
            status = values.get("测试状态")
            if status not in ("passed", "na"):
                pending[key].append({"id": row["id"], "开发状态": values.get("开发状态"), "测试状态": status})
    print(json.dumps({
        "project": project,
        "health": get(base, "/api/health"),
        "overview": overview,
        "versions": versions,
        "pending_objects": pending,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
