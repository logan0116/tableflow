#!/usr/bin/env python3
"""tf-dev-plan：推进版本第 1 节点「版本需求设计」（开发 Agent；board@8/旧契约兼容）。

只读校验版本范围与需求挂载，然后写 ``ver.版本需求设计=done`` 并回读。
表作用域：读 ``ver``/``indep``/``dep``/``bug``（bug 只读）；写只发生在受管版本创建/
委派与 ``ver``/``indep`` 阶段字段，不碰 ``case``/``run`` 或测试状态。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from _tf_common import (
    base_parser,
    entry,
    ensure_prior_nodes,
    make_client,
    parse_spec,
    readback_nodes,
    require_version,
    resolve_repo_root,
    scenario_count,
    spec_file,
    advance_node,
    error_text,
    SkillFailure,
)

ALLOWED = ("ver", "indep", "dep", "bug")
NODE = "版本需求设计"

# 需求 042-AR：spec 侧五个阶段字段由本节点驱动
STAGE_FIELDS = {
    "constitution": "speckit-constitution状态",
    "specify": "speckit-specify状态",
    "clarify": "speckit-clarify状态",
    "analyze": "speckit-analyze状态",
    "checklist": "speckit-checklist状态",
}

# 需求 039-AR：规格结构下限
STRUCT_FLOOR = {"us": 2, "scen": 5, "fr": 6, "edge": 3}

HEADING_RE = re.compile(r"^(#{1,4})\s+(.*?)\s*$")
EVIDENCE_FIELD = "阶段证据"
EVIDENCE_LINE_RE = re.compile(r"^\s*([a-z_]+)\s*=\s*(.+?)\s*$", re.I)


def merge_evidence(existing: object, updates: dict[str, str]) -> str:
    """把新证据并入既有「阶段证据」文本；同键覆盖，输出按键排序。"""
    lines: dict[str, str] = {}
    if isinstance(existing, str):
        for line in existing.splitlines():
            match = EVIDENCE_LINE_RE.match(line)
            if match:
                lines[match.group(1).lower()] = line.strip()
    for key, value in updates.items():
        lines[key] = f"{key}={value}"
    return "\n".join(lines[key] for key in sorted(lines))
FR_RE = re.compile(r"^\s*[-*]\s+\*\*FR-\d+", re.I)
BULLET_RE = re.compile(r"^\s*[-*]\s+\S")
FR_SECTION_TITLES = ("functional requirements", "功能需求", "需求")
EDGE_SECTION_TITLES = ("edge cases", "边界情况", "边界")


def structure_numbers(path: Path) -> dict:
    """统计规格的结构条数：功能需求与边界情况。

    章节名兼容中英文（本仓 001–013 用中文标题）；段名认不出或段内计 0 时，
    功能需求按 ``FR-\\d+`` 条目直接计数，避免"有内容但判定 0"。
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    fr = edge = 0
    section_level = None   # 当前计数的章节级别：None=不在计数章节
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


def clarify_state(path: Path) -> str:
    """有 Clarifications 章节且无未决标记 -> done；无该章节 -> na；否则 doing。"""
    text = path.read_text(encoding="utf-8")
    if "## Clarifications" not in text:
        return "na"
    body = text.split("## Clarifications", 1)[1]
    for stop in ("\n## ", "\n# "):
        if stop in body:
            body = body.split(stop, 1)[0]
    for marker in ("待定", "待澄清", "TODO", "未决", "TBD"):
        if marker in body:
            return "doing"
    return "done"


