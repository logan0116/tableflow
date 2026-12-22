#!/usr/bin/env python3
"""tf-dev-check：推进版本第 4 节点「开发验收」（开发 Agent；board@8/旧契约兼容）。

判据是客观的、不含人的判断：**本版每份规格的 speckit 流程完备（八个阶段状态齐全、
产物文件齐备且任务全勾选、结构满足 039 下限），且本版三类对象开发侧状态完成**
。本技能据此校验三类对象开发侧状态（旧契约按旧验收/回归/状态字段；board@8 ``开发状态=done``，不要求缺陷测试状态闭环），再推进 ``ver.开发验收``。

049-AR 起判据从「认可 implement=done」改为「审查 speckit 流程完备」：先前只读
``speckit-implement状态``，另外七个阶段字段写入后无人再查，空计划骨架也能通过。
现在八个阶段逐个检查（除 implement 外允许 na），并核对 ``spec.md``/``plan.md``/
``tasks.md`` 三份产物、任务勾选状态与结构下限。

v1.0.1（DEP-08-BR）起收紧：依赖需求未回归完或缺陷未清零时，开发验收不得置 done——
开发验收是「本版可以交付」的判定，不只是「代码写完」。

两层分工（不叠加、不互相复核）：

- 开发节点（``tf-dev-implement``）：跑单测、校验 ``plan.md``/``tasks.md`` 回链，
  成立才写 ``speckit-implement状态=done``——它是「实现+单测成立」的唯一证据点；
- 开发验收节点（本技能）：认这个结论，把它翻译成「验收通过」，并推进节点。

所以本技能**不重跑单测**：单测是开发节点的证据，重跑等于给同一件事加第二套判据。

表作用域：读/写 ``ver``/``indep``/``dep``/``bug``/``case``（写仅 ``ver`` 节点及受管测试版本/
清单闭合；封版经受管 ``deliveries``/待办动作，不写三类对象状态）；不写测试验收。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from _tf_common import (
    SkillFailure,
    advance_node,
    base_parser,
    ensure_prior_nodes,
    entry,
    make_client,
    parse_spec,
    parse_tasks,
    readback_nodes,
    require_version,
    resolve_repo_root,
    scenario_count,
    spec_dir_of,
    stage_done,
)

ALLOWED = ("ver", "indep", "dep", "bug", "case")
NODE = "开发验收"
IMPLEMENT_FIELD = "speckit-implement状态"
ACCEPT_FIELD = "验收状态"  # 旧契约默认；board@8 运行时按字段自适应

# 049-AR：开发验收审查 speckit 流程完备，八个阶段字段全部要看到。
# `implement` 是「实现+单测成立」的落点，必须 done；其余阶段允许 na（未启用）。
STAGE_FIELDS: dict[str, str] = {
    "constitution": "speckit-constitution状态",
    "specify": "speckit-specify状态",
    "clarify": "speckit-clarify状态",
    "analyze": "speckit-analyze状态",
    "checklist": "speckit-checklist状态",
    "plan": "speckit-plan状态",
    "task": "speckit-task状态",
    "implement": IMPLEMENT_FIELD,
}
# 需求 039-AR 的结构下限，与 tf-dev-plan 保持同一口径。
STRUCT_FLOOR = {"us": 2, "scen": 5, "fr": 6, "edge": 3}

HEADING_RE = re.compile(r"^(#{1,4})\s+(.*?)\s*$")
FR_RE = re.compile(r"^\s*[-*]\s+\*\*FR-\d+\*\*")
BULLET_RE = re.compile(r"^\s*[-*]\s+\S")
FR_SECTION_TITLES = ("functional requirements", "功能需求", "需求")
EDGE_SECTION_TITLES = ("edge cases", "边界情况", "边界")



def _has_dev_field(table) -> bool:
    getter = getattr(table, "field", None)
    return callable(getter) and getter("开发状态") is not None


def _dev_field(table, legacy: str) -> str:
    """按表实际字段选择旧契约字段或 board@8 开发状态字段。"""
    return "开发状态" if _has_dev_field(table) else legacy


def _dev_done(table, legacy_done: str) -> str:
    return "done" if _has_dev_field(table) else legacy_done


def _is_dual(table) -> bool:
    return _has_dev_field(table)


def structure_numbers(path: Path) -> dict:
    """统计功能需求与边界情况条数；章节名兼容中英文，FR 段计 0 时按 `FR-N` 直数。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    fr = edge = 0
    section_level = None
    section = None
    for line in lines:
        match = HEADING_RE.match(line)
        if match:
            level, title = len(match.group(1)), match.group(2).strip()
            if section_level is not None and level <= section_level:
                section_level, section = None, None
            low = title.lower()
            if any(low.startswith(item) for item in FR_SECTION_TITLES):
                section, section_level = "fr", level
            elif any(low.startswith(item) for item in EDGE_SECTION_TITLES):
                section, section_level = "edge", level
            continue
        if section == "fr" and FR_RE.match(line):
            fr += 1
        elif section == "edge" and BULLET_RE.match(line):
            edge += 1
    if fr == 0:
        fr = sum(1 for line in lines if FR_RE.match(line))
    return {"fr": fr, "edge": edge}


