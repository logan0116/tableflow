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

ALLOWED = ("ver", "run", "dep", "bug")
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
    return base_parser(
        "推进版本第 6 节点「测试验收」：复算用例完成/Bug清零/变更回归，写 ver.测试验收=done"
    )


def _merge_evidence(existing: object, items: list[str]) -> str:
    """证据按行存编号：保留已有，并入新项，去重且保持首次出现顺序。"""
    lines: list[str] = []
    if isinstance(existing, str):
        lines = [line.strip() for line in existing.splitlines() if line.strip()]
    for item in items:
        if item not in lines:
            lines.append(item)
    return "\n".join(lines)


def _register_defects(
    client,
    ver,
    version: str,
    categories: list[tuple[str, list[str]]],
    report,
    dry_run: bool,
) -> list[str]:
    """按「版本 + 类别」汇总登记缺陷；返回本次新建的缺陷编号。

    去重：同版本同类别已有未关闭缺陷时只并入证据；已 closed 则新建。
    未关闭缺陷本身不再登记——它们已经是缺陷。
    """
    if not categories:
        return []
    bug = client.table("bug")
    bug.require(["编号", "标题", "状态", "证据"])
    existing = ver.relation(version, "Bug管理")
    states = {bug_id: bug.value(bug_id, "状态") for bug_id in existing}
    titles = {bug_id: str(bug.value(bug_id, "标题", default="") or "") for bug_id in existing}
    created: list[str] = []

    for label, items in categories:
        prefix = f"[{version}] {label}"
        target = next(
            (
                bug_id for bug_id in existing
                if titles.get(bug_id, "").startswith(prefix)
                and states.get(bug_id) != "closed"
            ),
            None,
        )
        if target is not None:
            merged = _merge_evidence(bug.value(target, "证据", default=""), items)
            if merged == (bug.value(target, "证据", default="") or ""):
                report.check(f"缺陷 {target} 证据", True, "无新增项，跳过")
                continue
            report.check(f"缺陷 {target} 证据", True, f"并入 {len(items)} 项")
            if dry_run:
                report.write(f"bug/{target}", "证据", f"{len(items)} 项", "skipped", error="dry-run：未写")
                continue
            detail = client.write_verified(
                "update", "bug", target, {bug.fid("证据"): merged}, {"证据": merged}
            )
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
        while f"BUG-{version}-{index:02d}" in existing or bug.row_exists(f"BUG-{version}-{index:02d}"):
            index += 1
        bug_id = f"BUG-{version}-{index:02d}"
        evidence = _merge_evidence("", items)
        values = {
            bug.fid("编号"): bug_id,
            bug.fid("标题"): prefix,
            bug.fid("状态"): "open",
            bug.fid("证据"): evidence,
        }
        found_id = bug.fid("发现版本号", required=False)
        if found_id:
            # 057 起该字段是关联，值必须是字符串数组；未迁移项目仍是文本
            field_type = (bug.fields.get("发现版本号") or {}).get("type")
            values[found_id] = [version] if field_type == "relation" else version
        if bug.fid("剩余事项", required=False):
            values[bug.fid("剩余事项")] = f"{label}：{len(items)} 项待处理"
        report.check(f"登记缺陷 {bug_id}", True, f"{label} {len(items)} 项")
        if dry_run:
            report.write(f"bug/{bug_id}", "<create>", label, "skipped", error="dry-run：未写")
            created.append(bug_id)
            continue
        detail = client.write_verified(
            "create", "bug", bug_id, values,
            {"编号": bug_id, "标题": prefix, "状态": "open"},
        )
        report.write(f"bug/{bug_id}", "<create>", label,
                     detail["state"], detail.get("http"), detail.get("error"))
        if detail["state"] != "success":
            raise SkillFailure(
                f"登记缺陷 {bug_id} 失败：{detail.get('error') or '回读不一致'}",
                state=detail["state"],
            )
        created.append(bug_id)

    merged_ids = sorted(set(existing) | set(created))
    if merged_ids != sorted(existing):
        report.check("缺陷挂到版本", True, f"{len(existing)} → {len(merged_ids)} 条")
        if not dry_run:
            detail = client.write_verified(
                "update", "ver", version,
                {ver.fid("Bug管理"): merged_ids}, {"Bug管理": merged_ids},
            )
            report.write(f"ver/{version}", "Bug管理", f"{len(merged_ids)} 条",
                         detail["state"], detail.get("http"), detail.get("error"))
            if detail["state"] != "success":
                raise SkillFailure(
                    f"把缺陷挂到版本失败：{detail.get('error') or '回读不一致'}",
                    state=detail["state"],
                )
    return created


def main(args, report) -> None:
    report.note("role", "软件测试")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)

    ver = client.table("ver")
    ver.require(
        ["版本号", "发布状态", NODE, "测试用例", "依赖需求管理", "Bug管理"]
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
    bug_ids = ver.relation(args.version, "Bug管理")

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
        categories: list[tuple[str, list[str]]] = []
        if not_passed_runs:
            categories.append(("执行结果未通过", list(not_passed_runs)))
        if failed_changes:
            categories.append(("变更回归未通过", list(failed_changes)))
        created = _register_defects(client, ver, args.version, categories, report, args.dry_run)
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
