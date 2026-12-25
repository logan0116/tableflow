#!/usr/bin/env python3
"""tf-test-implement：推进版本第 5 节点「测试」（软件测试角色）。

把指定用例在目标版本里的 ``run`` 行写成 ``执行状态=done`` + ``执行结果`` + 证据/时间/执行人；
本版当前闭合清单内每条 ``run`` 都 ``done``（pass/fail/blocked/skip 均算已执行）后，
把 ``ver.测试`` 置 done；不要求缺陷对象测试状态全部 passed（需求对象不再设测试状态），也不要求⑥测试验收已 done。
重跑就地更新同一行，不新建。

158-AR：缺陷对象测试状态/不适用裁决只由缺陷当前有效挂载版本的最新有效测试委派责任人写入（需求对象测试状态写入已停用）；
来源版本历史责任人只读，目标版本未建立有效测试责任时拒绝全部写入且不回退来源责任；
当前有效挂载存在歧义时拒绝并报告候选。普通/批量/受管入口判定一致。

表作用域：读 ``ver``/``run``/``case``；写 ``run``/``ver``。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from _tf_common import (
    RUN_RESULT_VALUES,
    SkillFailure,
    advance_node,
    base_parser,
    ensure_prior_nodes,
    entry,
    make_client,
    now_iso,
    readback_nodes,
    require_version,
    require_run_version,
    error_text,
)

ALLOWED = ("ver", "run", "case")
NODE = "测试"


ENV_VAR = "TF_ENV"


def require_test_env(report) -> None:
    """051：执行记录只属于测试环境。显式声明 dev 时拒绝；未声明时放行并提示。"""
    env = (os.environ.get(ENV_VAR) or "").strip().lower()
    if env == "dev":
        raise SkillFailure(
            "用例执行记录只能在测试环境产生（当前 TF_ENV=dev）："
            "请到测试环境执行，或在测试机设 TF_ENV=test"
        )
    if env:
        report.note("env", env)
        report.check("执行环境为测试环境", True, f"{ENV_VAR}={env}")
    else:
        report.note("env", "未声明")
        report.check(
            "执行环境为测试环境",
            True,
            f"未声明 {ENV_VAR}：按未隔离处理，建议在测试环境设 {ENV_VAR}=test",
        )


def build_parser():
    # 统一参数 --dry-run/--apply/--no-stage 由 _tf_common.base_parser 提供。
    parser = base_parser(
        "仅测试 Agent 执行⑤测试：写 run 执行状态/结果/证据；⑤完成只要求当前闭合清单 run 全部执行状态=done（失败也算已执行，不要求全部 pass 或对象测试状态全 passed），--to 2 仅测试域⑤⑥连续编排，不代做②/③④"
    )
    parser.add_argument("--case", action="append", default=[], metavar="CASE_OR_RUN_ID",
                        help="要执行的用例号或执行记录 id；可重复")
    parser.add_argument("--all-pending", action="store_true", help="执行本版所有 state!=done 的执行记录")
    parser.add_argument("--result", choices=sorted(RUN_RESULT_VALUES), help="执行结果")
    parser.add_argument("--evidence", default=None, help="证据：截图目录/日志路径/提交号")
    parser.add_argument("--executor", default=None, help="执行人，默认 TF_AGENT")
    parser.add_argument("--note", default=None, help="备注（失败或阻塞原因）")
    parser.add_argument("--at", default=None, help="执行时间，默认当前时间（ISO 8601）")
    parser.add_argument("--select", action="store_true",
                        help="测试Agent选版模式：建立本版测试责任；不执行用例、不写节点、不封版")
    parser.add_argument(
        "--to", "--execute-until", dest="to", choices=("1", "2"), default="1",
        help="测试域执行到：1=只测试实施（默认）；2=两灯，测试实施后内部调用tf-test-check完成测试验收",
    )
    return parser


def _run_id(version: str, raw: str) -> str:
    return raw if raw.startswith(f"{version}--") else f"{version}--{raw}"


def _managed_version_view(client, report) -> dict | None:
    """受管/身份模型项目返回版本视图；老/未初始化项目返回 None（保持旧行为）。"""
    # 112/115/116：身份模型项目通过 identity 视图识别；迁移项目遗留的旧
    # project_inits 行只读保留，不能被当成旧受管试点来校委派状态。
    try:
        ident = client.get(f"/api/projects/{client.project}/identity")
    except SkillFailure:
        ident = None
    if isinstance(ident, dict) and ident.get("identity_model"):
        return {"initialized": True, "managed_pilot": True, "identity_model": True, "versions": {}}
    try:
        view = client.get(f"/api/projects/{client.project}/init")
    except SkillFailure:
        view = None
    if isinstance(view, dict) and view.get("initialized") and view.get("managed_pilot"):
        return view
    return None


def _select_version(client, args, report) -> None:  # P23：测试Agent选版，不封版/不写节点
    """--select：测试Agent选择版本；不写节点/不封版/不改测试版本号。"""
    forbidden = (
        args.case, args.all_pending, args.result, args.evidence,
        args.executor, args.note, args.at,
    )
    if any(forbidden):
        raise SkillFailure("--select 选版模式不能同时给 --case/--all-pending/--result/--evidence/--executor/--note/--at")
    if str(getattr(args, "to", "1")) != "1":
        raise SkillFailure("--select 选版模式不能与 --to 2 同用；先选版，再执行测试实施/两灯")
    ver = client.table("ver")
    ver.require(["版本号", "发布状态", "版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"])
    if not ver.row_exists(args.version):
        raise SkillFailure(f"版本「{args.version}」不存在")
    status = ver.value(args.version, "发布状态")
    if status != "planned":
        raise SkillFailure(f"版本 {args.version} 发布状态是 {status}，只有 planned 版本可以选择测试Agent")
    nodes = {name: ver.value(args.version, name) for name in
             ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")}
    if any(nodes[name] != "done" for name in ("版本需求设计", "测试设计", "开发", "开发验收")):
        raise SkillFailure(
            f"版本 {args.version} 前四灯尚未全部 done，不能选择测试Agent：{nodes}"
        )
    if nodes["测试"] != "todo" or nodes["测试验收"] != "todo":
        raise SkillFailure(
            f"版本 {args.version} 已进入/完成测试阶段（测试={nodes['测试']}，测试验收={nodes['测试验收']}），不能再选版"
        )
    if args.dry_run:
        report.check("测试Agent选版预检", True, f"版本 {args.version} 前四灯done、测试待开始；dry-run：不写")
        report.note("planned", {"version": args.version, "action": "select_test_agent"})
        report.finish("success")
        return
    resp = client._request(
        "POST", f"/api/agent/projects/{client.project}/versions/{args.version}/test-agent", {}
    )
    if resp["state"] != "success":
        raise SkillFailure(f"测试Agent选择版本 {args.version} 失败：{error_text(resp)}", state=resp["state"])
    payload = resp.get("payload") or {}
    report.write(f"ver/{args.version}", "测试责任", f"{payload.get('test_agent')}", "success", resp.get("http"))
    report.note("selection", payload)
    report.check(
        "测试Agent选版",
        True,
        f"版本 {args.version}；测试责任={payload.get('test_agent')}；"
        + ("幂等已存在" if payload.get("already") else f"委派修订 {payload.get('revision')}"),
    )
    report.finish("success")


def _prepare_managed_test_runs(client, args, report, ver):  # P24：从闭合用例清单补齐run，不封版
    """受管版本：校验已选测试Agent，并从闭合用例清单生成run（不封版）。"""
    view = _managed_version_view(client, report)
    if view is None:
        return ver
    if not view.get("identity_model"):
        info = (view.get("versions") or {}).get(args.version) or {}
        if not info.get("test_agent"):
            raise SkillFailure(
                f"版本 {args.version} 尚未选择测试Agent；先执行 "
                f"tf-test-implement --version {args.version} --select --apply"
            )
        if info.get("status") != "effective":
            raise SkillFailure(
                f"版本 {args.version} 的测试责任委派未生效（status={info.get('status')}）；请检查入口/联测"
            )
    manifest = ver.relation(args.version, "用例清单") if ver.fid("用例清单", required=False) else []
    if args.dry_run:
        existing = ver.relation(args.version, "测试用例")
        missing = [f"{args.version}--{cid}" for cid in manifest
                   if f"{args.version}--{cid}" not in existing]
        report.check(
            "从闭合用例清单生成run",
            True,
            f"dry-run：清单 {len(manifest)} 条，将补齐 {len(missing)} 条（未写）",
        )
        if not existing:
            report.note("planned_runs", [f"{args.version}--{cid}" for cid in manifest])
            report.check("全部用例已执行", True, "dry-run：run尚未生成，未写")
            return None
        return ver
    resp = client._request(
        "POST", f"/api/agent/projects/{client.project}/versions/{args.version}/test-runs", {}
    )
    if resp["state"] != "success":
        raise SkillFailure(f"从闭合用例清单生成run失败：{error_text(resp)}", state=resp["state"])
    payload = resp.get("payload") or {}
    report.note("test_runs", {
        "manifest": len(payload.get("manifest") or []),
        "runs": len(payload.get("runs") or []),
        "created": payload.get("created_runs") or [],
        "extra": payload.get("extra_runs") or [],
    })
    report.check(
        "从闭合用例清单生成run",
        True,
        f"清单 {len(payload.get('manifest') or [])} 条；已有/新建 run {len(payload.get('runs') or [])} 条；"
        f"本次新建 {len(payload.get('created_runs') or [])} 条",
    )
    if payload.get("extra_runs"):
        report.note("extra_runs", payload["extra_runs"])
    return client.table("ver", refresh=True)


def _implement_main(args, report) -> None:
    report.note("role", "软件测试")
    report.note("node", NODE)
    require_test_env(report)
    client = make_client(args, ALLOWED)
    if args.select:
        _select_version(client, args, report)
        return
    if args.case and args.all_pending:
        raise SkillFailure("--case 与 --all-pending 只能二选一，避免执行范围歧义")
    if not args.case and not args.all_pending:
        raise SkillFailure("必须指定 --case <用例号> 或 --all-pending")

    require_run_version(args.version)
    ver = client.table("ver")
    ver.require(["版本号", "发布状态", NODE, "测试用例"])
    require_version(ver, args.version, report)
    ensure_prior_nodes(ver, args.version, NODE, report)
    ver = _prepare_managed_test_runs(client, args, report, ver)
    if ver is None:
        report.finish("success")
        return
    version_runs = ver.relation(args.version, "测试用例")
    report.check("版本已纳入用例", bool(version_runs), f"{len(version_runs)} 条执行记录")
    if not version_runs:
        specs = ver.relation(args.version, "独立需求管理") if ver.fid("独立需求管理", required=False) else []
        bugs = ver.relation(args.version, "关联的已知bug") if ver.fid("关联的已知bug", required=False) else []
        deps = ver.relation(args.version, "依赖需求管理") if ver.fid("依赖需求管理", required=False) else []
        if specs or bugs:
            raise SkillFailure(
                f"版本 {args.version} 仍有独立规格或已知bug但未纳入任何用例执行记录："
                "空清单仅允许无独立规格且无已知缺陷的版本"
            )
        if not deps:
            raise SkillFailure(f"版本 {args.version} 未纳入任何用例，测试节点无对象")
        report.note("fix_only", "纯变更/回归版本：无独立规格且无已知bug，空清单按空集收口")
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
        return

    if not args.result:
        raise SkillFailure("必须指定 --result（pass/fail/blocked/skip）")
    if args.result == "pass" and not args.evidence:
        raise SkillFailure("执行结果 pass 必须提供 --evidence（截图/日志/提交号）")

    run_table = client.table("run")
    run_table.require(["执行编号", "用例号", "用例", "执行状态", "执行结果", "证据", "执行时间", "执行人", "备注"])
    manifest = ver.relation(args.version, "用例清单") if ver.fid("用例清单", required=False) else []
    if manifest:
        expected_runs = [f"{args.version}--{case_id}" for case_id in manifest]
        version_runs = [
            run_id for run_id in expected_runs
            if run_id in version_runs or run_table.row_exists(run_id)
        ]
    case_table = client.table("case")
    case_table.require(["用例号"])

    if args.case:
        targets = []
        for raw in dict.fromkeys(args.case):
            run_id = _run_id(args.version, raw)
            if run_id not in version_runs:
                raise SkillFailure(f"执行记录 {run_id} 不在版本 {args.version} 的执行清单中")
            if not run_table.row_exists(run_id):
                raise SkillFailure(f"版本清单引用的执行记录 {run_id} 在表中不存在")
            targets.append(run_id)
    else:
        targets = [
            run_id for run_id in version_runs if run_table.value(run_id, "执行状态") != "done"
        ]
        if not targets:
            report.check("待执行记录", True, "本版用例已全部执行，只推进节点")

    executor = args.executor or args.agent
    executed_at = args.at or now_iso()
    executed = 0
    for run_id in targets:
        if not run_table.row_exists(run_id):
            raise SkillFailure(f"执行记录 {run_id} 不存在")
        case_id = run_table.value(run_id, "用例号")
        link = run_table.relation(run_id, "用例")
        if not case_id or link != [case_id]:
            raise SkillFailure(
                f"执行记录 {run_id} 的用例号/用例关系不一致（用例号={case_id}，用例={link}）"
            )
        if not case_table.row_exists(case_id):
            raise SkillFailure(f"执行记录 {run_id} 指向的用例 {case_id} 不存在")

        # 客户端先按 020 校验状态/结果一致性：done 必须有结果。
        if not args.result:
            raise SkillFailure("state=done 时执行结果不能为空")
        values = {
            run_table.fid("执行状态"): "done",
            run_table.fid("执行结果"): args.result,
            run_table.fid("执行时间"): executed_at,
            run_table.fid("执行人"): executor,
        }
        expected = {
            "执行状态": "done",
            "执行结果": args.result,
            "执行时间": executed_at,
            "执行人": executor,
        }
        if args.evidence:
            values[run_table.fid("证据")] = args.evidence
            expected["证据"] = args.evidence
        if args.note:
            values[run_table.fid("备注")] = args.note
            expected["备注"] = args.note

        executed += 1
        if args.dry_run:
            report.write(
                f"run/{run_id}", "执行状态/执行结果", f"done/{args.result}",
                "skipped", error="dry-run：未写",
            )
            continue
        detail = client.write_verified("update", "run", run_id, values, expected)
        report.write(
            f"run/{run_id}", "执行状态/执行结果", f"done/{args.result}", detail["state"],
            detail.get("http"), detail.get("error"),
        )
        report.readback(f"run/{run_id}", detail.get("readback") or {})
        if detail["state"] != "success":
            raise SkillFailure(
                f"写执行记录 {run_id} 失败：{detail.get('error') or '回读不一致'}",
                state=detail["state"],
            )

    fresh_run = client.table("run", refresh=not args.dry_run)
    states = {run_id: fresh_run.value(run_id, "执行状态") for run_id in version_runs}
    pending = [run_id for run_id, state in states.items() if state != "done"]
    report.readback(f"run#state/{args.version}", states)
    report.count(executed=executed, pending=len(pending), runs=len(version_runs))
    if args.dry_run:
        report.check(
            "全部用例已执行",
            True,
            f"dry-run：当前待执行 {len(pending)} 条，本次预计执行 {executed} 条（未写）",
        )
    else:
        report.check(
            "全部用例已执行",
            not pending,
            f"{len(version_runs)} 条全部 done" if not pending else f"仍待执行 {pending}",
        )

    if pending:
        report.note("stage_advanced", False)
        report.note("blocker", f"仍有 {len(pending)} 条执行记录未执行，测试节点未推进")
    else:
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




def _test_check_script() -> Path:
    """定位独立skill tf-test-check 的脚本；以子进程调用，不import。"""
    candidates: list[Path] = []
    skills_dir = os.environ.get("TF_SKILLS_DIR")
    if skills_dir:
        candidates.append(Path(skills_dir) / "tf-test-check" / "scripts" / "tf_test_check.py")
    candidates.append(Path(__file__).resolve().parents[2] / "tf-test-check" / "scripts" / "tf_test_check.py")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SkillFailure("tf-test-implement 需要内部调用 tf-test-check，但找不到其脚本")


def _invoke_test_check(client, args, report) -> None:
    """两灯编排：内部调用 tf-test-check；失败时保留其bug确认单信息并停止。"""
    script = _test_check_script()
    env = os.environ.copy()
    env["TF_BASE"] = client.base
    env["TF_PROJECT"] = client.project
    env["TF_AGENT"] = client.agent
    env["TF_ORIGIN"] = client.origin
    env["TF_API_KEY"] = getattr(client, "_api_key", "") or ""
    cmd = [
        sys.executable, str(script),
        "--version", args.version,
        "--base", client.base, "--project", client.project, "--agent", client.agent,
        "--apply",
    ]
    if getattr(args, "repo_root", None):
        cmd += ["--repo-root", str(args.repo_root)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300, check=False)
    except OSError as exc:
        raise SkillFailure(f"内部调用 tf-test-check 失败：{exc}") from exc
    raw = (proc.stdout or "").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}
    report.note("test_check", {
        "result": payload.get("result") if isinstance(payload, dict) else None,
        "errors": payload.get("errors") if isinstance(payload, dict) else None,
        "bug_confirmation_id": payload.get("bug_confirmation_id") if isinstance(payload, dict) else None,
        "bug_confirmation": payload.get("bug_confirmation") if isinstance(payload, dict) else None,
    })
    if proc.returncode != 0 or not isinstance(payload, dict) or payload.get("result") != "success":
        detail = payload.get("errors") if isinstance(payload, dict) else None
        if not detail:
            detail = (proc.stderr or raw or "无输出")[-600:]
        cid = payload.get("bug_confirmation_id") if isinstance(payload, dict) else None
        hint = ""
        if cid:
            hint = (
                f"；失败用例bug确认号 {cid}，用户确认后运行 "
                f"tf-test-check --version {args.version} --confirm {cid} 由tf-register登记"
            )
        report.check("内部调用第6灯测试验收", False, f"测试验收未通过：{detail}")
        raise SkillFailure(f"内部编排第6灯测试验收失败：{detail}{hint}")
    report.check("内部调用第6灯测试验收", True, "测试验收完成")


def main(args, report) -> None:  # P26：--to 2两灯编排
    target_to = str(getattr(args, "to", "1") or "1")
    _implement_main(args, report)
    if getattr(args, "select", False):
        return
    if report.data.get("result") != "success" or target_to == "1":
        return
    if args.dry_run:
        report.check("内部调用第6灯测试验收", True, "dry-run：未调用测试验收")
        report.finish("success")
        return
    client = make_client(args, ALLOWED)
    fresh = client.table("ver", refresh=True)
    if fresh.value(args.version, "测试") != "done":
        raise SkillFailure(
            "测试实施未完成（测试灯未 done，仍有待执行记录或未推进），不能继续执行测试验收"
        )
    report.note("execute_to", target_to)
    _invoke_test_check(client, args, report)
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-test-implement", build_parser(), main))
