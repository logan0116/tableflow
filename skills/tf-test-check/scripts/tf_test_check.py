#!/usr/bin/env python3
"""tf-test-check：推进版本第 6 节点「测试验收」（软件测试角色）。

只检查测试工作：本版当前闭合清单 run 全部 done，且每条执行结果为 pass 或带有效放行
标记；全部通过且必测旅程独立通过、本版发现为空时⑥才可 done（⑤只要求执行状态 done，
失败也算已执行；有效 na 不冒充 passed且不替代必测旅程/run 通过结论）；本版发现非空时
⑥不得 done（DEP-25-BR：版本应转 failed+dropped 并写关闭理由/时间，失败用例确认登记
新 bug 同样处置）。dry-run 与 apply 使用同一判据：按 R-ACCEPT-007 只读查询版本进度视图，
检查 board@8 有效范围内缺陷对象测试状态全部 passed 或有效 na（需求对象不再设测试状态；范围外/有效顺延豁免不误报，
未闭环/非法 na 列出对象并失败，不写⑥done）；不把缺陷对象状态当做 run 通过/放行/必测旅程
的替代旁证，不读依赖需求/缺陷作为 run 通过/放行旁证，不自动登记“变更回归未通过”bug。
版本进度只读接口 /progress 读取失败（HTTP 404/401/403/5xx、超时、连接异常、非 JSON、
缺必要字段/响应格式异常）属于环境/接口读取错误，不是对象测试状态未闭环或验收失败结论：
dry-run 与 apply 均保持零灯位/业务写入（不写 ver.测试验收=failed/done），返回失败/未知
三态语义并给出接口路径/HTTP 状态、协调端 health/version 与 OpenAPI 检查、升级到包含
该只读路由的当前构建或切换兼容协调端的提示；不输出凭据、不自动升级协调端。
BUG-v1.23.39-01：需求对象（独立需求/依赖需求）不再设测试状态，不再参与⑥对象测试
闭环门禁；⑥只校验缺陷（真实测试对象）的测试状态。历史需求测试状态值只读保留。

BUG-v1.23.39-02：tf-register 只做登记；tf-test-check 按失败/通过结果登记缺陷测试状态
并梳理失败缺陷。失败用例来源为既有缺陷（用例.来源bug）时，把该缺陷测试状态登记为
``failed`` 并复用继续验证，不关闭该缺陷、不生成新缺陷候选；验证通过则登记 ``passed``。
来源缺陷缺失/异常定位用例与缺失编号后拒绝，不静默按无来源新失败生成候选。仅无来源
缺陷的新失败才生成 bug 候选，经独立 skill ``tf-register`` 生成确认单（不写）；用户确认
后带 ``--confirm <id>`` 再调用 ``tf-register`` 写入（来源 test）。来源悬空/确认号不一致
/未确认不写bug。状态写入与重放幂等（已是目标状态不重复写/不重复审计）。

BUG-v1.23.42-01：旧契约项目（mode=legacy）不再把“未执行对象闭环”当作闭环通过，也不
按定向 run 全 pass 乐观批量写缺陷 passed 或计划⑥done：legacy 有缺陷测试状态字段时按
本版挂载缺陷的现有测试状态核对（passed/有效 na 才闭环；pending/doing/failed 阻断且保持
原值，不自动写 passed）；无测试状态字段时明确标注未校验，绝不显示为 board@8 闭环通过。

BUG-v1.23.42-02：提供受管失败结论入口 ``--failure-reason`` + ``--failure-evidence`` +
``--defect-result BUG=passed|failed``（测试主体；dry-run 生成确认号/preview，apply 可带
``--confirm <确认号>`` 校验基线，幂等重放、旧确认失效零写入）。用于闭合清单 run 全 pass
但清单外独立探索/复测发现缺陷未修复的场景：写⑥failed 并按逐缺陷结论写缺陷测试状态；
不放宽既有 run/放行/旅程/本版发现门禁，不通过通用行写绕过。

BUG-v1.23.42-04：board@8 有效范围缺陷的测试状态映射按 ``用例.来源bug`` ∪
``bug.关联用例``（均按挂载/有效范围收敛）计算并去重；任一关联 run 失败未有效放行
优先写 failed，全部 pass 才写 passed；关联用例悬空拒绝零写入并定位；范围外/有效顺延
豁免对象不误报、不写入；无关联失败仍按既有流程生成候选。旧契约不套用 bug.关联用例
新映射。

158-AR：⑥测试验收与 run 推进不自动代写对象测试状态/passed/关闭；对象测试状态与
不适用裁决只由当前有效挂载版本的最新有效测试责任人按 142-AR 规则写入，来源历史责任只读。

表作用域：读 ``ver``/``run``/``case``/``bug``，并只读版本进度视图核对有效范围缺陷测试
状态；写 ``ver`` 节点与缺陷测试状态（仅测试主体/当前有效测试责任，来源缺陷场景）；
不写需求测试状态/不新建缺陷行；新缺陷行由 tf-register 确认后登记。
"""

from __future__ import annotations

import json
import os
import re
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

