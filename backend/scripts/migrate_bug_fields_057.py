#!/usr/bin/env python3
"""057：缺陷表字段与关联改造的迁移脚本。

做五件事（幂等，可重复执行）：

1. 把发现版本、解决版本从文本改成指向版本表的关联，并迁移已有数据；
2. 删除 MS 用例号字段；
3. 把「验证用例」改名为「关联用例」；
4. 版本表新增「本版发现」（自动维护的关联）与「本版发现数」；
5. 发布条件追加一条：本版发现数必须为 0。

用法：
    python3 backend/scripts/migrate_bug_fields_057.py --dry-run
    python3 backend/scripts/migrate_bug_fields_057.py --apply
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
PROJECT = os.environ.get("TF_PROJECT", "tableflow")


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"X-API-Key": KEY, "X-Agent-Id": "agent-migrate-057",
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


def tables() -> dict[str, str]:
    out = {}
    for table in call("GET", f"/api/projects/{PROJECT}/tables").get("tables", []):
        out[str(table["id"]).rsplit("-", 1)[-1]] = table["id"]
    return out


def fields_of(table_id: str) -> dict[str, dict]:
    return {f["id"]: f for f in call("GET", f"/api/tables/{table_id}/table")["fields"]}


def by_name(fields: dict[str, dict], name: str) -> dict | None:
    for field in fields.values():
        if field["name"] == name:
            return field
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    apply = args.apply and not args.dry_run

    t = tables()
    bug, ver = t.get("bug"), t.get("ver")
    if not bug or not ver:
        print(f"[fail] 找不到缺陷表或版本表：{t}", file=sys.stderr)
        return 1

    versions = [r["id"] for r in call("GET", f"/api/tables/{ver}/table")["rows"]]
    bugs = call("GET", f"/api/tables/{bug}/table")["rows"]
    print(f"环境 {BASE}；版本行 {len(versions)} 条；缺陷行 {len(bugs)} 条")

    bug_fields = fields_of(bug)
    ver_fields = fields_of(ver)
    report: list[str] = []

    # 1) 文本字段腾位
    for name, fid in (("发现版本号", "tf-b-found-ver"), ("解决版本号", "tf-b-fixed-ver")):
        field = by_name(bug_fields, name)
        if field and field["type"] == "text":
            if apply:
                call("PATCH", f"/api/agent/fields/{field['id']}", {"name": f"{name}(旧)"})
            report.append(f"「{name}」文本字段改名腾位")

    # 2) 关联字段
    for fid, name, order in (
        ("tf-b-found-rel", "发现版本号", 6),
        ("tf-b-fixed-rel", "解决版本号", 7),
    ):
        if fid in bug_fields:
            report.append(f"{name} 关联字段已存在")
            continue
        if apply:
            res = call("POST", f"/api/agent/tables/{bug}/fields", {
                "id": fid, "name": name, "type": "relation", "order": order, "visible": 1,
                "options": {"table_id": ver, "display_field": "tf-v-ver",
                            "constraints": {"relation_must_exist": True}},
            })
            report.append(f"新建 {name}：{res.get('result')}")
        else:
            report.append(f"将新建 {name}")

    # 3) 迁移版本文本到关联
    if apply:
        migrated = 0
        missed = []
        for row in bugs:
            values = row["values"]
            for old, new in (("tf-b-found-ver", "tf-b-found-rel"), ("tf-b-fixed-ver", "tf-b-fixed-rel")):
                raw = values.get(old)
                if not raw or isinstance(raw, list):
                    continue
                if str(raw).strip() in versions:
                    call("PATCH", f"/api/agent/tables/{bug}/rows/{row['id']}",
                         {"values": {new: [str(raw).strip()]}})
                    migrated += 1
                else:
                    missed.append(f"{row['id']}={raw}")
        report.append(f"迁移版本关联 {migrated} 项，无法匹配 {len(missed)} 项")
        if missed:
            report.append("无法匹配：" + "、".join(missed[:10]))

    # 4) 删除旧文本字段与 MS 用例号
    for field in list(fields_of(bug).values()):
        if field["name"] in {"发现版本号(旧)", "解决版本号(旧)", "MS用例号"}:
            if apply:
                call("DELETE", f"/api/agent/fields/{field['id']}")
            report.append(f"删除字段 {field['name']}")

    # 5) 验证用例改名
    link = by_name(fields_of(bug), "验证用例")
    if link:
        if apply:
            call("PATCH", f"/api/agent/fields/{link['id']}", {"name": "关联用例"})
        report.append("「验证用例」改名「关联用例」")

    # 6) 版本表：本版发现集合与计数
    if "tf-v-found" not in ver_fields:
        if apply:
            res = call("POST", f"/api/agent/tables/{ver}/fields", {
                "id": "tf-v-found", "name": "本版发现", "type": "relation", "order": 28, "visible": 1,
                "options": {"table_id": bug, "display_field": "tf-b-title",
                            "status_field": "tf-b-status"},
            })
            report.append(f"新建 本版发现：{res.get('result')}")
        else:
            report.append("将新建 本版发现")
    if "tf-v-found-count" not in ver_fields:
        if apply:
            res = call("POST", f"/api/agent/tables/{ver}/fields", {
                "id": "tf-v-found-count", "name": "本版发现数", "type": "computed", "order": 29, "visible": 1,
                "options": {"kind": "count", "source": "tf-v-found"},
            })
            report.append(f"新建 本版发现数：{res.get('result')}")
        else:
            report.append("将新建 本版发现数")

    # 7) 发布条件追加一条
    gate = by_name(fields_of(ver), "发布条件")
    if gate:
        options = gate.get("options") or {}
        conditions = list(options.get("conditions") or [])
        if not any(c.get("field_id") == "tf-v-found-count" for c in conditions):
            conditions.append({"field_id": "tf-v-found-count", "equals": 0})
            options["conditions"] = conditions
            if apply:
                res = call("PATCH", f"/api/agent/fields/{gate['id']}", {"options": options})
                report.append(f"发布条件追加本版发现数为 0：{res.get('result')}")
            else:
                report.append("将为发布条件追加本版发现数为 0")

    mode = "apply" if apply else "dry-run"
    print(f"\n== {mode} ==")
    for line in report:
        print(" -", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
