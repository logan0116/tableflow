#!/usr/bin/env python3
"""tf-register：需求与 bug 的统一登记入口（082/094）。

规则：

- 需求登记不挂版本；版本归属留给开发过程。
- bug 来源只有 ``test``（测试发现）和 ``manual``（手工登记）；标题、状态、
  严重度、来源、发现版本、证据必须齐全。未指定发现版本时取最新已完成版本
  （前五灯done、最后一灯done或failed，不按发布状态过滤，版本号最大）。
- 新bug登记后，只要发现版本「本版发现」非空（无论登记前⑥为 done/todo/doing/failed），
  该版本⑥不得为done：转failed、发布状态dropped并写关闭理由/时间（含封版/已发布/已dropped
  幂等兼容，保留已有理由/时间）；由tf-register内部调用tf-release的drop-for-bug动作执行，
  同批同版只处置一次；确认单展示版本影响并绑定版本行基线。
- 先出确认单，用户可修改输入后重新预览；确认后带 ``--apply`` 一次写入一批。
- 已有 bug 编号只追加证据与可选关联，保留首次发现版本和其余字段。
- 需求／bug 判定与写入只有一套实现：``build_plan`` / ``apply_plan`` 可被其他
  技能作为子函数导入调用。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from _tf_common import (
    Report,
    SkillFailure,
    entry,
    error_text,
    make_client,
    same_value,
)

ALLOWED = ("ver", "indep", "dep", "bug", "case")



def _has_dev_field(table) -> bool:
    getter = getattr(table, "field", None)
    return callable(getter) and getter("开发状态") is not None


def _dev_field(table, legacy: str) -> str:
    return "开发状态" if _has_dev_field(table) else legacy


def _dev_done(table, legacy_done: str) -> str:
    return "done" if _has_dev_field(table) else legacy_done


def _is_dual(table) -> bool:
    return _has_dev_field(table)


def _bug_link_case_script() -> Path:
    """定位独立skill tf-bug-link-case 的脚本；tf-register 内部调用它，不 import。"""
    candidates: list[Path] = []
    skills_dir = os.environ.get("TF_SKILLS_DIR")
    if skills_dir:
        candidates.append(Path(skills_dir) / "tf-bug-link-case" / "scripts" / "tf_bug_link_case.py")
    candidates.append(
        Path(__file__).resolve().parents[2] / "tf-bug-link-case" / "scripts" / "tf_bug_link_case.py"
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SkillFailure(
        "tf-register需要内部调用 tf-bug-link-case 这个独立skill，但找不到其脚本；请先安装/放置该skill"
    )


def _validate_bug_cases(tables: dict, cases: list[str]) -> None:
    """已有用例必须是真实存在的case行；关联由内部调用tf-bug-link-case完成。"""
    if not cases:
        return
    bug = tables["bug"]
    if bug.fid("关联用例", required=False) is None:
        raise SkillFailure("缺陷表缺少字段「关联用例」，无法关联用例")
    case_table = tables.get("case")
    if case_table is None:
        raise SkillFailure("当前项目没有用例表，不能关联用例")
    missing = [case_id for case_id in cases if not case_table.row_exists(case_id)]
    if missing:
        raise SkillFailure("关联用例不存在：" + "、".join(missing))
    _bug_link_case_script()


def _invoke_bug_link_case(client, bug_id: str, cases: list[str]) -> dict:
    """内部调用独立skill tf-bug-link-case；只把已有用例挂到bug.关联用例。"""
    script = _bug_link_case_script()
    env = os.environ.copy()
    env["TF_BASE"] = client.base
    env["TF_PROJECT"] = client.project
    env["TF_AGENT"] = client.agent
    env["TF_ORIGIN"] = client.origin
    env["TF_API_KEY"] = getattr(client, "_api_key", "") or ""
    cmd = [
        sys.executable, str(script),
        "--base", client.base, "--project", client.project, "--agent", client.agent,
        "--bug", bug_id,
    ]
    for case_id in cases:
        cmd += ["--case", case_id]
    cmd.append("--apply")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60, check=False)
    except OSError as exc:
        raise SkillFailure(f"内部调用 tf-bug-link-case 失败：{exc}") from exc
    raw = (proc.stdout or "").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get("result") != "success":
        detail = payload.get("errors") if isinstance(payload, dict) else None
        if not detail:
            detail = (proc.stderr or raw or "无输出")[-500:]
        raise SkillFailure(f"内部调用 tf-bug-link-case 失败：{detail}")
    return payload
def _create_case_script() -> Path:
    """定位独立skill tf-create-case 的脚本；manual bug内部创建验证用例，不 import。"""
    candidates: list[Path] = []
    skills_dir = os.environ.get("TF_SKILLS_DIR")
    if skills_dir:
        candidates.append(Path(skills_dir) / "tf-create-case" / "scripts" / "tf_create_case.py")
    candidates.append(Path(__file__).resolve().parents[2] / "tf-create-case" / "scripts" / "tf_create_case.py")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SkillFailure("tf-register需要内部调用 tf-create-case，但找不到其脚本；请先安装/放置该skill")


def _invoke_create_case(client, bug_id: str, title: str, evidence: str) -> dict:
    """manual bug内部调用 tf-create-case 创建来源bug验证用例。"""
    script = _create_case_script()
    item = {
        "name": f"验证 {bug_id}：{title}"[:200],
        "source": "bug",
        "source_id": bug_id,
        "precondition": "缺陷已登记并修复，准备复验",
        "steps": evidence or "按缺陷证据复现",
        "expect": "缺陷已修复，不再复现",
        "priority": "P1",
    }
    env = os.environ.copy()
    env["TF_BASE"] = client.base
    env["TF_PROJECT"] = client.project
    env["TF_AGENT"] = client.agent
    env["TF_ORIGIN"] = client.origin
    env["TF_API_KEY"] = getattr(client, "_api_key", "") or ""
    cmd = [
        sys.executable, str(script),
        "--base", client.base, "--project", client.project, "--agent", client.agent,
        "--json", json.dumps({"items": [item]}, ensure_ascii=False), "--apply",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60, check=False)
    except OSError as exc:
        raise SkillFailure(f"内部调用 tf-create-case 失败：{exc}") from exc
    raw = (proc.stdout or "").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get("result") != "success":
        detail = payload.get("errors") if isinstance(payload, dict) else None
        if not detail:
            detail = (proc.stderr or raw or "无输出")[-600:]
        raise SkillFailure(f"内部调用 tf-create-case 创建验证用例失败：{detail}")
    return payload


KINDS = ("in_place", "change", "cross", "new_spec", "out_of_board")
REQUIREMENT_FIELDS = ("编号", "条款")
BUG_REQUIRED = ("标题", "严重度", "来源", "发现版本号", "证据")
TABLE_LABEL = {"indep": "独立需求", "dep": "依赖需求", "bug": "缺陷"}
NEW_SPEC_STAGES = (
    "speckit-constitution状态",
    "speckit-specify状态",
    "speckit-plan状态",
    "speckit-task状态",
    "speckit-implement状态",
    "speckit-clarify状态",
    "speckit-analyze状态",
    "speckit-checklist状态",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="统一登记需求与 bug：默认只生成确认单，确认后 --apply 写入",
        epilog="身份模型新契约 board@8/protocol@5：开发/测试双状态（开发状态/测试状态）、显式顺延跨版本对象；旧契约 board@5/6/7 只读兼容。",
    )
    parser.add_argument("--base", default=os.environ.get("TF_BASE"), help="看板地址，默认 TF_BASE")
    parser.add_argument("--project", default=os.environ.get("TF_PROJECT", "tableflow"))
    parser.add_argument("--agent", default=os.environ.get("TF_AGENT", "agent-tf-role"))
    parser.add_argument("--apply", action="store_true", help="用户已确认，写入本次确认单")
    parser.add_argument("--confirm", help="用户确认单的 confirmation_id；--apply 时必须与当前清单一致")
    parser.add_argument("--dry-run", action="store_true", help="只读生成确认单（默认行为）")

    batch = parser.add_mutually_exclusive_group()
    batch.add_argument("--payload", help="登记项 JSON 文件；数组或 {\"items\": [...]}")
    batch.add_argument("--json", help="登记项 JSON 字符串；数组或 {\"items\": [...]}")

    # 单条需求
    parser.add_argument("--clause", help="需求原文（不给 payload 时登记一条需求）")
    parser.add_argument("--spec", action="append", default=[], help="关联规格编号，可重复")
    parser.add_argument("--id", help="新行编号（需求 id 或 bug id）")
    parser.add_argument("--dir", help="new_spec 的规格目录")
    parser.add_argument("--impact", help="change/cross 的影响面")
    parser.add_argument("--affected", help="change/cross 的受影响条款")
    parser.add_argument("--kind", choices=KINDS, help="需求分派结果（强制指定）")

    # 单条 bug
    parser.add_argument("--bug", action="store_true", help="按bug参数登记一条bug")
    parser.add_argument("--title", help="bug 标题")
    parser.add_argument("--severity", help="bug 严重度")
    parser.add_argument("--source", choices=("test", "manual"), help="bug 来源")
    parser.add_argument("--found-version", help="bug 发现版本；缺省取最新已完成版本（前五灯done+最后一灯done/failed，版本号最大）")
    parser.add_argument("--evidence", help="证据/说明")
    parser.add_argument("--existing-bug-id", help="已有bug编号：只追加证据与关联")
    parser.add_argument("--bug-id", help="新bug编号；省略自动生成 BUG-<发现版本>-<序号>")
    parser.add_argument("--case", action="append", default=[], help="关联用例编号，可重复")
    parser.add_argument("--owner", help="负责人")
    return parser


# ---------------------------------------------------------------------------
# 输入归一化
# ---------------------------------------------------------------------------

def _as_list(value: object) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, str) and item.strip()]
    raise SkillFailure("关联编号必须是字符串或字符串数组")


def _load_batch(args: argparse.Namespace) -> list[dict]:
    raw_text: str | None = None
    source = ""
    if args.payload:
        path = Path(args.payload).expanduser()
        try:
            raw_text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SkillFailure(f"读取登记文件失败：{exc}") from exc
        source = str(path)
    elif args.json:
        raw_text = args.json
        source = "--json"
    if raw_text is None:
        return []
    try:
        loaded = json.loads(raw_text)
    except ValueError as exc:
        raise SkillFailure(f"登记 JSON 无法解析（{source}）：{exc}") from exc
    if isinstance(loaded, dict) and isinstance(loaded.get("items"), list):
        loaded = loaded["items"]
    elif isinstance(loaded, dict):
        loaded = [loaded]
    if not isinstance(loaded, list) or not loaded:
        raise SkillFailure("登记输入必须是对象、对象数组或 {\"items\": [...]}，且至少一项")
    return loaded


def _items_from_args(args: argparse.Namespace) -> list[dict]:
    loaded = _load_batch(args)
    if loaded:
        if args.clause or args.bug or args.title or args.found_version:
            raise SkillFailure("--payload/--json 不能与单条登记参数同时使用")
        return loaded
    if args.bug:
        return [{
            "type": "bug",
            "id": args.id or args.bug_id,
            "title": args.title,
            "severity": args.severity,
            "source": args.source,
            "found_version": args.found_version,
            "evidence": args.evidence,
            "existing_bug_id": args.existing_bug_id,
            "cases": args.case,
            "specs": args.spec,
            "owner": args.owner,
        }]
    if args.clause is not None:
        return [{
            "type": "requirement",
            "clause": args.clause,
            "specs": args.spec,
            "id": args.id,
            "dir": args.dir,
            "impact": args.impact,
            "affected": args.affected,
            "kind": args.kind,
        }]
    raise SkillFailure("请提供 --payload/--json、需求参数（--clause）或bug参数（--bug）")


def _normalize_item(raw: dict, index: int) -> dict:
    if not isinstance(raw, dict):
        raise SkillFailure(f"第 {index} 项必须是对象")
    item = dict(raw)
    item["_index"] = index
    type_name = item.get("type")
    if type_name is None:
        if item.get("clause") is not None:
            type_name = "requirement"
        elif item.get("title") is not None or item.get("evidence") is not None or item.get("found_version") is not None:
            type_name = "bug"
    type_name = str(type_name or "").lower()
    if type_name in ("requirement", "req", "需求"):
        type_name = "requirement"
    elif type_name in ("bug", "缺陷"):
        type_name = "bug"
    else:
        raise SkillFailure(f"第 {index} 项 type 必须是 requirement 或 bug")
    item["type"] = type_name
    if type_name == "requirement":
        forbidden = [key for key in ("version", "version_id", "target_version", "版本", "版本号") if item.get(key)]
        if forbidden:
            raise SkillFailure(
                "P7：需求登记不挂版本，不接受版本字段：" + "、".join(forbidden)
            )
    if "spec" in item and "specs" not in item:
        item["specs"] = item["spec"]
    return item


# ---------------------------------------------------------------------------
# 字段与计划
# ---------------------------------------------------------------------------

def _enum_values(table, name: str) -> set[str]:
    field = table.field(name)
    if field is None:
        return set()
    options = field.get("options")
    if isinstance(options, str):
        try:
            options = json.loads(options)
        except ValueError:
            options = None
    items = options.get("items") if isinstance(options, dict) else options
    if not isinstance(items, list):
        return set()
    return {
        str(item.get("value"))
        for item in items
        if isinstance(item, dict) and item.get("value") is not None
    }


def _field_options(field: dict) -> dict:
    options = field.get("options")
    if isinstance(options, str):
        try:
            options = json.loads(options)
        except ValueError:
            options = None
    return options if isinstance(options, dict) else {}


def _required_missing(table, values: dict) -> list[str]:
    """按字段 metadata 的 required 约束预检；真实模板的约束不能被漏掉。"""
    missing: list[str] = []
    for name, field in table.fields.items():
        options = _field_options(field)
        constraints = options.get("constraints")
        if not isinstance(constraints, dict) or not constraints.get("required"):
            continue
        field_id = field.get("id")
        if values.get(field_id) in (None, "", []):
            if "default" in options:
                continue
            missing.append(name)
    return missing


def _preflight_required(tables: dict, entry_: dict) -> None:
    write = entry_.get("write")
    if not write:
        return
    table = tables.get(write["table"])
    if table is None:
        return
    if write["op"] == "create":
        values = dict(write["values"])
    else:
        values = {**table.rows.get(write["row_id"], {}), **write["values"]}
    missing = _required_missing(table, values)
    if missing:
        raise SkillFailure(
            "必填字段缺失（引擎会拒绝）：" + "、".join(missing)
            + "；请在输入中补齐或先同步字段约束"
        )


def _text(item: dict, key: str) -> str | None:
    value = item.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise SkillFailure(f"{key} 必须是字符串")
    value = value.strip()
    return value or None


def _row_baseline(table, row_id: str) -> str | None:
    """R05：目标行预览时原值摘要；用于确认单绑定与批写前再核对。"""
    if table is None or not table.row_exists(row_id):
        return None
    raw = table.rows.get(row_id) or {}
    encoded = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _field_value(table, name: str, value: object) -> object:
    """按字段类型转换关系值：relation 写数组，其余按标量。"""
    field = table.field(name)
    if field is not None and field.get("type") == "relation":
        if isinstance(value, list):
            return value
        return [value] if value not in (None, "") else []
    return value


def _merge_text(old: str | None, new: str | None) -> str | None:
    old_text = (old or "").strip()
    new_text = (new or "").strip()
    if not new_text:
        return old_text or None
    if not old_text:
        return new_text
    if new_text in old_text:
        return old_text
    return old_text + "\n" + new_text


def _merge_relation(old: object, new: list[str]) -> list[str]:
    base = old if isinstance(old, list) else ([old] if isinstance(old, str) and old else [])
    out = [str(item) for item in base if isinstance(item, str)]
    for item in new:
        if item not in out:
            out.append(item)
    return out


def _classify_requirement(specs: list[str], indep, forced: str | None) -> str:
    if forced:
        if forced not in KINDS:
            raise SkillFailure(f"未知分派结果：{forced}")
        return forced
    if not specs:
        return "new_spec"
    if len(specs) > 1:
        return "cross"
    state = indep.value(specs[0], _dev_field(indep, "验收状态"))
    return "change" if state == _dev_done(indep, "accepted") else "in_place"


def classify(indep, specs: list[str], forced: str | None) -> str:
    """兼容旧调用：按需求分派规则给出 in_place/change/cross/new_spec/out_of_board。"""
    return _classify_requirement(specs, indep, forced)


def _requirement_plan(item: dict, tables: dict, reserved: set[tuple[str, str]]) -> dict:
    index = item["_index"]
    indep, dep = tables["indep"], tables["dep"]
    clause = _text(item, "clause")
    if not clause:
        raise SkillFailure("需求登记必须给出 clause（条款原文）")
    specs = list(dict.fromkeys(_as_list(item.get("specs"))))
    for spec_id in specs:
        if not indep.row_exists(spec_id):
            raise SkillFailure(f"规格「{spec_id}」不存在，无法作为登记依据")
    kind = _classify_requirement(specs, indep, item.get("kind"))
    target_id = _text(item, "id")
    confirmation = {
        "type": "requirement",
        "classification": kind,
        "clause": clause,
        "specs": specs,
    }

    if kind == "out_of_board":
        return {
            "item": index,
            "type": "requirement",
            "classification": kind,
            "action": "none",
            "confirmation": {**confirmation, "action": "no_write", "note": "不进看板，只记版本变更说明"},
        }

    if kind in ("change", "cross"):
        for spec_id in specs:
            state_field = _dev_field(indep, "验收状态")
            state = indep.value(spec_id, state_field)
            if state != _dev_done(indep, "accepted"):
                raise SkillFailure(
                    f"规格「{spec_id}」尚未完成（{state_field}={state}），不能登记依赖需求；"
                    "未完成时按 in_place 直接改规格"
                )
        if not target_id:
            raise SkillFailure("依赖需求必须指定 id（形如 DEP-07-BR）")
        if dep.row_exists(target_id):
            raise SkillFailure(f"依赖需求「{target_id}」已存在，登记不会复用既有行")
        if ("dep", target_id) in reserved:
            raise SkillFailure(f"本批登记里依赖需求「{target_id}」重复")
        impact = _text(item, "impact")
        affected = _text(item, "affected")
        if not impact:
            raise SkillFailure("依赖需求必须给出 impact（影响面）")
        if not affected:
            raise SkillFailure("依赖需求必须给出 affected（受影响条款）")
        dep_field = _dev_field(dep, "回归状态")
        dep_default = "pending" if _is_dual(dep) else "todo"
        values = {
            dep.fid("编号"): target_id,
            dep.fid("条款"): clause,
            dep.fid("关联的独立规格需求"): specs,
            dep.fid("影响面"): impact,
            dep.fid(dep_field): dep_default,
        }
        if _is_dual(dep) and dep.fid("测试状态", required=False):
            values[dep.fid("测试状态")] = "pending"
        affected_id = dep.fid("受影响条款", required=False)
        if affected_id:
            values[affected_id] = affected
        reserved.add(("dep", target_id))
        expected = {
            "编号": target_id,
            "条款": clause,
            "关联的独立规格需求": specs,
            "影响面": impact,
            dep_field: dep_default,
        }
        return {
            "item": index,
            "type": "requirement",
            "classification": kind,
            "action": "create",
            "table": "dep",
            "id": target_id,
            "confirmation": {
                **confirmation,
                "action": "create",
                "target": f"依赖需求/{target_id}",
                "impact": impact,
                "affected": affected,
            },
            "write": {"op": "create", "table": "dep", "row_id": target_id, "values": values, "expected": expected},
        }

    if kind == "new_spec":
        if not target_id:
            raise SkillFailure("独立需求必须指定 id（形如 083-AR）")
        if indep.row_exists(target_id):
            raise SkillFailure(f"独立需求「{target_id}」已存在，登记不会复用既有行")
        if ("indep", target_id) in reserved:
            raise SkillFailure(f"本批登记里独立需求「{target_id}」重复")
        values = {
            indep.fid("编号"): target_id,
            indep.fid("条款"): clause,
        }
        # 真实 board@5 模板要求 speckit-implement状态 必填；新需求登记时
        # 所有 speckit 阶段先置 todo，验收状态置 pending，后续再由 dev-plan
        # / dev-implement 推进。必填约束和默认值都由字段 metadata 驱动。
        for stage in NEW_SPEC_STAGES:
            stage_id = indep.fid(stage, required=False)
            if stage_id is not None:
                values[stage_id] = "todo"
        dir_id = indep.fid("规格目录", required=False)
        if dir_id and _text(item, "dir"):
            values[dir_id] = _text(item, "dir")
        dev_field = _dev_field(indep, "验收状态")
        acceptance_id = indep.fid(dev_field, required=False)
        if acceptance_id:
            values[acceptance_id] = "pending"
        if _is_dual(indep) and indep.fid("测试状态", required=False):
            values[indep.fid("测试状态")] = "pending"
        reserved.add(("indep", target_id))
        expected = {"编号": target_id, "条款": clause, dev_field: "pending"}
        return {
            "item": index,
            "type": "requirement",
            "classification": kind,
            "action": "create",
            "table": "indep",
            "id": target_id,
            "confirmation": {
                **confirmation,
                "action": "create",
                "target": f"独立需求/{target_id}",
                "dir": _text(item, "dir"),
            },
            "write": {"op": "create", "table": "indep", "row_id": target_id, "values": values, "expected": expected},
        }

    # in_place
    if len(specs) != 1:
        raise SkillFailure("in_place 必须且只能给一份 --spec")
    spec_id = specs[0]
    state_field = _dev_field(indep, "验收状态")
    state = indep.value(spec_id, state_field)
    if state == _dev_done(indep, "accepted"):
        raise SkillFailure(
            f"规格「{spec_id}」已验收，改条款应登记依赖需求（change），不能 in_place 修改已验收规格"
        )
    values = {indep.fid("条款"): clause}
    expected = {"条款": clause}
    baseline = _row_baseline(indep, spec_id)
    return {
        "item": index,
        "type": "requirement",
        "classification": kind,
        "action": "update",
        "table": "indep",
        "id": spec_id,
        "confirmation": {
            **confirmation,
            "action": "update",
            "target": f"独立需求/{spec_id}",
            "baseline": baseline,
        },
        "precondition": {"table": "indep", "row_id": spec_id, "baseline": baseline},
        "write": {"op": "update", "table": "indep", "row_id": spec_id, "values": values, "expected": expected},
    }


def _next_bug_id(bug, found_version: str, reserved: set[tuple[str, str]]) -> str:
    prefix = f"BUG-{found_version}-"
    used = {
        row_id for row_id in bug.rows
        if row_id.startswith(prefix)
    } | {row_id for table, row_id in reserved if table == "bug"}
    index = 1
    while f"{prefix}{index:02d}" in used:
        index += 1
    return f"{prefix}{index:02d}"


SEMVER_RE = re.compile(r"^v?(\d+(?:\.\d+){2,})(?:[-+][0-9A-Za-z._-]+)?$")
COMPLETED_STAGES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试")
LAST_STAGE = "测试验收"


def _semver_key(version: str) -> tuple[int, ...] | None:
    match = SEMVER_RE.match(str(version or "").strip())
    return tuple(int(part) for part in match.group(1).split(".")) if match else None


def _default_found_version(ver) -> str | None:
    """最新已完成版本：前五灯done、最后一灯done/failed；不按发布状态过滤；版本号最大。"""
    if any(ver.fid(name, required=False) is None for name in (*COMPLETED_STAGES, LAST_STAGE)):
        return None
    candidates: list[tuple[tuple[int, ...], str]] = []
    for version_id in list(ver.rows.keys()):
        key = _semver_key(version_id)
        if key is None:
            continue
        if not all(ver.value(version_id, name) == "done" for name in COMPLETED_STAGES):
            continue
        if ver.value(version_id, LAST_STAGE) not in ("done", "failed"):
            continue
        candidates.append((key, version_id))
    if not candidates:
        return None
    return max(candidates)[1]


def _version_bug_effect(ver, found_version: str) -> dict | None:
    """DEP-25-BR：新 bug 命中发现版本时触发版本处置。

    版本表有「本版发现」时，无论⑥测试验收处于 todo/doing/failed/done，
    登记后都应按规则转⑥failed+发布状态dropped并写关闭理由/时间。
    旧契约缺该字段时保留 094 语义（仅⑥=done 触发）。
    """
    if ver.fid(LAST_STAGE, required=False) is None:
        return None
    if ver.fid("发布状态", required=False) is None:
        return None
    if ver.fid("本版发现", required=False) is None:
        if ver.value(found_version, LAST_STAGE, default=None) != "done":
            return None
    return {
        "version": found_version,
        "test_accept": "failed",
        "release_status": "dropped",
    }


def _version_disposed(ver, version: str) -> bool:
    """版本是否已完成缺陷处置（failed/dropped 且已有 close 字段不缺失）。"""
    if ver.value(version, "发布状态", default=None) != "dropped":
        return False
    if ver.value(version, "测试验收", default=None) != "failed":
        return False
    for name in ("关闭理由", "关闭时间"):
        if ver.fid(name, required=False) is not None and not ver.value(version, name, default=None):
            return False
    return True


def _release_script() -> Path:
    """定位独立skill tf-release 脚本；tf-register 内部调用它执行版本转红/废弃。"""
    candidates: list[Path] = []
    skills_dir = os.environ.get("TF_SKILLS_DIR")
    if skills_dir:
        candidates.append(Path(skills_dir) / "tf-release" / "scripts" / "tf_release.py")
    candidates.append(Path(__file__).resolve().parents[2] / "tf-release" / "scripts" / "tf_release.py")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SkillFailure("tf-register需要内部调用 tf-release，但找不到其脚本；请先安装/放置该skill")


def _invoke_release_drop_for_bug(client, version: str, reason: str) -> dict:
    """内部调用 tf-release --drop-for-bug：本版发现非空版本转⑥failed+dropped。"""
    script = _release_script()
    env = os.environ.copy()
    env["TF_BASE"] = client.base
    env["TF_PROJECT"] = client.project
    env["TF_AGENT"] = client.agent
    env["TF_ORIGIN"] = client.origin
    env["TF_API_KEY"] = getattr(client, "_api_key", "") or ""
    cmd = [
        sys.executable, str(script),
        "--base", client.base, "--project", client.project, "--agent", client.agent,
        "--version", version, "--drop-for-bug", "--reason", reason, "--apply",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120, check=False)
    except OSError as exc:
        raise SkillFailure(f"内部调用 tf-release 转红/废弃版本失败：{exc}") from exc
    raw = (proc.stdout or "").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get("result") != "success":
        detail = payload.get("errors") if isinstance(payload, dict) else None
        if not detail:
            detail = (proc.stderr or raw or "无输出")[-600:]
        raise SkillFailure(f"内部调用 tf-release 转红/废弃版本失败：{detail}")
    return payload


def _bug_plan(item: dict, tables: dict, reserved: set[tuple[str, str]]) -> dict:  # P30：默认发现版本+版本影响
    index = item["_index"]
    bug, ver = tables["bug"], tables["ver"]
    source_values = _enum_values(bug, "来源")
    severity_values = _enum_values(bug, "严重度")
    if "test" not in source_values or "manual" not in source_values:
        raise SkillFailure("P9：缺陷来源枚举尚未收口为 test/manual；请先同步契约与字段")
    existing_id = _text(item, "existing_bug_id")
    evidence = _text(item, "evidence")

    if existing_id:
        if not bug.row_exists(existing_id):
            raise SkillFailure(f"P10：已有缺陷「{existing_id}」不存在")
        if not evidence:
            raise SkillFailure("P10：追加已有缺陷必须给出 evidence（追加说明）")
        old_evidence = bug.value(existing_id, "证据", default="") or ""
        merged_evidence = _merge_text(str(old_evidence), evidence)
        updates: dict[str, object] = {}
        expected: dict[str, object] = {}
        evidence_id = bug.fid("证据")
        if merged_evidence != old_evidence:
            updates[evidence_id] = merged_evidence
            expected["证据"] = merged_evidence
        cases = list(dict.fromkeys(_as_list(item.get("cases"))))
        specs = list(dict.fromkeys(_as_list(item.get("specs"))))
        _validate_bug_cases(tables, cases)
        if specs:
            field_id = bug.fid("关联规格", required=False)
            if field_id is None:
                raise SkillFailure("缺陷表缺少字段「关联规格」，无法写入关联")
            old = bug.value(existing_id, "关联规格", default=[])
            merged = _merge_relation(old, specs)
            if merged != _merge_relation(old, []):
                updates[field_id] = merged
                expected["关联规格"] = merged
        if not updates and not cases:
            raise SkillFailure("P10：追加内容与已有缺陷证据/关联完全一致，没有可写入的变化")
        found = bug.value(existing_id, "发现版本号", default=None)
        if isinstance(found, list):
            found = found[0] if found else None
        baseline = _row_baseline(bug, existing_id)
        return {
            "item": index,
            "type": "bug",
            "action": "append",
            "table": "bug",
            "id": existing_id,
            "confirmation": {
                "type": "bug",
                "action": "append",
                "target": f"缺陷/{existing_id}",
                "evidence": evidence,
                "found_version": found,
                "specs": specs,
                "baseline": baseline,
                "note": "不新建行、不改首次发现版本与标题/来源/严重度/状态；用例不进入确认单",
            },
            "precondition": {"table": "bug", "row_id": existing_id, "baseline": baseline},
            "case_link": cases,
            "write": {"op": "update", "table": "bug", "row_id": existing_id, "values": updates, "expected": expected} if updates else None,
        }

    missing = []
    for label, key in (
        ("标题", "title"), ("严重度", "severity"), ("来源", "source"),
        ("证据", "evidence"),
    ):
        value = _text(item, key)
        if not value:
            missing.append(label)
    if missing:
        raise SkillFailure("P9：bug登记缺少必填字段：" + "、".join(missing))
    title = _text(item, "title")
    severity = _text(item, "severity")
    source = _text(item, "source")
    found_version = _text(item, "found_version")
    found_source = "explicit"
    if not found_version:
        found_version = _default_found_version(ver)
        found_source = "default_latest_completed"
        if not found_version:
            raise SkillFailure(
                "P9：未指定发现版本，且没有已完成版本（前五灯done、最后一灯done/failed）；"
                "请显式给 --found-version"
            )
    assert title and severity and source and found_version and evidence
    if source not in ("test", "manual"):
        raise SkillFailure("P9：bug来源只能是 test（测试发现）或 manual（手工登记）")
    if source not in source_values:
        raise SkillFailure(f"P9：缺陷表来源枚举不支持 {source}")
    if severity not in severity_values:
        raise SkillFailure(f"P9：严重度不在缺陷表枚举内：{severity}")
    if not ver.row_exists(found_version):
        raise SkillFailure(f"P9：发现版本「{found_version}」不存在；请先确认版本号")
    effect = _version_bug_effect(ver, found_version)
    input_status = _text(item, "status")
    expected_open = "pending" if _is_dual(bug) else "open"
    if input_status and input_status != expected_open:
        raise SkillFailure(f"P9：新登记bug的状态只能是 {expected_open}")
    explicit_id = _text(item, "id")
    bug_id = explicit_id or _next_bug_id(bug, found_version, reserved)
    cases = list(dict.fromkeys(_as_list(item.get("cases"))))
    specs = list(dict.fromkeys(_as_list(item.get("specs"))))
    if specs:
        missing_specs = [s for s in specs if not tables["indep"].row_exists(s)]
        if missing_specs:
            raise SkillFailure("关联规格不存在：" + "、".join(missing_specs))
    _validate_bug_cases(tables, cases)
    bug_field = _dev_field(bug, "状态")
    bug_initial = "pending" if _is_dual(bug) else "open"
    values = {
        bug.fid("编号"): bug_id,
        bug.fid("标题"): title,
        bug.fid(bug_field): bug_initial,
        bug.fid("严重度"): severity,
        bug.fid("来源"): source,
        bug.fid("发现版本号"): _field_value(bug, "发现版本号", found_version),
        bug.fid("证据"): evidence,
    }
    if _is_dual(bug) and bug.fid("测试状态", required=False):
        values[bug.fid("测试状态")] = "pending"
    expected: dict[str, object] = {
        "编号": bug_id, "标题": title, bug_field: bug_initial,
        "严重度": severity, "来源": source,
        "发现版本号": _field_value(bug, "发现版本号", found_version),
        "证据": evidence,
    }
    for name, values_list in (("关联规格", specs),):
        if not values_list:
            continue
        field_id = bug.fid(name, required=False)
        if field_id is None:
            raise SkillFailure(f"缺陷表缺少字段「{name}」，无法写入关联")
        values[field_id] = values_list
        expected[name] = values_list
    owner = _text(item, "owner")
    owner_id = bug.fid("负责人", required=False)
    if owner and owner_id:
        values[owner_id] = owner
        expected["负责人"] = owner
    # R-REL-010：未显式给编号的重试先按同内容查找已登记 Bug，避免重复登记。
    if not explicit_id and not bug.row_exists(bug_id):
        for existing_candidate in sorted(bug.rows):
            if all(
                label == "编号"
                or same_value(bug.value(existing_candidate, label, default=None), desired)
                for label, desired in expected.items()
            ):
                bug_id = existing_candidate
                expected["编号"] = bug_id
                values[bug.fid("编号")] = bug_id
                break
    if ("bug", bug_id) in reserved:
        raise SkillFailure(f"P9：本批登记里缺陷「{bug_id}」重复")
    reserved.add(("bug", bug_id))
    version_precondition = {
        "version": found_version,
        "baseline": _row_baseline(ver, found_version),
    }
    # R-REL-010：前次登记已写入 Bug 但后续用例关联/版本处置失败时，
    # 按 Bug 编号回读并核对字段；一致则只补未完成步骤，不复用错行。
    if bug.row_exists(bug_id):
        mismatches = []
        for label, desired in expected.items():
            actual = bug.value(bug_id, label, default=None)
            if not same_value(actual, desired):
                mismatches.append(label)
        if mismatches:
            raise SkillFailure(
                f"P9：缺陷「{bug_id}」已存在但字段不一致（{'、'.join(mismatches)}）；"
                "如需追加证据请用 --existing-bug-id"
            )
        existing_cases = _as_list(bug.relation(bug_id, "关联用例")) if bug.fid("关联用例", required=False) else []
        return {
            "item": index,
            "type": "bug",
            "action": "reconcile",
            "table": "bug",
            "id": bug_id,
            "reconcile": {"bug_id": bug_id, "existing_cases": existing_cases},
            "confirmation": {
                "type": "bug",
                "action": "reconcile",
                "target": f"缺陷/{bug_id}",
                "title": title,
                "severity": severity,
                "source": source,
                "found_version": found_version,
                "found_version_source": found_source,
                "version_effect": effect,
                "evidence": evidence,
                "specs": specs,
                "owner": owner,
                "note": "缺陷已登记且字段一致；按回执只补用例关联与版本处置未完成步骤",
            },
            "version_precondition": version_precondition,
            "case_link": cases,
            "version_effect": effect,
            "write": None,
        }
    return {
        "item": index,
        "type": "bug",
        "action": "create",
        "table": "bug",
        "id": bug_id,
        "confirmation": {
            "type": "bug",
            "action": "create",
            "target": f"缺陷/{bug_id}",
            "title": title,
            "severity": severity,
            "source": source,
            "found_version": found_version,
            "found_version_source": found_source,
            "version_effect": effect,
            "evidence": evidence,
            "specs": specs,
            "owner": owner,
        },
        "version_precondition": version_precondition,
        "case_link": cases,
        "version_effect": effect,
        "write": {"op": "create", "table": "bug", "row_id": bug_id, "values": values, "expected": expected},
    }


def build_plan(client, raw_items: list[dict]) -> dict:  # P36：确认单绑定行基线/同批同目标预检
    """校验一批登记项并生成确认单；不写看板。可被其他技能导入调用。"""
    tables = {
        "ver": client.table("ver"),
        "indep": client.table("indep"),
        "dep": client.table("dep"),
        "bug": client.table("bug"),
    }
    tables["ver"].require(["版本号"])
    for key in ("indep", "dep", "bug"):
        tables[key].require(["编号"])
    try:
        tables["case"] = client.table("case")
    except SkillFailure:
        tables["case"] = None
    tables["indep"].require(["编号", "条款", _dev_field(tables["indep"], "验收状态")])
    tables["bug"].require(["编号", "标题", _dev_field(tables["bug"], "状态"), "严重度", "来源", "发现版本号", "证据"])
    reserved: set[tuple[str, str]] = set()
    planned: list[dict] = []
    errors: list[str] = []
    for position, raw in enumerate(raw_items, start=1):
        try:
            item = _normalize_item(raw, position)
            if item["type"] == "bug":
                entry_ = _bug_plan(item, tables, reserved)
            else:
                entry_ = _requirement_plan(item, tables, reserved)
            _preflight_required(tables, entry_)
            planned.append(entry_)
        except SkillFailure as exc:
            errors.append(f"第 {position} 项：{exc}")
    seen_updates: dict[tuple[str, str], int] = {}
    for entry_ in planned:
        write = entry_.get("write")
        if not write or write.get("op") != "update":
            continue
        key = (str(write.get("table")), str(write.get("row_id")))
        if key in seen_updates:
            errors.append(
                f"第 {entry_['item']} 项与第 {seen_updates[key]} 项对同一目标 {key[0]}/{key[1]} 重复更新；"
                "同一批同目标只允许一次（请合并证据或分两次确认），整批不写入"
            )
        else:
            seen_updates[key] = entry_["item"]
    digest_source = json.dumps(
        [
            {"confirmation": item["confirmation"], "version_precondition": item.get("version_precondition")}
            for item in planned
        ],
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    confirmation_id = hashlib.sha256(digest_source.encode("utf-8")).hexdigest()[:12]
    return {"items": planned, "errors": errors, "confirmation_id": confirmation_id}


def apply_plan(client, plan: dict, report: Report, *, confirm: str | None = None) -> list[dict]:
    """写入已确认的登记单；写入前必须已通过 build_plan 预检。"""
    if plan.get("errors"):
        raise SkillFailure("确认单预检未通过：" + "；".join(plan["errors"]))
    expected_id = plan.get("confirmation_id")
    if not confirm:
        raise SkillFailure("P8：写入前必须带上预览生成的 confirmation_id（--confirm）")
    if confirm != expected_id:
        raise SkillFailure(
            "P8：确认号与当前登记清单不一致；输入或看板状态已变化，请重新预览并让用户确认"
        )
    write_entries = [entry_ for entry_ in plan["items"] if entry_.get("write")]
    for entry_ in plan["items"]:
        vpre = entry_.get("version_precondition")
        if not vpre:
            continue
        fresh_ver = client.table("ver", refresh=True)
        if not fresh_ver.row_exists(vpre["version"]):
            raise SkillFailure(
                f"确认单已过期：版本/{vpre['version']} 在预览后不存在；请重新预览"
            )
        current = _row_baseline(fresh_ver, vpre["version"])
        if current != vpre["baseline"]:
            raise SkillFailure(
                f"确认单已过期：版本/{vpre['version']} 在预览后已变化；"
                "请重新预览并让用户确认，本次未写入任何行"
            )
    if write_entries:
        for entry_ in write_entries:
            precondition = entry_.get("precondition")
            if not precondition or precondition.get("baseline") is None:
                continue
            fresh = client.table(precondition["table"], refresh=True)
            current = _row_baseline(fresh, precondition["row_id"])
            if current != precondition["baseline"]:
                raise SkillFailure(
                    f"确认单已过期：{precondition['table']}/{precondition['row_id']} 在预览后已变化；"
                    "请重新预览并让用户确认，本次未写入任何行"
                )
        operations = []
        for entry_ in write_entries:
            write = entry_["write"]
            operations.append({
                "op": write["op"],
                "table_id": client.table(write["table"]).table_id,
                "row_id": write["row_id"],
                "values": write["values"],
            })
        resp = client._request("POST", "/api/agent/tables/batch", {"operations": operations})
        if resp["state"] != "success":
            raise SkillFailure(
                f"批写入失败，整批未写入：{error_text(resp)}",
                state=resp["state"],
            )
        # 批写事务已提交；逐项回读核对，避免把服务端 success 当作事实。
        for entry_ in write_entries:
            write = entry_["write"]
            checked = client.verify_row(write["table"], write["row_id"], write["expected"])
            if not checked.get("ok"):
                raise SkillFailure(
                    f"第 {entry_['item']} 项写入后回读不一致：{checked.get('error') or '字段值不匹配'}",
                    state="unknown" if checked.get("unknown") else "failed",
                )
    # 086/095：bug.关联用例不在登记批写里直接写，统一内部调用独立skill。
    # manual来源新bug且未带已有cases时，先按tf-create-case创建来源bug验证用例，再关联。
    internal_calls: list[dict] = []
    bug_table = client.table("bug", refresh=True) if any(
        entry_.get("type") == "bug" for entry_ in plan["items"]
    ) else None
    for entry_ in plan["items"]:
        if entry_.get("type") != "bug":
            continue
        bug_id = entry_.get("id")
        if not bug_id:
            raise SkillFailure("内部错误：bug登记项缺少缺陷编号")
        existing_cases = (
            _as_list(bug_table.relation(bug_id, "关联用例"))
            if bug_table is not None and bug_table.row_exists(bug_id)
            and bug_table.fid("关联用例", required=False)
            else []
        )
        if existing_cases:
            # 中断恢复：回读 Bug 已关联用例，不重复创建/重复关联。
            entry_["case_link"] = list(dict.fromkeys([*existing_cases, *(entry_.get("case_link") or [])]))
        if entry_.get("action") == "reconcile":
            continue
        conf = entry_.get("confirmation") or {}
        if conf.get("source") != "manual" or (entry_.get("case_link") or []):
            continue
        created = _invoke_create_case(
            client, bug_id, str(conf.get("title") or ""), str(conf.get("evidence") or "")
        )
        cases_payload = created.get("cases") or []
        case_id = None
        if cases_payload and isinstance(cases_payload[0], dict):
            case_id = cases_payload[0].get("case_id")
        if not case_id:
            raise SkillFailure("内部调用 tf-create-case 未返回验证用例编号")
        entry_["case_link"] = [str(case_id)]
        internal_calls.append({
            "skill": "tf-create-case", "bug": bug_id, "case": str(case_id),
            "result": created.get("result"), "counts": created.get("counts"),
        })
    for entry_ in plan["items"]:
        cases = entry_.get("case_link") or []
        if not cases:
            continue
        bug_id = entry_.get("id")
        if not bug_id:
            raise SkillFailure("内部错误：bug登记项缺少缺陷编号")
        linked = (
            _as_list(bug_table.relation(bug_id, "关联用例"))
            if bug_table is not None and bug_table.row_exists(bug_id)
            and bug_table.fid("关联用例", required=False)
            else []
        )
        missing_cases = [case_id for case_id in cases if case_id not in linked]
        if not missing_cases:
            report.check(f"缺陷 {bug_id} 关联用例已存在", True, "回读一致，跳过重复关联")
            continue
        payload = _invoke_bug_link_case(client, bug_id, missing_cases)
        internal_calls.append({
            "skill": "tf-bug-link-case", "bug": bug_id, "cases": missing_cases,
            "result": payload.get("result"), "counts": payload.get("counts"),
        })
    if internal_calls:
        report.note("internal_calls", internal_calls)
    # 094/095 + DEP-25-BR：新bug登记后，只要发现版本「本版发现」非空，
    # ⑥不得为 done，统一转 failed、发布状态 dropped 并留关闭理由/时间；按版本聚合只处置一次。
    # R-REL-010：中途失败时保留已登记 Bug/关联用例，重试先回读版本回执只补未完成处置。
    version_effects: list[dict] = []
    version_table = client.table("ver", refresh=True) if any(
        entry_.get("type") == "bug" and entry_.get("action") in ("create", "reconcile")
        for entry_ in plan["items"]
    ) else None
    effect_groups: dict[str, list[dict]] = {}
    for entry_ in plan["items"]:
        if entry_.get("type") != "bug" or entry_.get("action") not in ("create", "reconcile"):
            continue
        effect = entry_.get("version_effect")
        if not effect:
            continue
        effect_groups.setdefault(effect["version"], []).append(entry_)
    for version, entries in effect_groups.items():
        bug_ids = [entry_.get("id") or "-" for entry_ in entries]
        bug_id = bug_ids[0]
        if version_table is not None and _version_disposed(version_table, version):
            version_effects.append({
                "bug": bug_id, "bugs": bug_ids, "version": version, "result": "success",
                "changed": False, "reconciled": True,
                "note": "版本已转红/废弃，回读一致，跳过重复处置",
            })
            report.write(
                f"ver/{version}", "测试验收/发布状态", "failed/dropped",
                "skipped", 200, None,
            )
            continue
        titles = [
            (entry_.get("confirmation") or {}).get("title") or ""
            for entry_ in entries
        ]
        title_text = "、".join(
            f"{bid}：{title}" for bid, title in zip(bug_ids, titles) if title
        )
        reason = (
            f"发现缺陷 {title_text or '、'.join(bug_ids)}；"
            "本版发现非空，测试验收转failed、版本废弃"
        )
        try:
            payload = _invoke_release_drop_for_bug(client, version, reason)
        except SkillFailure as exc:
            version_effects.append({
                "bug": bug_id, "bugs": bug_ids, "version": version, "result": "failed",
                "pending_reconcile": True, "error": str(exc)[:500],
            })
            report.note("version_effects", version_effects)
            report.check(
                f"版本处置待对账 {version}", False,
                f"缺陷 {'、'.join(bug_ids)} 已登记且用例关联已保留；重试按回执只补版本处置：{exc}",
            )
            raise SkillFailure(
                f"缺陷 {'、'.join(bug_ids)} 已登记、用例关联已保留；版本 {version} 处置失败，"
                f"重试会先回读回执只补未完成步骤：{exc}",
                state=getattr(exc, "state", "failed"),
            ) from exc
        effect_payload = payload.get("bug_found_effect") or {}
        version_effects.append({
            "bug": bug_id, "bugs": bug_ids, "version": version,
            "result": payload.get("result"), "changed": effect_payload.get("changed"),
            "fields": effect_payload.get("fields"),
        })
        report.write(
            f"ver/{version}", "测试验收/发布状态", "failed/dropped",
            "success", 200, None,
        )
    if version_effects:
        report.note("version_effects", version_effects)
    results: list[dict] = []
    for entry_ in plan["items"]:
        item_no = entry_["item"]
        write = entry_.get("write")
        cases = entry_.get("case_link") or []
        if not write:
            if entry_.get("action") == "reconcile":
                bug_id = entry_.get("id")
                report.write(
                    f"bug/{bug_id}", "reconcile", "已存在，按回执补未完成步骤",
                    "success", 200, None,
                )
                results.append({
                    "item": item_no, "target": f"bug/{bug_id}", "table": "bug",
                    "row_id": bug_id, "action": "reconcile", "state": "success",
                })
                continue
            if cases:
                bug_id = entry_.get("id")
                report.write(f"bug/{bug_id}", "link_cases", "、".join(cases), "success", 200, None)
                results.append({
                    "item": item_no, "target": f"bug/{bug_id}", "table": "bug",
                    "row_id": bug_id, "action": "link_cases", "state": "success",
                })
                continue
            report.write(
                f"requirement/{entry_.get('confirmation', {}).get('target', item_no)}",
                "out_of_board", "no_write", "skipped",
            )
            results.append({"item": item_no, "action": "none", "state": "success"})
            continue
        target = f"{write['table']}/{write['row_id']}"
        report.write(
            target, entry_["action"], entry_["confirmation"].get("title") or entry_["confirmation"].get("clause") or "",
            "success", 200, None,
        )
        if cases:
            report.write(f"bug/{entry_.get('id')}", "link_cases", "、".join(cases), "success", 200, None)
        results.append({
            "item": item_no, "target": target, "table": write["table"],
            "row_id": write["row_id"], "action": entry_["action"], "state": "success",
        })
    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(args: argparse.Namespace, report: Report) -> None:  # P17：bug登记内部调用用例能力，不直接写关联用例
    apply = bool(args.apply) and not bool(args.dry_run)
    report.data["mode"] = "apply" if apply else "preview"
    raw_items = _items_from_args(args)
    client = make_client(args, ALLOWED)
    plan = build_plan(client, raw_items)
    report.note("confirmation", [entry_["confirmation"] for entry_ in plan["items"]])
    report.note("confirmation_id", plan["confirmation_id"])
    report.note("classification", [entry_.get("classification") for entry_ in plan["items"] if entry_.get("classification")])
    effects = [entry_.get("version_effect") for entry_ in plan["items"] if entry_.get("version_effect")]
    if effects:
        report.note("version_effects", effects)
    report.count(
        items=len(raw_items),
        requirements=sum(1 for item in plan["items"] if item["type"] == "requirement"),
        bugs=sum(1 for item in plan["items"] if item["type"] == "bug"),
        writes=sum(1 for item in plan["items"] if item.get("write")),
    )
    for entry_ in plan["items"]:
        report.check(
            f"第 {entry_['item']} 项",
            True,
            f"{entry_['type']} / {entry_.get('classification') or entry_['action']} -> "
            f"{entry_.get('confirmation', {}).get('target', entry_.get('confirmation', {}).get('action'))}",
        )
    if plan["errors"]:
        for error in plan["errors"]:
            report.check("预检项", False, error)
        raise SkillFailure("确认单预检未通过：" + "；".join(plan["errors"]))
    if not apply:
        plan_items = [
            {"item": item["item"], "action": item["action"], "target": item["confirmation"].get("target")}
            for item in plan["items"]
        ]
        report.note(
            "next_step",
            "把 confirmation 列表交给用户确认；用户可修改后重新预览，"
            f"确认后带 --apply --confirm {plan['confirmation_id']} 写入",
        )
        report.note("planned", plan_items)
        report.finish("success")
        return
    if not args.confirm:
        raise SkillFailure("P8：写入前必须带上预览生成的 confirmation_id（--confirm）")
    results = apply_plan(client, plan, report, confirm=args.confirm)
    report.note("applied", results)
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-register", build_parser(), main))
