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
- 已有 bug 编号只追加证据与可选关联，保留首次发现版本和其余字段；预览/apply 回执通过
  next_steps/steps 给出测试主体后续收口指引（缺陷测试结论经 tf-test-check 受管入口登记
  failed/passed、版本测试验收结论与必要版本处置、责任角色/条件/恢复入口），追加本身不得
  自动改缺陷测试状态或版本结论；后续步骤未完成不宣称整体收口完成。
- 需求／bug 判定与写入只有一套实现：``build_plan`` / ``apply_plan`` 可被其他
  技能作为子函数导入调用。

156-AR/157-AR：
- 预览确认单含后续步骤角色/凭据/条件（next_steps/caller/version_baselines）；
  manual 来源验证用例创建与关联由测试主体角色/凭据执行，开发主体不替代。
- 确认号绑定内容、目标、发现版本/版本影响、版本/目标基线快照与操作摘要；
  服务端写事务内复验，冲突整批零写入并保留脱敏失败审计，旧确认永久失效。
- 分步写入/恢复先回读实际状态，只补未完成步骤；不重复缺陷/用例/关联，
  不覆盖首次版本关闭字段；任一必需步骤未完成不报告整体成功。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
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


def _invoke_create_case(
    client, bug_id: str, title: str, evidence: str, *, case_id: str | None = None,
) -> dict:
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
    if case_id:
        item["case_id"] = case_id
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
    parser.add_argument(
        "--existing-bug-id",
        help="已有bug编号：只追加证据与关联，回执给出测试主体后续收口指引（缺陷测试结论/版本验收/责任角色）",
    )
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


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()[:12]


def _operations_digest(operations: list[dict]) -> str:
    normalized = [
        {
            "op": op.get("op"),
            "table_id": op.get("table_id"),
            "row_id": op.get("row_id"),
            "values": op.get("values"),
        }
        for op in operations
        if isinstance(op, dict)
    ]
    return _digest(normalized)


def _request_digest(raw_items: list[dict]) -> str:
    """同一登记请求内容摘要（不含内部序号），用于并发/重试幂等重放核对。"""
    normalized = [
        {k: v for k, v in item.items() if k != "_index"}
        if isinstance(item, dict) else item
        for item in (raw_items or [])
    ]
    return _digest(normalized)


def _confirmation_status(client, confirmation_id: str) -> dict | None:
    """只读查询既有写审计中的确认单状态（不写业务/不产生审计）。"""
    if not confirmation_id:
        return None
    resp = client._request(
        "GET",
        f"/api/agent/projects/{client.project}/confirmations/{confirmation_id}",
    )
    if resp.get("http") == 200 and isinstance(resp.get("payload"), dict):
        data = resp["payload"].get("data")
        if isinstance(data, dict):
            return data
    return None


def _safe_build_plan(client, raw_items: list[dict]) -> dict | None:
    try:
        return build_plan(client, raw_items)
    except SkillFailure:
        return None


def _refresh_step_tables(client, plan: dict | None) -> dict:
    tables: dict = {"bug": None, "ver": None, "case": None}
    if not plan:
        return tables
    if any(entry.get("type") == "bug" for entry in plan.get("items", [])):
        try:
            tables["bug"] = client.table("bug", refresh=True)
        except SkillFailure:
            pass
        try:
            tables["ver"] = client.table("ver", refresh=True)
        except SkillFailure:
            pass
        try:
            tables["case"] = client.table("case", refresh=True)
        except SkillFailure:
            pass
    return tables


def _plan_steps_complete(client, plan: dict | None) -> tuple[bool, dict, list[dict]]:
    if not plan:
        return True, {"bug": None, "ver": None, "case": None}, []
    bug_entries = [entry for entry in plan.get("items", []) if entry.get("type") == "bug"]
    if not bug_entries:
        return True, {"bug": None, "ver": None, "case": None}, []
    caller = _caller_info(client)
    tables = _refresh_step_tables(client, plan)
    reports: list[dict] = []
    complete = True
    for step_entry in bug_entries:
        steps = _steps_for_bug_entry(step_entry, tables, caller, executed=True)
        if any(step.get("status") != "completed" for step in steps):
            complete = False
        reports.append({"entry": step_entry, "steps": steps})
    return complete, tables, reports


def _wait_plan_completion(client, plan: dict | None, timeout: float = 30.0) -> bool:
    if not plan:
        return True
    bug_entries = [entry for entry in plan.get("items", []) if entry.get("type") == "bug"]
    if not bug_entries:
        return True
    deadline = time.time() + timeout
    while True:
        complete, _tables, _reports = _plan_steps_complete(client, plan)
        if complete:
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.1)


def _emit_replayed_success(
    client,
    report: Report,
    confirmation_id: str,
    status: dict,
    raw_items: list[dict] | None,
    plan: dict | None,
    *,
    emit_checks: bool = False,
) -> list[dict]:
    """输出与首次成功一致的可核对幂等成功回执；不执行任何写入/后续步骤。"""
    content = status.get("content") if isinstance(status.get("content"), list) else []
    confirmations: list[dict] = []
    source_content: list[dict] = []
    for item in content:
        if isinstance(item, dict) and isinstance(item.get("confirmation"), dict):
            confirmations.append(item["confirmation"])
            source_content.append(item)
    if not confirmations and plan:
        for entry in plan.get("items", []):
            if isinstance(entry.get("confirmation"), dict):
                confirmations.append(entry["confirmation"])
                source_content.append({
                    "item": entry.get("item"),
                    "type": entry.get("type"),
                    "action": entry.get("action"),
                    "confirmation": entry.get("confirmation"),
                    "version_effect": entry.get("version_effect"),
                })
    report.note("confirmation", confirmations)
    report.note("confirmation_id", confirmation_id)
    classifications = [
        item.get("classification") for item in confirmations if item.get("classification")
    ]
    if classifications:
        report.note("classification", classifications)
    effects = [
        item.get("version_effect") for item in source_content
        if isinstance(item, dict) and item.get("version_effect")
    ]
    if effects:
        report.note("version_effects", effects)
    if raw_items is not None:
        report.count(
            items=len(raw_items),
            requirements=sum(1 for item in raw_items if isinstance(item, dict) and (
                item.get("type") in ("requirement", "req", "需求")
                or (item.get("type") is None and item.get("clause") is not None)
            )),
            bugs=sum(1 for item in raw_items if isinstance(item, dict) and (
                item.get("type") in ("bug", "缺陷")
                or (item.get("type") is None and item.get("clause") is None)
            )),
            writes=sum(1 for item in source_content if item.get("action") not in ("append",)),
        )
    if emit_checks:
        for position, item in enumerate(source_content, start=1):
            conf = item.get("confirmation") if isinstance(item.get("confirmation"), dict) else {}
            report.check(
                f"第 {item.get('item') or position} 项",
                True,
                f"{item.get('type')} / {conf.get('classification') or item.get('action')} -> "
                f"{conf.get('target', item.get('action'))}",
            )

    if plan:
        # 并发 race 中首个真实写入方可能仍在补建例/关联；等待其完成后再输出一致回执。
        _wait_plan_completion(client, plan)
    _emit_steps_for_replay(client, report, plan)
    results: list[dict] = []
    for position, item in enumerate(source_content, start=1):
        conf = item.get("confirmation") if isinstance(item.get("confirmation"), dict) else {}
        item_type = str(item.get("type") or "")
        action = item.get("action") or conf.get("action")
        target_text = str(conf.get("target") or "")
        row_id = target_text.split("/", 1)[1] if "/" in target_text else target_text
        table = {"bug": "bug", "requirement": "indep"}.get(item_type, item_type or "unknown")
        if item_type == "requirement":
            if target_text.startswith("依赖需求/"):
                table = "dep"
            elif target_text.startswith("独立需求/"):
                table = "indep"
        target = f"{table}/{row_id}" if row_id else target_text
        title = conf.get("title") or conf.get("clause") or ""
        report.write(target, str(action or "replay"), str(title), "success", 200)
        results.append({
            "item": item.get("item") or position,
            "target": target,
            "table": table,
            "row_id": row_id,
            "action": action,
            "state": "success",
            "replayed": True,
        })
    return results