def stage_problems(indep, spec_id: str, report) -> list[str]:
    """八个阶段的状态检查：除 implement 外允许 na，其余必须是 done。"""
    problems: list[str] = []
    for key, field in STAGE_FIELDS.items():
        value = indep.value(spec_id, field)
        allowed = {"done"} if key == "implement" else {"done", "na"}
        ok = value in allowed
        report.check(f"规格 {spec_id} 阶段 {key}", ok, f"{field}={value if value not in (None, '') else '空'}")
        if not ok:
            expected = "done" if key == "implement" else "done 或 na"
            problems.append(f"{spec_id} 的「{key}」阶段为 {value if value not in (None, '') else '空'}（要求 {expected}）")
    return problems


def artifact_problems(repo_root: Path, indep, spec_id: str, report) -> list[str]:
    """产物文件与结构：spec/plan/tasks 存在且非空、任务全勾选、满足 039 下限。"""
    problems: list[str] = []
    base = repo_root / spec_dir_of(indep, spec_id)
    for name in ("spec.md", "plan.md", "tasks.md"):
        path = base / name
        exists = path.is_file()
        size = path.stat().st_size if exists else 0
        ok = exists and size > 0
        report.check(f"规格 {spec_id} 产物 {name}", ok, f"{path}" if ok else f"缺失或为空：{path}")
        if not ok:
            problems.append(f"{spec_id} 的 {name} 缺失或为空：{path}")
    if problems:
        return problems

    tasks = parse_tasks(base / "tasks.md")
    # 059：勾选的每条任务都要写明证据，勾了却没证据等于假完成。
    # 已勾选行只在本技能内解析，不依赖各技能共用名的公共模块（同名模块会互相覆盖）。
    checked_lines = [
        line.strip()
        for line in (base / "tasks.md").read_text(encoding="utf-8").splitlines()
        if re.match(r"^\s*- \[[xX]\]", line)
    ]
    evidence_missing = [
        line for line in checked_lines
        if "｜证据：" not in line or line.split("｜证据：", 1)[1].strip() == ""
    ]
    report.check(
        f"规格 {spec_id} 任务证据齐备",
        not evidence_missing,
        f"{len(checked_lines)} 条已勾选，缺证据 {len(evidence_missing)} 条",
    )
    if evidence_missing:
        problems.append(
            f"{spec_id} 有 {len(evidence_missing)} 条勾选任务没写证据：{evidence_missing[0][:60]}"
        )
    ok = not tasks["unchecked"] and tasks["checked"] > 0
    report.check(
        f"规格 {spec_id} 任务全部勾选",
        ok,
        f"已勾选 {tasks['checked']} 条，未勾选 {len(tasks['unchecked'])} 条",
    )
    if not ok:
        problems.append(
            f"{spec_id} 的 tasks.md 有 {len(tasks['unchecked'])} 条未勾选任务"
            + (f"（如：{tasks['unchecked'][0]}）" if tasks["unchecked"] else "（空清单不算完成）")
        )

    spec_path = base / "spec.md"
    stories = parse_spec(spec_path)
    numbers = structure_numbers(spec_path)
    actual = {"us": len(stories), "scen": scenario_count(stories), **numbers}
    short = {k: f"{actual[k]}/{STRUCT_FLOOR[k]}" for k in STRUCT_FLOOR if actual[k] < STRUCT_FLOOR[k]}
    report.check(
        f"规格 {spec_id} 结构达标",
        not short,
        "US/scen/FR/edge = {us}/{scen}/{fr}/{edge}".format(**actual)
        if not short
        else "低于下限：" + "、".join(f"{k} {v}" for k, v in short.items()),
    )
    if short:
        problems.append(f"{spec_id} 结构未达下限（039）：" + "、".join(f"{k} {v}" for k, v in short.items()))
    return problems