def build_parser():
    # 统一参数 --dry-run/--apply/--no-stage 由 _tf_common.base_parser 提供。
    parser = base_parser(
        "仅开发 Agent 执行①版本需求设计：身份模型项目 board@8/protocol@5 ①完成后停止、不再执行跨角色 --to 2/4 编排；校验版本范围与需求挂载，写 ver.版本需求设计=done"
    )
    for action in parser._actions:
        if action.dest == "version":
            action.required = False
            action.help = "目标版本号（版本表行 id）；创建新版本时必填"
    parser.add_argument("--requirement", action="append", default=[], metavar="ID",
                        help="挂接到新版本的已登记需求ID（独立/依赖均可），可重复")
    parser.add_argument("--bug", action="append", default=[], metavar="BUG_ID",
                        help="挂接到新版本的已登记历史bug ID，可重复")
    parser.add_argument("--new-requirement", action="append", default=[], metavar="JSON",
                        help="新需求项（与 tf-register 的 item 同结构，JSON），可重复；由 tf-register 登记")
    parser.add_argument("--confirm", help="带新需求时，tf-register 预览生成的 confirmation_id")
    parser.add_argument(
        "--to", "--execute-until", dest="to", choices=("1", "2", "4"), default="1",
        help="兼容参数：旧契约项目可编排到 2/4；身份模型项目(board@8/protocol@5)仅完成①后停止，不再执行跨角色 --to 2/4 编排，②由测试 Agent、③④由开发 Agent 分别执行",
    )
    parser.add_argument("--test-cmd", default=None,
                        help="旧契约 --to 4 兼容：传递给 tf-dev-implement 的单测命令；默认自动探测")
    # --to 4 透传给 tf-dev-check（受管封版）
    parser.add_argument("--seal", action="store_true", help="透传 tf-dev-check：显式走一次封版")
    parser.add_argument("--build-receipt", default=None, help="透传 tf-dev-check 的构建回执")
    parser.add_argument("--artifact-ref", default=None, help="透传 tf-dev-check 的制品引用")
    parser.add_argument("--artifact-digest", default=None, help="透传 tf-dev-check 的制品摘要")
    parser.add_argument("--source-commit", default=None, help="透传 tf-dev-check 的源码提交")
    parser.add_argument("--default-line", default=None, help="透传 tf-dev-check 的默认线")
    parser.add_argument("--base-line", default=None, help="透传 tf-dev-check 的实际基线")
    parser.add_argument("--config-contract", default=None, help="透传 tf-dev-check 的配置契约")
    parser.add_argument("--operation-id", default=None, help="透传 tf-dev-check 的封版操作号")
    parser.add_argument("--expected-revision", type=int, default=None, help="透传 tf-dev-check 的封版期望修订")
    return parser


def _new_requirement_items(args) -> list[dict]:
    items: list[dict] = []
    for raw in getattr(args, "new_requirement", []) or []:
        try:
            loaded = json.loads(raw)
        except ValueError as exc:
            raise SkillFailure(f"--new-requirement 不是合法 JSON：{exc}") from exc
        if isinstance(loaded, dict) and isinstance(loaded.get("items"), list):
            loaded = loaded["items"]
        if isinstance(loaded, list):
            items.extend(loaded)
        elif isinstance(loaded, dict):
            items.append(loaded)
        else:
            raise SkillFailure("--new-requirement 必须是 JSON 对象或数组")
    if any(not isinstance(item, dict) for item in items):
        raise SkillFailure("--new-requirement 的每一项必须是对象")
    for index, item in enumerate(items, start=1):
        kind = item.get("type")
        if kind is not None:
            normalized = str(kind).strip().lower()
            if normalized in ("bug", "缺陷"):
                raise SkillFailure(
                    f"第 {index} 项 --new-requirement 只接受需求；缺陷请改用 --bug 或 tf-register 登记"
                )
            if normalized not in ("requirement", "req", "需求"):
                raise SkillFailure(
                    f"第 {index} 项 --new-requirement 只接受 requirement 类型，收到 {kind!r}"
                )
        elif "clause" not in item and any(
            key in item for key in ("title", "evidence", "found_version", "existing_bug_id")
        ):
            raise SkillFailure(
                f"第 {index} 项 --new-requirement 只接受需求条款；缺陷请改用 --bug 或 tf-register 登记"
            )
    return items


def _require_unique_inputs(values: list[str], label: str) -> list[str]:
    """095修复：重复输入直接拒绝、版本/关系/灯零写入，不静默去重。"""
    seen: set[str] = set()
    dup: list[str] = []
    out: list[str] = []
    for raw in values or []:
        value = str(raw or "").strip()
        if not value:
            continue
        if value in seen:
            if value not in dup:
                dup.append(value)
            continue
        seen.add(value)
        out.append(value)
    if dup:
        raise SkillFailure(f"重复的{label}输入：{'、'.join(dup)}；重复输入拒绝且不写入")
    return out


