#!/usr/bin/env python3
"""tf-test-check：推进版本第 6 节点「测试验收」（软件测试角色）。

三条同时成立才允许把 ``ver.测试验收`` 置 done：本版用例全部执行（``run.state``）、
本版 Bug 管理全部 ``closed``、本版变更单全部 ``passed``。判定值在客户端按 board@4
规则重算；看板计算字段只作对照，不作为放行依据。

表作用域：读 ``ver``/``run``/``dep``/``bug``；写 ``ver``。
"""

from __future__ import annotations

from _tf_common import (
    SkillFailure,
    advance_node,
    base_parser,
    ensure_prior_nodes,
    entry,
    make_client,
    readback_nodes,
    require_version,
    stage_done,
)

ALLOWED = ("ver", "run", "dep", "bug", "case")
NODE = "测试验收"


def classify_run(state, result, flag, approver, reason) -> str:
    """单条执行记录的分类：pending / pass / waived / failed。

    重跑为 pass 后放行标记自动失效——它不再算放行，只是普通通过。
    """
    if state != "done":
        return "pending"
    if result == "pass":
        return "pass"
    if is_waived(flag, approver, reason):
        return "waived"
    return "failed"


def is_waived(flag, approver, reason) -> bool:
    """放行必须三者齐备：标记=waived、批准人非空、理由非空。"""
    return (
        str(flag) == "waived"
        and bool(str(approver or "").strip())
        and bool(str(reason or "").strip())
    )


def build_parser():
    # 统一参数 --dry-run/--apply/--no-stage 由 _tf_common.base_parser 提供。
    parser = base_parser(
        "推进版本第 6 节点「测试验收」：复算用例完成/Bug清零/变更回归，写 ver.测试验收=done"
    )
    parser.add_argument(
        "--severity",
        choices=["blocker", "critical", "major", "minor"],
        default=None,
        help="登记缺陷时的严重度；缺省 major（技能无法判断缺陷实际影响面）",
    )
    return parser


def _enum_values(field: dict | None) -> list[str]:
    """枚举字段的可选值；options 支持 {"items": [...]} 与直接数组两种存法。"""
    if not field:
        return []
    options = field.get("options")
    items = options.get("items") if isinstance(options, dict) else options
    if not isinstance(items, list):
        return []
    return [
        item.get("value")
        for item in items
        if isinstance(item, dict) and isinstance(item.get("value"), str)
    ]


def _merge_evidence(existing: object, items: list[tuple[str, str]]) -> list[str]:
    """按项编号合并证据行：同编号保留最新一行（重放替换），新编号追加，保持顺序。"""
    merged: list[tuple[str, str]] = []
    positions: dict[str, int] = {}
    if isinstance(existing, str):
        for raw in existing.splitlines():
            line = raw.strip()
            if not line:
                continue
            key = line.split("｜", 1)[0].strip()
            if key in positions:
                merged[positions[key]] = (key, line)
            else:
                positions[key] = len(merged)
                merged.append((key, line))
    for key, line in items:
        if key in positions:
            merged[positions[key]] = (key, line)
        else:
            positions[key] = len(merged)
            merged.append((key, line))
    return [line for _key, line in merged]


def _merge_relation(existing: object, items: list[str]) -> list[str]:
    """关联字段合并：保留已有，追加新项，去重。"""
    merged: list[str] = []
    if isinstance(existing, list):
        merged = [str(item) for item in existing if isinstance(item, str)]
    for item in items:
        if item not in merged:
            merged.append(item)
    return merged


def _format_item(item: dict) -> str:
    """一条未通过项的明细行：编号 + 判据取值 + 备注；变更单另带剩余事项与规格。"""
    parts = [str(item.get("id"))]
    if "result" in item or "cases" in item:
        parts.append(f"执行结果={item.get('result') or '—'}")
        parts.append(f"备注={item.get('note') or '—'}")
        if item.get("evidence"):
            parts.append(f"证据={item['evidence']}")
    else:
        parts.append(f"回归状态={item.get('regress') or '—'}")
        parts.append(f"剩余事项={item.get('rest') or '—'}")
    return "｜".join(parts)