ALLOWED = ("ver", "run", "case", "bug")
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
        "仅测试 Agent 执行⑥测试验收：需②测试设计及①-⑤完成；dry-run/apply 同判据——校验当前闭合清单 run 全部 done 且每条 pass 或有效放行、必测旅程独立通过、本版发现为空，并按 R-ACCEPT-007 只读检查 board@8 有效范围缺陷测试状态全部 passed 或有效 na（需求对象不再设测试状态、不参与⑥闭环门禁；范围外/有效顺延豁免不误报，未闭环/非法na列出对象并失败）才写 ver.测试验收=done；旧契约 mode=legacy 不把未执行对象闭环显示为闭环，有缺陷测试状态字段时按挂载缺陷现有状态核对（pending/doing/failed 阻断），不乐观写缺陷 passed 或计划⑥done；按失败/通过结果登记缺陷测试状态：按 用例.来源bug ∪ bug.关联用例（board@8 有效范围）映射，失败优先、全部通过才 passed，关联悬空拒绝零写入，旧契约不套新映射；失败用例来源为缺陷时不关闭该缺陷、登记原缺陷测试状态failed并复用，不再生成新缺陷候选；仅无来源缺陷的新失败生成候选经tf-register确认登记；受管失败结论入口 --failure-reason --failure-evidence --defect-result BUG=passed|failed（测试主体；dry-run 生成确认号，apply 可带 --confirm；写⑥failed 与逐缺陷结论，幂等/旧确认失效零写入；不放宽既有门禁）；重放幂等；⑤不要求全部 pass/对象测试状态全 passed；对象状态不作 run 旁证；版本进度只读接口 /progress 读取失败（HTTP 404/401/403/5xx、超时、连接异常、非 JSON、缺必要字段）按环境/接口读取错误处理，不归类为对象未闭环或验收失败结论，dry-run/apply 零灯位写入（不写⑥failed/done）并输出接口/HTTP、协调端 health/version 与 OpenAPI 检查、升级到含该路由当前构建或切换兼容协调端的提示；不输出凭据、不自动升级；不通过先写failed，失败用例经tf-register确认后登记bug；本版发现非空不得done"
    )
    parser.add_argument(
        "--operation-id",
        dest="operation_id",
        default=None,
        help="可选稳定操作号/重放标识（状态写入按当前值幂等，同请求重放不重复写/审计）",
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
        help="确认号：与受管失败结论参数同用时为失败结论确认号（dry-run 返回，apply 校验基线）；否则为 bug 登记确认号",
    )
    parser.add_argument(
        "--failure-reason",
        default=None,
        help="受管失败结论：测试验收判 failed 的原因（与 --failure-evidence/--defect-result 同用；测试主体）",
    )
    parser.add_argument(
        "--failure-evidence",
        action="append",
        default=[],
        metavar="TEXT",
        help="受管失败结论：清单外探索/复测失败证据（可重复或传文本，至少一项非空）",
    )
    parser.add_argument(
        "--defect-result",
        action="append",
        default=[],
        metavar="BUG_ID=passed|failed",
        help="受管失败结论：逐缺陷测试结论（可重复；仅允许 passed/failed；需覆盖有效范围所有缺陷）",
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
    """无来源缺陷的“已完成但未通过”run生成候选（来源test，复用该run的用例）。

    BUG-v1.23.39-02：同一用例多个失败 run 去重为一条候选；来源为既有缺陷的失败
    run 不进入本函数（由 tf-test-check 直接登记原缺陷测试状态 failed）。
    """
    items: list[dict] = []
    seen: set[str] = set()
    for run_id in not_passed_runs:
        linked = run_table.relation(run_id, "用例") if run_table.fid("用例", required=False) else []
        case_id = linked[0] if linked else str(run_table.value(run_id, "用例号", default="") or "").strip()
        dedupe_key = f"case:{case_id}" if case_id else f"run:{run_id}"
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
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


def _run_case_id(run_table, run_id: str) -> str:
    linked = run_table.relation(run_id, "用例") if run_table.fid("用例", required=False) else []
    if linked:
        return str(linked[0])
    return str(run_table.value(run_id, "用例号", default="") or "").strip()


def _case_source_bugs(case_table, case_id: str) -> list[str]:
    """读取用例「来源bug」关联（兼容字符串/数组/空值）；缺字段视为无来源bug。"""
    if not case_id or not case_table.row_exists(case_id):
        return []
    fid = case_table.fid("来源bug", required=False)
    if fid is None:
        return []
    raw = case_table.value(case_id, "来源bug")
    if isinstance(raw, str):
        return [raw.strip()] if raw.strip() else []
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item or "").strip()]
    return []


def _caller_info(client) -> dict:
    """只读读取当前主体角色；旧契约/旧服务未核实时如实标注，不猜测。"""
    data: dict = {}
    try:
        payload = client.get(f"/api/agent/v3/projects/{client.project}/capabilities")
        if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
            data = payload["data"]
    except SkillFailure as exc:
        message = str(exc)
        if "HTTP 401" in message or "HTTP 403" in message:
            raise
        data = {}
    except Exception:  # noqa: BLE001 - 旧服务没有 capabilities 时按未核实处理
        data = {}
    role = data.get("caller_role") if isinstance(data, dict) else None
    verified = role in ("dev", "test")
    return {
        "agent": getattr(client, "agent", None),
        "role": role if verified else "unknown",
        "role_verified": verified,
    }


def _failure_mode_requested(args) -> bool:
    return bool(
        getattr(args, "failure_reason", None)
        or getattr(args, "failure_evidence", None)
        or getattr(args, "defect_result", None)
    )


def _parse_defect_results(raw_values: list[str] | None) -> dict[str, str]:
    """解析 --defect-result BUG_ID=passed|failed；非法/冲突结论在任何写入前拒绝。"""
    results: dict[str, str] = {}
    for raw in raw_values or []:
        text = str(raw or "").strip()
        if "=" not in text:
            raise SkillFailure(
                f"逐缺陷结论格式错误：{raw!r}（应为 BUG_ID=passed 或 BUG_ID=failed）"
            )
        bug_id, verdict = (part.strip() for part in text.split("=", 1))
        if not bug_id:
            raise SkillFailure(f"逐缺陷结论缺少缺陷编号：{raw!r}")
        if verdict not in ("passed", "failed"):
            raise SkillFailure(
                f"逐缺陷结论非法：{bug_id}={verdict}（仅允许 passed/failed）"
            )
        if bug_id in results and results[bug_id] != verdict:
            raise SkillFailure(
                f"逐缺陷结论冲突：{bug_id} 同时给出 {results[bug_id]} 与 {verdict}"
            )
        results[bug_id] = verdict
    return results


def _validate_failure_inputs(args) -> tuple[str, str, dict[str, str]]:
    """校验受管失败结论必填项；失败时抛出 SkillFailure（调用方保证尚未写入）。"""
    reason = str(getattr(args, "failure_reason", None) or "").strip()
    evidence_parts = [
        str(item).strip()
        for item in (getattr(args, "failure_evidence", None) or [])
        if str(item or "").strip()
    ]
    evidence = "\n".join(evidence_parts)
    if not reason:
        raise SkillFailure("受管失败结论缺少失败原因：--failure-reason 必填")
    if not evidence:
        raise SkillFailure("受管失败结论缺少失败证据：--failure-evidence 至少提供一项非空证据")
    results = _parse_defect_results(getattr(args, "defect_result", None))
    if not results:
        raise SkillFailure("受管失败结论缺少逐缺陷结论：至少提供一项 --defect-result BUG_ID=passed|failed")
    return reason, evidence, results