def _emit_steps_for_replay(client, report: Report, plan: dict | None) -> None:
    bug_entries = [
        entry for entry in (plan or {}).get("items", []) if entry.get("type") == "bug"
    ]
    if not bug_entries:
        return
    complete, tables, reports = _plan_steps_complete(client, plan)
    caller = _caller_info(client)
    step_reports: list[dict] = []
    followups: list[dict] = []
    completed_all: list[str] = []
    pending_all: list[str] = []
    for item in reports:
        entry = item["entry"]
        all_steps = _steps_for_bug_entry(entry, tables, caller, executed=True, include_next=True)
        steps = [step for step in all_steps if not step.get("advisory")]
        next_steps = [step for step in all_steps if step.get("advisory")]
        completed = [step["label"] for step in steps if step.get("status") == "completed"]
        pending_steps = [step for step in steps if step.get("status") != "completed"]
        report_item = {
            "item": entry.get("item"),
            "bug_id": str(entry.get("id") or ""),
            "source": (entry.get("confirmation") or {}).get("source"),
            "action": entry.get("action"),
            "steps": steps,
            "completed_steps": completed,
            "pending_steps": [step["label"] for step in pending_steps],
            "all_required_completed": not pending_steps,
            "followup_pending": bool(next_steps),
            "closure_complete": not bool(next_steps),
        }
        if next_steps:
            report_item["next_steps"] = next_steps
        step_reports.append(report_item)
        completed_all.extend(completed)
        pending_all.extend(step["label"] for step in pending_steps)
        if next_steps:
            followups.append({
                "item": entry.get("item"),
                "type": "bug",
                "target": f"缺陷/{entry.get('id')}" if entry.get("id") else None,
                "bug_id": str(entry.get("id") or ""),
                "action": entry.get("action"),
                "steps": next_steps,
                "caller": caller,
            })
    report.note("steps", step_reports)
    report.note("completed_steps", completed_all)
    report.note("pending_steps", pending_all)
    if followups:
        report.note("next_steps", followups)
        report.note("followup_required", True)
        report.check(
            "后续收口步骤",
            True,
            "已返回测试主体后续收口指引；追加本身只完成证据合并，不等同整体收口完成",
        )
    # 回执写入目标摘要：保持与原确认动作/目标一致，供并发双方核对。
    for report_item in reports:
        entry = report_item["entry"]
        conf = entry.get("confirmation") or {}
        bug_id = str(entry.get("id") or "")
        effect = entry.get("version_effect") or {}
        version = str(effect.get("version") or "")
        if version and not pending_all:
            report.write(
                f"ver/{version}", "测试验收/发布状态", "failed/dropped", "success", 200,
            )
        if conf.get("source") == "manual" and tables.get("case") is not None:
            source_cases = _validation_cases_for_bug(tables.get("case"), bug_id)
            if source_cases and not pending_all:
                report.write(
                    f"case/{source_cases[0]}", "create", f"来源bug/{bug_id}", "success", 200,
                )
        if tables.get("bug") is not None and not pending_all:
            for linked_case in _linked_cases_for_bug(tables.get("bug"), bug_id):
                report.write(
                    f"bug/{bug_id}", "link_validation_case", linked_case, "success", 200,
                )
    if complete and not pending_all:
        report.note("idempotent_replay", True)
    else:
        raise SkillFailure(
            "确认单已成功提交，但后续必需步骤在等待回读后仍未完成："
            + "、".join(dict.fromkeys(pending_all))
            + "；请回读缺陷/版本处置/用例/关联实际状态后按步骤补齐，不重复登记"
        )


def _row_snapshot(table, row_id: str) -> dict[str, object] | None:
    """与读表接口一致的可见字段快照（字段名 -> 值；含计算字段当前有效值）。"""
    if table is None or not table.row_exists(row_id):
        return None
    raw = table.rows.get(row_id) or {}
    out: dict[str, object] = {}
    for name, field in (table.fields or {}).items():
        if isinstance(field, dict):
            out[str(name)] = raw.get(field.get("id"))
    return out


def _caller_info(client) -> dict:
    """读取当前主体角色（只读；旧契约未核实角色时明确标注，不猜测）。"""
    data: dict = {}
    previous = getattr(client, "preview_read_only", False)
    try:
        client.preview_read_only = True
        payload = client.get(
            f"/api/agent/v3/projects/{client.project}/capabilities"
        )
        if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
            data = payload["data"]
    except Exception:  # noqa: BLE001 - 旧服务/旧契约没有 capabilities 时按未核实处理
        data = {}
    finally:
        client.preview_read_only = previous
    role = data.get("caller_role") if isinstance(data, dict) else None
    verified = role in ("dev", "test")
    return {
        "agent": getattr(client, "agent", None),
        "role": role if verified else "unknown",
        "role_label": {"dev": "开发主体", "test": "测试主体"}.get(role, "未核实角色"),
        "role_verified": verified,
        "credential_source": "当前主体自身项目 API Key（TF_API_KEY；不在回执中回显）",
    }


def _validation_cases_for_bug(case, bug_id: str) -> list[str]:
    if case is None:
        return []
    field = case.field("来源bug")
    if field is None:
        return []
    fid = field.get("id")
    out: list[str] = []
    for case_id in sorted(case.rows):
        value = (case.rows.get(case_id) or {}).get(fid)
        values = value if isinstance(value, list) else ([value] if isinstance(value, str) and value else [])
        if bug_id in values:
            out.append(case_id)
    return out


