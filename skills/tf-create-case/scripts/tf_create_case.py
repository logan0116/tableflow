#!/usr/bin/env python3
"""tf-create-case：Agent按技能说明分析spec设计场景用例并记录。

不修改spec；只写case行；必须带来源独立需求/来源依赖需求/来源bug之一。
用例资产与版本解耦：不检查来源关联版本/第四灯；版本用例关联与冻结由1.20.8的tf-test-plan负责。

169-AR 确定性校验边界（仅已确认口径）：
- 新增或本次显式提交/更新预期结果时，空/空白/仅标点/仅空泛短语组合在写入前硬拒绝；
- 历史存量用例读取、更新未提交预期结果的无关字段不回溯拒绝或改写；
- 前置条件缺失、完全重复/近似重复仅输出分级警告，不阻断写入，不升级为强制门禁；
- 业务理解、方法选择、高风险判断与具体业务断言由 Agent 负责，脚本不替代业务判断。
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
from pathlib import Path

from _tf_common import Client, Report, SkillFailure, entry, error_text, make_client

ALLOWED = ("indep", "dep", "bug", "case")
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
SOURCE_INPUT_KEYS = (
    "source", "来源类型", "source_type", "source_id", "来源id", "来源编号", "sourceId",
    "来源独立需求", "来源依赖需求", "来源bug", "indep", "dep", "bug",
)
# 已确认的空泛预期短语；不含具体可观察对象/字段/状态/返回码/权限/历史/下游结果。
VAGUE_EXPECT_PHRASES = (
    "结果正确", "操作正常", "符合预期", "正常", "成功", "结果正常", "功能正常",
    "运行正常", "操作成功", "功能正确", "预期正确", "符合要求", "正确", "通过",
    "测试通过", "用例通过", "验证通过", "结果符合预期", "操作符合预期",
    "功能符合预期", "无异常", "没有异常", "没有问题", "ok", "pass", "success",
    "done", "correct", "normal",
)
VAGUE_CONNECTORS = ("并且", "以及", "然后", "且", "和", "并", "及")
PUNCT_OR_SPACE_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="按 Agent 设计的结构化用例记录 case：唯一来源+版本门禁；不写spec/版本/run；"
        "新增/更新空泛预期结果硬拒绝，前置条件缺失与重复/近似用例输出分级警告（不阻断）",
        epilog="身份模型新契约 board@8/protocol@5：开发/测试双状态（开发状态/测试状态）、显式顺延跨版本对象；旧契约 board@5/6/7 只读兼容。"
        "169-AR：硬拒绝不回溯历史存量与未修改用例；Agent负责业务理解/方法选择/高风险判断，脚本仅做已确认的确定性校验。",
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


def _has_key(item: dict, *keys: str) -> bool:
    return any(key in item for key in keys)


def _raw_text(item: dict, *keys: str) -> object:
    for key in keys:
        if key in item:
            return item.get(key)
    return None


def _has_source_input(item: dict) -> bool:
    return any(
        key in item and item.get(key) not in (None, "", [])
        for key in SOURCE_INPUT_KEYS
    )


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


def _next_case_id(source_id: str, used: set[str], reserved: set[str]) -> str:
    n = 1
    while True:
        candidate = f"{source_id}-C{n:02d}"
        if candidate not in used and candidate not in reserved:
            return candidate
        n += 1


def _existing_text(row: dict | None, case_fields: dict, name: str) -> str:
    if row is None:
        return ""
    field = case_fields.get(name)
    if field is None:
        return ""
    value = row.get(field["id"])
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    return str(value)


def _normalize_expect_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()


def is_vague_expect(value: object) -> bool:
    """仅捕获已确认空泛口径：空/空白/纯标点/仅空泛短语或短语组合；具体断言不误拒。"""
    if not isinstance(value, str):
        return True
    raw = value.strip()
    if not raw:
        return True
    compact = PUNCT_OR_SPACE_RE.sub("", raw).lower()
    if not compact:
        return True
    remaining = compact
    # 逐条移除已确认空泛短语（长短语优先，避免“结果正确”被拆成“正确”残片）。
    for _ in range(4):
        before = remaining
        for phrase in sorted(VAGUE_EXPECT_PHRASES, key=len, reverse=True):
            remaining = remaining.replace(phrase, "")
        for connector in VAGUE_CONNECTORS:
            remaining = remaining.replace(connector, "")
        if remaining == before:
            break
    return remaining == ""


def _vague_error(index: int, case_id: str, name: str) -> SkillFailure:
    who = f"第 {index} 条用例" + (f"（用例号 {case_id}）" if case_id else "")
    if name:
        who += f"「{name}」"
    return SkillFailure(
        f"{who} 预期结果不具体：不能为空、空白、纯标点或仅填写"
        "“结果正确/操作正常/符合预期/正常/成功”等空泛表述及其组合；"
        "需写明可观察对象、字段/状态变化、返回值/错误码、权限、历史或下游结果等判定依据"
    )


def _norm_duplicate_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value.strip()).lower()


def _similarity(left: str, right: str) -> float:
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return difflib.SequenceMatcher(None, left, right).ratio()


def _duplicate_kind(a: dict, b: dict) -> tuple[str | None, float]:
    name_a, name_b = _norm_duplicate_text(a.get("name")), _norm_duplicate_text(b.get("name"))
    steps_a, steps_b = _norm_duplicate_text(a.get("steps")), _norm_duplicate_text(b.get("steps"))
    expect_a, expect_b = _norm_duplicate_text(a.get("expect")), _norm_duplicate_text(b.get("expect"))
    if name_a == name_b and steps_a == steps_b and expect_a == expect_b and (name_a or steps_a or expect_a):
        return "exact", 1.0
    co_a = "|".join((name_a, steps_a, expect_a))
    co_b = "|".join((name_b, steps_b, expect_b))
    combined = _similarity(co_a, co_b)
    name_ratio = _similarity(name_a, name_b)
    steps_ratio = _similarity(steps_a, steps_b)
    expect_ratio = _similarity(expect_a, expect_b)
    if (
        name_ratio >= 0.8
        or combined >= 0.75
        or (steps_ratio >= 0.8 and name_ratio >= 0.5)
        or (expect_ratio >= 0.8 and name_ratio >= 0.5)
    ):
        return "near", max(combined, name_ratio, steps_ratio, expect_ratio)
    return None, combined


def _warning(code: str, level: str, message: str, *, index: int, case_id: str, **extra) -> dict:
    item = {
        "code": code,
        "level": level,
        "severity": level,
        "message": message,
        "index": index,
        "case_id": case_id,
    }
    item.update(extra)
    return item


def _duplicate_warnings(
    index: int,
    case_id: str,
    content: dict,
    existing_records: list[dict],
    planned_records: list[dict],
) -> list[dict]:
    warnings: list[dict] = []
    exact_match: dict | None = None
    near_match: dict | None = None
    near_score = 0.0
    for record in existing_records:
        if record["case_id"] == case_id:
            continue
        kind, score = _duplicate_kind(content, record)
        if kind == "exact":
            exact_match = {**record, "scope": "existing"}
            break
        if kind == "near" and score > near_score:
            near_match = {**record, "scope": "existing"}
            near_score = score
    if exact_match is None:
        for record in planned_records:
            if record["case_id"] == case_id:
                continue
            kind, score = _duplicate_kind(content, record)
            if kind == "exact":
                exact_match = {**record, "scope": "batch"}
                break
            if kind == "near" and near_match is None and score > near_score:
                near_match = {**record, "scope": "batch"}
                near_score = score
    if exact_match is not None:
        scope_text = "本批" if exact_match.get("scope") == "batch" else "已有"
        target = exact_match["case_id"]
        warnings.append(_warning(
            "duplicate_case", "high",
            f"高等级警告：第 {index} 条用例 {case_id} 与{scope_text}用例 {target} 完全重复"
            "（用例名、操作步骤、预期结果相同）；不阻断写入，请复核是否复用已有用例",
            index=index, case_id=case_id, duplicate_of=target,
            duplicate_scope=exact_match.get("scope"), field="用例名/操作步骤/预期结果",
        ))
    elif near_match is not None:
        scope_text = "本批" if near_match.get("scope") == "batch" else "已有"
        target = near_match["case_id"]
        warnings.append(_warning(
            "near_duplicate_case", "low",
            f"低等级警告：第 {index} 条用例 {case_id} 与{scope_text}用例 {target} 近似重复"
            f"（相似度 {near_score:.2f}）；不阻断写入，请复核是否复用已有用例",
            index=index, case_id=case_id, duplicate_of=target,
            duplicate_scope=near_match.get("scope"), similarity=round(near_score, 3),
            field="用例名/操作步骤/预期结果",
        ))
    return warnings


def main(args: argparse.Namespace, report: Report) -> None:  # P14/P16：来源唯一存在、自建bug来源（用例资产与版本解耦）
    client = make_client(args, ALLOWED)
    items = _load_items(args)
    try:
        case = client.table("case")
        indep = client.table("indep")
        dep = client.table("dep")
        bug = client.table("bug")
    except SkillFailure:
        raise
    required_case_fields = (
        "用例号", "用例名", "前置条件", "操作步骤", "预期结果", "优先级",
    )
    missing = [name for name in required_case_fields if case.field(name) is None]
    if missing:
        raise SkillFailure(
            "用例表缺少085字段/字段未升级：" + "、".join(missing) + "；请使用085三来源字段模型"
        )
    present_sources = [name for name in SOURCE_FIELDS.values() if case.field(name) is not None]
    if not present_sources:
        raise SkillFailure(
            "用例表缺少085来源字段（来源独立需求/来源依赖需求/来源bug）；旧项目请先迁移字段"
        )
    case_fields = {f["name"]: f for f in case.fields.values() if isinstance(f, dict)}
    case_rows = dict(case.rows)
    planned: list[dict] = []
    planned_records: list[dict] = []
    warnings: list[dict] = []
    reserved: set[str] = set()
    used = set(case_rows)
    existing_records = [
        {
            "case_id": cid,
            "name": _existing_text(row, case_fields, "用例名"),
            "steps": _existing_text(row, case_fields, "操作步骤"),
            "expect": _existing_text(row, case_fields, "预期结果"),
        }
        for cid, row in case_rows.items()
    ]

    for index, raw in enumerate(items, start=1):
        explicit_case_id = _text(raw, "case_id", "用例号")
        existing = case_rows.get(explicit_case_id) if explicit_case_id else None
        old_source: dict[str, str] = {}
        if existing is not None:
            old_source = _existing_source(client, existing, case_fields)

        # 来源：新增必须有唯一来源；更新可只提交 case_id 与原字段局部更新，来源沿用已有或在提交时校验一致。
        if existing is not None and not _has_source_input(raw):
            if len(old_source) != 1:
                raise SkillFailure(
                    "每条用例必须且只能带一个来源：来源独立需求/来源依赖需求/来源bug"
                )
            source_type, source_id = next(iter(old_source.items()))
        else:
            raw_type = _text(raw, "source", "来源类型", "source_type").lower()
            raw_id = _text(raw, "source_id", "来源id", "来源编号", "sourceId")
            if raw_type and raw_id:
                stype = SOURCE_ALIASES.get(raw_type)
                if stype is None:
                    raise SkillFailure(f"来源类型只能是 indep/dep/bug，当前 {raw_type!r}")
                source_type, source_id = stype, raw_id
            elif existing is not None and raw_type and not raw_id:
                stype = SOURCE_ALIASES.get(raw_type)
                if stype is None:
                    raise SkillFailure(f"来源类型只能是 indep/dep/bug，当前 {raw_type!r}")
                if stype not in old_source:
                    raise SkillFailure(
                        f"用例号 {explicit_case_id} 已存在且来源不同：当前 {old_source}，"
                        f"提交 {stype}/"
                    )
                source_type, source_id = stype, old_source[stype]
            elif existing is not None and raw_id and not raw_type:
                if len(old_source) != 1:
                    raise SkillFailure("来源类型只能是 indep/dep/bug，当前为空")
                source_type = next(iter(old_source))
                source_id = raw_id
            else:
                source_type, source_id = _source_of(raw)
        if case.field(SOURCE_FIELDS[source_type]) is None:
            raise SkillFailure(
                f"用例表缺少字段「{SOURCE_FIELDS[source_type]}」，当前项目不能创建该来源用例；请先迁移/升级字段"
            )
        table = {"indep": indep, "dep": dep, "bug": bug}[source_type]
        if not table.row_exists(source_id):
            raise SkillFailure(f"第 {index} 条来源不存在：{source_type}/{source_id}")

        # 字段局部更新：已存在用例允许未提交字段沿用旧值（尤其历史空泛预期不回溯）。
        def submitted_or_old(keys: tuple[str, ...], field_name: str) -> tuple[object, bool]:
            if _has_key(raw, *keys):
                return _raw_text(raw, *keys), True
            return _existing_text(existing, case_fields, field_name), False

        name_raw, _name_present = submitted_or_old(("name", "用例名"), "用例名")
        name = name_raw.strip() if isinstance(name_raw, str) else ""
        steps_raw, _steps_present = submitted_or_old(("steps", "操作步骤"), "操作步骤")
        steps = steps_raw.strip() if isinstance(steps_raw, str) else ""
        precondition_raw, _precondition_present = submitted_or_old(
            ("precondition", "前置条件"), "前置条件"
        )
        precondition = precondition_raw.strip() if isinstance(precondition_raw, str) else ""
        priority_raw, _priority_present = submitted_or_old(("priority", "优先级"), "优先级")
        priority = (priority_raw.strip() if isinstance(priority_raw, str) and priority_raw.strip() else "P1")
        expect_raw, expect_present = submitted_or_old(("expect", "预期结果"), "预期结果")
        expect = expect_raw.strip() if isinstance(expect_raw, str) else (
            "" if expect_raw is None else str(expect_raw).strip()
        )
        case_id = explicit_case_id or _next_case_id(
            source_id, used, reserved
        )

        if not name:
            raise SkillFailure(f"第 {index} 条缺少用例名")
        if not steps:
            raise SkillFailure(f"第 {index} 条缺少操作步骤")
        if priority not in ("P0", "P1", "P2"):
            raise SkillFailure(f"第 {index} 条优先级只能是 P0/P1/P2，当前 {priority!r}")

        # 169-AR 已确认硬拒绝：仅新增或显式提交预期结果时校验；历史未提交预期不回溯。
        if expect_present or existing is None:
            if is_vague_expect(expect_raw if expect_present else expect):
                raise _vague_error(index, case_id, name)
        if existing is not None:
            if old_source != {source_type: source_id}:
                raise SkillFailure(
                    f"用例号 {case_id} 已存在且来源不同：当前 {old_source}，提交 {source_type}/{source_id}"
                )
            op = "update"
        else:
            op = "create"
        reserved.add(case_id)
        values = {
            case.fid("用例号"): case_id,
            case.fid("用例名"): name,
            case.fid("前置条件"): precondition,
            case.fid("操作步骤"): steps,
            case.fid("预期结果"): expect,
            case.fid("优先级"): priority,
        }
        for stype, sname in SOURCE_FIELDS.items():
            if case.field(sname) is not None:
                values[case.fid(sname)] = [source_id] if source_type == stype else []
        # 旧后端（未部署085契约）的归属校验仍认旧字段「来源规格」；存在桥接字段时同步写。
        legacy_indep = case.field("来源规格")
        if legacy_indep is not None and source_type == "indep":
            values[legacy_indep["id"]] = [source_id]

        content = {"name": name, "steps": steps, "expect": expect}
        if not precondition:
            warnings.append(_warning(
                "missing_precondition", "medium",
                f"中等级警告：第 {index} 条用例 {case_id} 缺少前置条件（前置条件为空）；"
                "不阻断写入，建议补充 Given 前置条件",
                index=index, case_id=case_id, field="前置条件",
            ))
        warnings.extend(_duplicate_warnings(
            index, case_id, content, existing_records, planned_records
        ))
        planned_records.append({"case_id": case_id, "index": index, **content})
        planned.append({
            "index": index,
            "case_id": case_id,
            "op": op,
            "source_type": source_type,
            "source_id": source_id,
            "values": values,
            "expected": {
                "用例号": case_id, "用例名": name,
                SOURCE_FIELDS[source_type]: [source_id],
                "前置条件": precondition,
                "操作步骤": steps, "预期结果": expect, "优先级": priority,
            },
        })
        report.check(
            f"第 {index} 条用例 {case_id}", True,
            f"来源 {source_type}/{source_id}；预期结果具体可判定；用例资产不绑定版本"
            if expect_present or existing is None
            else f"来源 {source_type}/{source_id}；未提交预期结果，保留历史值；用例资产不绑定版本",
        )

    report.note("warnings", warnings)
    report.note("warning_count", len(warnings))
    report.note("warning_levels", sorted({item["level"] for item in warnings}))
    if warnings:
        report.check(
            "分级警告（不阻断写入）", True,
            "；".join(item["message"] for item in warnings),
        )
    report.count(cases=len(planned), creates=sum(1 for p in planned if p["op"] == "create"),
                 updates=sum(1 for p in planned if p["op"] == "update"),
                 warnings=len(warnings))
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
                           "op": p["op"]} for p in planned])
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-create-case", build_parser(), main))