def _register_client(args):
    """加载兄弟技能 tf-register 的登记子函数；写入仍由 tf-register 负责。"""
    sibling = Path(__file__).resolve().parents[2] / "tf-register" / "scripts"
    if str(sibling) not in sys.path:
        sys.path.insert(0, str(sibling))
    import tf_register  # noqa: PLC0415 - 仅在新需求登记时需要

    return tf_register, tf_register.make_client(args, tf_register.ALLOWED)


def _create_version(client, version: str, requirements: list[str], bugs: list[str]) -> dict:
    payload: dict = {"version": version, "requirements": requirements, "bugs": bugs}
    resp = client._request(
        "POST", f"/api/agent/projects/{client.project}/versions", payload
    )
    if resp["state"] != "success":
        raise SkillFailure(
            f"版本 {version} 创建失败：{error_text(resp)}",
            state=resp["state"],
        )
    return resp


def _append_scope(client, version: str, requirements: list[str], bugs: list[str]) -> dict:
    resp = client._request(
        "POST",
        f"/api/agent/projects/{client.project}/versions/{version}/scope",
        {"requirements": requirements, "bugs": bugs},
    )
    if resp["state"] != "success":
        raise SkillFailure(
            f"版本 {version} 追加范围失败：{error_text(resp)}",
            state=resp["state"],
        )
    return resp


def _register_new_requirements(args, report) -> tuple[list[str], bool]:
    """返回(新需求ID列表, 是否需要等待用户确认)。

    展示/确认/确认号/写入全部调用 tf-register 的 build_plan/apply_plan；
    tf-dev-plan 不生成自己的确认单或确认号。
    """
    raw_items = _new_requirement_items(args)
    if not raw_items:
        return [], False
    register, register_client = _register_client(args)
    plan = register.build_plan(register_client, raw_items)
    if plan.get("errors"):
        raise SkillFailure("新需求登记预检未通过：" + "；".join(plan["errors"]))
    if args.dry_run or not args.apply:
        report.note("mode", "preview")
        confirmation = [
            item.get("confirmation")
            for item in plan.get("items", [])
            if isinstance(item, dict) and item.get("confirmation")
        ]
        report.note("registration", {
            "confirmation": confirmation,
            "confirmation_id": plan.get("confirmation_id"),
        })
        report.note("awaiting_confirmation", True)
        report.note("next_step", (
            "把 tf-register 的确认单交给用户确认；确认后带 --apply "
            f"--confirm {plan.get('confirmation_id')} 重新执行，版本此时尚未创建或追加，灯位未变"
        ))
        report.data["awaiting_confirmation"] = True
        report.finish("success")
        return [], True
    if not args.confirm:
        raise SkillFailure(
            "带新需求时必须先经 tf-register 预览确认，并带上 --confirm <tf-register确认号>"
        )
    results = register.apply_plan(register_client, plan, report, confirm=args.confirm)
    created = [
        result["row_id"]
        for result in results
        if result.get("table") in ("indep", "dep")
        for item in plan.get("items", [])
        if item.get("item") == result.get("item")
        and item.get("write", {}).get("op") == "create"
    ]
    return created, False