def _next_validation_case_id(case_table, bug_id: str) -> str:
    """并发恢复时使用确定性验证用例编号，避免两个恢复请求各自生成 C01/C02。"""
    used = set(case_table.rows.keys()) if case_table is not None else set()
    index = 1
    while f"{bug_id}-C{index:02d}" in used:
        index += 1
    return f"{bug_id}-C{index:02d}"


def _linked_cases_for_bug(bug, bug_id: str) -> list[str]:
    if bug is None or not bug.row_exists(bug_id):
        return []
    if bug.fid("关联用例", required=False) is None:
        return []
    return list(dict.fromkeys(bug.relation(bug_id, "关联用例")))


STEP_ROLE_LABELS = {"dev": "开发主体", "test": "测试主体"}


def _step(
    order: int,
    key: str,
    label: str,
    roles: list[str],
    condition: str,
    *,
    status: str = "pending",
    owner: str = "",
    recovery: str = "",
) -> dict:
    test_only = roles == ["test"]
    return {
        "order": order,
        "step": order,
        "key": key,
        "label": label,
        "required_roles": roles,
        "required_role": "测试主体（test）" if test_only else "当前登记主体（dev 或 test）",
        "required_credential": (
            "测试主体自身项目 API Key（测试角色凭据，TF_API_KEY）"
            if test_only else "当前登记主体自身项目 API Key（TF_API_KEY）"
        ),
        "condition": condition,
        "status": status,
        "owner": owner or ("测试主体" if test_only else "当前登记主体"),
        "recovery": recovery or (
            "由测试主体使用自身项目 Key 重新预览确认该恢复请求后执行；开发主体不能替代建例或关联"
            if test_only else "当前主体按实际回读只补未完成步骤"
        ),
    }


def _append_followup_steps(bug_id: str, start_order: int) -> list[dict]:
    """追加已有缺陷证据后的后续收口指引（仅提示/角色/恢复入口，非本次写操作必需步骤）。

    追加动作本身不自动改缺陷测试状态或版本结论；这些结论必须由测试主体经受管入口
    tf-test-check（失败结论入口）与必要版本处置完成，不能靠通用行 PATCH 绕过。
    """
    defect_entry = (
        "tf-test-check --version <挂载该缺陷的版本> --failure-reason <失败原因> "
        f"--failure-evidence <失败证据> --defect-result {bug_id}=failed|passed --apply [--confirm <确认号>]"
        "（或正常 run 结果路径 tf-test-check --version <版本> --apply：关联失败 run 写 failed、全部通过写 passed）"
    )
    version_entry = (
        "tf-test-check --version <挂载该缺陷的版本> --failure-reason <失败原因> "
        f"--failure-evidence <失败证据> --defect-result {bug_id}=failed|passed --apply --confirm <确认号>"
        "（验收失败路径）/ tf-test-check --version <挂载该缺陷的版本> --apply"
        "（无阻断且门禁满足时写⑥done；run 失败未放行时写⑥failed）"
    )
    conclusion = _step(
        start_order,
        "record_defect_test_conclusion",
        "缺陷测试结论收口（失败/通过复测结果登记原缺陷测试状态）",
        ["test"],
        (
            "追加证据只登记证据、不自动改缺陷测试状态；由测试主体按失败/通过复测结果，"
            f"用受管入口 {defect_entry} 登记原缺陷测试状态 failed/passed；"
            "不得用通用行 PATCH 直接改缺陷测试状态"
        ),
        recovery=(
            "测试主体使用自身项目 API Key 重新执行 tf-test-check 受管入口；开发主体不能代写测试状态；"
            "恢复时按回读只补未完成结论，不重复追加证据/不新建重复缺陷"
        ),
    )
    conclusion["advisory"] = True
    conclusion["entry"] = defect_entry
    acceptance = _step(
        start_order + 1,
        "close_version_acceptance",
        "版本测试验收结论收口（⑥测试验收与必要版本处置）",
        ["test"],
        (
            "版本测试验收与必要版本处置由测试主体用受管入口收口："
            f"{version_entry}；若本版发现非空，须按 DEP-25-BR 经受管动作 "
            "tf-release --drop-for-bug 转⑥failed/发布状态dropped，不得手工改版本行；"
            "追加证据本身不重选发现版本、不触发版本处置"
        ),
        recovery=(
            "测试主体持自身项目 API Key 重新执行 tf-test-check 或受管版本处置入口；"
            "按回读只补未完成步骤；开发主体不能代替测试主体写版本验收结论"
        ),
    )
    acceptance["advisory"] = True
    acceptance["entry"] = version_entry
    return [conclusion, acceptance]


