#!/usr/bin/env python3
"""082：缺陷来源收口与必填字段迁移（幂等）。

1. 缺陷来源枚举收为 ``test``（测试发现）/ ``manual``（手工登记）。
2. 标题、状态、严重度、来源、发现版本、证据设为必填。
3. 存量来源映射：ms_case → test；review/prod → manual；
   历史上由测试验收自动生成、标题形如 ``[vX] 执行结果未通过`` 的 review 记录 → test。

用法：
    python3 backend/scripts/migrate_bug_fields_082.py --dry-run
    python3 backend/scripts/migrate_bug_fields_082.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("TF_BASE", "http://127.0.0.1:8090")
KEY = os.environ.get("TF_API_KEY", "")
PROJECT = os.environ.get("TF_PROJECT", "tableflow")
SOURCE_ITEMS = [
    {"value": "test", "label": "测试发现", "tone": "info"},
    {"value": "manual", "label": "手工登记", "tone": "warning"},
]
REQUIRED_NAMES = ("标题", "状态", "严重度", "来源", "发现版本号", "证据")
HISTORICAL_TEST_TITLE = re.compile(r"^\[v[^\]]+\] (执行结果未通过|变更回归未通过)")


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={
            "X-API-Key": KEY,
            "X-Agent-Id": "agent-migrate-082",
            "X-Origin": "seed",
            "Content-Type": "application/json",
        },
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


def _tables() -> dict[str, str]:
    data = call("GET", f"/api/projects/{PROJECT}/tables")
    return {str(t["id"]).rsplit("-", 1)[-1]: t["id"] for t in data.get("tables", [])}


def _bug_table() -> tuple[str, dict, dict[str, dict]]:
    table_id = _tables().get("bug")
    if not table_id:
        raise RuntimeError("找不到缺陷表")
    data = call("GET", f"/api/tables/{table_id}/table")
    if data.get("result") not in (None, "success") and "fields" not in data:
        raise RuntimeError(f"读取缺陷表失败：{data}")
    fields = {f["name"]: f for f in data.get("fields", [])}
    rows = {r["id"]: r.get("values") or {} for r in data.get("rows", [])}
    return table_id, fields, rows


def mapped_source(row_id: str, source: object, title: object) -> str | None:
    """返回需要迁移到的来源；已是新值或无需迁移返回 None。"""
    value = str(source or "").strip()
    if value == "test":
        return None
    if value == "manual":
        return None
    if value == "ms_case":
        return "test"
    if HISTORICAL_TEST_TITLE.match(str(title or "").strip()):
        return "test"
    if value in ("prod", "review"):
        return "manual"
    return None


def _required_options(field: dict) -> tuple[dict, bool]:
    options = field.get("options")
    if options is None:
        options = {}
    elif isinstance(options, str):
        options = json.loads(options)
    if not isinstance(options, dict):
        options = {}
    constraints = dict(options.get("constraints") or {})
    changed = not constraints.get("required")
    if changed:
        constraints["required"] = True
        options = {**options, "constraints": constraints}
    return options, changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="082 bug来源/必填字段迁移")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    apply = args.apply and not args.dry_run
    if not KEY:
        print("缺少 TF_API_KEY", file=sys.stderr)
        return 1
    try:
        table_id, fields, rows = _bug_table()
    except RuntimeError as exc:
        print(f"[fail] {exc}", file=sys.stderr)
        return 1
    print(f"环境 {BASE}；项目 {PROJECT}；缺陷 {len(rows)} 条")
    actions: list[str] = []
    for name in REQUIRED_NAMES:
        field = fields.get(name)
        if field is None:
            print(f"[fail] 缺陷表缺少字段 {name}", file=sys.stderr)
            return 1
        options, changed = _required_options(field)
        if name == "来源":
            current_items = (options.get("items") if isinstance(options, dict) else None) or []
            desired = SOURCE_ITEMS
            source_changed = current_items != desired
            if source_changed:
                options = {**options, "items": desired}
                changed = True
        else:
            source_changed = False
        if not changed:
            continue
        actions.append(f"字段 {name}：{'补齐必填' if options.get('constraints', {}).get('required') else '更新'}"
                       + ("并收口来源枚举" if source_changed else ""))
        if apply:
            result = call("PATCH", f"/api/agent/fields/{field['id']}", {"options": options})
            if result.get("result") != "success":
                print(f"[fail] 更新字段 {name} 失败：{result}", file=sys.stderr)
                return 1
    moved: dict[str, str] = {}
    for row_id, values in rows.items():
        source_field = fields["来源"]
        title_field = fields["标题"]
        new_source = mapped_source(
            row_id,
            values.get(source_field["id"]),
            values.get(title_field["id"]),
        )
        if new_source is None:
            if str(values.get(source_field["id"]) or "") not in ("test", "manual"):
                actions.append(f"缺陷 {row_id}：来源为空或未知 {values.get(source_field['id'])!r}，跳过")
            continue
        moved[new_source] = moved.get(new_source, 0) + 1
        actions.append(f"缺陷 {row_id}：{values.get(source_field['id'])} → {new_source}")
        if apply:
            result = call(
                "PATCH", f"/api/agent/tables/{table_id}/rows/{row_id}",
                {"values": {source_field["id"]: new_source}},
            )
            if result.get("result") != "success":
                print(f"[fail] 迁移缺陷 {row_id} 失败：{result}", file=sys.stderr)
                return 1
    print("== apply ==" if apply else "== dry-run ==")
    for line in actions:
        print(" -", line)
    if not actions:
        print(" - 无需迁移")
    print(f"来源迁移统计：{moved}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