def build_parser():
    # 统一参数 --dry-run/--apply/--no-stage 由 _tf_common.base_parser 提供。
    parser = base_parser(
        "仅开发 Agent 执行④开发验收：需②测试设计完成并清单齐备；只校验三类对象开发侧状态并写 ver.开发验收=done（不写三类对象状态、不写测试验收），发布测试版本并闭合冻结用例清单；旧契约受管试点自动走一次封版，身份模型/迁移 board@8 项目需显式 --seal 才封版并生成唯一验收待办"
    )
    parser.add_argument(
        "--seal", action="store_true",
        help="强制走 073 一次封版流程（需 --build-receipt/--artifact-ref 等；旧契约受管试点自动启用，身份模型/迁移 board@8 即使遗留 managed_pilot=true 也需显式指定）",
    )
    parser.add_argument("--build-receipt", default=None, help="构建回执 JSON 文件或内联 JSON")
    parser.add_argument("--artifact-ref", default=None, help="归档根目录下制品相对路径")
    parser.add_argument("--artifact-digest", default=None, help="制品摘要 sha256:<64位>")
    parser.add_argument("--source-commit", default=None, help="封存源码提交")
    parser.add_argument("--default-line", default=None, help="默认线（tf-dev-plan 记录）")
    parser.add_argument("--base-line", default=None, help="实际基线（tf-dev-plan 记录）")
    parser.add_argument("--config-contract", default=None, help="配置契约 JSON 文件或内联 JSON")
    parser.add_argument("--operation-id", default=None, help="封版操作号；缺省用 seal-<版本>")
    parser.add_argument("--expected-revision", type=int, default=0, help="封版期望修订，首次为 0")
    return parser


def _json_arg(value: str | None, label: str):
    """读 JSON 文件或内联 JSON；缺省返回 None。"""
    if value is None:
        return None
    path = Path(value)
    text = path.read_text(encoding="utf-8") if path.is_file() else value
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SkillFailure(f"{label} 不是合法 JSON：{exc}") from exc


def _project_init_view(client) -> dict:
    try:
        view = client.get(f"/api/projects/{client.project}/init")
        return view if isinstance(view, dict) else {}
    except SkillFailure:
        return {}


def _is_identity_project(client) -> bool:
    try:
        view = client.get(f"/api/projects/{client.project}/identity")
    except SkillFailure:
        return False
    return isinstance(view, dict) and bool(view.get("identity_model"))


def _seal_required(client, args) -> bool:
    if getattr(args, "seal", False):
        return True
    if _is_identity_project(client):
        # board@8 身份项目：迁移遗留的旧 project_inits 只读保留，不再自动进入
        # 旧受管试点的“一次封版”；需要封版时由调用方显式 --seal。
        return False
    view = _project_init_view(client)
    if not (view.get("initialized") and view.get("managed_pilot")):
        return False
    # 083：本版不实现测试Agent选择；只有开发责任、没有测试责任的新建版本
    # 先完成前四灯，不进入需要测试责任的一次封版。测试责任后续场景补齐后再封版。
    version = (view.get("versions") or {}).get(args.version) or {}
    if version.get("status") == "dev_ready" and not version.get("test_agent"):
        return False
    return True