def _steps_for_bug_entry(
    entry: dict,
    tables: dict,
    caller: dict,
    *,
    executed: bool = False,
    include_next: bool = False,
) -> list[dict]:
    conf = entry.get("confirmation") or {}
    bug_id = str(entry.get("id") or "")
    action = entry.get("action")
    source = conf.get("source")
    case_link = list(dict.fromkeys(entry.get("case_link") or []))
    linked = _linked_cases_for_bug(tables.get("bug"), bug_id)
    source_cases = _validation_cases_for_bug(tables.get("case"), bug_id)
    effect = entry.get("version_effect")
    steps: list[dict] = []

    if action == "append":
        steps.append(_step(
            1, "update_bug", "追加已有缺陷证据/关联",
            ["dev", "test"],
            "按已有缺陷编号只补证据/可选关联，不改首次发现版本、不新建缺陷、不自动建验证用例",
            status="completed" if executed and bug_id and tables.get("bug") is not None
            and tables["bug"].row_exists(bug_id) else "pending",
        ))
        order = 2
        if case_link or linked:
            missing = [cid for cid in case_link if cid not in linked]
            steps.append(_step(
                order, "link_validation_case", "关联已有用例",
                ["test"],
                "缺陷关联用例由测试主体经 tf-bug-link-case 维护；用例已存在时只追加关联",
                status="completed" if not missing else "pending",
            ))
            order += 1
        if include_next:
            for followup in _append_followup_steps(bug_id, order):
                steps.append(followup)
        return steps

    if action == "reconcile" or (executed and action == "create"):
        done_bug = True
        manual_create_done = bool(case_link or linked or source_cases)
        steps.append(_step(
            1, "register_bug", "缺陷登记",
            ["dev", "test"],
            "缺陷行已存在且关键字段一致，不重复登记",
            status="completed" if done_bug else "pending",
        ))
        if effect:
            version = str(effect.get("version") or "")
            ver = tables.get("ver")
            disposed = bool(ver is not None and _version_disposed(ver, version))
            steps.append(_step(
                2, "dispose_version", "版本处置（⑥failed + 发布状态dropped + 关闭理由/时间）",
                ["dev", "test"],
                "仅当本版发现非空；回读 version_effects 与版本实际字段一致则跳过，缺失则内部调用 tf-release --drop-for-bug 只补未完成处置，不覆盖首次关闭理由/时间",
                status="completed" if disposed else "pending",
            ))
        else:
            steps.append(_step(
                2, "dispose_version", "版本处置",
                ["dev", "test"],
                "当前发现版本无待处置影响（version_effect=null），无需执行",
                status="completed",
            ))
        if source == "manual":
            create_status = "completed" if manual_create_done else "pending"
            steps.append(_step(
                3, "create_validation_case", "创建来源bug验证用例",
                ["test"],
                "manual 来源缺陷需恰有一条来源bug验证用例；若已存在可复用则不重复创建；身份模型用例表仅测试主体可写",
                status=create_status,
            ))
            link_done = bool(linked) if not case_link else all(cid in linked for cid in case_link)
            steps.append(_step(
                4, "link_validation_case", "关联验证用例",
                ["test"],
                "须由测试主体使用自身角色/凭据，经既有 tf-bug-link-case 将验证用例写入缺陷关联用例；已关联幂等保持",
                status="completed" if link_done else "pending",
            ))
        elif case_link:
            missing = [cid for cid in case_link if cid not in linked]
            steps.append(_step(
                3, "link_validation_case", "关联已有用例",
                ["test"],
                "test 来源复用已有用例，须由测试主体使用自身角色/凭据经 tf-bug-link-case 关联；不自动创建用例",
                status="completed" if not missing else "pending",
            ))
        return steps

    # create / 其它新建流程
    steps.append(_step(
        1, "register_bug", "缺陷登记",
        ["dev", "test"],
        "登记内容、目标与发现版本校验通过后写缺陷行；不写目标版本",
        status="pending",
    ))
    order = 2
    if effect:
        steps.append(_step(
            order, "dispose_version", "版本处置（⑥failed + 发布状态dropped + 关闭理由/时间）",
            ["dev", "test"],
            "发现版本本版发现变为非空后，经既有受管动作转⑥failed/发布状态dropped/关闭理由时间/alive=false；同批同版只处置一次",
            status="pending",
        ))
        order += 1
    if source == "manual":
        if case_link:
            steps.append(_step(
                order, "create_validation_case", "创建来源bug验证用例",
                ["test"],
                "已提供既有用例时按现行口径复用已有用例不新建；否则须由测试主体创建验证用例",
                status="completed",
            ))
        else:
            steps.append(_step(
                order, "create_validation_case", "创建来源bug验证用例",
                ["test"],
                "manual 来源新缺陷必须恰有一条来源bug验证用例；身份模型项目用例表仅测试主体可写，开发主体不能替代",
                status="pending",
            ))
        order += 1
        steps.append(_step(
            order, "link_validation_case", "关联验证用例",
            ["test"],
            "须由测试主体使用自身角色/凭据，经既有 tf-bug-link-case 将验证用例写入缺陷关联用例；不直接写缺陷关联字段",
            status="pending",
        ))
    elif case_link:
        steps.append(_step(
            order, "link_validation_case", "关联已有用例",
            ["test"],
            "test 来源只复用已有用例不创建用例，须由测试主体使用自身角色/凭据经 tf-bug-link-case 关联",
            status="pending",
        ))
    return steps


def _enrich_steps(entry: dict, tables: dict, caller: dict) -> None:
    if entry.get("type") != "bug":
        return
    conf = entry.get("confirmation")
    if not isinstance(conf, dict):
        return
    steps = _steps_for_bug_entry(entry, tables, caller, include_next=True)
    pending = [step for step in steps if step.get("status") == "pending"]
    role = caller.get("role")
    role_verified = bool(caller.get("role_verified"))
    if not pending:
        can_all: object = True if role_verified else None
    elif role_verified:
        can_all = all(role in step.get("required_roles", []) for step in pending)
    else:
        can_all = None
    needed: list[str] = []
    if role_verified:
        for step in pending:
            if role not in step.get("required_roles", []):
                label = "测试主体（test）" if step.get("required_roles") == ["test"] else "开发或测试主体"
                if label not in needed:
                    needed.append(label)
    unverified = []
    if not role_verified:
        unverified.append("当前主体角色（旧契约/未迁移项目未核实）")
    conf["caller"] = {
        **caller,
        "can_complete_all_required_steps": can_all,
        "pending_role_requirements": needed,
        "unverified": unverified,
    }
    conf["next_steps"] = steps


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
    """版本是否已完成缺陷处置（回读实际字段与回执一致，含 alive/发布条件）。"""
    if not ver.row_exists(version):
        return False
    return not _version_disposal_problems(ver, version)


def _version_disposal_problems(ver, version: str) -> list[str]:
    problems: list[str] = []
    status = ver.value(version, "发布状态", default=None)
    last = ver.value(version, "测试验收", default=None)
    if status != "dropped":
        problems.append(f"发布状态预期 dropped 实际 {status or '空'}")
    if last != "failed":
        problems.append(f"测试验收预期 failed 实际 {last or '空'}")
    for name in ("关闭理由", "关闭时间"):
        if ver.fid(name, required=False) is not None and not ver.value(version, name, default=None):
            problems.append(f"{name}缺失")
    if ver.fid("alive", required=False) is not None and ver.value(version, "alive", default=None) is not False:
        problems.append(f"alive 预期 false 实际 {ver.value(version, 'alive', default=None)}")
    if ver.fid("发布条件", required=False) is not None and ver.value(version, "发布条件", default=None) is not False:
        problems.append(f"发布条件预期 false 实际 {ver.value(version, '发布条件', default=None)}")
    return problems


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
    caller = _caller_info(client)
    for item in planned:
        _enrich_steps(item, tables, caller)
    operations: list[dict] = []
    targets: list[dict] = []
    versions: dict[tuple[str, str], dict] = {}
    for entry_ in planned:
        conf = entry_.get("confirmation")
        write = entry_.get("write")
        if write:
            table = tables[write["table"]]
            table_id = table.table_id
            row_id = write["row_id"]
            operations.append({
                "op": write["op"],
                "table_id": table_id,
                "row_id": row_id,
                "values": write["values"],
            })
            if write["op"] == "create":
                if isinstance(conf, dict):
                    conf["target_baseline"] = {
                        "table": write["table"], "row_id": row_id, "exists": False,
                    }
                targets.append({
                    "op": "create", "table_id": table_id, "row_id": row_id,
                    "expect_exists": False,
                })
            else:
                precondition = entry_.get("precondition") or {}
                baseline = precondition.get("baseline") or _row_baseline(table, row_id)
                snapshot = _row_snapshot(table, row_id)
                precondition["baseline"] = baseline
                precondition["snapshot"] = snapshot
                entry_["precondition"] = precondition
                if isinstance(conf, dict):
                    conf["expected_revision"] = baseline
                    conf["target_baseline"] = {
                        "table": write["table"], "row_id": row_id,
                        "exists": True, "baseline": baseline,
                        "snapshot": snapshot,
                    }
                targets.append({
                    "op": "update", "table_id": table_id, "row_id": row_id,
                    "expect_exists": True, "baseline": baseline,
                    "snapshot": snapshot,
                })
        vpre = entry_.get("version_precondition")
        if vpre:
            ver = tables["ver"]
            version = vpre["version"]
            baseline = vpre.get("baseline") or _row_baseline(ver, version)
            snapshot = _row_snapshot(ver, version)
            vpre["baseline"] = baseline
            vpre["expected_revision"] = baseline
            vpre["snapshot"] = snapshot
            entry_["version_precondition"] = vpre
            if isinstance(conf, dict):
                conf["version_baseline"] = {
                    "version": version,
                    "baseline": baseline,
                    "expected_revision": baseline,
                    "snapshot": snapshot,
                }
            versions[(ver.table_id, version)] = {
                "table_id": ver.table_id,
                "row_id": version,
                "baseline": baseline,
                "expected_revision": baseline,
                "snapshot": snapshot,
            }
    content: list[dict] = []
    for entry_ in planned:
        item = {
            "item": entry_.get("item"),
            "type": entry_.get("type"),
            "action": entry_.get("action"),
            "confirmation": entry_.get("confirmation"),
        }
        if entry_.get("type") == "bug":
            item["version_effect"] = entry_.get("version_effect")
        content.append(item)
    binding = {
        "version": 1,
        "request_digest": _request_digest(raw_items),
        "content": content,
        "targets": targets,
        "versions": list(versions.values()),
        "operations_digest": _operations_digest(operations),
    }
    confirmation_id = _digest(binding)
    return {
        "items": planned,
        "errors": errors,
        "confirmation_id": confirmation_id,
        "confirmation_binding": binding,
        "confirmation_envelope": {
            "confirmation_id": confirmation_id,
            "operations_digest": binding["operations_digest"],
            "binding": binding,
        },
    }