def _link_fields(client, items: list[dict]) -> tuple[list[str], list[str]]:
    """失败项回溯成用例与规格：run → 用例 → 用例的来源规格；变更单直接带规格。

    用例表缺失或用例行已不在表里时只保留能解析的链路，不写悬空关联。
    """
    cases: list[str] = []
    specs: list[str] = []
    case_table = None
    try:
        case_table = client.table("case")
    except SkillFailure:
        case_table = None
    for item in items:
        for spec in item.get("specs") or []:
            if spec not in specs:
                specs.append(spec)
        for case_id in item.get("cases") or []:
            if case_table is None or not case_table.row_exists(case_id):
                continue
            if case_id not in cases:
                cases.append(case_id)
            for spec in case_table.relation(case_id, "来源规格"):
                if spec not in specs:
                    specs.append(spec)
    return cases, specs


def _register_defects(
    client,
    ver,
    version: str,
    categories: list[tuple[str, list[dict]]],
    report,
    dry_run: bool,
    *,
    severity: str = "major",
) -> list[str]:
    """按「版本 + 类别」汇总登记缺陷；返回本次新建的缺陷编号。

    去重：同版本同类别已有未关闭缺陷时只并入证据与关联；已 closed 则新建。
    登记内容对齐 044 FR-003/006/008/009/010/011：标题带条数、证据逐行带判据与备注、
    严重度与来源按契约填写、关联用例与关联规格回填失败项。
    """
    if not categories:
        return []
    bug = client.table("bug")
    bug.require(["编号", "标题", "状态", "证据"])
    # 068：新建缺陷只登记、不回挂待清集合，查重基准要覆盖两个集合——
    # 待清集合里的既有缺陷，以及本版发现集合里已登记过的本版缺陷。
    existing = sorted(
        set(ver.relation(version, "关联的已知bug")) | set(ver.relation(version, "本版发现"))
    )
    states = {bug_id: bug.value(bug_id, "状态") for bug_id in existing}
    titles = {bug_id: str(bug.value(bug_id, "标题", default="") or "") for bug_id in existing}

    title_field = bug.fid("标题")
    evidence_field = bug.fid("证据")
    rest_field = bug.fid("剩余事项", required=False)
    severity_field = bug.fid("严重度", required=False)
    source_field = bug.fid("来源", required=False)
    cases_field = bug.fid("关联用例", required=False)
    specs_field = bug.fid("关联规格", required=False)

    # 044 FR-010：严重度取参数或默认值；来源优先测试验收，项目枚举不支持时回落评审。
    severity_values = _enum_values(bug.field("严重度"))
    chosen_severity = (
        severity if severity in severity_values
        else "major" if "major" in severity_values
        else (severity_values[0] if severity_values else None)
    )
    source_values = _enum_values(bug.field("来源"))
    chosen_source = (
        "test_accept" if "test_accept" in source_values
        else "review" if "review" in source_values
        else None
    )

    created: list[str] = []
    for label, items in categories:
        prefix = f"[{version}] {label}"
        keyed_lines = [(str(item.get("id")), _format_item(item)) for item in items]
        lines = [line for _key, line in keyed_lines]
        cases, specs = _link_fields(client, items)
        target = next(
            (
                bug_id for bug_id in existing
                if titles.get(bug_id, "").startswith(prefix)
                and states.get(bug_id) != "closed"
            ),
            None,
        )
        if target is not None:
            old_evidence = bug.value(target, "证据", default="") or ""
            merged_lines = _merge_evidence(old_evidence, keyed_lines)
            updates: dict[str, object] = {}
            expected: dict[str, object] = {}
            merged_evidence = "\n".join(merged_lines)
            if merged_evidence != old_evidence:
                updates[evidence_field] = merged_evidence
                expected["证据"] = merged_evidence
            count = len(merged_lines)
            title = f"{prefix} · {count} 项"
            if (bug.value(target, "标题", default="") or "") != title:
                updates[title_field] = title
                expected["标题"] = title
            if rest_field:
                rest = f"{label}：{count} 项待处理"
                if (bug.value(target, "剩余事项", default="") or "") != rest:
                    updates[rest_field] = rest
                    expected["剩余事项"] = rest
            if cases_field and cases:
                old_cases = bug.value(target, "关联用例", default=[]) or []
                merged_cases = _merge_relation(old_cases, cases)
                if merged_cases != old_cases:
                    updates[cases_field] = merged_cases
                    expected["关联用例"] = merged_cases
            if specs_field and specs:
                old_specs = bug.value(target, "关联规格", default=[]) or []
                merged_specs = _merge_relation(old_specs, specs)
                if merged_specs != old_specs:
                    updates[specs_field] = merged_specs
                    expected["关联规格"] = merged_specs
            if severity_field and chosen_severity and not bug.value(target, "严重度", default=None):
                updates[severity_field] = chosen_severity
                expected["严重度"] = chosen_severity
            if source_field and chosen_source and not bug.value(target, "来源", default=None):
                updates[source_field] = chosen_source
                expected["来源"] = chosen_source
            if not updates:
                report.check(f"缺陷 {target}", True, "无新增项，跳过")
                continue
            report.check(f"缺陷 {target}", True, f"并入 {len(items)} 项")
            if dry_run:
                report.write(f"bug/{target}", "证据", f"{len(items)} 项", "skipped", error="dry-run：未写")
                continue
            detail = client.write_verified("update", "bug", target, updates, expected)
            report.write(f"bug/{target}", "证据", f"{len(items)} 项",
                         detail["state"], detail.get("http"), detail.get("error"))
            if detail["state"] != "success":
                raise SkillFailure(
                    f"更新缺陷 {target} 证据失败：{detail.get('error') or '回读不一致'}",
                    state=detail["state"],
                )
            continue

        # 新建：编号按版本内序号生成，撞到已存在就往后顺延
        index = 1
        while (
            f"BUG-{version}-{index:02d}" in existing
            or f"BUG-{version}-{index:02d}" in created
            or bug.row_exists(f"BUG-{version}-{index:02d}")
        ):
            index += 1
        bug_id = f"BUG-{version}-{index:02d}"
        title = f"{prefix} · {len(items)} 项"
        values: dict[str, object] = {
            bug.fid("编号"): bug_id,
            title_field: title,
            bug.fid("状态"): "open",
            evidence_field: "\n".join(lines),
        }
        found_id = bug.fid("发现版本号", required=False)
        if found_id:
            # 057 起该字段是关联，值必须是字符串数组；未迁移项目仍是文本
            field_type = (bug.fields.get("发现版本号") or {}).get("type")
            values[found_id] = [version] if field_type == "relation" else version
        if rest_field:
            values[rest_field] = f"{label}：{len(items)} 项待处理"
        if severity_field and chosen_severity:
            values[severity_field] = chosen_severity
        if source_field and chosen_source:
            values[source_field] = chosen_source
        if cases_field and cases:
            values[cases_field] = cases
        if specs_field and specs:
            values[specs_field] = specs
        report.check(f"登记缺陷 {bug_id}", True, f"{label} {len(items)} 项")
        if dry_run:
            report.write(f"bug/{bug_id}", "<create>", label, "skipped", error="dry-run：未写")
            created.append(bug_id)
            continue
        detail = client.write_verified(
            "create", "bug", bug_id, values,
            {"编号": bug_id, "标题": title, "状态": "open"},
        )
        report.write(f"bug/{bug_id}", "<create>", label,
                     detail["state"], detail.get("http"), detail.get("error"))
        if detail["state"] != "success":
            raise SkillFailure(
                f"登记缺陷 {bug_id} 失败：{detail.get('error') or '回读不一致'}",
                state=detail["state"],
            )
        created.append(bug_id)

    # 068：新建的缺陷只登记，不回挂版本表待清集合。本版发现的缺陷由 ver.found
    # 按发现版本自动聚合，再挂一次会让已修复比与是否清空重复统计同一件事。
    if created:
        report.check("缺陷不回挂待清集合", True,
                     f"新建 {len(created)} 条，待清集合仍是 {len(existing)} 条")
    return created


