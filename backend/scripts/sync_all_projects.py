#!/usr/bin/env python3
"""把 board@5 的新增字段同步到全部项目（057/052/053/060 的字段级变更）。

背景：这些字段最初只迁了 tableflow 一个项目，其余项目的表结构与契约脱节。

对每个项目做六件事（幂等，可重复执行）：
1. 缺陷表：删除 MS 用例号；
2. 缺陷表：「验证用例」改名「关联用例」，缺失则新建；
3. 缺陷表：新增「单测结果」；
4. 缺陷表：发现版本、解决版本由文本改为关联版本表并迁移数据，随后删除旧文本字段；
5. 版本表：新增「本版发现」与「本版发现数」；
6. 版本表：发布条件追加「本版发现数为 0」，并把本版发现两列排在 Bug管理 之后。

用法：
    python3 backend/scripts/sync_all_projects.py --dry-run
    python3 backend/scripts/sync_all_projects.py --apply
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

STATUS_ITEMS = [
    {"value": "open", "label": "待修", "tone": "danger"},
    {"value": "fixing", "label": "修复中", "tone": "warning"},
    {"value": "verifying", "label": "已修待验", "tone": "info"},
    {"value": "closed", "label": "已关闭", "tone": "success"},
]


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"X-API-Key": KEY, "X-Agent-Id": "agent-sync-all",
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


def project_tables(project_id: str) -> dict[str, str]:
    out: dict[str, str] = {}
    payload = call("GET", f"/api/projects/{project_id}/tables")
    for table in payload.get("tables", []):
        out[str(table["id"]).rsplit("-", 1)[-1]] = table["id"]
    return out


def fields_of(table_id: str) -> dict[str, dict]:
    return {f["id"]: f for f in call("GET", f"/api/tables/{table_id}/table")["fields"]}


def by_name(fields: dict[str, dict], name: str) -> dict | None:
    for field in fields.values():
        if field["name"] == name:
            return field
    return None


def prefix_of(table_id: str, suffix: str) -> str:
    return table_id[: -(len(suffix) + 1)]


def sync_project(project_id: str, apply: bool, report: list[str]) -> None:
    tables = project_tables(project_id)
    bug, ver, case = tables.get("bug"), tables.get("ver"), tables.get("case")
    if not bug or not ver:
        report.append(f"[{project_id}] 跳过：缺缺陷表或版本表")
        return

    b_pre = prefix_of(bug, "bug")
    v_pre = prefix_of(ver, "ver")
    versions = [r["id"] for r in call("GET", f"/api/tables/{ver}/table")["rows"]]
    bugs = call("GET", f"/api/tables/{bug}/table")["rows"]

    # 1) 删除 MS 用例号
    ms = by_name(fields_of(bug), "MS用例号")
    if ms:
        if apply:
            call("DELETE", f"/api/agent/fields/{ms['id']}")
        report.append(f"[{project_id}] 删除 MS用例号")

    # 2) 验证用例 -> 关联用例（缺失则新建）
    fields = fields_of(bug)
    link = by_name(fields, "关联用例")
    if link:
        pass
    else:
        legacy = by_name(fields, "验证用例")
        if legacy:
            if apply:
                call("PATCH", f"/api/agent/fields/{legacy['id']}", {"name": "关联用例"})
            report.append(f"[{project_id}] 验证用例改名关联用例")
        elif case:
            if apply:
                call("POST", f"/api/agent/tables/{bug}/fields", {
                    "id": f"{b_pre}-b-cases", "name": "关联用例", "type": "relation",
                    "order": 12, "visible": 1,
                    "options": {"table_id": case, "display_field": f"{prefix_of(case, 'case')}-c-name"},
                })
            report.append(f"[{project_id}] 新建 关联用例")

    # 3) 单测结果
    if not by_name(fields_of(bug), "单测结果"):
        if apply:
            call("POST", f"/api/agent/tables/{bug}/fields", {
                "id": f"{b_pre}-b-unit", "name": "单测结果", "type": "enum",
                "order": 13, "visible": 1,
                "options": {"items": [
                    {"value": "pass", "label": "通过", "tone": "success"},
                    {"value": "fail", "label": "未通过", "tone": "danger"},
                    {"value": "na", "label": "不可测", "tone": "neutral"},
                ]},
            })
        report.append(f"[{project_id}] 新建 单测结果")

    # 4) 发现/解决版本改关联
    for label, old_suffix, new_suffix, order in (
        ("发现版本号", "found-ver", "found-rel", 6),
        ("解决版本号", "fixed-ver", "fixed-rel", 7),
    ):
        current = by_name(fields_of(bug), label)
        if current and current["type"] == "relation":
            continue
        if current and current["type"] == "text":
            if apply:
                call("PATCH", f"/api/agent/fields/{current['id']}", {"name": f"{label}(旧)"})
            report.append(f"[{project_id}] {label} 文本字段腾位")
        new_id = f"{b_pre}-b-{new_suffix}"
        if not any(f["id"] == new_id for f in fields_of(bug).values()):
            if apply:
                call("POST", f"/api/agent/tables/{bug}/fields", {
                    "id": new_id, "name": label, "type": "relation",
                    "order": order, "visible": 1,
                    "options": {"table_id": ver, "display_field": f"{v_pre}-v-ver",
                                "constraints": {"relation_must_exist": True}},
                })
            report.append(f"[{project_id}] 新建 {label} 关联")
        if apply:
            migrated = 0
            for row in call("GET", f"/api/tables/{bug}/table")["rows"]:
                raw = row["values"].get(f"{b_pre}-b-{old_suffix}")
                if not raw or isinstance(raw, list):
                    continue
                if str(raw).strip() in versions:
                    call("PATCH", f"/api/agent/tables/{bug}/rows/{row['id']}",
                         {"values": {new_id: [str(raw).strip()]}})
                    migrated += 1
            report.append(f"[{project_id}] {label} 迁移 {migrated} 项")
            old_field = by_name(fields_of(bug), f"{label}(旧)")
            if old_field:
                call("DELETE", f"/api/agent/fields/{old_field['id']}")
                report.append(f"[{project_id}] 删除 {label}(旧)")

    # 5) 版本表：本版发现与本版发现数
    ver_fields = fields_of(ver)
    if not by_name(ver_fields, "本版发现"):
        if apply:
            call("POST", f"/api/agent/tables/{ver}/fields", {
                "id": f"{v_pre}-v-found", "name": "本版发现", "type": "relation",
                "order": 23, "visible": 1,
                "options": {"table_id": bug, "display_field": f"{b_pre}-b-title",
                            "status_field": f"{b_pre}-b-status"},
            })
        report.append(f"[{project_id}] 新建 本版发现")
    if not by_name(fields_of(ver), "本版发现数"):
        if apply:
            call("POST", f"/api/agent/tables/{ver}/fields", {
                "id": f"{v_pre}-v-found-count", "name": "本版发现数", "type": "computed",
                "order": 24, "visible": 1,
                "options": {"kind": "count", "source": f"{v_pre}-v-found"},
            })
        report.append(f"[{project_id}] 新建 本版发现数")

    # 6) 发布条件追加本版发现数为 0
    gate = by_name(fields_of(ver), "发布条件")
    if gate:
        options = dict(gate.get("options") or {})
        conditions = list(options.get("conditions") or [])
        if not any(c.get("field_id") == f"{v_pre}-v-found-count" for c in conditions):
            conditions.append({"field_id": f"{v_pre}-v-found-count", "equals": 0})
            options["conditions"] = conditions
            if apply:
                call("PATCH", f"/api/agent/fields/{gate['id']}", {"options": options})
            report.append(f"[{project_id}] 发布条件追加本版发现数为 0")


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
    print(f"环境 {BASE}；项目 {len(projects)} 个：{'、'.join(projects)}\n")

    report: list[str] = []
    for project in projects:
        sync_project(project, apply, report)

    mode = "apply" if apply else "dry-run"
    print(f"== {mode} ==")
    for line in report:
        print(" -", line)
    print(f"\n合计 {len(report)} 项")

    # 建字段不会自动回填历史数据：同步完必须再跑一次发现集合的聚合，
    # 否则「已建字段但值为空」会让界面上的新增bug 一直显示 0。
    print("\n回填本版发现（backend/scripts/backfill_found_bugs.py）")
    backfill = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backfill_found_bugs.py")
    if os.path.exists(backfill):
        import subprocess
        subprocess.run([sys.executable, backfill, "--apply" if apply else "--dry-run"] + (
            [arg for project in args.project for arg in ("--project", project)]
        ), check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
