#!/usr/bin/env python3
"""tf-create-case：Agent按技能说明分析spec设计场景用例并记录。

不修改spec；只写case行；必须带来源独立需求/来源依赖需求/来源bug之一；
来源没有关联版本或关联版本全部开发验收done时拒绝。
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from _tf_common import Client, Report, SkillFailure, entry, error_text, make_client

ALLOWED = ("ver", "indep", "dep", "bug", "case")
SOURCE_FIELDS = {
    "indep": "来源独立需求",
    "dep": "来源依赖需求",
    "bug": "来源bug",
}
SOURCE_ALIASES = {
    "indep": "indep", "independent": "indep", "独立需求": "indep", "来源独立需求": "indep",
    "dep": "dep", "dependent": "dep", "依赖需求": "dep", "来源依赖需求": "dep",
    "bug": "bug", "缺陷": "bug", "来源bug": "bug",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="按 Agent 设计的结构化用例记录 case：唯一来源+版本门禁；不写spec/版本/run"
    )
    parser.add_argument("--base", default=os.environ.get("TF_BASE"), help="看板地址，默认 TF_BASE")
    parser.add_argument("--project", default=os.environ.get("TF_PROJECT", "tableflow"))
    parser.add_argument("--agent", default=os.environ.get("TF_AGENT", "agent-tf-role"))
    parser.add_argument("--payload", help="用例 JSON 文件；数组或 {\"items\": [...]}")
    parser.add_argument("--json", help="用例 JSON 字符串；数组或 {\"items\": [...]}")
    parser.add_argument("--apply", action="store_true", help="显式写入（默认也写）")
    parser.add_argument("--dry-run", action="store_true", help="只读预览，不写")
    return parser


def _load_items(args: argparse.Namespace) -> list[dict]:
    if bool(args.payload) == bool(args.json):
        raise SkillFailure("必须且只能给 --payload 或 --json 之一")
    if args.payload:
        path = Path(args.payload).expanduser()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SkillFailure(f"读取 --payload 失败：{exc}") from exc
    else:
        try:
            raw = json.loads(args.json)
        except ValueError as exc:
            raise SkillFailure(f"--json 不是合法 JSON：{exc}") from exc
    if isinstance(raw, dict) and isinstance(raw.get("items"), list):
        raw = raw["items"]
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list) or not raw or any(not isinstance(item, dict) for item in raw):
        raise SkillFailure("用例必须是非空 JSON 对象数组或 {\"items\":[...]}")
    return raw


def _text(item: dict, *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _source_of(item: dict) -> tuple[str, str]:
    raw_type = _text(item, "source", "来源类型", "source_type").lower()
    raw_id = _text(item, "source_id", "来源id", "来源编号", "sourceId")
    if raw_type and raw_id:
        source_type = SOURCE_ALIASES.get(raw_type)
        if source_type is None:
            raise SkillFailure(f"来源类型只能是 indep/dep/bug，当前 {raw_type!r}")
        return source_type, raw_id
    # 也接受直接字段：来源独立需求/来源依赖需求/来源bug 或 indep/dep/bug 单值
    found: list[tuple[str, str]] = []
    for key in ("来源独立需求", "来源依赖需求", "来源bug", "indep", "dep", "bug"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            source_type = SOURCE_ALIASES.get(key)
            assert source_type is not None
            found.append((source_type, value.strip()))
    if len(found) != 1:
        raise SkillFailure("每条用例必须且只能带一个来源：来源独立需求/来源依赖需求/来源bug")
    return found[0]


def _existing_source(client: Client, row: dict, fields: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for source_type, name in SOURCE_FIELDS.items():
        field = fields.get(name)
        if field is None:
            continue
        value = row.get(field["id"])
        if isinstance(value, str) and value:
            out[source_type] = value
        elif isinstance(value, list) and len(value) == 1:
            out[source_type] = str(value[0])
    return out


def _source_versions(ver, source_type: str, source_id: str) -> tuple[list[str], list[str]]:
    relation_name = {"indep": "独立需求管理", "dep": "依赖需求管理", "bug": "关联的已知bug"}[source_type]
    linked = [
        vid for vid in ver.rows
        if source_id in ver.relation(vid, relation_name)
    ]
    active = [vid for vid in linked if ver.value(vid, "开发验收") != "done"]
    return linked, active


def _next_case_id(source_id: str, used: set[str], reserved: set[str]) -> str:
    n = 1
    while True:
        candidate = f"{source_id}-C{n:02d}"
        if candidate not in used and candidate not in reserved:
            return candidate
        n += 1


def main(args: argparse.Namespace, report: Report) -> None:  # P14/P16：来源与第四灯门禁、自建bug来源
    client = make_client(args, ALLOWED)
    items = _load_items(args)
    try:
        case = client.table("case")
        ver = client.table("ver")
        indep = client.table("indep")
        dep = client.table("dep")
        bug = client.table("bug")
    except SkillFailure:
        raise
    required_case_fields = (
        "用例号", "用例名", "来源独立需求", "来源依赖需求", "来源bug",
        "前置条件", "操作步骤", "预期结果", "优先级",
    )
    missing = [name for name in required_case_fields if case.field(name) is None]
    if missing:
        raise SkillFailure(
            "用例表缺少085来源字段/字段未升级：" + "、".join(missing) + "；请使用085三来源字段模型"
        )
    ver.require(["版本号", "发布状态", "开发验收", "独立需求管理", "依赖需求管理", "关联的已知bug"])
    case_fields = {f["name"]: f for f in case.fields.values() if isinstance(f, dict)}
    case_rows = dict(case.rows)
    planned: list[dict] = []
    reserved: set[str] = set()
    used = set(case_rows)

    for index, raw in enumerate(items, start=1):
        source_type, source_id = _source_of(raw)
        table = {"indep": indep, "dep": dep, "bug": bug}[source_type]
        if not table.row_exists(source_id):
            raise SkillFailure(f"第 {index} 条来源不存在：{source_type}/{source_id}")
        linked, active = _source_versions(ver, source_type, source_id)
        if not linked:
            raise SkillFailure(
                f"第 {index} 条来源 {source_id} 没有任何关联版本；不能创建用例（先挂到版本）"
            )
        if not active:
            raise SkillFailure(
                f"第 {index} 条来源 {source_id} 的关联版本均已开发验收done（第四灯绿）：{linked}"
            )
        name = _text(raw, "name", "用例名")
        steps = _text(raw, "steps", "操作步骤")
        expect = _text(raw, "expect", "预期结果")
        precondition = _text(raw, "precondition", "前置条件")
        if not name:
            raise SkillFailure(f"第 {index} 条缺少用例名")
        if not steps:
            raise SkillFailure(f"第 {index} 条缺少操作步骤")
        if not expect:
            raise SkillFailure(f"第 {index} 条缺少预期结果")
        priority = _text(raw, "priority", "优先级") or "P1"
        if priority not in ("P0", "P1", "P2"):
            raise SkillFailure(f"第 {index} 条优先级只能是 P0/P1/P2，当前 {priority!r}")
        case_id = _text(raw, "case_id", "用例号")
        if case_id:
            if case_id in reserved:
                raise SkillFailure(f"本批用例号重复：{case_id}")
        else:
            case_id = _next_case_id(source_id, used, reserved)
        reserved.add(case_id)
        existing = case_rows.get(case_id)
        if existing is not None:
            old_source = _existing_source(client, existing, case_fields)
            if old_source != {source_type: source_id}:
                raise SkillFailure(
                    f"用例号 {case_id} 已存在且来源不同：当前 {old_source}，提交 {source_type}/{source_id}"
                )
            op = "update"
        else:
            op = "create"
        values = {
            case.fid("用例号"): case_id,
            case.fid("用例名"): name,
            case.fid("来源独立需求"): [source_id] if source_type == "indep" else [],
            case.fid("来源依赖需求"): [source_id] if source_type == "dep" else [],
            case.fid("来源bug"): [source_id] if source_type == "bug" else [],
            case.fid("前置条件"): precondition,
            case.fid("操作步骤"): steps,
            case.fid("预期结果"): expect,
            case.fid("优先级"): priority,
        }
        planned.append({
            "index": index,
            "case_id": case_id,
            "op": op,
            "source_type": source_type,
            "source_id": source_id,
            "linked_versions": linked,
            "active_versions": active,
            "values": values,
            "expected": {
                "用例号": case_id, "用例名": name,
                SOURCE_FIELDS[source_type]: [source_id],
                "操作步骤": steps, "预期结果": expect, "优先级": priority,
            },
        })
        report.check(f"第 {index} 条用例 {case_id}", True,
                     f"{source_type}/{source_id}；关联版本 {linked}；未绿版本 {active}")

    report.count(cases=len(planned), creates=sum(1 for p in planned if p["op"] == "create"),
                 updates=sum(1 for p in planned if p["op"] == "update"))
    if args.dry_run:
        for item in planned:
            report.write(f"case/{item['case_id']}", item["op"], item["source_id"], "skipped",
                         error="dry-run：未写")
        report.note("planned", [{"case_id": p["case_id"], "op": p["op"],
                                 "source": f"{p['source_type']}/{p['source_id']}"} for p in planned])
        report.finish("success")
        return

    operations = [
        {"op": item["op"], "table_id": case.table_id, "row_id": item["case_id"], "values": item["values"]}
        for item in planned
    ]
    resp = client._request("POST", "/api/agent/tables/batch", {"operations": operations})
    if resp["state"] != "success":
        raise SkillFailure(f"用例批写失败：{error_text(resp)}", state=resp["state"])
    fresh = client.table("case", refresh=True)
    for item in planned:
        row = fresh.rows.get(item["case_id"]) or {}
        missing_fields = [
            name for name, expected in item["expected"].items()
            if row.get(fresh.fid(name)) != expected
        ]
        if missing_fields:
            raise SkillFailure(
                f"用例 {item['case_id']} 写入后回读不一致：{missing_fields}", state="unknown"
            )
        report.write(f"case/{item['case_id']}", item["op"], f"{item['source_type']}/{item['source_id']}",
                     "success", 200)
        report.readback(f"case/{item['case_id']}", {"id": item["case_id"], "source": f"{item['source_type']}/{item['source_id']}"})
    report.note("cases", [{"case_id": p["case_id"], "source": f"{p['source_type']}/{p['source_id']}",
                           "op": p["op"], "linked_versions": p["linked_versions"]} for p in planned])
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-create-case", build_parser(), main))