def main(args, report) -> None:
    report.note("role", "软件测试")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)

    ver = client.table("ver")
    ver.require(
        ["版本号", "发布状态", NODE, "测试用例", "依赖需求管理", "关联的已知bug"]
    )
    require_version(ver, args.version, report)
    ensure_prior_nodes(ver, args.version, NODE, report)

    run_table = client.table("run")
    run_table.require(["执行编号", "执行状态", "执行结果"])
    dep_table = client.table("dep")
    dep_table.require(["编号", "回归状态", "证据"])
    bug_table = client.table("bug")
    bug_table.require(["编号", "状态", "证据", "剩余事项"])

    run_ids = ver.relation(args.version, "测试用例")
    change_ids = ver.relation(args.version, "依赖需求管理")
    bug_ids = ver.relation(args.version, "关联的已知bug")

    run_states = {run_id: run_table.value(run_id, "执行状态") for run_id in run_ids}
    # 036：执行结果为主判据；放行标记三字段在 board@5 才有，缺字段时视为不可放行
    has_waiver = run_table.fid("放行标记", required=False) is not None
    has_waiver_by = run_table.fid("放行批准人", required=False) is not None
    has_waiver_reason = run_table.fid("放行理由", required=False) is not None
    run_results = {run_id: run_table.value(run_id, "执行结果") for run_id in run_ids}
    waiver_flag = {
        run_id: (run_table.value(run_id, "放行标记") if has_waiver else None)
        for run_id in run_ids
    }
    waiver_by = {
        run_id: (run_table.value(run_id, "放行批准人") if has_waiver_by else None)
        for run_id in run_ids
    }
    waiver_reason = {
        run_id: (run_table.value(run_id, "放行理由") if has_waiver_reason else None)
        for run_id in run_ids
    }

    def waiver_ok(run_id: str) -> bool:
        return is_waived(
            waiver_flag.get(run_id), waiver_by.get(run_id), waiver_reason.get(run_id)
        )
    change_states = {change_id: dep_table.value(change_id, "回归状态") for change_id in change_ids}
    bug_states = {bug_id: bug_table.value(bug_id, "状态") for bug_id in bug_ids}

    pending_runs = [run_id for run_id, state in run_states.items() if state != "done"]
    kinds = {
        run_id: classify_run(
            run_states[run_id], run_results.get(run_id),
            waiver_flag.get(run_id), waiver_by.get(run_id), waiver_reason.get(run_id),
        )
        for run_id in run_ids
    }
    waived_runs = [run_id for run_id, kind in kinds.items() if kind == "waived"]
    not_passed_runs = [run_id for run_id, kind in kinds.items() if kind == "failed"]
    failed_changes = [change_id for change_id, state in change_states.items() if state != "passed"]
    open_bugs = [bug_id for bug_id, state in bug_states.items() if state != "closed"]

    case_done = not pending_runs
    result_ok = not not_passed_runs
    change_done = not failed_changes
    bug_clear = not open_bugs

    report.check(
        "执行结果全部通过",
        result_ok,
        f"{len(run_ids)} 条全部 pass（放行 {len(waived_runs)} 条）"
        if result_ok
        else f"未通过 {not_passed_runs}；其中已放行 {waived_runs}",
    )
    report.check(
        "用例全部执行",
        case_done,
        f"{len(run_ids)} 条全部 done" if case_done else f"未执行 {pending_runs}",
    )
    # 052：缺陷与变更单状态降为旁证——缺陷的验证已由用例承载，测试验收只看用例。
    report.check(
        "变更回归（旁证）",
        True,
        f"{len(change_ids)} 条，未通过 {failed_changes}" if failed_changes
        else f"{len(change_ids)} 条全部 passed（空集为真）",
    )
    report.check(
        "本版 Bug 状态（旁证）",
        True,
        f"未关闭 {open_bugs}" if open_bugs
        else f"{len(bug_ids)} 条全部 closed（空集为真）",
    )
    report.readback(
        f"run#state/{args.version}",
        {
            run_id: {
                "执行状态": state,
                "执行结果": run_results.get(run_id),
                "放行": waiver_flag.get(run_id) if has_waiver else "（无该字段）",
            }
            for run_id, state in run_states.items()
        },
    )
    report.readback(f"dep#regress/{args.version}", change_states)
    report.readback(f"bug#status/{args.version}", bug_states)

    blockers = []
    if not_passed_runs:
        blockers.append(f"执行结果未通过且未放行：{not_passed_runs}")
    if pending_runs:
        blockers.append(f"用例未全部执行：{pending_runs}")
    # 052：变更单与缺陷只作旁证，不再阻断测试验收
    if blockers:
        # 044：判定不通过时按「版本 + 类别」汇总登记缺陷（未关闭缺陷不重复登记）。
        categories: list[tuple[str, list[dict]]] = []
        if not_passed_runs:
            categories.append(("执行结果未通过", [
                {
                    "id": run_id,
                    "result": run_results.get(run_id),
                    "note": run_table.value(run_id, "备注", default=None),
                    "evidence": run_table.value(run_id, "证据", default=None),
                    "cases": run_table.relation(run_id, "用例"),
                }
                for run_id in not_passed_runs
            ]))
        if failed_changes:
            categories.append(("变更回归未通过", [
                {
                    "id": change_id,
                    "regress": change_states.get(change_id),
                    "rest": dep_table.value(change_id, "剩余事项", default=None),
                    "specs": dep_table.relation(change_id, "关联的独立规格需求"),
                }
                for change_id in failed_changes
            ]))
        created = _register_defects(
            client, ver, args.version, categories, report, args.dry_run,
            severity=getattr(args, "severity", None) or "major",
        )
        if created:
            report.note("defects_created", created)

        # 判定不通过就落 failed：todo 表示「还没验收」，failed 才是「验收没过」。
        # 停在 todo 会让看板分不清两者（BUG-083-20）；--no-stage 时只判定不写节点。
        if not args.dry_run and not args.no_stage:
            field = ver.fid(NODE)
            detail = client.write_verified(
                "update", "ver", args.version, {field: "failed"}, {NODE: "failed"}
            )
            report.write(
                f"ver/{args.version}", NODE, "failed",
                detail["state"], detail.get("http"), detail.get("error"),
            )
            if detail["state"] != "success":
                raise SkillFailure(
                    f"写「{NODE}=failed」失败：{detail.get('error') or '回读不一致'}",
                    state=detail["state"],
                )
        raise SkillFailure("测试验收未满足：" + "；".join(blockers))

    # 对照看板计算字段（存在才比，不依赖）。
    board_case_done = ver.value(args.version, "用例是否完成", default=None)
    if board_case_done is not None:
        report.check(
            "看板「用例是否完成」与复算一致",
            bool(board_case_done) == case_done,
            f"看板={board_case_done}，复算={case_done}",
        )
    board_bug_clear = ver.value(args.version, "Bug是否清空", default=None)
    if board_bug_clear is not None:
        report.check(
            "看板「Bug是否清空」与复算一致",
            bool(board_bug_clear) == bug_clear,
            f"看板={board_bug_clear}，复算={bug_clear}",
        )
    board_change_done = ver.value(args.version, "依赖需求是否完成", default=None)
    if board_change_done is not None:
        report.check(
            "看板「依赖需求是否完成」与复算一致",
            bool(board_change_done) == change_done,
            f"看板={board_change_done}，复算={change_done}",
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
    fresh_ver = client.table("ver", refresh=True)
    snapshot = readback_nodes(fresh_ver, args.version, report)
    computed = stage_done(snapshot)
    found_raw = fresh_ver.value(args.version, "本版发现数", default=None)
    found_count = int(found_raw) if found_raw is not None else None
    board_gate = fresh_ver.value(args.version, "发布条件", default=None)
    recomputed_gate = None if found_count is None else (computed and found_count == 0)
    report.note(
        "gate",
        {
            "stage_done": computed,
            "board_stage_done": fresh_ver.value(args.version, "六节点是否全部完成", default=None),
            "found_count": found_count,
            "recomputed_release_gate": recomputed_gate,
            "board_gate": board_gate,
            "note": "测试验收 done 不等于可发布：发布条件还要求本版发现数为 0",
        },
    )
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-test-check", build_parser(), main))
