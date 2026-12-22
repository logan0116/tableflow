#!/usr/bin/env python3
"""tf-test-plan：推进版本第 2 节点「测试设计」（身份模型项目由测试 Agent 执行；①③④归开发、②⑤⑥归测试；旧契约保留兼容）。

087 起：
- 用例资产由 ``tf-create-case``（技能内部调用/包含）按 spec 场景设计并记录；
  tf-test-plan 不再从 spec 直接派生 case、也不再创建 run；
- 版本显式设计清单是 ``ver.用例清单``（relation→case）；run 只属于测试阶段；
- 纳入范围：版本规格来源的已有 case、显式 ``--link-case``、``--reuse-from`` 源版本用例、
  版本 ``关联的已知bug`` 的全部 ``关联用例``；不自动纳入无关 case；
- 门禁：只检查版本 ``开发验收=done``（第四灯绿）——已有新增就拒绝；
  四灯前追加时第二灯保持 done，第三/四灯退回 todo。
- ``--dry-run`` 只读预览；``--no-stage`` 只写清单不推进第二灯。

170-AR 第二阶段（只读辅助，不写业务/不新增数据源或字段/第一阶段不新增阻断）：
- ``--coverage-analysis``（别名 --analyze/--coverage-report/--report）：基于既有规格、规则、
  用例与版本清单输出风险分级、覆盖维度适用性、覆盖矩阵与缺口报告；
- ``--design-review``：输出确定性错误/需 Agent 或人工复核风险/需用户决定业务问题三类清单；
- ``--reanalyze --change ...``：输出变化后受影响规格/规则/维度/已有用例/缺口与复用建议；
- 分析类入口始终只读、可与 --dry-run 同用、不推进灯位/不改清单/不自动改规则追踪映射；
  Agent/人工负责风险分级、适用性、业务判断与用户决策，脚本只做确定性统计/定位/提示。
"""

from __future__ import annotations

import re

from _tf_common import (
    SkillFailure,
    base_parser,
    ensure_prior_nodes,
    entry,
    make_client,
    readback_nodes,
    require_version,
    resolve_repo_root,
    same_value,
)

ALLOWED = ("ver", "indep", "dep", "case", "bug")
NODE = "测试设计"
SOURCE_INDEP_FIELDS = ("来源独立需求", "来源规格")  # 085新字段；旧项目回退旧字段
SOURCE_DEP_FIELD = "来源依赖需求"


def build_parser():
    parser = base_parser(
        "仅测试 Agent 执行②测试设计（开发只读）：关联已有用例到版本用例清单；第四灯绿后清单闭合拒绝追加，并提示探索性测试/新版本/显式变更流程；"
        "170-AR 支持只读风险驱动覆盖分析/覆盖矩阵/缺口报告、第二灯设计评审三类分层与变化重分析（不新增强制阻断、不新增数据源/字段）"
    )
    parser.add_argument("--link-case", action="append", default=[], metavar="CASE_ID",
                        help="显式纳入本版的已有用例号；可重复；来源可不在本版交付范围")
    parser.add_argument("--reuse-from", metavar="VERSION",
                        help="复用源版本已闭合/已登记的用例清单；不重新设计用例")
    parser.add_argument("--case", action="append", default=[], metavar="CASE_ID",
                        help="配合 --reuse-from：只复用源版本里的这些已有用例号；可重复")
    parser.add_argument("--select", action="store_true",
                        help="测试 Agent 为多测试 Agent 项目显式选版建立唯一测试责任（不写灯位）")
    parser.add_argument(
        "--coverage-analysis", "--analyze", "--analysis", "--risk-analysis",
        "--coverage-report", "--report", "--risk-report",
        dest="coverage_analysis", action="store_true",
        help="只读输出 170-AR 风险驱动覆盖分析、覆盖矩阵与缺口报告（不写业务/不新增数据源）",
    )
    parser.add_argument(
        "--design-review", "--review", "--review-design", dest="design_review",
        action="store_true",
        help="只读输出第二灯设计评审清单：确定性错误/需 Agent 或人工复核风险/需用户决定业务问题",
    )
    parser.add_argument(
        "--reanalyze", "--reanalysis", "--impact-analysis", dest="reanalyze",
        action="store_true",
        help="只读输出变化后的受影响设计重分析与已有用例复用建议（不自动改清单）",
    )
    parser.add_argument(
        "--change", "--changes", "--change-type", "--changed", dest="changes",
        action="append", default=[],
        metavar="CHANGE",
        help="重分析变化来源，可重复或逗号分隔（如 requirement_added:NEW-AR、scope_changed、rule_changed、case_invalidated:CASE-1、test_responsibility_changed）；--change 也可独立触发重分析",
    )
    return parser