def _validate_found_empty(ver, version: str) -> None:
    """155：校验本版发现为空且关系/计数一致；非空或数据异常直接拒绝（不改写历史）。"""
    if ver.fid("本版发现", required=False) is None:
        return
    found_ids = list(ver.relation(version, "本版发现"))
    if ver.fid("本版发现数", required=False) is None:
        raise SkillFailure(
            f"版本 {version} 本版发现数据异常：本版发现={found_ids}，"
            "本版发现数=空（缺少字段）；拒绝置⑥done，不擅自清空关系或计数"
        )
    found_raw = ver.value(version, "本版发现数", default=None)

    def _count_value(raw):
        if raw is None or isinstance(raw, bool):
            return None, False
        if isinstance(raw, int):
            return raw, True
        if isinstance(raw, float) and raw == int(raw):
            return int(raw), True
        if isinstance(raw, str) and raw.strip():
            try:
                return int(raw.strip()), True
            except ValueError:
                return None, False
        return None, False

    if found_ids:
        count, ok = _count_value(found_raw)
        if not ok or count != len(found_ids):
            raise SkillFailure(
                f"版本 {version} 本版发现数据异常：本版发现={found_ids}，"
                f"本版发现数={found_raw}；关系与计数不一致，拒绝置⑥done且不清空关系/计数"
            )
        raise SkillFailure(
            f"版本 {version} 本版发现非空（{'、'.join(found_ids)}）："
            "测试验收不得置 done；版本应转为测试验收 failed、发布状态 dropped 并写入关闭理由/关闭时间"
        )
    if found_raw is not None and not (isinstance(found_raw, str) and not found_raw.strip()):
        count, ok = _count_value(found_raw)
        if not ok or count != 0:
            raise SkillFailure(
                f"版本 {version} 本版发现数据异常：本版发现=[]，"
                f"本版发现数={found_raw}（关系为空但计数非 0 或不是有效整数）；拒绝置⑥done"
            )


def _failure_confirmation_id(
    project: str, version: str, operation_id: str | None, reason: str, evidence: str,
    results: dict[str, str], baseline: dict,
) -> str:
    """失败结论确认号：绑定输入、操作号与当前版本/缺陷/run 基线；基线变化即失效。"""
    import hashlib

    payload = {
        "skill": "tf-test-check",
        "project": project,
        "version": version,
        "operation_id": str(operation_id or ""),
        "failure_reason": reason,
        "failure_evidence": evidence,
        "defect_results": {key: results[key] for key in sorted(results)},
        "baseline": baseline,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _sealed_journey_problems(client, version: str) -> list[str]:
    """封版版本的必测用户旅程门禁（只读）；未封版/旧接口不可用时返回空，由服务端兜底。"""
    base = f"/api/agent/v3/projects/{client.project}/deliveries"
    resp = client._request("GET", f"{base}/by-version/{version}")
    if resp.get("http") != 200 or not isinstance(resp.get("payload"), dict):
        return []
    delivery = resp["payload"]
    if delivery.get("result") == "failed":
        return []
    delivery_id = delivery.get("id")
    if not delivery_id:
        return []
    resp2 = client._request("GET", f"{base}/{delivery_id}/journey")
    if resp2.get("http") != 200 or not isinstance(resp2.get("payload"), dict):
        return []
    journey = resp2["payload"]
    if journey.get("result") == "failed":
        return []
    problems: list[str] = []
    if journey.get("veto"):
        problems.append("封版版本存在已确认产品缺陷永久否决")
    open_blocks = journey.get("open_blocks") or []
    if open_blocks:
        problems.append(f"存在 {len(open_blocks)} 个未解决环境阻塞")
    attempts = journey.get("attempts") or []
    failed_attempts = [
        a for a in attempts if isinstance(a, dict) and a.get("outcome") == "fail"
    ]
    if failed_attempts:
        problems.append(f"存在 {len(failed_attempts)} 个失败尝试")
    mandatory = journey.get("mandatory_cases") or []
    case_status = journey.get("case_status") or {}
    if not mandatory:
        problems.append("封版验收清单为空：空集或不完整旅程不能通过测试验收")
    else:
        for case_id in mandatory:
            status = case_status.get(case_id) or {}
            if status.get("failed"):
                problems.append(f"必测旅程 {case_id} 存在失败尝试")
            elif not status.get("passed"):
                problems.append(f"必测旅程 {case_id} 缺少独立用户实测通过证据")
    return problems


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


def _write_bug_status_targets(
    client, bug_table, targets: dict[str, str], report, *, dry_run: bool, no_stage: bool
) -> None:
    """按失败/通过结果登记缺陷测试状态（重放幂等：已是目标状态跳过写入/审计）。"""
    for bug_id, target in sorted(targets.items()):
        current = bug_table.value(bug_id, "测试状态")
        if ("" if current is None else str(current)) == target:
            report.write(
                f"bug/{bug_id}", "测试状态", target, "skipped",
                error="已是目标状态（重放幂等，不重复写/审计）",
            )
            continue
        if dry_run or no_stage:
            report.write(
                f"bug/{bug_id}", "测试状态", target, "skipped",
                error=("dry-run" if dry_run else "no-stage") + "：未写",
            )
            continue
        fid = bug_table.fid("测试状态")
        detail = client.write_verified(
            "update", "bug", bug_id, {fid: target}, {"测试状态": target}
        )
        report.write(
            f"bug/{bug_id}", "测试状态", target, detail["state"],
            detail.get("http"), detail.get("error"),
        )
        if detail["state"] != "success":
            raise SkillFailure(
                f"登记缺陷 {bug_id} 测试状态={target} 失败：{detail.get('error') or '回读不一致'}",
                state=detail["state"],
            )


class ProgressReadError(Exception):
    """版本进度只读接口读取失败：环境/接口错误，不是对象未闭环或验收失败结论。"""

    def __init__(self, message: str, *, state: str = "failed", diagnostic: dict | None = None):
        super().__init__(message)
        self.state = state if state in ("failed", "unknown") else "failed"
        self.diagnostic = diagnostic or {}


def _safe_diag_text(value: object, limit: int = 240) -> str:
    """错误诊断只保留有限文本并脱敏，绝不回显请求头/凭据。"""
    text = str(value or "")
    for name in ("TF_API_KEY", "TABLEFLOW_ADMIN_TOKEN", "TF_ADMIN_TOKEN"):
        secret = os.environ.get(name) or ""
        if len(secret) >= 4 and secret in text:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"tfk_[A-Za-z0-9_-]+", "[REDACTED]", text)
    text = re.sub(r"(?i)(x-api-key|x-admin-token|authorization)\s*[:=]\s*\S+", r"\1=[REDACTED]", text)
    return text[:limit]


def _progress_failure_message(endpoint: str, reason: str) -> str:
    return (
        f"环境/接口读取失败：版本进度只读接口 GET {endpoint} 读取失败（{reason}）；"
        "这是协调端接口/环境问题，不作为对象状态或测试验收结论；"
        "保持零灯位/业务写入（不写 ver.测试验收=failed/done，即不写⑥failed/⑥done）。"
        "请检查协调端 health/version 与 OpenAPI（/openapi.json）是否提供该只读路由；"
        "若协调端版本不匹配（例如旧协调端 1.23.12 无 /progress 路由），请升级到包含该只读路由的"
        "当前构建或切换兼容协调端后重试。本技能不会自动升级协调端，也不会输出任何 API Key/"
        "管理口令等凭据。"
    )