def _seal_payload(client, args) -> dict:
    payload: dict = {
        "version_id": args.version,
        "operation_id": getattr(args, "operation_id", None) or f"seal-{args.version}",
        "expected_revision": int(getattr(args, "expected_revision", 0) or 0),
    }
    for key in (
        "source_commit", "default_line", "base_line", "artifact_ref", "artifact_digest",
    ):
        value = getattr(args, key, None)
        if value is not None:
            payload[key] = value
    receipt = _json_arg(getattr(args, "build_receipt", None), "--build-receipt")
    if receipt is not None:
        payload["build_receipt"] = receipt
    contract = _json_arg(getattr(args, "config_contract", None), "--config-contract")
    if contract is not None:
        payload["config_contract"] = contract
    return payload


def seal_preflight(client, args, report) -> dict:
    """封版前置预检：缺构建回执、归档不可取用或摘要不一致时在写验收前停下。"""
    payload = _seal_payload(client, args)
    resp = client._request(
        "POST",
        f"/api/agent/v3/projects/{client.project}/deliveries/preflight",
        payload,
    )
    if resp["http"] != 200 or not isinstance(resp.get("payload"), dict):
        raise SkillFailure(
            f"封版预检失败：{resp.get('error') or resp['http']}",
            state="unknown" if resp["state"] == "unknown" else "failed",
        )
    data = resp["payload"]
    for item in data.get("checks", []):
        report.check(
            f"封版预检：{item.get('name')}", bool(item.get("ok")), str(item.get("detail") or "")
        )
    if not data.get("ok"):
        raise SkillFailure(
            "封版预检未通过：" + "；".join(str(p) for p in data.get("problems", []))
        )
    report.note("seal_preflight", {"ok": True, "payload": payload})
    return payload


def submit_seal(client, args, payload: dict, report) -> dict:
    """提交一次封版；同操作号重试与结果未知均按版本交付回读对账。"""
    resp = client._request(
        "POST", f"/api/agent/v3/projects/{client.project}/deliveries", payload
    )
    if resp["state"] != "success":
        if resp["state"] == "unknown":
            read = client._request(
                "GET",
                f"/api/agent/v3/projects/{client.project}/deliveries/by-version/{args.version}",
            )
            if read["http"] == 200 and isinstance(read.get("payload"), dict):
                view = read["payload"]
                data = {
                    "delivery_id": view.get("id"),
                    "work_id": view.get("work_id"),
                    "status": view.get("status"),
                    "manifest_digest": view.get("manifest_digest"),
                    "artifact_digest": (view.get("artifact") or {}).get("digest"),
                    "revision": view.get("revision"),
                }
                report.write(
                    f"delivery/{data['delivery_id']}", "seal",
                    {"reconciled": True}, "success",
                )
                return data
        raise SkillFailure(
            f"封版失败：{resp.get('error') or resp['http']}",
            state="unknown" if resp["state"] == "unknown" else "failed",
        )
    data = resp.get("payload") or {}
    if data.get("result") != "success":
        raise SkillFailure(f"封版失败：{resp.get('error') or '响应不完整'}")
    report.write(
        f"delivery/{data.get('delivery_id')}", "seal", data.get("manifest_digest"),
        "success", resp["http"],
    )
    report.readback(f"delivery/{data.get('delivery_id')}", data)
    report.check(
        "封版与第四灯同事务完成",
        data.get("nodes", {}).get("开发验收") == "done",
        f"开发验收={data.get('nodes', {}).get('开发验收')}",
    )
    report.check(
        "唯一主验收待办已生成",
        bool(data.get("work_id")),
        f"work_id={data.get('work_id')}",
    )
    return data


TEST_VERSION_FIELD = "测试版本号"
CASE_MANIFEST_FIELD = "用例清单"
SOURCE_INDEP_FIELDS = ("来源独立需求", "来源规格")


def _case_source_values(case_table, values: dict, names: tuple[str, ...]) -> set[str]:
    out: set[str] = set()
    for name in names:
        field = case_table.field(name)
        if field is None:
            continue
        raw = values.get(field["id"])
        if isinstance(raw, str) and raw:
            out.add(raw)
        elif isinstance(raw, list):
            out.update(str(item) for item in raw if item)
    return out