# ---------------------------------------------------------------------------
# 旧测试/辅助函数保留：只做纯决策，不再参与派生/run写入
# ---------------------------------------------------------------------------

def _include_bug_cases(args, report, client, ver) -> list[str]:
    """版本``关联的已知bug``的全部``关联用例``；缺用例属于数据损坏，拒绝。"""
    bugs = (
        ver.relation(args.version, "关联的已知bug")
        if ver.fid("关联的已知bug", required=False)
        else []
    )
    if not bugs:
        report.check("缺陷验证用例", True, "本版未挂缺陷（空集）")
        return []
    bug_table = client.table("bug")
    bug_table.require(["编号"])
    link_field_name = "关联用例" if bug_table.fid("关联用例", required=False) else "验证用例"
    if not bug_table.fid(link_field_name, required=False):
        report.check("缺陷关联用例字段", False, "缺陷表既无「关联用例」也无「验证用例」字段")
        raise SkillFailure(
            "缺陷表缺少「关联用例」字段，bug关联用例无法纳入；先同步缺陷表字段"
        )
    missing: list[str] = []
    case_ids: set[str] = set()
    for bug_id in bugs:
        raw = bug_table.value(bug_id, link_field_name) or []
        ids = [str(item) for item in (raw if isinstance(raw, list) else [raw]) if item]
        if not ids:
            missing.append(bug_id)
        case_ids.update(ids)
    report.check(
        "缺陷都有关联用例",
        not missing,
        f"{len(bugs)} 条缺陷均有用例" if not missing else f"缺用例：{'、'.join(missing)}",
    )
    if missing:
        raise SkillFailure(
            "本版缺陷缺少关联用例，无法纳入用例清单："
            + "、".join(missing)
            + "；bug登记必有全部关联用例，请检查数据是否损坏"
        )
    report.count(bug_cases=len(case_ids))
    return sorted(case_ids)


def _is_identity_project(client) -> bool:
    try:
        view = client.get(f"/api/projects/{client.project}/identity")
    except SkillFailure:
        return False
    return isinstance(view, dict) and bool(view.get("identity_model"))


def split_scope(wanted: list[str], version_specs: list[str]) -> tuple[list[str], list[str]]:
    """035：交付范围与测试范围分离。"""
    version_set = set(version_specs)
    in_scope = [spec_id for spec_id in wanted if spec_id in version_set]
    out_of_scope = [spec_id for spec_id in wanted if spec_id not in version_set]
    return in_scope, out_of_scope


def find_orphans(existing_ids: list[str], derived_ids: list[str], spec_prefix: str) -> list[str]:
    """旧纯函数保留：同前缀但不在本次预期集合里的既有用例。"""
    derived = set(derived_ids)
    return sorted(
        case_id for case_id in existing_ids
        if case_id.startswith(f"{spec_prefix}-") and case_id not in derived
    )


def _source_indep_name(case_table) -> str:
    for name in SOURCE_INDEP_FIELDS:
        if case_table.field(name) is not None:
            return name
    raise SkillFailure("用例表缺少字段「来源独立需求」（旧项目为「来源规格」）")