def _plan_main(args, report) -> None:  # P36：等待确认即停/需求类型限定
    report.note("role", "软件开发")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)
    repo_root = resolve_repo_root(args.repo_root)

    ver = client.table("ver")
    ver.require(["版本号", "发布状态", NODE, "独立需求管理", "依赖需求管理"])
    if not getattr(args, "version", None):
        raise SkillFailure(
            "缺少版本号：请先向用户确认版本号，再执行 tf-dev-plan --version <版本号>；本技能不自动编号"
        )
    existing = ver.row_exists(args.version)
    explicit_requirements = _require_unique_inputs(
        list(getattr(args, "requirement", []) or []), "需求"
    )
    explicit_bugs = _require_unique_inputs(
        list(getattr(args, "bug", []) or []), "bug"
    )
    has_list = bool(
        explicit_requirements
        or explicit_bugs
        or getattr(args, "new_requirement", [])
    )
    if existing and has_list:
        new_ids, waiting = _register_new_requirements(args, report)
        if waiting:
            return
        requirements = _require_unique_inputs(explicit_requirements + new_ids, "需求")
        append_bugs = list(explicit_bugs)
        if args.dry_run:
            report.note("mode", "preview")
            report.note("planned_scope_append", {
                "version": args.version,
                "requirements": requirements,
                "bugs": append_bugs,
                "rollback": "有新增时退回第一灯；同一次调用重推第一灯",
            })
            report.check(
                "将追加版本范围",
                True,
                f"版本 {args.version}；需求 {len(requirements)} 条；bug {len(append_bugs)} 条",
            )
            report.finish("success")
            return
        resp = _append_scope(client, args.version, requirements, append_bugs)
        payload = resp.get("payload") or {}
        changed = bool(payload.get("changed"))
        report.note("scope_append", {
            "changed": changed,
            "added": payload.get("added", {}),
            "already": payload.get("already", {}),
            "reset_stages": payload.get("reset_stages", []),
        })
        if changed:
            report.write(
                f"ver/{args.version}", "scope", "append+rollback", "success", resp.get("http")
            )
        else:
            report.check("追加项已全部在版本内（幂等，不重复退灯）", True, args.version)
        ver = client.table("ver", refresh=True)
    created_new = False
    if not existing:
        new_ids, waiting = _register_new_requirements(args, report)
        if waiting:
            return
        requirements = _require_unique_inputs(explicit_requirements + new_ids, "需求")
        bugs = list(explicit_bugs)
        if args.dry_run:
            report.write(f"ver/{args.version}", "version", "create", "skipped", error="dry-run：未写")
            report.check("将创建版本", True, f"版本 {args.version}；需求 {len(requirements)} 条；bug {len(bugs)} 条")
            report.finish("success")
            return
        resp = _create_version(client, args.version, requirements, bugs)
        report.write(f"ver/{args.version}", "version", "create", "success", resp.get("http"))
        created_new = True
        if not requirements and not bugs:
            report.check("空版本已创建", True, f"版本 {args.version}；第一灯保持 todo")
            report.finish("success")
            return
        ver = client.table("ver", refresh=True)
    report.note("created_version", created_new or None)
    require_version(ver, args.version, report)
    ensure_prior_nodes(ver, args.version, NODE, report)

    specs = ver.relation(args.version, "独立需求管理")
    changes = ver.relation(args.version, "依赖需求管理")
    bugs = ver.relation(args.version, "关联的已知bug")
    runs = ver.relation(args.version, "测试用例")
    report.count(specs=len(specs), changes=len(changes), bugs=len(bugs), runs=len(runs))
    # 055：执行记录不再单独构成版本范围；范围必须由需求（独立/变更单）或缺陷界定。
    report.check(
        "版本范围已确定",
        bool(specs or changes or bugs),
        f"规格 {len(specs)} 条 / 变更单 {len(changes)} 条 / 缺陷 {len(bugs)} 条"
        + (f"（另有执行记录 {len(runs)} 条，不作为范围依据）" if runs else ""),
    )
    if not (specs or changes or bugs):
        raise SkillFailure(
            "本版未关联任何需求（独立需求或变更单）或缺陷，版本范围未确定，不能推进「版本需求设计」；"
            "只为复测而建的版本也要先建一条测试专用需求并挂到本版，执行记录本身不构成范围"
        )

    # R07：混合/纯缺陷/纯变更/纯规格版本都必须逐条检查本版缺陷复现证据。
    if bugs:
        bug_table = client.table("bug")
        bug_table.require(["编号", "证据"])
        no_evidence = [
            bug_id for bug_id in bugs
            if not str(bug_table.value(bug_id, "证据", default="") or "").strip()
        ]
        report.check(
            "本版缺陷有复现证据",
            not no_evidence,
            f"{len(bugs)} 条均有证据"
            if not no_evidence
            else f"缺证据：{'、'.join(no_evidence)}",
        )
        if no_evidence:
            raise SkillFailure(
                "缺陷没有复现证据，范围无法确认："
                + "、".join(no_evidence)
                + "；先补证据（复现测试或现象记录）"
            )

    # 035/034：修复版与回归版没有新规格，范围由缺陷（或已挂接需求/变更单）界定；
    # 只有测试用例/runs 已在上面按 R-PLAN-006 拒绝，不构成版本范围。
    if not (specs or changes):
        report.check(
            "修复/回归版范围",
            True,
            f"缺陷 {len(bugs)} 条，无新规格交付（执行记录 {len(runs)} 条不作为范围依据）",
        )
        advance_node(
            client, ver, args.version, NODE, report,
            dry_run=args.dry_run, no_stage=args.no_stage,
        )
        readback_nodes(client.table("ver", refresh=True), args.version, report)
        report.finish("success")
        return

    indep = client.table("indep")
    dep = client.table("dep")
    indep.require(["编号", "条款", "规格目录", "场景数", "宪法版本",
                   *STAGE_FIELDS.values()])
    dep.require(["编号", "条款", "关联的独立规格需求"])

    constant_version = indep.value(specs[0], "宪法版本") if specs else None
    stage_plan: dict[str, dict[str, str]] = {}
    stage_evidence: dict[str, dict[str, str]] = {}

    for spec_id in specs:
        if not indep.row_exists(spec_id):
            raise SkillFailure(f"版本关联的规格「{spec_id}」在独立规格需求表中不存在")
        path = spec_file(repo_root, indep, spec_id)
        # 证据行要写的相对路径取自实际读到的文件，不另起一套推导（038）。
        spec_rel = path.parent.relative_to(repo_root).as_posix()
        stories = parse_spec(path)
        count = scenario_count(stories)
        report.check(
            f"规格 {spec_id} 有验收场景",
            count > 0,
            f"{len(stories)} 个 User Story / {count} 条 Acceptance Scenario",
        )
        if count == 0:
            raise SkillFailure(f"规格 {spec_id} 没有 Acceptance Scenario：{path}")
        recorded = indep.value(spec_id, "场景数")
        if isinstance(recorded, (int, float)) and int(recorded) != count:
            report.note(
                "scene_drift",
                {**(report.data.get("scene_drift") or {}), spec_id: {"recorded": recorded, "actual": count}},
            )

        # 需求 039-AR：结构下限校验，specify 阶段据此判定
        numbers = structure_numbers(path)
        actual = {"us": len(stories), "scen": count, **numbers}
        short = {k: f"{actual[k]}/{STRUCT_FLOOR[k]}" for k in STRUCT_FLOOR if actual[k] < STRUCT_FLOOR[k]}
        report.check(
            f"规格 {spec_id} 结构达标",
            not short,
            "US/scen/FR/edge = {us}/{scen}/{fr}/{edge}".format(**actual)
            if not short
            else "低于下限：" + "、".join(f"{k} {v}" for k, v in short.items()),
        )
        if short:
            raise SkillFailure(
                f"规格 {spec_id} 结构未达下限（需求 039）：" + "、".join(f"{k} {v}" for k, v in short.items())
            )

        stage_plan[spec_id] = {
            STAGE_FIELDS["specify"]: "done",
            STAGE_FIELDS["constitution"]: "done" if (constant_version or (repo_root / ".specify" / "memory" / "constitution.md").exists()) else "na",
            STAGE_FIELDS["clarify"]: clarify_state(path),
            STAGE_FIELDS["analyze"]: "na",
            STAGE_FIELDS["checklist"]: "na",
        }

        # 038：置 done 的阶段必须留下可定位证据
        stage_evidence[spec_id] = {
            "specify": f"{spec_rel}/spec.md（US{len(stories)}/场景{count}/FR{numbers['fr']}/边界{numbers['edge']}）",
        }
        constitution_state = stage_plan[spec_id][STAGE_FIELDS["constitution"]]
        if constitution_state == "done":
            stage_evidence[spec_id]["constitution"] = (
                f"reused:.specify/memory/constitution.md@{constant_version or '未记录版本'}"
            )
        if stage_plan[spec_id][STAGE_FIELDS["clarify"]] == "done":
            stage_evidence[spec_id]["clarify"] = f"{spec_rel}/spec.md#Clarifications（无未决项）"

    for change_id in changes:
        if not dep.row_exists(change_id):
            raise SkillFailure(f"版本关联的变更单「{change_id}」在依赖需求表中不存在")
        clause = dep.value(change_id, "条款")
        report.check(f"变更单 {change_id} 有条款", bool(clause), "条款非空" if clause else "条款为空")
        if not clause:
            raise SkillFailure(f"变更单「{change_id}」的条款为空，无法确认影响面")
        targets = dep.relation(change_id, "关联的独立规格需求")
        missing = [target for target in targets if not indep.row_exists(target)]
        report.check(
            f"变更单 {change_id} 关联规格存在",
            bool(targets) and not missing,
            f"关联 {targets}" if targets and not missing else f"缺失 {missing or '全部'}",
        )
        if not targets or missing:
            raise SkillFailure(
                f"变更单「{change_id}」关联的独立规格需求为空或不存在：{missing or '空数组'}"
            )

    # 需求 042-AR / 038-AR：spec 侧阶段状态必须有写入者，逐字段落库
    if stage_plan:
        report.note(
            "stage_na_reasons",
            {
                STAGE_FIELDS["analyze"]: "本项目未启用 speckit-analyze 跨文档一致性分析",
                STAGE_FIELDS["checklist"]: "本项目未启用 speckit-checklist 检查清单",
            },
        )
    evidence_fid = indep.fid(EVIDENCE_FIELD, required=False)
    if evidence_fid:
        for spec_id, entries in stage_evidence.items():
            if not entries:
                continue
            merged = merge_evidence(indep.value(spec_id, EVIDENCE_FIELD, default=None), entries)
            if indep.value(spec_id, EVIDENCE_FIELD, default=None) == merged:
                continue
            if args.dry_run:
                report.write(f"indep/{spec_id}", EVIDENCE_FIELD, f"{len(entries)} 条", "skipped", error="dry-run：未写")
                continue
            detail = client.write_verified(
                "update", "indep", spec_id, {evidence_fid: merged}, {EVIDENCE_FIELD: merged}
            )
            report.write(f"indep/{spec_id}", EVIDENCE_FIELD, f"{len(entries)} 条",
                         detail["state"], detail.get("http"), detail.get("error"))
            if detail["state"] != "success":
                raise SkillFailure(
                    f"写规格 {spec_id} 的阶段证据失败：{detail.get('error') or '回读不一致'}",
                    state=detail["state"],
                )

    for spec_id, updates in stage_plan.items():
        for field, value in updates.items():
            if indep.value(spec_id, field) == value:
                report.check(f"{spec_id} {field}", True, f"已是 {value}，跳过写入")
                continue
            if args.dry_run:
                report.write(f"indep/{spec_id}", field, value, "skipped", error="dry-run：未写")
                continue
            detail = client.write_verified(
                "update", "indep", spec_id, {indep.fid(field): value}, {field: value}
            )
            report.write(f"indep/{spec_id}", field, value, detail["state"], detail.get("http"), detail.get("error"))
            if detail["state"] != "success":
                raise SkillFailure(
                    f"写规格 {spec_id} 的 {field} 失败：{detail.get('error') or '回读不一致'}",
                    state=detail["state"],
                )

    advance_node(
        client,
        ver,
        args.version,
        NODE,
        report,
        dry_run=args.dry_run,
        no_stage=args.no_stage,
    )
    readback_nodes(client.table("ver", refresh=True), args.version, report)
    report.finish("success")