def close_case_manifest(client, ver, args, report) -> None:  # P18：第四灯发布测试版本并闭合用例清单
    """087：开发验收通过时校验并闭合版本用例清单（设计清单）。

    第四灯闭合点是``开发验收=done``：此函数只做闭合前校验，拒绝空清单、缺用例、
    规格无来源用例、已知bug有关联用例未纳入清单；闭合后由tf-test-plan门禁拒绝追加。
    旧项目（版本表无`用例清单`字段）跳过，不阻断历史项目。
    """
    if ver.fid(CASE_MANIFEST_FIELD, required=False) is None:
        report.check("版本用例清单闭合", True, "版本表无「用例清单」字段，跳过（旧项目）")
        return
    manifest = list(ver.relation(args.version, CASE_MANIFEST_FIELD))
    specs = list(ver.relation(args.version, "独立需求管理"))
    bugs = list(ver.relation(args.version, "关联的已知bug")) if ver.fid("关联的已知bug", required=False) else []
    if not manifest and not specs and not bugs:
        report.check("版本用例清单闭合", True, f"{args.version}：无规格/无已知bug，空清单闭合")
        report.note("case_manifest", [])
        return
    if not manifest:
        raise SkillFailure(
            "版本用例清单为空，不能发布测试版本；请先用 tf-create-case/tf-test-plan 完成用例清单"
        )
    case_table = client.table("case")
    case_table.require(["用例号"])
    missing = [cid for cid in manifest if not case_table.row_exists(cid)]
    if missing:
        raise SkillFailure("版本用例清单引用的用例不存在：" + "、".join(missing))

    uncovered: list[str] = []
    for spec_id in specs:
        covered = False
        for case_id in manifest:
            values = case_table.rows.get(case_id) or {}
            if spec_id in _case_source_values(case_table, values, SOURCE_INDEP_FIELDS):
                covered = True
                break
        if not covered:
            uncovered.append(spec_id)
    if uncovered:
        raise SkillFailure(
            "以下本版规格在用例清单中没有来源用例：" + "、".join(uncovered)
            + "；请先通过 tf-create-case/tf-test-plan 补齐后再发布测试版本"
        )

    if bugs:
        bug_table = client.table("bug")
        bug_table.require(["编号"])
        link_name = "关联用例" if bug_table.fid("关联用例", required=False) else "验证用例"
        if bug_table.fid(link_name, required=False) is None:
            raise SkillFailure("缺陷表缺少「关联用例」字段，无法校验已知bug用例闭合")
        missing_bug_cases: list[str] = []
        absent_in_manifest: list[str] = []
        for bug_id in bugs:
            raw = bug_table.value(bug_id, link_name) or []
            ids = [str(item) for item in (raw if isinstance(raw, list) else [raw]) if item]
            if not ids:
                missing_bug_cases.append(bug_id)
                continue
            not_in = [cid for cid in ids if cid not in manifest]
            if not_in:
                absent_in_manifest.extend(f"{bug_id}:{cid}" for cid in not_in)
        if missing_bug_cases:
            raise SkillFailure(
                "本版已知bug缺少关联用例，不能闭合：" + "、".join(missing_bug_cases)
            )
        if absent_in_manifest:
            raise SkillFailure(
                "本版已知bug的关联用例未全部纳入用例清单，不能闭合："
                + "、".join(absent_in_manifest)
            )
    report.check(
        "版本用例清单闭合",
        True,
        f"{args.version}：{len(manifest)} 条用例；规格 {len(specs)} 份；已知bug {len(bugs)} 条全部覆盖",
    )
    report.note("case_manifest", manifest)


def record_test_version(client, ver, args, report) -> None:
    """050：把本版的测试版本号写进版本行（`<正式版本号>test`），不建独立版本行。

    字段不存在时跳过——旧项目没迁移过，不让它阻断开发验收；写入幂等，已有值不动。
    """
    if not ver.fid(TEST_VERSION_FIELD, required=False):
        report.check("测试版本号已记录", True, "版本表无「测试版本号」字段，跳过（未迁移项目）")
        return
    expected = f"{args.version}test"
    current = ver.value(args.version, TEST_VERSION_FIELD)
    if current:
        report.check("测试版本号已记录", True, f"已有值 {current}（幂等，不覆盖）")
        return
    if args.dry_run:
        report.check("测试版本号已记录", True, f"dry-run：将写 {expected}")
        return
    detail = client.write_verified(
        "update", "ver", args.version,
        {ver.fid(TEST_VERSION_FIELD): expected}, {TEST_VERSION_FIELD: expected},
    )
    report.write(f"ver/{args.version}", TEST_VERSION_FIELD, expected, detail["state"], detail.get("http"), detail.get("error"))
    if detail["state"] != "success":
        raise SkillFailure(
            f"写测试版本号失败：{detail.get('error') or '回读不一致'}",
            state=detail["state"],
        )
    report.check("测试版本号已记录", True, expected)