def _progress_error(
    endpoint: str, reason: str, *, category: str, state: str, http: int | None = None,
    detail: str = "",
) -> ProgressReadError:
    diagnostic = {
        "endpoint": endpoint,
        "category": category,
        "http_status": http,
        "state": state if state in ("failed", "unknown") else "failed",
        "detail": _safe_diag_text(reason),
        "hint": (
            "检查协调端 health/version 与 OpenAPI（/openapi.json）是否包含该只读路由；"
            "旧协调端版本不匹配时升级到包含 /progress 路由的当前构建或切换兼容协调端后重试；"
            "不自动升级协调端。"
        ),
    }
    return ProgressReadError(
        _progress_failure_message(endpoint, _safe_diag_text(reason, 400)),
        state=diagnostic["state"],
        diagnostic=diagnostic,
    )


def _progress_http_reason(http: int, state: str, detail: str) -> tuple[str, str, str]:
    detail = _safe_diag_text(detail)
    suffix = f"；服务端说明：{detail}" if detail else ""
    if http in (401, 403):
        return f"HTTP {http}（鉴权/权限失败或接口不可用）{suffix}", "http_auth", "failed"
    if 500 <= http < 600:
        return f"HTTP {http}（协调端服务异常/暂不可用）{suffix}", "http_server_error", "unknown"
    if http == 404:
        return f"HTTP 404（接口不可用/路由不存在或协调端版本不匹配）{suffix}", "http_not_found", "failed"
    return f"HTTP {http}（接口读取失败）{suffix}", "http_error", "failed"


def _service_detail(resp: dict) -> str:
    payload = resp.get("payload")
    if isinstance(payload, dict):
        for key in ("detail", "error"):
            value = payload.get(key)
            if isinstance(value, str) and value:
                return _safe_diag_text(value)
            if isinstance(value, list):
                return _safe_diag_text(json.dumps(value, ensure_ascii=False))
    return _safe_diag_text(resp.get("error") or "")


def _fetch_progress_payload(client, endpoint: str) -> dict:
    raw_request = getattr(client, "_request", None)
    if callable(raw_request):
        try:
            resp = raw_request("GET", endpoint)
        except Exception as exc:  # noqa: BLE001 - 网络/超时统一归类环境错误
            detail = _safe_diag_text(f"{type(exc).__name__}: {exc}")
            low = detail.lower()
            if "timeout" in low or "timed out" in low or "超时" in detail:
                raise _progress_error(
                    endpoint, f"请求超时（timeout）{detail}", category="timeout",
                    state="unknown", http=None,
                ) from exc
            raise _progress_error(
                endpoint, f"连接异常/网络不可达（{detail}）", category="connection",
                state="unknown", http=None,
            ) from exc
        if not isinstance(resp, dict):
            raise _progress_error(
                endpoint, "响应格式异常（读取客户端未返回结构化响应）",
                category="invalid_payload", state="failed",
            )
        http = resp.get("http")
        if isinstance(http, bool) or not isinstance(http, int):
            http = 0
        if http <= 0:
            detail = _safe_diag_text(resp.get("error") or "")
            low = detail.lower()
            if "timeout" in low or "timed out" in low or "超时" in detail:
                raise _progress_error(
                    endpoint, f"请求超时（timeout）{detail}", category="timeout",
                    state="unknown", http=None,
                )
            raise _progress_error(
                endpoint, f"连接异常/网络不可达（{detail or '无 HTTP 响应'}）",
                category="connection", state="unknown", http=None,
            )
        if http != 200:
            reason, category, err_state = _progress_http_reason(
                http, str(resp.get("state") or "failed"), _service_detail(resp)
            )
            raise _progress_error(
                endpoint, reason, category=category, state=err_state, http=http,
                detail=_service_detail(resp),
            )
        payload = resp.get("payload")
        if payload is None:
            raise _progress_error(
                endpoint, "HTTP 200 但响应为非 JSON 或无效 JSON（JSON 解析失败/空响应）",
                category="invalid_json", state="failed", http=http,
            )
        if not isinstance(payload, dict):
            raise _progress_error(
                endpoint, "响应格式异常（JSON 顶层不是对象）",
                category="invalid_payload", state="failed", http=http,
            )
        return payload

    getter = getattr(client, "get", None)
    if not callable(getter):
        raise _progress_error(
            endpoint, "读取客户端不可用（缺少 GET 能力）", category="interface_error",
            state="failed",
        )
    try:
        payload = getter(endpoint)
    except SkillFailure as exc:
        msg = _safe_diag_text(exc)
        match = re.search(r"HTTP\s+(\d+)", msg)
        http = int(match.group(1)) if match else 0
        state = getattr(exc, "state", "failed")
        if http > 0 and http != 200:
            reason, category, err_state = _progress_http_reason(http, str(state), msg)
            raise _progress_error(
                endpoint, reason, category=category, state=err_state, http=http,
            ) from exc
        low = msg.lower()
        if "timeout" in low or "timed out" in low or "超时" in msg:
            raise _progress_error(
                endpoint, f"请求超时（timeout）{msg}", category="timeout",
                state="unknown", http=None,
            ) from exc
        if "json" in low or "非 json" in msg:
            raise _progress_error(
                endpoint, f"响应为非 JSON 或无效 JSON（JSON 解析失败）{msg}",
                category="invalid_json", state="failed", http=200,
            ) from exc
        if any(token in low for token in ("urlopen", "connection", "refused", "network", "urlerror", "连接")):
            raise _progress_error(
                endpoint, f"连接异常/网络不可达（{msg}）", category="connection",
                state="unknown", http=None,
            ) from exc
        raise _progress_error(
            endpoint, f"读取失败（{msg}）", category="interface_error",
            state="unknown" if state == "unknown" else "failed", http=None,
        ) from exc
    except Exception as exc:  # noqa: BLE001 - 未预期传输异常按环境/接口错误处理
        raise _progress_error(
            endpoint, f"连接异常/读取失败（{type(exc).__name__}: {_safe_diag_text(exc)}）",
            category="connection", state="unknown", http=None,
        ) from exc
    if not isinstance(payload, dict):
        raise _progress_error(
            endpoint, "响应格式异常（JSON 顶层不是对象）",
            category="invalid_payload", state="failed", http=200,
        )
    return payload