def _skill_script(skill: str, filename: str) -> Path:
    path = Path(__file__).resolve().parents[2] / skill / "scripts" / filename
    if not path.is_file():
        raise SkillFailure(f"内部编排找不到独立技能脚本：{skill}/{filename}")
    return path


def _invoke_internal_skill(client, args, report, skill: str, filename: str, extra: list[str], label: str) -> None:
    script = _skill_script(skill, filename)
    repo_root = resolve_repo_root(args.repo_root)
    env = os.environ.copy()
    env['TF_BASE'] = client.base
    env['TF_PROJECT'] = client.project
    env['TF_AGENT'] = client.agent
    env['TF_ORIGIN'] = client.origin
    env['TF_API_KEY'] = getattr(client, '_api_key', '') or ''
    env['TF_REPO_ROOT'] = str(repo_root)
    cmd = [
        sys.executable, str(script),
        '--version', args.version,
        '--base', client.base, '--project', client.project, '--agent', client.agent,
        '--repo-root', str(repo_root), '--apply',
    ]
    if skill == 'tf-dev-implement' and getattr(args, 'test_cmd', None):
        cmd += ['--test-cmd', str(args.test_cmd)]
    if skill == 'tf-dev-check':
        for opt in ("seal",):
            if getattr(args, opt, False):
                cmd.append(f'--{opt}')
        for opt in ("build_receipt", "artifact_ref", "artifact_digest", "source_commit",
                    "default_line", "base_line", "config_contract", "operation_id",
                    "expected_revision"):
            value = getattr(args, opt, None)
            if value is not None:
                cmd += [f'--{opt.replace("_", "-")}', str(value)]
    cmd += extra
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=900, check=False)
    except OSError as exc:
        raise SkillFailure(f"内部调用{label}失败：{exc}") from exc
    raw = (proc.stdout or '').strip()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get('result') != 'success':
        detail = payload.get('errors') if isinstance(payload, dict) else None
        if not detail:
            detail = (proc.stderr or raw or '无输出')[-600:]
        raise SkillFailure(f"内部编排{label}失败：{detail}")
    calls = report.data.setdefault('internal_calls', [])
    calls.append({
        'skill': skill, 'label': label, 'result': payload.get('result'),
        'counts': payload.get('counts'), 'errors': payload.get('errors'),
    })
    report.check(f"内部调用{label}", True, f"{skill} 完成")