def _mark_dev_accept_failed(client, ver, args, report, reason: str) -> None:  # P22：业务失败写failed并退回开发
    """场景14：业务校验不通过时写开发验收=failed，由后端联动退回开发。

    不适用于 dry-run、--no-stage、已 done、已封版/已发布版本；封版预检失败在
    调用本函数之外（不写 failed，保持 todo）。不回滚三类状态。
    """
    if args.dry_run or getattr(args, "no_stage", False):
        report.check("开发验收失败回退", True, "dry-run/no-stage：不写 failed")
        return
    try:
        current = ver.value(args.version, "开发验收")
        status = ver.value(args.version, "发布状态")
        if current == "done":
            report.check("开发验收失败回退", True, "开发验收已 done，不回退")
            return
        if status != "planned":
            report.check("开发验收失败回退", True, f"发布状态={status}，不回退")
            return
        detail = client.write_verified(
            "update", "ver", args.version,
            {ver.fid("开发验收"): "failed"}, {"开发验收": "failed"},
        )
        report.write(f"ver/{args.version}", "开发验收", "failed",
                     detail["state"], detail.get("http"), detail.get("error"))
        if detail["state"] != "success":
            report.check("开发验收失败回退", False,
                         detail.get("error") or "写 failed 失败")
            return
        fresh = client.table("ver", refresh=True)
        dev_state = fresh.value(args.version, "开发")
        report.check("开发验收失败回退", True,
                     f"开发验收=failed；开发={dev_state}（业务失败原因：{reason[:80]}）")
    except SkillFailure as exc:  # 回退写入失败不能掩盖原始验收错误
        report.check("开发验收失败回退", False, str(exc))