def _relations(case_table, row_values: dict, name: str) -> set[str]:
    field = case_table.field(name)
    if field is None:
        return set()
    raw = row_values.get(field["id"])
    if raw is None:
        return set()
    if isinstance(raw, list):
        return {str(item) for item in raw if item}
    return {str(raw)} if raw else set()


def _case_sources(case_table, row_values: dict) -> set[str]:
    names = (*SOURCE_INDEP_FIELDS, SOURCE_DEP_FIELD)
    found: set[str] = set()
    for name in names:
        found |= _relations(case_table, row_values, name)
    return found


def _source_manifest_cases(args, report, client, ver, case_table) -> list[str]:
    """--reuse-from：取源版本用例清单（新字段；旧项目回退测试用例/run→case）。"""
    source = args.reuse_from
    if not ver.row_exists(source):
        raise SkillFailure(f"源版本 {source} 不存在")
    manifest_field = ver.fid("用例清单", required=False)
    source_cases: list[str] = []
    if manifest_field is not None:
        source_cases = list(ver.relation(source, "用例清单"))
    if not source_cases:
        # 旧项目兼容：源版本测试用例是 run id（<版本>--<用例>）
        run_ids = ver.relation(source, "测试用例")
        for run_id in run_ids:
            text = str(run_id)
            source_cases.append(text.split("--", 1)[1] if "--" in text else text)
        source_cases = list(dict.fromkeys(source_cases))
    report.check("源版本有用例", bool(source_cases), f"{source}：{len(source_cases)} 条")
    if not source_cases:
        raise SkillFailure(f"源版本 {source} 没有用例清单，无法复用")
    if args.case:
        wanted = list(dict.fromkeys(args.case))
        missing = [item for item in wanted if item not in source_cases]
        report.check("指定的用例都在源版本里", not missing,
                     f"{len(wanted)} 条已确认" if not missing else f"源版本没有：{'、'.join(missing)}")
        if missing:
            raise SkillFailure(f"源版本 {source} 没有这些用例，无法复用：{'、'.join(missing)}")
        source_cases = wanted
    return source_cases


def _validate_select_capabilities(client, report) -> dict:
    """148：严格校验能力查询，失败/未知/角色不符不得包装成功。"""
    resp = client._request(
        "GET", f"/api/agent/v3/projects/{client.project}/capabilities"
    )
    state = resp.get("state")
    if state != "success":
        raise SkillFailure(
            f"能力查询失败（HTTP {resp.get('http')}）：{resp.get('error') or '无法确认调用方能力'}",
            state="unknown" if state == "unknown" else "failed",
        )
    payload = resp.get("payload")
    if not isinstance(payload, dict) or payload.get("result") != "success":
        raise SkillFailure(
            "能力查询响应格式异常（缺少 success 信封）",
            state="unknown",
        )
    data = payload.get("data")
    if not isinstance(data, dict):
        raise SkillFailure(
            "能力查询响应缺少 data 或字段类型异常",
            state="unknown",
        )
    contract = data.get("contract")
    if not isinstance(contract, str) or not contract.strip():
        raise SkillFailure("能力查询响应缺少 contract 字段", state="unknown")
    managed = data.get("managed")
    if not isinstance(managed, bool):
        raise SkillFailure("能力查询响应 managed 字段缺失或类型异常", state="unknown")
    if managed is not True:
        raise SkillFailure(
            f"项目契约 {data.get('contract_id') or contract} 未受管或契约不支持测试选版（managed=false）",
            state="failed",
        )
    if "caller_role" not in data:
        raise SkillFailure(
            "能力查询未返回 caller_role，无法确认当前测试身份",
            state="failed",
        )
    role = data.get("caller_role")
    if not isinstance(role, str) or not role:
        raise SkillFailure(
            "能力查询 caller_role 字段类型异常",
            state="unknown",
        )
    if role != "test":
        raise SkillFailure(
            f"只有测试 Agent 可以选择测试责任；当前角色 {role}",
            state="failed",
        )
    report.check(
        "能力查询与测试角色校验", True,
        f"contract={contract} managed=true caller_role=test",
    )
    return data