def _validate_progress_payload(payload: dict, endpoint: str) -> tuple[dict | None, str]:
    if "result" in payload and payload.get("result") not in ("success", None):
        raise _progress_error(
            endpoint, f"响应 result={_safe_diag_text(payload.get('result'))}（非成功响应）",
            category="invalid_payload", state="failed", http=200,
        )
    if "data" in payload:
        data = payload.get("data")
        if not isinstance(data, dict):
            raise _progress_error(
                endpoint, "响应缺少必要字段或类型异常：data 必须为对象",
                category="missing_field", state="failed", http=200,
            )
    else:
        if "mode" not in payload:
            raise _progress_error(
                endpoint, "响应缺少必要字段：data/mode",
                category="missing_field", state="failed", http=200,
            )
        data = payload
    mode = data.get("mode")
    if not isinstance(mode, str) or mode not in ("board8", "legacy"):
        raise _progress_error(
            endpoint,
            f"响应缺少必要字段或字段不支持：mode={_safe_diag_text(mode)!r}（期望 board8/legacy）",
            category="missing_field", state="failed", http=200,
        )
    if mode == "legacy":
        return None, "legacy"
    if "objects" not in data or not isinstance(data.get("objects"), list):
        raise _progress_error(
            endpoint, "响应缺少必要字段或类型异常：objects 必须为数组",
            category="missing_field", state="failed", http=200,
        )
    bugs = data.get("bugs", {})
    if not isinstance(bugs, dict):
        raise _progress_error(
            endpoint, "响应字段类型异常：bugs 必须为对象",
            category="invalid_payload", state="failed", http=200,
        )
    bug_objects = bugs.get("objects", [])
    if not isinstance(bug_objects, list):
        raise _progress_error(
            endpoint, "响应缺少必要字段或类型异常：bugs.objects 必须为数组",
            category="missing_field", state="failed", http=200,
        )
    for index, item in enumerate(list(data["objects"]) + list(bug_objects), start=1):
        if not isinstance(item, dict):
            raise _progress_error(
                endpoint, f"响应对象项格式异常：第 {index} 项不是对象",
                category="invalid_payload", state="failed", http=200,
            )
        has_id = (
            isinstance(item.get("row_id"), str) and bool(item.get("row_id"))
        ) or (
            isinstance(item.get("id"), str) and bool(item.get("id"))
        )
        if not has_id:
            raise _progress_error(
                endpoint, f"响应对象项缺少必要字段：row_id/id（第 {index} 项）",
                category="missing_field", state="failed", http=200,
            )
        for key in ("dev_status", "test_status", "effective_scope"):
            if key not in item:
                raise _progress_error(
                    endpoint, f"响应对象项缺少必要字段：{key}（第 {index} 项）",
                    category="missing_field", state="failed", http=200,
                )
        if not isinstance(item.get("effective_scope"), bool):
            raise _progress_error(
                endpoint,
                f"响应对象项字段类型异常：effective_scope 必须为布尔值（第 {index} 项）",
                category="invalid_payload", state="failed", http=200,
            )
    return data, "board8"


def _load_progress(client, version: str):
    """读取并校验版本进度只读视图；失败抛 ProgressReadError（环境/接口错误）。"""
    path = f"/api/projects/{client.project}/versions/{version}/progress"
    payload = _fetch_progress_payload(client, path)
    data, mode = _validate_progress_payload(payload, path)
    return data, mode


def _legacy_closure_check(
    ver, bug_table, version: str, overrides: dict[str, str] | None
) -> tuple[list[str], dict]:
    """旧契约对象闭环：有缺陷测试状态字段时按挂载缺陷现有状态核对，不套 board@8 字段。"""
    if ver is None or bug_table is None:
        return [], {"mode": "legacy", "skipped": True}
    mounted = list(dict.fromkeys(ver.relation(version, "关联的已知bug")))
    test_fid = bug_table.fid("测试状态", required=False)
    if test_fid is None:
        return [], {
            "mode": "legacy",
            "skipped": True,
            "legacy_checked": False,
            "mounted_bugs": mounted,
            "reason": "旧契约缺陷表缺少测试状态字段，未执行对象闭环校验",
        }
    overrides = overrides or {}
    problems: list[str] = []
    statuses: dict[str, str] = {}
    na_valid_flags: dict[str, bool] = {}
    na_fields = [
        name for name in ("测试不适用理由", "测试裁决人", "测试证据")
        if bug_table.fid(name, required=False)
    ]
    for bug_id in mounted:
        if not bug_table.row_exists(bug_id):
            problems.append(f"缺陷/{bug_id}(未找到缺陷行，未闭环)")
            continue
        test = overrides.get(bug_id, bug_table.value(bug_id, "测试状态"))
        test = "" if test is None else str(test)
        statuses[bug_id] = test
        if test == "passed":
            na_valid_flags[bug_id] = False
            continue
        if test == "na":
            missing = [
                name for name in na_fields
                if not str(bug_table.value(bug_id, name, default="") or "").strip()
            ]
            if na_fields and missing:
                na_valid_flags[bug_id] = False
                problems.append(
                    f"缺陷/{bug_id}(测试状态=na，缺少当轮有效不适用裁决字段：{'、'.join(missing)})"
                )
            else:
                na_valid_flags[bug_id] = True
            continue
        na_valid_flags[bug_id] = False
        problems.append(f"缺陷/{bug_id}(测试状态={test or '空'}，未闭环)")
    return problems, {
        "mode": "legacy",
        "skipped": False,
        "legacy_checked": True,
        "mounted_bugs": mounted,
        "effective_bug_ids": list(mounted),
        "effective_bug_test_status": statuses,
        "effective_bug_na_valid": na_valid_flags,
    }


def _evaluate_object_closure(
    data: dict | None, mode: str, version: str = "", *,
    bug_status_overrides: dict[str, str] | None = None,
    ver=None, bug_table=None,
) -> tuple[list[str], dict]:
    """按已读取进度/旧契约挂载缺陷核对对象测试状态闭环（纯判定，不写入）。"""
    if mode == "legacy":
        return _legacy_closure_check(ver, bug_table, version, bug_status_overrides)
    assert data is not None
    bugs = data.get("bugs") or {}
    raw_objects = list(bugs.get("objects") or []) if isinstance(bugs, dict) else []
    overrides = bug_status_overrides or {}
    problems: list[str] = []
    checked = 0
    effective_bug_ids: list[str] = []
    effective_bug_test_status: dict[str, str] = {}
    effective_bug_na_valid: dict[str, bool] = {}
    for item in raw_objects:
        if not isinstance(item, dict):
            continue
        if item.get("effective_scope") is False:
            continue
        checked += 1
        row_id = item.get("row_id") or item.get("id") or "?"
        kind = item.get("kind") or "object"
        dev = item.get("dev_status")
        test = overrides.get(str(row_id), item.get("test_status"))
        predicted = str(row_id) in overrides
        if kind == "bug":
            effective_bug_ids.append(str(row_id))
            effective_bug_test_status[str(row_id)] = "" if test is None else str(test)
        if dev != "done":
            if kind == "bug":
                effective_bug_na_valid[str(row_id)] = False
            problems.append(f"{kind}/{row_id}(开发状态={dev or '空'}，未完成)")
            continue
        if test == "na":
            na_ok = predicted or not (
                item.get("na_kind") not in ("valid", "historical")
                or item.get("na_missing")
                or item.get("na_round_valid") is not True
            )
            if kind == "bug":
                effective_bug_na_valid[str(row_id)] = bool(na_ok)
            if not na_ok:
                problems.append(
                    f"{kind}/{row_id}(测试状态=na，缺少当轮有效不适用裁决三字段或裁决已失效)"
                )
        elif test != "passed":
            if kind == "bug":
                effective_bug_na_valid[str(row_id)] = False
            problems.append(f"{kind}/{row_id}(测试状态={test or '空'}，未闭环)")
        elif kind == "bug":
            effective_bug_na_valid[str(row_id)] = False
    return problems, {
        "mode": "board8",
        "effective_objects_checked": checked,
        "effective_scope_total": data.get("effective_scope_total"),
        "excluded_members": data.get("effective_scope_excluded_members") or [],
        "effective_bug_ids": effective_bug_ids,
        "effective_bug_test_status": effective_bug_test_status,
        "effective_bug_na_valid": effective_bug_na_valid,
    }