def main(args, report) -> None:
    report.note("role", "软件开发")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)

    ver = client.table("ver")
    ver.require(["版本号", "发布状态", NODE, "独立需求管理"])
    require_version(ver, args.version, report)
    ensure_prior_nodes(ver, args.version, NODE, report)

    try:
        indep = client.table("indep")
        accept_field = _dev_field(indep, ACCEPT_FIELD)
        accept_done = _dev_done(indep, "accepted")
        indep.require(["编号", accept_field, "规格目录", *STAGE_FIELDS.values()])
        specs = ver.relation(args.version, "独立需求管理")
        report.check("版本已关联规格", True, f"{len(specs)} 份：{'、'.join(specs) or '无（空集语义）'}")

        repo_root = resolve_repo_root(args.repo_root)
        blockers: list[str] = []
        statuses: dict[str, dict] = {}
        for spec_id in specs:
            if not indep.row_exists(spec_id):
                blockers.append(f"{spec_id} 不在独立规格需求表中")
                statuses[spec_id] = {"存在": False}
                continue
            implement = indep.value(spec_id, IMPLEMENT_FIELD)
            acceptance = indep.value(spec_id, accept_field)
            statuses[spec_id] = {IMPLEMENT_FIELD: implement, accept_field: acceptance}
            # 049：先审 speckit 流程完备（八阶段），再审产物与结构；不跑单测。
            stage_issues = stage_problems(indep, spec_id, report)
            artifact_issues = artifact_problems(repo_root, indep, spec_id, report)
            if stage_issues or artifact_issues:
                blockers.extend(stage_issues)
                blockers.extend(artifact_issues)
                continue
            if acceptance != accept_done:
                blockers.append(
                    f"{spec_id} {accept_field}不是 {accept_done}（当前 {acceptance or '空'}）；"
                    "开发实施（tf-dev-implement）收口时写入"
                )

        # 依赖需求与缺陷：开发验收要求本版变更单/缺陷开发侧状态就绪（旧契约 passed/closed；board@8 开发状态=done，不要求测试状态）
        dep_table = client.table("dep")
        dep_field = _dev_field(dep_table, "回归状态")
        dep_done = _dev_done(dep_table, "passed")
        dep_table.require(["编号", dep_field])
        bug_table = client.table("bug")
        bug_field = _dev_field(bug_table, "状态")
        bug_done = _dev_done(bug_table, "closed")
        bug_table.require(["编号", bug_field])

        changes = (
            ver.relation(args.version, "依赖需求管理")
            if ver.fid("依赖需求管理", required=False)
            else []
        )
        bugs = (
            ver.relation(args.version, "关联的已知bug")
            if ver.fid("关联的已知bug", required=False)
            else []
        )
        report.check(
            "本版依赖需求已回归",
            not changes or all(dep_table.value(cid, dep_field) == dep_done for cid in changes),
            f"{len(changes)} 条：" + "、".join(
                f"{cid}={dep_table.value(cid, dep_field)}" for cid in changes
            ) if changes else "0 条（空集）",
        )
        report.check(
            "本版缺陷已清零",
            not bugs or all(bug_table.value(bid, bug_field) == bug_done for bid in bugs),
            f"{len(bugs)} 条：" + "、".join(
                f"{bid}={bug_table.value(bid, bug_field)}" for bid in bugs
            ) if bugs else "0 条（空集）",
        )
        for change_id in changes:
            state = dep_table.value(change_id, dep_field)
            if state != dep_done:
                blockers.append(f"变更单 {change_id} 未完成（{dep_field}={state}）")
        for bug_id in bugs:
            state = bug_table.value(bug_id, bug_field)
            if state != bug_done:
                blockers.append(f"缺陷 {bug_id} 未完成（{bug_field}={state}）")

        report.readback(f"indep#status/{args.version}", statuses)
        if blockers:
            raise SkillFailure("开发验收未满足：" + "；".join(blockers))
        close_case_manifest(client, ver, args, report)
    except SkillFailure as exc:
        _mark_dev_accept_failed(client, ver, args, report, str(exc))
        raise

    seal_mode = _seal_required(client, args)
    seal_body = None
    if seal_mode:
        seal_body = seal_preflight(client, args, report)
        report.check("交付封版模式", True, "受管/显式 --seal：缺回执或取包权时第四灯不完成")

    report.note("accept_criteria", "实现完成 + 单测通过（由开发节点采集），无需人工判断")

    report.check(
        "全部规格已验收",
        not blockers,
        f"{len(specs)} 份全部完成（由开发实施写入）" if not blockers else "存在未完成项",
    )
    report.note("spec_acceptance", statuses)

    if seal_mode:
        if args.dry_run:
            report.check("一次封版（dry-run）", True, "预检通过；dry-run 不写入封版与交付")
            snapshot = readback_nodes(client.table("ver", refresh=True), args.version, report)
            report.note("stage_done", stage_done(snapshot))
            report.finish("success")
            return
        sealed = submit_seal(client, args, seal_body or _seal_payload(client, args), report)
        report.note("delivery_id", sealed.get("delivery_id"))
        report.note("delivery_work_id", sealed.get("work_id"))
        report.note("manifest_digest", sealed.get("manifest_digest"))
        snapshot = readback_nodes(client.table("ver", refresh=True), args.version, report)
        report.check(
            "封版后开发验收读回 done",
            snapshot.get("开发验收") == "done",
            f"开发验收={snapshot.get('开发验收')}",
        )
        report.note("stage_done", stage_done(snapshot))
        report.finish("success")
        return

    # 050：开发验收通过即产出测试版本标识；写入版本行字段，不建独立版本行。
    record_test_version(client, ver, args, report)

    advance_node(
        client,
        ver,
        args.version,
        NODE,
        report,
        dry_run=args.dry_run,
        no_stage=args.no_stage,
    )
    snapshot = readback_nodes(client.table("ver", refresh=True), args.version, report)
    report.note("stage_done", stage_done(snapshot))
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-dev-check", build_parser(), main))