def _version_relation_problems(ver, version: str, bug_ids: list[str]) -> list[str]:
    problems: list[str] = []
    found_fid = ver.fid("本版发现", required=False)
    if found_fid is None:
        return problems
    relation = ver.relation(version, "本版发现")
    missing = [bug_id for bug_id in bug_ids if bug_id not in relation]
    if missing:
        problems.append(
            f"本版发现关系缺少缺陷 {'、'.join(missing)}（实际关系 {relation or '空'}）"
        )
    count_fid = ver.fid("本版发现数", required=False)
    if count_fid is not None:
        count_value = ver.value(version, "本版发现数", default=None)
        if isinstance(count_value, (int, float)) and int(count_value) != len(relation):
            problems.append(
                f"本版发现数={count_value} 与实际关系数 {len(relation)} 不一致"
            )
    return problems


def _reconcile_version_group(
    client,
    version: str,
    entries: list[dict],
    report: Report,
) -> dict:
    ver = client.table("ver", refresh=True)
    bug_ids = [str(entry.get("id") or "-") for entry in entries]
    bug_id = bug_ids[0]
    relation_problems = _version_relation_problems(ver, version, bug_ids)
    if relation_problems:
        raise SkillFailure(
            "版本处置回执对账冲突：版本/" + version + " " + "；".join(relation_problems)
            + "；无法安全确认发现关系，不擅自清空/改写关系或计数，不报告整体成功"
        )
    if _version_disposed(ver, version):
        report.write(
            f"ver/{version}", "测试验收/发布状态", "failed/dropped",
            "skipped", 200, None,
        )
        return {
            "bug": bug_id, "bugs": bug_ids, "version": version, "result": "success",
            "changed": False, "reconciled": True,
            "note": "版本已转红/废弃，回读一致，跳过重复处置",
        }
    titles = [
        (entry.get("confirmation") or {}).get("title") or ""
        for entry in entries
    ]
    title_text = "、".join(
        f"{bid}：{title}" for bid, title in zip(bug_ids, titles) if title
    )
    reason = (
        f"发现缺陷 {title_text or '、'.join(bug_ids)}；"
        "本版发现非空，测试验收转failed、版本废弃"
    )
    payload = _invoke_release_drop_for_bug(client, version, reason)
    ver_after = client.table("ver", refresh=True)
    problems = [
        *_version_disposal_problems(ver_after, version),
        *_version_relation_problems(ver_after, version, bug_ids),
    ]
    if problems:
        raise SkillFailure(
            "版本处置回执与版本实际状态不一致：版本/" + version + " "
            + "；".join(problems)
            + "；已停止并如实报告差异，不覆盖首次关闭理由/时间、不改写历史、不报告整体成功"
        )
    effect_payload = payload.get("bug_found_effect") or {}
    report.write(
        f"ver/{version}", "测试验收/发布状态", "failed/dropped",
        "success", 200, None,
    )
    return {
        "bug": bug_id, "bugs": bug_ids, "version": version,
        "result": payload.get("result"), "changed": effect_payload.get("changed"),
        "fields": effect_payload.get("fields"),
    }