def _preview_capabilities(client, report) -> dict:
    previous_preview = getattr(client, "preview_read_only", False)
    client.preview_read_only = True
    try:
        return _validate_select_capabilities(client, report)
    finally:
        client.preview_read_only = previous_preview



def _optional_relation(table, row_id: str, name: str) -> list[str]:
    if table.field(name) is None:
        return []
    try:
        return [str(item) for item in table.relation(row_id, name) if item]
    except Exception:
        return []


def _optional_value(table, row_id: str, name: str, default=None):
    if table.field(name) is None:
        return default
    try:
        return table.value(row_id, name, default)
    except Exception:
        return default


def _analysis_context(client, args):
    ver = client.table("ver")
    ver.require(["版本号", "发布状态"])
    require_version(ver, args.version, report=_NoopReport(), require_planned=False)
    version = {
        "id": args.version,
        "publish_status": _optional_value(ver, args.version, "发布状态"),
        "dev_accept": _optional_value(ver, args.version, "开发验收"),
        "manifest": _optional_relation(ver, args.version, "用例清单"),
        "specs": _optional_relation(ver, args.version, "独立需求管理"),
        "deps": _optional_relation(ver, args.version, "依赖需求管理"),
        "known_bugs": _optional_relation(ver, args.version, "关联的已知bug"),
        "found_bugs": _optional_relation(ver, args.version, "本版发现"),
        "nodes": {
            name: _optional_value(ver, args.version, name)
            for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")
        },
    }
    indep = client.table("indep")
    dep = client.table("dep")
    bug = client.table("bug")
    case = client.table("case")
    case.require(["用例号"])
    source_indep = _source_indep_name(case)
    case_fields = {name: case.field(name) for name in (
        "用例号", "用例名", "前置条件", "操作步骤", "预期结果", "优先级",
        source_indep, SOURCE_DEP_FIELD, "来源bug",
    )}
    specs = []
    for spec_id in version["specs"]:
        if not indep.row_exists(spec_id):
            specs.append({
                "id": spec_id, "clause": "", "title": spec_id,
                "spec_dir": "", "spec_dir_field_exists": indep.field("规格目录") is not None,
                "row_missing": True,
            })
            continue
        specs.append({
            "id": spec_id,
            "title": spec_id,
            "clause": _optional_value(indep, spec_id, "条款", ""),
            "spec_dir": _optional_value(indep, spec_id, "规格目录", ""),
            "spec_dir_field_exists": indep.field("规格目录") is not None,
        })
    deps = []
    for dep_id in version["deps"]:
        dep_row_exists = dep.row_exists(dep_id)
        deps.append({
            "id": dep_id,
            "clause": _optional_value(dep, dep_id, "条款", "") if dep_row_exists else "",
            "impact": _optional_value(dep, dep_id, "影响面", "") if dep_row_exists else "",
            "affected": _optional_value(dep, dep_id, "受影响条款", "") if dep_row_exists else "",
            "related_specs": _optional_relation(dep, dep_id, "关联的独立规格需求") if dep_row_exists else [],
            "spec_dir": _optional_value(dep, dep_id, "规格目录", "") if dep_row_exists else "",
        })
    bug_ids = list(dict.fromkeys([*version["known_bugs"], *version["found_bugs"]]))
    bugs = []
    for bug_id in bug_ids:
        if not bug.row_exists(bug_id):
            bugs.append({
                "id": bug_id, "title": bug_id, "status": "",
                "statement": "", "evidence": "", "case_ids": [],
            })
            continue
        linked_cases = _optional_relation(bug, bug_id, "关联用例")
        if not linked_cases:
            linked_cases = _optional_relation(bug, bug_id, "验证用例")
        bugs.append({
            "id": bug_id,
            "title": _optional_value(bug, bug_id, "标题", bug_id),
            "status": _optional_value(bug, bug_id, "状态", ""),
            "test_status": _optional_value(bug, bug_id, "测试状态", ""),
            "statement": _optional_value(bug, bug_id, "影响说明", "") or _optional_value(bug, bug_id, "标题", ""),
            "evidence": _optional_value(bug, bug_id, "证据", ""),
            "case_ids": linked_cases,
        })
    cases = []
    for case_id, row in case.rows.items():
        if not isinstance(row, dict):
            continue
        def cval(name: str, default=""):
            field = case_fields.get(name)
            if not field:
                return default
            return row.get(field.get("id"), default)
        cases.append({
            "id": str(case_id),
            "case_no": cval("用例号", str(case_id)),
            "name": cval("用例名", ""),
            "precondition": cval("前置条件", ""),
            "steps": cval("操作步骤", ""),
            "expect": cval("预期结果", ""),
            "priority": cval("优先级", ""),
            "sources": {
                "indep": sorted(_relations(case, row, source_indep)),
                "dep": sorted(_relations(case, row, SOURCE_DEP_FIELD)),
                "bug": sorted(_relations(case, row, "来源bug")),
            },
        })
    targets = {
        "indep": set(indep.rows),
        "dep": set(dep.rows),
        "bug": set(bug.rows),
        "case": set(case.rows),
    }
    return {
        "version": version,
        "specs": specs,
        "deps": deps,
        "bugs": bugs,
        "cases": cases,
        "targets": targets,
        "manifest": version["manifest"],
        "version_id": args.version,
    }