def main(args, report) -> None:  # P21：--to 2/4内部编排前四灯
    target_to = str(getattr(args, 'to', '1') or '1')
    if target_to != '1' and getattr(args, 'no_stage', False):
        raise SkillFailure("--to 2/4 是执行后续灯位的编排，不能与 --no-stage 同用")
    _plan_main(args, report)
    if report.data.get('result') != 'success' or report.data.get('awaiting_confirmation'):
        return
    if target_to == '1':
        return
    if args.dry_run:
        report.check("后续灯位编排", True, f"dry-run：未执行到{target_to}灯")
        report.finish("success")
        return
    client = make_client(args, ALLOWED)
    # 115-AR：身份模型项目不再跨角色连续编排前四灯；①完成后停，由测试/开发各自执行。
    if target_to != '1':
        probe = client._request("GET", f"/api/agent/v3/projects/{client.project}/capabilities")
        data = ((probe.get("payload") or {}).get("data") or {})
        if data.get("contract_id") == "board@8/protocol@5":
            report.check(
                "跨角色编排已移除", True,
                "身份模型项目仅完成①后停止；②/③④分别由测试/开发 Agent 执行，不再执行 --to 2/4",
            )
            report.note("execute_to", "1")
            report.finish("success")
            return
    report.note("execute_to", target_to)
    ver = client.table("ver")
    ver.require(["版本号", "独立需求管理", "依赖需求管理", "关联的已知bug", "测试设计", "开发", "开发验收"])
    if not (
        ver.relation(args.version, "独立需求管理")
        or ver.relation(args.version, "依赖需求管理")
        or ver.relation(args.version, "关联的已知bug")
    ):
        raise SkillFailure(
            f"版本 {args.version} 未关联任何需求/缺陷，不能执行到{target_to}灯；先挂版本范围"
        )
    if ver.value(args.version, "测试设计") == "done":
        report.check("内部调用第2灯测试设计", True, "测试设计已是 done，跳过")
    else:
        _invoke_internal_skill(client, args, report, 'tf-test-plan', 'tf_test_plan.py', [], '第2灯测试设计')
        ver = client.table("ver", refresh=True)
    if target_to == '2':
        report.finish("success")
        return
    if ver.value(args.version, "开发") == "done":
        report.check("内部调用第3灯开发", True, "开发已是 done，跳过")
    else:
        _invoke_internal_skill(client, args, report, 'tf-dev-implement', 'tf_dev_implement.py', [], '第3灯开发')
        ver = client.table("ver", refresh=True)
    if ver.value(args.version, "开发验收") == "done":
        report.check("内部调用第4灯开发验收", True, "开发验收已是 done，跳过")
    else:
        _invoke_internal_skill(client, args, report, 'tf-dev-check', 'tf_dev_check.py', [], '第4灯开发验收')
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-dev-plan", build_parser(), main))