def apply_plan(client, plan: dict, report: Report, *, confirm: str | None = None) -> list[dict]:
    """写入已确认的登记单；写入前必须已通过 build_plan 预检。

    156-AR：预览/回执区分必需步骤；恢复先回读实际状态只补未完成步骤；
    任一必需步骤未完成不报告整体成功；已完成缺陷/版本处置/用例关联不撤销。
    157-AR：确认号/内容/目标/版本基线绑定随批写提交服务端，在同一写事务内复验；
    冲突整批零写入并保留脱敏失败审计。
    """
    if plan.get("errors"):
        raise SkillFailure("确认单预检未通过：" + "；".join(plan["errors"]))
    expected_id = plan.get("confirmation_id")
    envelope = plan.get("confirmation_envelope") or {}
    if not confirm:
        raise SkillFailure("P8：写入前必须带上预览生成的 confirmation_id（--confirm）")
    if confirm != expected_id:
        # FIX-156-002/157-002：并发请求可能在本进程重建计划前已由同确认单提交成功；
        # 先按服务端成功审计核对同主体/同请求摘要，命中则返回一致幂等成功，不误报旧确认。
        binding_now = envelope.get("binding") if isinstance(envelope.get("binding"), dict) else {}
        req_digest_now = binding_now.get("request_digest")
        status_now = _confirmation_status(client, confirm)
        if (
            status_now and status_now.get("status") == "success"
            and status_now.get("identity_model") is True
        ):
            if req_digest_now and status_now.get("request_digest") == req_digest_now:
                if status_now.get("actor_matches"):
                    return _emit_replayed_success(
                        client, report, confirm, status_now, None, plan, emit_checks=False,
                    )
                raise SkillFailure(
                    "确认单已由其他主体使用，旧确认不能由当前主体再次写入；"
                    "请重新读取最新状态、重新预览并重新确认"
                )
        if (
            status_now and status_now.get("status") == "failed"
            and req_digest_now and status_now.get("request_digest") == req_digest_now
        ):
            raise SkillFailure(
                "P8：确认单已因冲突/失败失效，旧确认不可重试生效（即使当前状态恢复）；"
                "请重新读取最新状态、重新预览并重新确认"
            )
        # 旧确认号/被修改内容：把原确认号与当前绑定送服务端校验，留失败审计且零业务写入。
        try:
            client._request(
                "POST", "/api/agent/tables/batch",
                {
                    "confirmation": {
                        "confirmation_id": confirm,
                        "operations_digest": envelope.get("operations_digest"),
                        "binding": envelope.get("binding"),
                    },
                    "operations": [],
                },
            )
        except Exception:  # noqa: BLE001 - 审计失败不掩盖确认单过期错误
            pass
        baseline_notes: list[str] = []
        binding = envelope.get("binding") if isinstance(envelope.get("binding"), dict) else {}
        for target in binding.get("targets") or []:
            if isinstance(target, dict) and target.get("expect_exists"):
                baseline_notes.append(
                    f"目标/{target.get('table_id')}/{target.get('row_id')}"
                    f"（预期基线 {str(target.get('baseline') or '')[:12]}）"
                )
            elif isinstance(target, dict) and not target.get("expect_exists"):
                baseline_notes.append(
                    f"目标/{target.get('table_id')}/{target.get('row_id')}（预期不存在，当前已存在）"
                )
        for version in binding.get("versions") or []:
            if not isinstance(version, dict):
                continue
            snapshot = version.get("snapshot") if isinstance(version.get("snapshot"), dict) else {}
            fields = [
                name for name in (
                    "发布状态", "测试验收", "本版发现", "本版发现数",
                    "发布条件", "关闭理由", "关闭时间",
                ) if name in snapshot
            ]
            # 连同当前可见字段一起列出，便于定位发生变化的对象/字段（如变更说明等）。
            extra = [name for name in snapshot.keys() if name not in fields]
            shown = fields + extra[:24]
            baseline_notes.append(
                f"版本/{version.get('row_id') or version.get('version')}"
                f"（预期基线=原确认单（已失效）；当前实际基线 "
                f"{str(version.get('expected_revision') or version.get('baseline') or '')[:12]}；"
                f"核对字段 {'、'.join(shown) or '版本字段'}）"
            )
        detail = ("；" + "；".join(baseline_notes)) if baseline_notes else ""
        raise SkillFailure(
            "P8：确认单已过期或与当前登记清单不一致（基线/目标变化，旧确认号失效）；"
            "登记内容、目标、发现版本、后续步骤条件或看板业务状态已变化" + detail
            + "；请重新读取最新状态、重新预览并重新确认"
        )
    write_entries = [entry_ for entry_ in plan["items"] if entry_.get("write")]
    operations: list[dict] = []
    for entry_ in write_entries:
        write = entry_["write"]
        table = client.table(write["table"])
        operations.append({
            "op": write["op"],
            "table_id": table.table_id,
            "row_id": write["row_id"],
            "values": write["values"],
        })
    if write_entries:
        resp = client._request(
            "POST", "/api/agent/tables/batch",
            {"confirmation": envelope, "operations": operations},
        )
        if resp["state"] != "success":
            raise SkillFailure(
                f"确认单批写被拒绝，整批未写入：{error_text(resp)}",
                state=resp["state"],
            )
        batch_replayed = bool((resp.get("payload") or {}).get("idempotent_replay"))
        if batch_replayed:
            # 并发同确认单的只读幂等重放：不重复执行后续版本处置/建例/关联，等待
            # 首个真实写入方补齐必需步骤后按实际回读输出一致成功回执。
            _wait_plan_completion(client, plan, timeout=30.0)
        for entry_ in write_entries:
            write = entry_["write"]
            checked = client.verify_row(write["table"], write["row_id"], write["expected"])
            if not checked.get("ok"):
                raise SkillFailure(
                    f"第 {entry_['item']} 项写入后回读不一致：{checked.get('error') or '字段值不匹配'}",
                    state="unknown" if checked.get("unknown") else "failed",
                )
    else:
        # 无新建/更新项的恢复路径同样在服务端写事务内校验确认单与版本基线。
        resp = client._request(
            "POST", "/api/agent/tables/batch",
            {"confirmation": envelope, "operations": []},
        )
        if resp["state"] != "success":
            raise SkillFailure(
                f"确认单基线校验被拒绝，未写入任何业务数据：{error_text(resp)}",
                state=resp["state"],
            )
        batch_replayed = bool((resp.get("payload") or {}).get("idempotent_replay"))
        if batch_replayed:
            _wait_plan_completion(client, plan, timeout=30.0)

    caller = _caller_info(client)
    bug_entries = [entry_ for entry_ in plan["items"] if entry_.get("type") == "bug"]
    internal_calls: list[dict] = []
    version_effects: list[dict] = []
    errors: list[str] = []

    # 1) 版本处置：先于建例/关联执行；失败只记录并不撤销已登记缺陷，后续仍尝试建例/关联。
    effect_groups: dict[str, list[dict]] = {}
    for entry_ in bug_entries:
        if entry_.get("action") not in ("create", "reconcile"):
            continue
        effect = entry_.get("version_effect")
        if not effect:
            continue
        effect_groups.setdefault(effect["version"], []).append(entry_)
    conflict_versions: set[str] = set()
    for version, entries in ([] if batch_replayed else effect_groups.items()):
        try:
            version_effects.append(
                _reconcile_version_group(client, version, entries, report)
            )
        except SkillFailure as exc:
            bug_ids = [str(entry_.get("id") or "-") for entry_ in entries]
            version_effects.append({
                "bug": bug_ids[0], "bugs": bug_ids, "version": version,
                "result": "failed", "pending_reconcile": True,
                "error": str(exc)[:500],
            })
            errors.append(f"版本 {version} 处置未完成：{exc}")
            if "对账冲突" in str(exc) or "版本处置回执与版本实际状态不一致" in str(exc):
                conflict_versions.add(version)
            report.write(
                f"ver/{version}", "测试验收/发布状态", "failed/dropped",
                "failed", None, str(exc)[:300],
            )
            report.check(f"版本处置待对账 {version}", False, str(exc))

    # 2) 按回读实际状态补建来源bug验证用例并调用 tf-bug-link-case 关联。
    for entry_ in ([] if batch_replayed else bug_entries):
        bug_id = str(entry_.get("id") or "")
        conf = entry_.get("confirmation") or {}
        source = conf.get("source")
        user_links = list(dict.fromkeys(entry_.get("case_link") or []))
        if not bug_id:
            errors.append(f"第 {entry_.get('item')} 项缺少缺陷编号，无法补齐用例步骤")
            continue
        effect = entry_.get("version_effect") or {}
        if effect and str(effect.get("version") or "") in conflict_versions:
            # 版本处置对账冲突时停止该缺陷的后续建例/关联，避免改写版本发现关系后再假成功。
            continue
        if entry_.get("action") == "append":
            if not user_links:
                continue
            bug_table = client.table("bug", refresh=True)
            linked = _linked_cases_for_bug(bug_table, bug_id)
            missing = [case_id for case_id in user_links if case_id not in linked]
            if not missing:
                continue
            try:
                payload = _invoke_bug_link_case(client, bug_id, missing)
                internal_calls.append({
                    "skill": "tf-bug-link-case", "bug": bug_id, "cases": missing,
                    "result": payload.get("result"), "counts": payload.get("counts"),
                })
                for case_id in missing:
                    report.write(f"bug/{bug_id}", "link_validation_case", case_id, "success", 200)
            except SkillFailure as exc:
                errors.append(f"缺陷 {bug_id} 关联已有用例未完成：{exc}")
                report.write(
                    f"bug/{bug_id}", "link_validation_case", "、".join(missing),
                    "failed", None, str(exc)[:300],
                )
            continue

        bug_table = client.table("bug", refresh=True)
        try:
            case_table = client.table("case", refresh=True)
        except SkillFailure:
            case_table = None
        linked = _linked_cases_for_bug(bug_table, bug_id)
        source_cases = _validation_cases_for_bug(case_table, bug_id)
        target_cases: list[str] = []
        if source == "manual":
            if user_links:
                target_cases = user_links
            elif linked:
                target_cases = []
            elif len(source_cases) > 1:
                errors.append(
                    f"缺陷 {bug_id} 存在多条来源bug验证用例（{'、'.join(source_cases)}），"
                    "无法确认唯一必需验证用例；未重复创建、不报告整体成功"
                )
            elif source_cases:
                target_cases = [source_cases[0]]
            else:
                try:
                    candidate_case_id = _next_validation_case_id(case_table, bug_id)
                    created = _invoke_create_case(
                        client, bug_id, str(conf.get("title") or ""),
                        str(conf.get("evidence") or ""),
                        case_id=candidate_case_id,
                    )
                    cases_payload = created.get("cases") or []
                    case_id = None
                    if cases_payload and isinstance(cases_payload[0], dict):
                        case_id = cases_payload[0].get("case_id")
                    if not case_id:
                        raise SkillFailure("内部调用 tf-create-case 未返回验证用例编号")
                    internal_calls.append({
                        "skill": "tf-create-case", "bug": bug_id, "case": str(case_id),
                        "result": created.get("result"), "counts": created.get("counts"),
                    })
                    report.write(
                        f"case/{case_id}", "create", f"来源bug/{bug_id}", "success", 200,
                    )
                    target_cases = [str(case_id)]
                except SkillFailure as exc:
                    # 未知/并发的场景先回读是否已生成来源bug验证用例，避免重复建第二条。
                    try:
                        case_table = client.table("case", refresh=True)
                    except SkillFailure:
                        case_table = None
                    source_cases = _validation_cases_for_bug(case_table, bug_id)
                    if len(source_cases) == 1:
                        target_cases = [source_cases[0]]
                        report.check(
                            f"缺陷 {bug_id} 来源bug验证用例已存在", True,
                            f"回读发现 {source_cases[0]}，不重复创建",
                        )
                    else:
                        errors.append(
                            f"缺陷 {bug_id} 创建来源bug验证用例未完成：{exc}"
                        )
                        report.write(
                            f"bug/{bug_id}", "create_validation_case",
                            "来源bug验证用例", "failed", None, str(exc)[:300],
                        )
                        report.check(
                            f"缺陷 {bug_id} 创建验证用例未完成", False,
                            f"{exc}；需要测试主体角色与自身项目 API Key（测试凭据）",
                        )
        else:
            target_cases = user_links

        if target_cases:
            bug_table = client.table("bug", refresh=True)
            linked = _linked_cases_for_bug(bug_table, bug_id)
            missing = [case_id for case_id in target_cases if case_id not in linked]
            if missing:
                try:
                    payload = _invoke_bug_link_case(client, bug_id, missing)
                    internal_calls.append({
                        "skill": "tf-bug-link-case", "bug": bug_id, "cases": missing,
                        "result": payload.get("result"), "counts": payload.get("counts"),
                    })
                    for case_id in missing:
                        report.write(
                            f"bug/{bug_id}", "link_validation_case", case_id, "success", 200,
                        )
                except SkillFailure as exc:
                    errors.append(f"缺陷 {bug_id} 关联验证用例未完成：{exc}")
                    report.write(
                        f"bug/{bug_id}", "link_validation_case", "、".join(missing),
                        "failed", None, str(exc)[:300],
                    )
                    report.check(
                        f"缺陷 {bug_id} 关联验证用例未完成", False,
                        f"{exc}；需要测试主体角色与自身项目 API Key（测试凭据）",
                    )
    if internal_calls:
        report.note("internal_calls", internal_calls)
    if version_effects:
        report.note("version_effects", version_effects)

    # 3) 最终回读：按实际状态生成步骤回执；任一必需步骤未完成不得报告整体成功。
    try:
        bug_table = client.table("bug", refresh=True) if bug_entries else None
    except SkillFailure:
        bug_table = None
    try:
        ver_table = client.table("ver", refresh=True) if (
            bug_entries or any(e.get("version_precondition") for e in plan["items"])
        ) else None
    except SkillFailure:
        ver_table = None
    try:
        case_table = client.table("case", refresh=True) if bug_entries else None
    except SkillFailure:
        case_table = None
    tables_for_steps = {"bug": bug_table, "ver": ver_table, "case": case_table}
    step_reports: list[dict] = []
    followups: list[dict] = []
    completed_all: list[str] = []
    pending_all: list[str] = []
    item_states: dict[int, str] = {}
    role_requirements: list[str] = []
    for entry_ in bug_entries:
        conf = entry_.get("confirmation") or {}
        bug_id = str(entry_.get("id") or "")
        all_steps = _steps_for_bug_entry(entry_, tables_for_steps, caller, executed=True, include_next=True)
        steps = [step for step in all_steps if not step.get("advisory")]
        next_steps = [step for step in all_steps if step.get("advisory")]
        completed = [step["label"] for step in steps if step.get("status") == "completed"]
        pending_steps = [step for step in steps if step.get("status") != "completed"]
        for step in pending_steps:
            if step["required_role"] not in role_requirements:
                role_requirements.append(step["required_role"])
            message = (
                f"缺陷 {bug_id} 未完成步骤：{step['label']}（需要 {step['required_role']} / "
                f"{step['required_credential']}；{step['recovery']}）"
            )
            if message not in errors:
                errors.append(message)
        item_states[entry_.get("item")] = "success" if not pending_steps else "failed"
        report_item = {
            "item": entry_.get("item"),
            "bug_id": bug_id,
            "source": conf.get("source"),
            "action": entry_.get("action"),
            "steps": steps,
            "completed_steps": completed,
            "pending_steps": [step["label"] for step in pending_steps],
            "all_required_completed": not pending_steps,
            "followup_pending": bool(next_steps),
            "closure_complete": not bool(next_steps),
        }
        if next_steps:
            report_item["next_steps"] = next_steps
            followups.append({
                "item": entry_.get("item"),
                "type": "bug",
                "target": f"缺陷/{bug_id}" if bug_id else None,
                "bug_id": bug_id,
                "action": entry_.get("action"),
                "steps": next_steps,
                "caller": caller,
            })
        step_reports.append(report_item)
        completed_all.extend(completed)
        pending_all.extend(step["label"] for step in pending_steps)
    report.note("steps", step_reports)
    report.note("completed_steps", completed_all)
    report.note("pending_steps", pending_all)
    if followups:
        report.note("next_steps", followups)
        report.note("followup_required", True)
        report.check(
            "后续收口步骤",
            True,
            "已返回测试主体后续收口指引；追加本身只完成证据合并，不等同整体收口完成",
        )
    if pending_all or errors:
        report.note("recovery", {
            "required": True,
            "pending_steps": pending_all,
            "required_roles": role_requirements,
            "instructions": (
                "先回读缺陷行、版本处置字段/version_effects、来源bug验证用例与缺陷关联用例，"
                "只补未完成步骤；不重复登记缺陷、不重复创建第二条验证用例、不覆盖首次版本处置关闭理由/时间；"
                "缺少测试主体角色/凭据时由测试主体使用自身项目 Key 重新预览确认后恢复；"
                "必需步骤未完成，不得报告整体成功"
            ),
        })

    results: list[dict] = []
    for entry_ in plan["items"]:
        item_no = entry_["item"]
        write = entry_.get("write")
        cases = entry_.get("case_link") or []
        if entry_.get("type") == "bug" and item_states.get(item_no) != "success":
            state = "failed"
        else:
            state = "success"
        if not write:
            if entry_.get("action") == "reconcile":
                bug_id = entry_.get("id")
                report.write(
                    f"bug/{bug_id}", "reconcile", "已存在，按实际回读补未完成步骤",
                    state, 200 if state == "success" else None,
                    None if state == "success" else "必需步骤未全部完成，见步骤回执",
                )
                results.append({
                    "item": item_no, "target": f"bug/{bug_id}", "table": "bug",
                    "row_id": bug_id, "action": "reconcile", "state": state,
                })
                continue
            if cases:
                bug_id = entry_.get("id")
                report.write(
                    f"bug/{bug_id}", "link_validation_case", "、".join(cases),
                    state, 200 if state == "success" else None,
                    None if state == "success" else "必需步骤未全部完成，见步骤回执",
                )
                results.append({
                    "item": item_no, "target": f"bug/{bug_id}", "table": "bug",
                    "row_id": bug_id, "action": "link_validation_case", "state": state,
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
            target, entry_["action"],
            entry_["confirmation"].get("title") or entry_["confirmation"].get("clause") or "",
            state, 200 if state == "success" else None,
            None if state == "success" else "缺陷已写入但后续必需步骤未全部完成，见步骤回执",
        )
        results.append({
            "item": item_no, "target": target, "table": write["table"],
            "row_id": write["row_id"], "action": entry_["action"], "state": state,
        })
    if pending_all or errors:
        summary = "；".join(dict.fromkeys(errors)) or ("未完成步骤：" + "、".join(dict.fromkeys(pending_all)))
        raise SkillFailure(
            "登记未整体成功：" + summary
            + "；已成功写入的缺陷/版本处置/用例关联事实保留，不重复登记；"
            "请按 steps/completed_steps/pending_steps 回读后由对应角色只补未完成步骤"
        )
    return results

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(args: argparse.Namespace, report: Report) -> None:  # P17：bug登记内部调用用例能力，不直接写关联用例
    apply = bool(args.apply) and not bool(args.dry_run)
    report.data["mode"] = "apply" if apply else "preview"
    raw_items = _items_from_args(args)
    client = make_client(args, ALLOWED)
    if apply and args.confirm:
        request_digest = _request_digest(raw_items)
        prior_status = _confirmation_status(client, args.confirm)
        if (
            prior_status and prior_status.get("status") == "success"
            and prior_status.get("identity_model") is True
        ):
            if prior_status.get("request_digest") == request_digest:
                if not prior_status.get("actor_matches"):
                    raise SkillFailure(
                        "确认单已由其他主体使用，旧确认不能由当前主体重放；"
                        "请重新读取最新状态、重新预览并重新确认"
                    )
                plan_for_replay = _safe_build_plan(client, raw_items)
                replay_results = _emit_replayed_success(
                    client, report, args.confirm, prior_status, raw_items,
                    plan_for_replay, emit_checks=True,
                )
                report.note("applied", replay_results)
                report.finish("success")
                return
        if (
            prior_status and prior_status.get("status") == "failed"
            and prior_status.get("request_digest") == request_digest
        ):
            raise SkillFailure(
                "P8：确认单已因冲突/失败失效，旧确认不可重试生效（即使当前状态恢复）；"
                "请重新读取最新状态、重新预览并重新确认"
            )
    plan = build_plan(client, raw_items)
    if apply and args.confirm and plan.get("errors"):
        # 并发时序：状态查询时首个请求尚未提交，重建计划时已完成而报“已存在”；
        # 再次按成功审计核对同主体/同请求摘要，命中则返回一致幂等成功。
        retry_status = _confirmation_status(client, args.confirm)
        if (
            retry_status and retry_status.get("status") == "success"
            and retry_status.get("identity_model") is True
            and retry_status.get("request_digest") == _request_digest(raw_items)
        ):
            if not retry_status.get("actor_matches"):
                raise SkillFailure(
                    "确认单已由其他主体使用，旧确认不能由当前主体重放；"
                    "请重新读取最新状态、重新预览并重新确认"
                )
            plan_for_replay = plan if plan.get("items") else None
            replay_results = _emit_replayed_success(
                client, report, args.confirm, retry_status, raw_items,
                plan_for_replay, emit_checks=True,
            )
            report.note("applied", replay_results)
            report.finish("success")
            return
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
        next_steps = [
            {
                "item": item.get("item"),
                "type": item.get("type"),
                "action": item.get("action"),
                "target": (item.get("confirmation") or {}).get("target"),
                "steps": (item.get("confirmation") or {}).get("next_steps") or [],
                "caller": (item.get("confirmation") or {}).get("caller"),
            }
            for item in plan["items"]
            if (item.get("confirmation") or {}).get("next_steps")
        ]
        if next_steps:
            report.note("next_steps", next_steps)
        version_baselines = []
        seen_versions: set[tuple[str, str]] = set()
        for item in plan["items"]:
            vpre = item.get("version_precondition") or {}
            version = vpre.get("version")
            if version and version not in seen_versions:
                seen_versions.add(version)
                version_baselines.append({
                    "version": version,
                    "baseline": vpre.get("baseline"),
                    "expected_revision": vpre.get("expected_revision"),
                    "snapshot": vpre.get("snapshot"),
                })
        if version_baselines:
            report.note("version_baselines", version_baselines)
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