def _object_closure_check(
    client, version, *, bug_status_overrides: dict[str, str] | None = None,
    ver=None, bug_table=None,
):
    """R-ACCEPT-007：只读检查有效范围缺陷测试状态闭环。

    读取失败/响应畸形抛 ProgressReadError（环境/接口错误，不归类为对象未闭环）；
    正常 board@8 返回未闭环缺陷列表；旧契约有缺陷测试状态字段时按挂载缺陷现有
    状态核对（不再把未校验显示为闭环），无字段时明确 skipped。
    BUG-v1.23.39-01：需求对象（独立需求/依赖需求）不再设测试状态，不参与⑥对象测试
    闭环门禁；只校验缺陷对象。``bug_status_overrides`` 用于按本次失败/通过结果
    预判缺陷测试状态（dry-run 只读、apply 写入前同一判据）。
    """
    data, mode = _load_progress(client, version)
    return _evaluate_object_closure(
        data, mode, version, bug_status_overrides=bug_status_overrides,
        ver=ver, bug_table=bug_table,
    )


def main(args, report) -> None:  # P25：只验收测试；失败先failed，bug经确认后由tf-register登记
    report.note("role", "软件测试")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)

    failure_mode = _failure_mode_requested(args)
    failure_reason = failure_evidence = ""
    defect_results: dict[str, str] = {}
    caller: dict | None = None
    if failure_mode:
        failure_reason, failure_evidence, defect_results = _validate_failure_inputs(args)
        caller = _caller_info(client)
        report.note("caller", {
            "agent": caller.get("agent"),
            "role": caller.get("role"),
            "role_verified": caller.get("role_verified"),
        })
        if caller.get("role_verified") and caller.get("role") != "test":
            raise SkillFailure(
                "拒绝：仅测试主体（test）可执行测试验收受管失败结论入口；"
                f"当前角色 {caller.get('role')}（403），未写入任何字段",
                state="failed",
            )

    ver = client.table("ver")
    ver.require(["版本号", "发布状态", NODE, "测试用例"])
    require_version(ver, args.version, report)
    ensure_prior_nodes(ver, args.version, NODE, report)

    run_table = client.table("run")
    run_table.require(["执行编号", "执行状态", "执行结果"])
    case_table = client.table("case")

    all_run_ids = ver.relation(args.version, "测试用例")
    manifest = ver.relation(args.version, "用例清单") if ver.fid("用例清单", required=False) else []
    missing_manifest_runs: list[str] = []
    if manifest:
        expected_runs = [f"{args.version}--{case_id}" for case_id in manifest]
        linked = set(all_run_ids)
        run_ids = [
            run_id for run_id in expected_runs
            if run_id in linked or run_table.row_exists(run_id)
        ]
        missing_manifest_runs = [
            run_id for run_id in expected_runs if run_id not in run_ids
        ]
    else:
        run_ids = all_run_ids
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
    if missing_manifest_runs:
        pending_runs.extend(missing_manifest_runs)
        run_states.update({run_id: "missing" for run_id in missing_manifest_runs})
    kinds = {
        run_id: classify_run(
            run_states[run_id], run_results.get(run_id),
            waiver_flag.get(run_id), waiver_by.get(run_id), waiver_reason.get(run_id),
        )
        for run_id in run_ids
    }
    waived_runs = [run_id for run_id, kind in kinds.items() if kind == "waived"]
    not_passed_runs = [run_id for run_id, kind in kinds.items() if kind == "failed"]

    # BUG-v1.23.39-02：先按失败/通过用例来源分流并做数据完整性预检（异常零写入）。
    bug_table = client.table("bug")
    run_case = {run_id: _run_case_id(run_table, run_id) for run_id in run_ids}
    source_bugs = {
        run_id: _case_source_bugs(case_table, run_case.get(run_id, ""))
        for run_id in run_ids
    }
    missing_sources: list[tuple[str, str, str]] = []
    for run_id in run_ids:
        for bug_id in source_bugs.get(run_id, []):
            if not bug_table.row_exists(bug_id):
                missing_sources.append((run_id, run_case.get(run_id) or "?", bug_id))
    if missing_sources:
        missing_ids = sorted({bug_id for _, _, bug_id in missing_sources})
        detail = "、".join(
            f"用例 {case_id}（run {run_id}）来源bug {bug_id}"
            for run_id, case_id, bug_id in missing_sources
        )
        raise SkillFailure(
            "来源缺陷数据异常/悬空：" + detail
            + "；缺失缺陷编号 " + "、".join(missing_ids)
            + "；拒绝按无来源新失败生成缺陷候选，不篡改用例来源字段，不写半成品",
            state="failed",
        )
    if getattr(args, "operation_id", None):
        report.note("operation_id", str(args.operation_id))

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

    base_blockers: list[str] = []
    if not_passed_runs:
        base_blockers.append(f"执行结果未通过且未放行：{not_passed_runs}")
    if pending_runs:
        base_blockers.append(f"用例未全部执行：{pending_runs}")

    # progress 只读视图是对象闭环/有效范围判定的唯一真源；读取失败按环境错误零写入。
    try:
        progress_data, progress_mode = _load_progress(client, args.version)
    except ProgressReadError as exc:
        report.note("progress_read_error", exc.diagnostic)
        report.check("版本进度只读接口可用", False, str(exc))
        raise SkillFailure(str(exc), state=exc.state) from exc

    if failure_mode:
        # 受管失败结论入口：只用于闭合清单 run 全 pass 且其余既有⑥门禁满足、
        # 但清单外独立探索/复测发现缺陷未修复的场景；不放宽既有门禁。
        if base_blockers:
            raise SkillFailure(
                "测试验收未满足（受管失败结论入口不放宽既有 run/放行门禁）："
                + "；".join(base_blockers),
                state="failed",
            )
        journey_problems = _sealed_journey_problems(client, args.version)
        if journey_problems:
            raise SkillFailure(
                "测试验收未满足（受管失败结论入口不放宽封版必测旅程门禁）："
                + "；".join(journey_problems),
                state="failed",
            )
        _validate_found_empty(ver, args.version)
        current_problems, current_info = _evaluate_object_closure(
            progress_data, progress_mode, args.version,
            bug_status_overrides=None, ver=ver, bug_table=bug_table,
        )
        if current_info.get("mode") == "legacy" and not current_info.get("legacy_checked"):
            raise SkillFailure(
                "受管失败结论入口需要本版可写缺陷测试状态；"
                + str(current_info.get("reason") or "旧契约缺少测试状态字段"),
                state="failed",
            )
        effective_ids = list(current_info.get("effective_bug_ids") or [])
        current_status = dict(current_info.get("effective_bug_test_status") or {})
        if not effective_ids:
            raise SkillFailure(
                "受管失败结论入口需要逐缺陷结论，但本版有效范围/挂载缺陷为空",
                state="failed",
            )
        for bug_id in defect_results:
            if not bug_table.row_exists(bug_id):
                raise SkillFailure(
                    f"受管失败结论引用不存在的缺陷编号：{bug_id}；整批零写入",
                    state="failed",
                )
            if bug_id not in effective_ids:
                raise SkillFailure(
                    f"受管失败结论引用不在本版有效范围/挂载范围的缺陷：{bug_id}；整批零写入",
                    state="failed",
                )
        uncovered: list[str] = []
        for bug_id in effective_ids:
            final = defect_results.get(bug_id, current_status.get(bug_id, ""))
            if final in ("passed", "failed"):
                continue
            if final == "na" and (current_info.get("effective_bug_na_valid") or {}).get(bug_id):
                continue
            uncovered.append(f"{bug_id}（当前={final or '空'}）")
        if uncovered:
            raise SkillFailure(
                "受管失败结论缺少逐缺陷结论（有效范围内仍未给出 passed/failed）："
                + "、".join(uncovered) + "；整批零写入",
                state="failed",
            )
        version_baseline: dict[str, object] = {}
        for name in ("测试验收", "发布状态", "本版发现", "本版发现数", "测试", "开发",
                     "开发验收", "测试设计"):
            if ver.fid(name, required=False) is not None:
                version_baseline[name] = ver.value(args.version, name, default=None)
        failure_baseline = {
            "version": version_baseline,
            "bugs": {bid: current_status.get(bid, "") for bid in sorted(effective_ids)},
            "runs": {
                rid: {
                    "执行状态": run_states.get(rid),
                    "执行结果": run_results.get(rid),
                    "放行": waiver_flag.get(rid) if has_waiver else None,
                    "批准人": waiver_by.get(rid) if has_waiver_by else None,
                    "理由": waiver_reason.get(rid) if has_waiver_reason else None,
                }
                for rid in sorted(run_ids)
            },
        }
        failure_confirmation = _failure_confirmation_id(
            client.project, args.version, getattr(args, "operation_id", None),
            failure_reason, failure_evidence, defect_results, failure_baseline,
        )
        already_applied = (
            str(ver.value(args.version, NODE, default="")) == "failed"
            and all(
                str(bug_table.value(bid, "测试状态", default="") or "") == verdict
                for bid, verdict in defect_results.items()
            )
        )
        replay = False
        if args.confirm and str(args.confirm) != failure_confirmation:
            if not already_applied:
                raise SkillFailure(
                    "失败结论确认号已失效或不一致：当前基线确认号为 "
                    f"{failure_confirmation}，传入 {args.confirm}；版本/缺陷/run 状态已变化，"
                    "请重新 --dry-run 预览确认；整批零写入",
                    state="failed",
                )
            replay = True
            report.check("失败结论重放", True, "已是目标状态，幂等跳过写入/审计")
        else:
            report.check(
                "受管失败结论校验", True,
                f"失败原因/证据齐备；逐缺陷结论 {len(defect_results)} 条；确认号 {failure_confirmation}",
            )
        report.note("failure_confirmation_id", failure_confirmation)
        report.note("confirmation_id", failure_confirmation)
        report.note("failure_conclusion", {
            "confirmation_id": failure_confirmation,
            "operation_id": getattr(args, "operation_id", None),
            "failure_reason": failure_reason,
            "failure_evidence": failure_evidence,
            "defect_results": defect_results,
            "effective_bugs": effective_ids,
            "operator": {
                "agent": getattr(client, "agent", None),
                "role": (caller or {}).get("role"),
            },
            "replay": replay,
        })
        _write_bug_status_targets(
            client, bug_table, defect_results, report,
            dry_run=args.dry_run, no_stage=args.no_stage,
        )
        if args.dry_run or args.no_stage:
            reason = "dry-run" if args.dry_run else "no-stage"
            report.write(f"ver/{args.version}", NODE, "failed", "skipped", error=f"{reason}：未写")
        else:
            _write_failed(client, ver, args.version, report, dry_run=False, no_stage=False)
            fresh_ver = client.table("ver", refresh=True)
            actual = fresh_ver.value(args.version, NODE, default="")
            report.readback(f"ver/{args.version}", {"测试验收": actual, "expected": "failed"})
            report.check("失败结论回读", actual == "failed", f"测试验收={actual}")
            if actual != "failed":
                raise SkillFailure(
                    f"受管失败结论写入后回读不一致：测试验收={actual}", state="unknown"
                )
        targeted = "、".join(f"{bid}={verdict}" for bid, verdict in sorted(defect_results.items()))
        mode_text = "，dry-run 预演" if args.dry_run else ""
        report.finish(
            "failed",
            f"测试验收结论=failed（受管失败结论入口{mode_text}）：{failure_reason[:160]}；"
            f"逐缺陷结论={targeted}",
        )
        return

    # BUG-v1.23.42-04：board@8 按 来源bug ∪ bug.关联用例（有效范围）映射；
    # 旧契约不套用 bug.关联用例 新映射，也不按定向全 pass 乐观写 bug passed。
    bug_by_case: dict[str, set[str]] = {}
    effective_bug_ids: list[str] = []
    if progress_mode == "board8":
        raw_bugs = ((progress_data or {}).get("bugs") or {}).get("objects") or []
        dangling_links: list[tuple[str, str]] = []
        for item in raw_bugs:
            if not isinstance(item, dict) or item.get("effective_scope") is False:
                continue
            if (item.get("kind") or "bug") != "bug":
                continue
            bug_id = str(item.get("row_id") or item.get("id") or "")
            if not bug_id:
                continue
            effective_bug_ids.append(bug_id)
            if bug_table.fid("关联用例", required=False) is None:
                continue
            if not bug_table.row_exists(bug_id):
                continue
            for case_id in bug_table.relation(bug_id, "关联用例"):
                if not case_table.row_exists(case_id):
                    dangling_links.append((bug_id, case_id))
                else:
                    bug_by_case.setdefault(case_id, set()).add(bug_id)
        if dangling_links:
            detail = "；".join(
                f"缺陷 {bug_id} 关联用例 {case_id} 不存在" for bug_id, case_id in dangling_links
            )
            raise SkillFailure(
                "关联用例数据异常/悬空：" + detail
                + "；拒绝写入，不把悬空关联当作无关联，不据此生成新缺陷候选",
                state="failed",
            )
    effective_bug_set = set(effective_bug_ids)
    union_bugs_by_run: dict[str, set[str]] = {}
    for run_id in run_ids:
        linked_bugs = set(source_bugs.get(run_id, []))
        if progress_mode == "board8":
            linked_bugs |= set(bug_by_case.get(run_case.get(run_id, ""), set()))
            linked_bugs &= effective_bug_set
        union_bugs_by_run[run_id] = linked_bugs
    source_failed_runs = [run_id for run_id in not_passed_runs if source_bugs.get(run_id)]
    non_source_failed_runs = [
        run_id for run_id in not_passed_runs if not union_bugs_by_run.get(run_id)
    ]
    bug_status_targets: dict[str, str] = {}
    for run_id in not_passed_runs:
        for bug_id in union_bugs_by_run.get(run_id, set()):
            bug_status_targets[bug_id] = "failed"
    pass_source_bugs: list[str] = []
    for run_id in run_ids:
        if kinds.get(run_id) == "pass":
            pass_source_bugs.extend(source_bugs.get(run_id, []))
            if progress_mode == "board8":
                for bug_id in union_bugs_by_run.get(run_id, set()):
                    bug_status_targets.setdefault(bug_id, "passed")
    report.note("source_bug_failures", sorted({
        bug_id for run_id in source_failed_runs for bug_id in source_bugs.get(run_id, [])
    }))
    report.note("source_bug_passes", sorted(set(pass_source_bugs)))
    report.note("source_bug_vs_new_failure", {
        "source_bug_failed_runs": source_failed_runs,
        "new_bug_candidate_runs": non_source_failed_runs,
        "bug_status_targets": bug_status_targets,
    })
    report.note("bug_status_targets", bug_status_targets)
    if progress_mode == "board8":
        report.note("linked_case_bug_map", {
            case_id: sorted(bugs) for case_id, bugs in sorted(bug_by_case.items())
        })
    object_problems, object_info = _evaluate_object_closure(
        progress_data, progress_mode, args.version,
        bug_status_overrides=bug_status_targets, ver=ver, bug_table=bug_table,
    )
    if object_info:
        report.note("object_test_status_check", object_info)
    if object_info.get("mode") == "legacy":
        if object_info.get("legacy_checked"):
            object_detail = (
                "旧契约 mode=legacy：挂载缺陷测试状态全部 passed 或有效 na"
                if not object_problems
                else "旧契约 mode=legacy 未闭环：" + "、".join(object_problems)
            )
        else:
            object_detail = (
                "旧契约 mode=legacy：未执行对象闭环校验（"
                + str(object_info.get("reason") or "缺少测试状态字段")
                + "）；不得视为 board@8 对象闭环通过"
            )
    else:
        object_detail = (
            "全部 passed 或有效 na（范围外/有效顺延豁免不误报）"
            if not object_problems
            else "未闭环：" + "、".join(object_problems)
        )
    report.check(
        "有效范围缺陷测试状态闭环",
        not object_problems,
        object_detail,
    )
    blockers = list(base_blockers)
    if object_problems:
        if object_info.get("mode") == "legacy":
            blockers.append("旧契约挂载缺陷测试状态未闭环：" + "、".join(object_problems))
        else:
            blockers.append("有效范围内对象测试状态未闭环：" + "、".join(object_problems))
    # 按失败/通过结果登记缺陷测试状态（dry-run 只读；重放幂等跳过已一致状态）。
    if bug_status_targets:
        _write_bug_status_targets(
            client, bug_table, bug_status_targets, report,
            dry_run=args.dry_run, no_stage=args.no_stage,
        )
    if blockers:
        # 先写 failed：todo 表示「还没验收」，failed 才是「验收没过」。
        _write_failed(client, ver, args.version, report, dry_run=args.dry_run, no_stage=args.no_stage)
        if non_source_failed_runs:
            raw_items = _failed_run_bug_items(
                run_table, case_table, args.version, non_source_failed_runs,
                run_results, getattr(args, "severity", None),
            )
            if raw_items:
                preview = _invoke_register(client, args, raw_items, apply=False, confirm=None)
                confirmation_id = preview.get("confirmation_id")
                report.note("bug_confirmation_id", confirmation_id)
                report.note("bug_confirmation", preview.get("confirmation") or [])
                report.note("bug_candidates", [
                    {
                        "run": non_source_failed_runs[index]
                        if index < len(non_source_failed_runs) else None,
                        "case": (item.get("cases") or [None])[0],
                        "title": item.get("title"),
                    }
                    for index, item in enumerate(raw_items)
                ])
                report.check(
                    "失败用例bug确认单",
                    True,
                    f"{len(raw_items)} 项（仅无来源缺陷的新失败）；确认号 {confirmation_id}；未确认前不写bug",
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
                raise SkillFailure("失败用例均来源于既有缺陷，已登记原缺陷测试状态，无需确认登记新缺陷")
        elif args.confirm:
            raise SkillFailure("没有无来源缺陷的失败用例需要确认登记新缺陷（来源缺陷已复用并登记测试状态）")
        raise SkillFailure("测试验收未满足：" + "；".join(blockers))

    if args.confirm:
        raise SkillFailure("测试验收已满足，没有待确认登记的失败用例bug")

    # 155：区分旧契约缺字段、新契约无发现、有效发现与关系/计数数据异常。
    _validate_found_empty(ver, args.version)

    # 对照看板计算字段（存在才比，不依赖）。
    board_case_done = ver.value(args.version, "用例是否完成", default=None)
    if board_case_done is not None:
        report.check(
            "看板「用例是否完成」与复算一致",
            bool(board_case_done) == case_done,
            f"看板={board_case_done}，复算={case_done}",
        )

    if (
        not args.dry_run
        and not args.no_stage
        and str(ver.value(args.version, NODE, default="")) == "done"
    ):
        report.write(
            f"ver/{args.version}", NODE, "done", "skipped",
            error="已是 done（重放幂等，不重复写/审计）",
        )
        report.check(f"节点「{NODE}」", True, "已是 done，跳过重复写入")
        fresh_ver = ver.refresh()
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