class _NoopReport:
    def check(self, *_args, **_kwargs):
        return None

    def write(self, *_args, **_kwargs):
        return None

    def readback(self, *_args, **_kwargs):
        return None

    def count(self, **_kwargs):
        return None

    def note(self, *_args, **_kwargs):
        return None

    def finish(self, *_args, **_kwargs):
        return None


def run_analysis_mode(args, report, client) -> None:
    """170-AR 只读分析入口：不写业务、不写新字段、不阻断既有第二灯流程。"""
    import risk_coverage

    requested_modes = []
    if getattr(args, "coverage_analysis", False):
        requested_modes.append("coverage-analysis")
    if getattr(args, "design_review", False):
        requested_modes.append("design-review")
    if getattr(args, "reanalyze", False) or getattr(args, "changes", None):
        requested_modes.append("reanalysis")
    if not requested_modes:
        requested_modes.append("coverage-analysis")
    report.data["mode"] = "dry-run"
    report.note("read_only", True)
    report.note("analysis_mode", requested_modes)
    if getattr(args, "apply", False):
        report.note("apply_ignored_read_only", True)
    repo_root = resolve_repo_root(getattr(args, "repo_root", None))
    if not (repo_root / "docs" / "rules" / "current").is_dir():
        cwd = Path.cwd()
        if (cwd / "docs" / "rules" / "current").is_dir():
            repo_root = cwd
    context = _analysis_context(client, args)
    try:
        analysis = risk_coverage.analyze_context(
            repo_root, context, changes=list(getattr(args, "changes", None) or [])
        )
    except risk_coverage.AnalysisInputError as exc:
        raise SkillFailure(str(exc), state="failed") from exc
    report.note("analysis", analysis)
    for key in (
        "version", "summary", "data_sources", "risk_levels", "risk_analysis",
        "high_risk_domains", "risk_tips", "coverage_dimensions",
        "dimension_applicability", "coverage_matrix", "gap_report",
        "duplicate_cases", "invalid_references", "unclear_scope",
        "vague_expected_cases", "rule_evidence", "high_risk_rules",
        "review_checklist", "deterministic_errors", "agent_review_risks",
        "user_decisions", "responsibility_boundary", "non_blocking",
        "new_blocking_gate", "blocking_impact", "manifest", "reanalysis",
    ):
        if key in analysis:
            report.note(key, analysis[key])
    report.note("writes_expected", [])
    report.note("new_data_source", False)
    report.note("test_plan_md_required", False)
    report.note("new_business_fields_required", False)
    report.check(
        "只读分析/评审/重分析入口", True,
        f"版本 {args.version}；不写业务、不写 test-plan.md/新字段/第二套数据源；"
        "第一阶段不新增强制阻断",
    )
    report.check(
        "规格与既有第二灯前置条件", True,
        "已读取既有规格/规则/用例/版本清单；缺失规格目录或结构不合格按既有前置校验报错",
    )
    report.check(
        "分级与职责边界", True,
        "Agent/人工负责风险分级、维度适用性与业务决策；脚本仅做确定性统计、矩阵、定位与提示",
    )
    report.check(
        "阻断口径", True,
        "覆盖缺口/风险提示仅报告与评审提示，不阻断清单写入与第二灯推进；既有确认校验保持不变",
    )
    counts = analysis.get("summary") or {}
    report.count(**{
        "spec_items": counts.get("spec_items", 0),
        "selected_cases": counts.get("selected_cases", 0),
        "matrix_rows": counts.get("matrix_rows", 0),
        "gaps": counts.get("gaps", 0),
        "deterministic_errors": len(analysis.get("deterministic_errors") or []),
        "agent_review_risks": len(analysis.get("agent_review_risks") or []),
        "user_decisions": len(analysis.get("user_decisions") or []),
        "writes": 0,
    })
    report.finish("success")


