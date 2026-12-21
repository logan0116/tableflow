#!/usr/bin/env python3
"""tf-test-check：推进版本第 6 节点「测试验收」（软件测试角色）。

只检查测试工作：本版 run 全部 done，且每条执行结果为 pass 或带有效放行标记；
全部通过且本版发现为空时⑥可 done；本版发现非空时⑥不得 done（DEP-25-BR：版本应转
failed+dropped 并写关闭理由/时间，失败用例确认登记新 bug 同样处置）。
不读依赖需求/缺陷旁证，不自动登记“变更回归未通过”bug。
不通过时先写 ``ver.测试验收=failed``；对已完成但未通过的 run 逐条生成 bug候选，
经独立 skill ``tf-register`` 生成确认单（不写）；用户确认后带 ``--confirm <id>``
再调用 ``tf-register`` 写入（来源 test）。确认号不一致/未确认不写bug。

表作用域：读 ``ver``/``run``/``case``；写 ``ver`` 节点；bug 由 tf-register 写。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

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

ALLOWED = ("ver", "run", "case")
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
        "仅测试 Agent 执行⑥测试验收：需②测试设计及①-⑤完成；只校验测试工作，不通过先写failed，失败用例经tf-register确认后登记bug，全部通过且本版发现为空写 ver.测试验收=done；本版发现非空不得done"
    )
    parser.add_argument(
        "--severity",
        choices=["blocker", "critical", "major", "minor"],
        default=None,
        help="失败用例bug候选的严重度；缺省 major（技能无法判断实际影响面）",
    )
    parser.add_argument(
        "--confirm",
        default=None,
        metavar="CONFIRMATION_ID",
        help="用户确认过的bug登记确认号；带此参数重跑时由tf-register登记失败用例bug（需先预览）",
    )
    return parser


def _register_script() -> Path:
    """定位独立skill tf-register 的脚本；作为子进程调用，不import。"""
    candidates: list[Path] = []
    skills_dir = os.environ.get("TF_SKILLS_DIR")
    if skills_dir:
        candidates.append(Path(skills_dir) / "tf-register" / "scripts" / "tf_register.py")
    candidates.append(Path(__file__).resolve().parents[2] / "tf-register" / "scripts" / "tf_register.py")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SkillFailure("tf-test-check 需要内部调用 tf-register，但找不到其脚本；请先安装/放置该skill")


def _invoke_register(client, args, raw_items: list[dict], *, apply: bool, confirm: str | None) -> dict:
    """内部调用独立skill tf-register：预览生成确认单；确认后一次写入。"""
    script = _register_script()
    env = os.environ.copy()
    env["TF_BASE"] = client.base
    env["TF_PROJECT"] = client.project
    env["TF_AGENT"] = client.agent
    env["TF_ORIGIN"] = client.origin
    env["TF_API_KEY"] = getattr(client, "_api_key", "") or ""
    cmd = [
        sys.executable, str(script),
        "--base", client.base, "--project", client.project, "--agent", client.agent,
        "--json", json.dumps({"items": raw_items}, ensure_ascii=False),
    ]
    if apply:
        cmd += ["--apply", "--confirm", str(confirm or "")]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120, check=False)
    except OSError as exc:
        raise SkillFailure(f"内部调用 tf-register 失败：{exc}") from exc
    raw = (proc.stdout or "").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get("result") != "success":
        detail = payload.get("errors") if isinstance(payload, dict) else None
        if not detail:
            detail = (proc.stderr or raw or "无输出")[-600:]
        raise SkillFailure(f"内部调用 tf-register 失败：{detail}")
    return payload


def _failed_run_bug_items(
    run_table, case_table, version: str, not_passed_runs: list[str],
    run_results: dict, severity: str | None,
) -> list[dict]:
    """一条“已完成但未通过”的run对应一条bug候选（来源test，复用该run的用例）。"""
    items: list[dict] = []
    for run_id in not_passed_runs:
        linked = run_table.relation(run_id, "用例") if run_table.fid("用例", required=False) else []
        case_id = linked[0] if linked else str(run_table.value(run_id, "用例号", default="") or "").strip()
        case_name = ""
        if case_id and case_table.row_exists(case_id):
            case_name = str(case_table.value(case_id, "用例名", default="") or "").strip()
        label = f"{case_id} {case_name}".strip() or run_id
        title = f"[{version}] {label} 测试未通过"
        result = run_results.get(run_id)
        note = run_table.value(run_id, "备注", default="") or ""
        evidence = run_table.value(run_id, "证据", default="") or ""
        item = {
            "title": title,
            "severity": severity or "major",
            "source": "test",
            "found_version": version,
            "evidence": f"{run_id}｜执行结果={result or '—'}｜备注={note or '—'}｜证据={evidence or '—'}",
        }
        if case_id:
            item["cases"] = [case_id]
        items.append(item)
    return items


def _write_failed(client, ver, version: str, report, *, dry_run: bool, no_stage: bool) -> None:
    if dry_run or no_stage:
        return
    if ver.value(version, NODE) == "failed":
        report.check("测试验收失败状态", True, "已是 failed，跳过写入")
        return
    field = ver.fid(NODE)
    detail = client.write_verified("update", "ver", version, {field: "failed"}, {NODE: "failed"})
    report.write(f"ver/{version}", NODE, "failed", detail["state"], detail.get("http"), detail.get("error"))
    if detail["state"] != "success":
        raise SkillFailure(
            f"写「{NODE}=failed」失败：{detail.get('error') or '回读不一致'}",
            state=detail["state"],
        )
    report.check("测试验收失败状态", True, "已写 failed")


def main(args, report) -> None:  # P25：只验收测试；失败先failed，bug经确认后由tf-register登记
    report.note("role", "软件测试")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)

    ver = client.table("ver")
    ver.require(["版本号", "发布状态", NODE, "测试用例"])
    require_version(ver, args.version, report)
    ensure_prior_nodes(ver, args.version, NODE, report)

    run_table = client.table("run")
    run_table.require(["执行编号", "执行状态", "执行结果"])
    case_table = client.table("case")

    run_ids = ver.relation(args.version, "测试用例")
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

    case_done = not pending_runs
    result_ok = not not_passed_runs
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

    blockers = []
    if not_passed_runs:
        blockers.append(f"执行结果未通过且未放行：{not_passed_runs}")
    if pending_runs:
        blockers.append(f"用例未全部执行：{pending_runs}")
    if blockers:
        # 先写 failed：todo 表示「还没验收」，failed 才是「验收没过」。
        _write_failed(client, ver, args.version, report, dry_run=args.dry_run, no_stage=args.no_stage)
        if not_passed_runs:
            raw_items = _failed_run_bug_items(
                run_table, case_table, args.version, not_passed_runs,
                run_results, getattr(args, "severity", None),
            )
            preview = _invoke_register(client, args, raw_items, apply=False, confirm=None)
            confirmation_id = preview.get("confirmation_id")
            report.note("bug_confirmation_id", confirmation_id)
            report.note("bug_confirmation", preview.get("confirmation") or [])
            report.note("bug_candidates", [
                {"run": run_id, "case": (item.get("cases") or [None])[0], "title": item.get("title")}
                for run_id, item in zip(not_passed_runs, raw_items)
            ])
            report.check(
                "失败用例bug确认单",
                True,
                f"{len(raw_items)} 项；确认号 {confirmation_id}；未确认前不写bug",
            )
            if args.confirm:
                if args.dry_run:
                    raise SkillFailure("--dry-run 不能确认登记bug")
                if str(args.confirm) != str(confirmation_id):
                    raise SkillFailure(
                        f"确认号不一致：当前确认单为 {confirmation_id}，传入 {args.confirm}；"
                        "请重新运行预览并交给用户确认"
                    )
                applied = _invoke_register(
                    client, args, raw_items, apply=True, confirm=str(args.confirm)
                )
                report.note("bugs_registered", applied.get("applied") or applied.get("writes") or [])
                report.check("失败用例bug已登记", True, f"确认号 {args.confirm}；来源=test")
            elif not args.dry_run and not args.no_stage:
                report.note(
                    "next_step",
                    f"已写测试验收=failed；把 bug_confirmation 交给用户确认，"
                    f"确认后重跑 tf-test-check --version {args.version} --confirm {confirmation_id} 由tf-register登记",
                )
        elif args.confirm:
            raise SkillFailure("没有已完成但未通过的用例，无需确认登记bug")
        raise SkillFailure("测试验收未满足：" + "；".join(blockers))

    if args.confirm:
        raise SkillFailure("测试验收已满足，没有待确认登记的失败用例bug")

    # DEP-25-BR：本版发现非空时⑥不得为 done；应按缺陷处置转 failed/dropped。
    found_ids = (
        list(ver.relation(args.version, "本版发现"))
        if ver.fid("本版发现", required=False) is not None else []
    )
    found_raw = ver.value(args.version, "本版发现数", default=None)
    found_count_positive = (
        isinstance(found_raw, (int, float))
        and not isinstance(found_raw, bool)
        and found_raw > 0
    )
    if found_ids or found_count_positive:
        raise SkillFailure(
            f"版本 {args.version} 本版发现非空（{'、'.join(found_ids) or found_raw}）："
            "测试验收不得置 done；版本应转为测试验收 failed、发布状态 dropped 并写入关闭理由/关闭时间"
        )

    # 对照看板计算字段（存在才比，不依赖）。
    board_case_done = ver.value(args.version, "用例是否完成", default=None)
    if board_case_done is not None:
        report.check(
            "看板「用例是否完成」与复算一致",
            bool(board_case_done) == case_done,
            f"看板={board_case_done}，复算={case_done}",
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
