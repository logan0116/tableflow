#!/usr/bin/env python3
"""回填版本表的「本版发现」集合。

字段建好之后，历史缺陷的发现版本是直接改关联写入的，没有经过版本行的同步逻辑，
所以「本版发现」一直为空，界面上「新增bug」显示 0。

本脚本按缺陷的发现版本重新聚合：每个版本行的本版发现 = 发现版本指向该版本的缺陷集合。

用法：
    python3 backend/scripts/backfill_found_bugs.py --dry-run
    python3 backend/scripts/backfill_found_bugs.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("TF_BASE", "http://127.0.0.1:8090")
KEY = os.environ.get("TF_API_KEY", "")


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"X-API-Key": KEY, "X-Agent-Id": "agent-backfill-found",
                 "Content-Type": "application/json"},
    )
    try:
        return json.load(urllib.request.urlopen(request, timeout=30))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"result": "failed", "error": raw[:300]}
    except Exception as exc:  # noqa: BLE001
        return {"result": "failed", "error": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--project", action="append", default=[])
    args = parser.parse_args()
    apply = args.apply and not args.dry_run

    projects = [p["id"] for p in call("GET", "/api/projects")["projects"]]
    if args.project:
        projects = [p for p in projects if p in set(args.project)]

    total_rows = total_written = 0
    for pid in projects:
        tables = {
            t["id"].rsplit("-", 1)[-1]: t["id"]
            for t in call("GET", f"/api/projects/{pid}/tables").get("tables", [])
        }
        ver, bug = tables.get("ver"), tables.get("bug")
        if not ver or not bug:
            continue
        vpre = ver.rsplit("-ver", 1)[0]
        bpre = bug.rsplit("-bug", 1)[0]
        found_field = f"{vpre}-v-found"

        ver_fields = {f["id"] for f in call("GET", f"/api/tables/{ver}/table")["fields"]}
        if found_field not in ver_fields:
            print(f"[{pid}] 缺本版发现字段，跳过")
            continue

        bugs = call("GET", f"/api/tables/{bug}/table")["rows"]
        by_version: dict[str, list[str]] = {}
        for row in bugs:
            refs = row["values"].get(f"{bpre}-b-found-rel") or []
            if not isinstance(refs, list):
                continue
            for version_id in refs:
                by_version.setdefault(str(version_id), []).append(row["id"])

        rows = call("GET", f"/api/tables/{ver}/table")["rows"]
        written = 0
        for row in rows:
            expected = sorted(by_version.get(row["id"], []))
            current = row["values"].get(found_field) or []
            current = sorted(str(item) for item in current) if isinstance(current, list) else []
            total_rows += 1
            if expected == current:
                continue
            if apply:
                result = call("PATCH", f"/api/agent/tables/{ver}/rows/{row['id']}",
                              {"values": {found_field: expected}})
                if result.get("result") != "success":
                    print(f"[{pid}] {row['id']} 写入失败：{result.get('error')}")
                    continue
            written += 1
            if expected:
                print(f"[{pid}] {row['id']} 本版发现 <- {'、'.join(expected)}")
        total_written += written
        print(f"[{pid}] 版本行 {len(rows)}，更新 {written}")

    mode = "apply" if apply else "dry-run"
    print(f"\n== {mode} == 检查 {total_rows} 行，更新 {total_written} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