def analyze_coverage(repo_root, context, changes=None):
    """测试/调用方友好别名：调用 risk_coverage.analyze。"""
    import risk_coverage
    return risk_coverage.analyze(repo_root, context, changes)


def main(args, report) -> None:  # P18：版本用例清单设计与第四灯闭合
    report.note("role", "软件测试")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)
    analysis_requested = bool(
        getattr(args, "coverage_analysis", False)
        or getattr(args, "design_review", False)
        or getattr(args, "reanalyze", False)
        or getattr(args, "changes", None)
    )
    if analysis_requested:
        if (
            getattr(args, "select", False)
            or getattr(args, "link_case", None)
            or getattr(args, "reuse_from", None)
            or getattr(args, "case", None)
        ):
            raise SkillFailure(
                "--coverage-analysis/--design-review/--reanalyze/--change 为只读分析入口，"
                "不能与 --select/--link-case/--reuse-from/--case 同时使用",
                state="failed",
            )
        run_analysis_mode(args, report, client)
        return
    if getattr(args, "select", False):
        if getattr(args, "link_case", None) or getattr(args, "reuse_from", None) or getattr(args, "case", None):
            raise SkillFailure(
                "--select 不能与 --link-case/--reuse-from/--case 同时使用",
                state="failed",
            )
        if getattr(args, "no_stage", False):
            raise SkillFailure("--select 不支持 --no-stage", state="failed")
        ver = client.table("ver")
        ver.require(["版本号", "发布状态", "测试设计", "测试", "测试验收"])
        require_version(ver, args.version, report, require_planned=False)
        dry_run = bool(getattr(args, "dry_run", False))
        # 148：先用不记录联测的只读能力校验路径确认身份/角色；失败/未知不得伪装成功。
        _preview_capabilities(client, report)
        if dry_run:
            status = ver.value(args.version, "发布状态")
            nodes = {name: ver.value(args.version, name) for name in ("测试", "测试验收")}
            if status != "planned":
                raise SkillFailure(f"版本 {args.version} 发布状态是 {status}，只有 planned 版本可以选版")
            if nodes["测试"] != "todo" or nodes["测试验收"] != "todo":
                raise SkillFailure(
                    f"版本 {args.version} 测试阶段已推进（{nodes}），不能选版"
                )
            report.check(
                "测试Agent选版预演", True,
                f"版本 {args.version}；dry-run：不写委派/修订/灯位/清单",
            )
            report.note("planned", {"version": args.version, "action": "select_test_agent"})
            report.finish("success")
            return
        # 正式选版保留正常联测记录行为（仅有效测试身份走到此处）。
        _validate_select_capabilities(client, report)
        resp = client._request(
            "POST",
            f"/api/agent/projects/{client.project}/versions/{args.version}/test-agent",
            {},
        )
        if resp.get("state") != "success":
            raise SkillFailure(
                f"测试 Agent 选版建立测试责任失败：{resp.get('error') or '回读不一致'}",
                state=resp.get("state"),
            )
        payload = resp.get("payload") or {}
        report.check(
            "测试责任选版", True,
            f"test_agent={payload.get('test_agent')} revision={payload.get('revision')}",
        )
        report.note("select", payload)
        report.finish("success")
        return

    # 148：身份项目普通 dry-run 同样校验有效测试身份，零副作用（旧契约保持只读兼容）。
    if getattr(args, "dry_run", False) and _is_identity_project(client):
        _preview_capabilities(client, report)

    ver = client.table("ver")
    ver.require(["版本号", "发布状态", NODE, "开发验收", "独立需求管理", "关联的已知bug"])
    require_version(ver, args.version, report, require_planned=False)
    ensure_prior_nodes(ver, args.version, NODE, report)
    if ver.fid("用例清单", required=False) is None:
        raise SkillFailure(
            "版本表缺少「用例清单」字段（087）：请先迁移/使用新契约；旧项目缺少显式设计清单"
        )
    ver = client.table("ver", refresh=True)

    case_table = client.table("case")
    case_table.require(["用例号"])
    source_indep = _source_indep_name(case_table)
    if case_table.field(SOURCE_DEP_FIELD) is None:
        report.check("来源依赖需求字段", True, "用例表无来源依赖需求字段（旧项目）")
    bug_table = client.table("bug")
    bug_cases = _include_bug_cases(args, report, client, ver)

    version_specs = list(ver.relation(args.version, "独立需求管理"))
    version_deps = list(ver.relation(args.version, "依赖需求管理"))
    if not (version_specs or version_deps or bug_cases):
        raise SkillFailure(
            f"版本 {args.version} 当前没有交付范围（独立需求/依赖需求/已知缺陷均为空），"
            "不能推进「测试设计」；请先补范围、追加需求或关闭版本"
        )
    selected: set[str] = set()
    auto_spec_cases: dict[str, list[str]] = {spec_id: [] for spec_id in version_specs}
    for case_id, values in case_table.rows.items():
        if not isinstance(values, dict):
            continue
        indep_sources = _relations(case_table, values, source_indep)
        dep_sources = _relations(case_table, values, SOURCE_DEP_FIELD)
        if indep_sources & set(version_specs) or dep_sources & set(version_deps):
            selected.add(case_id)
            for spec_id in version_specs:
                if spec_id in indep_sources:
                    auto_spec_cases[spec_id].append(case_id)
    report.check(
        "版本规格来源用例",
        True,
        f"按来源自动纳入 {len(selected)} 条；规格 {len(version_specs)} 份",
    )

    # 规格必须有用例覆盖（由内部 create-case 设计并记录）
    uncovered = [spec_id for spec_id, ids in auto_spec_cases.items() if not ids]
    if uncovered:
        raise SkillFailure(
            "以下规格还没有来源用例：" + "、".join(uncovered)
            + "；请先在 tf-test-plan 内部按 tf-create-case 说明为规格场景创建用例"
        )

    explicit = list(dict.fromkeys(args.link_case or []))
    missing_explicit = [cid for cid in explicit if not case_table.row_exists(cid)]
    if missing_explicit:
        raise SkillFailure("显式关联的用例不存在：" + "、".join(missing_explicit))
    selected.update(explicit)

    if args.reuse_from:
        reuse = _source_manifest_cases(args, report, client, ver, case_table)
        missing_reuse = [cid for cid in reuse if not case_table.row_exists(cid)]
        if missing_reuse:
            raise SkillFailure("源版本清单引用的用例不存在：" + "、".join(missing_reuse))
        selected.update(reuse)
    elif args.case:
        raise SkillFailure("--case 只能配合 --reuse-from 使用；直接纳入已有用例请用 --link-case")

    for bug_case in bug_cases:
        if not case_table.row_exists(bug_case):
            raise SkillFailure(f"缺陷关联用例 {bug_case} 在用例表中不存在")
    selected.update(bug_cases)

    current = list(ver.relation(args.version, "用例清单"))
    current_set = set(current)
    ordered_merged = [
        *current,
        *[cid for cid in sorted(selected) if cid not in current_set],
    ]
    merged = ordered_merged
    new_cases = sorted(set(selected) - current_set)
    removed = sorted(current_set - set(merged))
    report.check(
        "纳入范围",
        True,
        f"现有 {len(current)} 条；本次选中 {len(selected)} 条；新增 {len(new_cases)} 条"
        + (f"；保留 {len(removed)} 条未在前次范围" if removed else ""),
    )
    report.count(selected_cases=len(selected), existing_cases=len(current),
                 new_cases=len(new_cases), bug_cases=len(bug_cases), manifest_cases=len(merged))

    dev_accept = ver.value(args.version, "开发验收")
    if dev_accept == "done":
        raise SkillFailure(
            f"版本 {args.version} 开发验收已通过（第四灯绿），测试版本用例清单已闭合，"
            "普通追加一律拒绝（含新成员/重复成员/空新增/旧快照）。"
            "⑤漏测请改用探索性测试并单独记录、创建新版本，或走独立授权清单调整流程；"
            "原清单与执行证据保留"
        )
    report.check(
        "第四灯门禁",
        True,
        f"开发验收={dev_accept}；四灯未绿，允许安全追加",
    )

    # 4) 写入版本用例清单（+第二灯done；有新增时第三/四灯退回todo）
    identity_model = _is_identity_project(client)
    values: dict[str, object] = {}
    expected: dict[str, object] = {}
    if ordered_merged != current:
        values[ver.fid("用例清单")] = ordered_merged
        expected["用例清单"] = ordered_merged
    reset_fields: list[str] = []
    if new_cases:
        for name in ("开发", "开发验收"):
            field_id = ver.fid(name, required=False)
            if field_id is not None and ver.value(args.version, name) != "todo":
                expected[name] = "todo"
                reset_fields.append(name)
                if not identity_model:
                    # 旧契约兼容：旧服务端无自动退灯，继续随清单提交退灯字段。
                    values[field_id] = "todo"
    if not args.no_stage and ver.value(args.version, NODE) != "done":
        values[ver.fid(NODE)] = "done"
        expected[NODE] = "done"
    report.note("reset_stages", reset_fields)

    if not values:
        report.check("版本用例清单", True, "清单与灯态无需变化（幂等）")
        readback_nodes(client.table("ver", refresh=True), args.version, report)
        report.finish("success")
        return
    if args.dry_run:
        report.write(f"ver/{args.version}", "用例清单/节点", sorted(expected), "skipped", error="dry-run：未写")
        report.note("planned", {"manifest_cases": merged, "new_cases": new_cases, "reset_stages": reset_fields})
        report.finish("success")
        return
    detail = client.write_verified("update", "ver", args.version, values, expected)
    report.write(f"ver/{args.version}", "用例清单/节点", sorted(expected), detail["state"],
                 detail.get("http"), detail.get("error"))
    if detail["state"] != "success":
        raise SkillFailure(
            f"更新版本用例清单失败：{detail.get('error') or '回读不一致'}",
            state=detail["state"],
        )
    fresh = client.table("ver", refresh=True)
    fresh_manifest = list(fresh.relation(args.version, "用例清单"))
    if fresh_manifest != ordered_merged:
        raise SkillFailure(f"回读用例清单不一致：期望 {len(ordered_merged)} 条，实际 {len(fresh_manifest)} 条",
                           state="unknown")
    report.readback(f"ver/{args.version}", {
        "用例清单": ordered_merged, "测试设计": fresh.value(args.version, NODE),
        "开发": fresh.value(args.version, "开发"), "开发验收": fresh.value(args.version, "开发验收"),
    })
    readback_nodes(fresh, args.version, report)
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-test-plan", build_parser(), main))
