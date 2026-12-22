#!/usr/bin/env python3
"""tf-work：工作收件与双向接续（071-AR / DEP-13-BR）。

只读发现：next / show / receipt（不需要先知道任务号，不占用任务）
写动作：create / claim / renew / unclaim / checkpoint / ask / reply / complete / late-evidence
- 写动作默认只预览，必须显式 --apply 才发写请求；
- 所有写动作带稳定 operation_id 与 expected_revision；同键重试先对账，不重做；
- 领取后用 claim_id 绑定代次；超时、改派或撤权后旧领取不能提交结论；
- 不在输出里打印任何凭据；结果三态 success / failed / unknown。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from typing import Any

READ_ACTIONS = ("next", "show", "receipt")
WRITE_ACTIONS = (
    "create", "claim", "renew", "unclaim", "checkpoint", "ask", "reply",
    "complete", "late-evidence",
)
EXIT = {"success": 0, "failed": 1, "unknown": 2}
_BASE = ""


class WorkFailure(Exception):
    def __init__(self, message: str, *, state: str = "failed"):
        super().__init__(message)
        self.state = state


def _base(args) -> str:
    base = (getattr(args, "base", None) or os.environ.get("TF_BASE") or "").strip()
    if not base:
        raise WorkFailure("未设置 TF_BASE（协调端地址），拒绝运行")
    return base.rstrip("/")


def _project(args) -> str:
    return getattr(args, "project", None) or os.environ.get("TF_PROJECT", "tableflow")


def _request(method: str, path: str, body: dict | None = None) -> dict[str, Any]:
    headers = {
        "Accept": "application/json",
        "X-Agent-Id": os.environ.get("TF_AGENT", "agent-tf-role"),
        "X-Origin": os.environ.get("TF_ORIGIN", "agent"),
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    api_key = os.environ.get("TF_API_KEY") or ""
    if api_key:
        headers["X-API-Key"] = api_key
    req = urllib.request.Request(_BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", "replace")
            payload = json.loads(raw) if raw else {}
            return {"http": resp.status, "state": "success", "payload": payload}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        if exc.code in (400, 401, 403, 404, 405, 409, 422):
            state = "failed"
        else:
            state = "unknown"
        error = None
        if isinstance(payload, dict):
            error = payload.get("error") or payload.get("detail")
        return {
            "http": exc.code, "state": state, "payload": payload,
            "error": error or f"HTTP {exc.code}",
        }
    except Exception as exc:  # 连接中断、超时或非 JSON：结果未知，先按操作号回读
        return {"http": 0, "state": "unknown", "payload": None,
                "error": f"{type(exc).__name__}: {exc}"}


def _parse_json(value: str | None, label: str, default: Any = None) -> Any:
    if value is None:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise WorkFailure(f"{label} 不是合法 JSON：{exc}") from exc


def _report(action: str, project: str, mode: str) -> dict[str, Any]:
    return {
        "skill": "tf-work",
        "action": action,
        "project": project,
        "mode": mode,
        "result": "failed",
        "checks": [],
        "writes": [],
        "readback": {},
    }


def _finish(report: dict, state: str, error: str | None = None) -> int:
    report["result"] = state
    if error:
        report["error"] = error
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return EXIT.get(state, 1)


def _path(project: str, suffix: str) -> str:
    return f"/api/agent/v3/projects/{project}/work{suffix}"


def _auto_expected_revision(project: str, work_id: str) -> int:
    resp = _request("GET", _path(project, f"/{work_id}"))
    if resp["state"] != "success":
        raise WorkFailure(
            f"读取当前工作失败（无法自动取得 expected_revision）：{resp.get('error')}",
            state=resp["state"],
        )
    payload = resp.get("payload") or {}
    revision = payload.get("revision")
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise WorkFailure("工作响应缺少 revision，请显式传 --expected-revision")
    return revision


def _auto_create_revision(project: str, version_id: str) -> int:
    """create 的 expected_revision 是版本委派修订；从只读项目初始化视图读取。"""
    resp = _request("GET", f"/api/projects/{project}/init")
    if resp["state"] != "success":
        raise WorkFailure(
            f"读取项目初始化失败，无法取得版本委派修订：{resp.get('error')}",
            state=resp["state"],
        )
    payload = resp.get("payload") or {}
    version = (payload.get("versions") or {}).get(version_id)
    if not isinstance(version, dict):
        raise WorkFailure(
            f"版本 {version_id} 尚未初始化/无有效委派；请先由 tf-dev-plan 创建版本并建立有效委派"
        )
    revision = version.get("revision")
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise WorkFailure("版本委派修订不可读，请显式传 --expected-revision")
    return revision


def _build_body(args, project: str) -> tuple[dict[str, Any], str | None]:
    action = args.action
    body: dict[str, Any] = {}
    body["operation_id"] = getattr(args, "operation_id", None) or ("op-" + uuid.uuid4().hex)
    expected = getattr(args, "expected_revision", None)
    if action == "create":
        if expected is None:
            expected = _auto_create_revision(project, args.version_id)
            args.expected_revision_source = "readback"
        body.update({
            "version_id": args.version_id,
            "required_role": args.role,
            "title": args.title,
            "summary": getattr(args, "summary", "") or "",
            "priority": args.priority,
            "expected_revision": expected,
        })
        materials = _parse_json(getattr(args, "materials_json", None), "--materials-json", [])
        if materials:
            body["materials"] = materials
        checkpoint = _parse_json(getattr(args, "checkpoint_json", None), "--checkpoint-json", {})
        if checkpoint:
            body["checkpoint"] = checkpoint
        allowed = _parse_json(getattr(args, "allowed_actions_json", None), "--allowed-actions-json", None)
        if allowed is not None:
            body["allowed_actions"] = allowed
        return body, "readback" if getattr(args, "expected_revision_source", None) else None
    if expected is None and action in WRITE_ACTIONS:
        expected = _auto_expected_revision(project, args.work)
        args.expected_revision_source = "readback"
    if expected is not None:
        body["expected_revision"] = expected
    if action == "claim":
        if args.ttl_seconds is not None:
            body["ttl_seconds"] = args.ttl_seconds
    elif action in ("renew", "unclaim", "checkpoint", "ask", "reply", "complete"):
        body["claim_id"] = args.claim_id
        if action == "renew":
            if args.ttl_seconds is not None:
                body["ttl_seconds"] = args.ttl_seconds
        elif action == "unclaim":
            checkpoint = _parse_json(args.checkpoint_json, "--checkpoint-json", {})
            if checkpoint:
                body["checkpoint"] = checkpoint
            if args.note is not None:
                body["note"] = args.note
        elif action == "checkpoint":
            body["checkpoint"] = _parse_json(args.checkpoint_json, "--checkpoint-json", {})
            if args.note is not None:
                body["note"] = args.note
        elif action == "ask":
            body["question"] = args.question
            materials = _parse_json(args.materials_json, "--materials-json", [])
            if materials:
                body["materials"] = materials
            checkpoint = _parse_json(args.checkpoint_json, "--checkpoint-json", {})
            if checkpoint:
                body["checkpoint"] = checkpoint
        elif action == "reply":
            body["answer"] = args.answer
            materials = _parse_json(args.materials_json, "--materials-json", [])
            if materials:
                body["materials"] = materials
        elif action == "complete":
            if args.result_json is not None:
                body["result"] = _parse_json(args.result_json, "--result-json")
            if args.note is not None:
                body["note"] = args.note
    elif action == "late-evidence":
        if getattr(args, "claim_id", None) is not None:
            body["claim_id"] = args.claim_id
        evidence = _parse_json(args.evidence_json, "--evidence-json")
        if evidence is not None:
            body["evidence"] = evidence
    return body, "readback" if getattr(args, "expected_revision_source", None) else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tf-work", description="工作收件与双向接续", epilog="身份模型新契约 board@8/protocol@5：开发/测试双状态（开发状态/测试状态）、显式顺延跨版本对象；旧契约 board@5/6/7 只读兼容。")
    parser.add_argument("--base", default=None, help="协调端地址，默认 TF_BASE")
    parser.add_argument("--project", default=None, help="项目 id，默认 TF_PROJECT/tableflow")
    sub = parser.add_subparsers(dest="action", required=True)

    p_next = sub.add_parser("next", help="按认证身份查询可办工作（零副作用）")
    p_next.add_argument("--limit", type=int, default=20)

    p_show = sub.add_parser("show", help="查看某工作的材料、检查点、事件与回执")
    p_show.add_argument("--work", required=True)

    p_receipt = sub.add_parser("receipt", help="按操作号查询回执")
    p_receipt.add_argument("--operation-id", required=True)

    p_create = sub.add_parser("create", help="向对侧责任主体提交一份待办（handoff）")
    p_create.add_argument("--version", dest="version_id", required=True, help="版本号")
    p_create.add_argument("--role", required=True, choices=["dev", "test"], help="责任角色")
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--summary", default="")
    p_create.add_argument("--materials-json", default=None)
    p_create.add_argument("--checkpoint-json", default=None)
    p_create.add_argument("--priority", type=int, default=100)
    p_create.add_argument("--allowed-actions-json", default=None)
    p_create.add_argument("--operation-id", default=None)
    p_create.add_argument("--expected-revision", type=int, default=None)
    p_create.add_argument("--apply", action="store_true", help="确认写入；缺省只预览")
    p_create.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")

    def write_parser(name: str, help_text: str):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--work", required=True)
        p.add_argument("--operation-id", default=None)
        p.add_argument("--expected-revision", type=int, default=None)
        p.add_argument("--apply", action="store_true", help="确认写入；缺省只预览")
        p.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
        return p

    p = write_parser("claim", "领取工作并取得有效代次与时限")
    p.add_argument("--ttl-seconds", type=int, default=None)

    p = write_parser("renew", "续期当前领取")
    p.add_argument("--claim-id", type=int, required=True)
    p.add_argument("--ttl-seconds", type=int, default=None)

    p = write_parser("unclaim", "保存进度并归还执行权")
    p.add_argument("--claim-id", type=int, required=True)
    p.add_argument("--checkpoint-json", default=None)
    p.add_argument("--note", default=None)

    p = write_parser("checkpoint", "在当前领取下保存检查点")
    p.add_argument("--claim-id", type=int, required=True)
    p.add_argument("--checkpoint-json", required=True)
    p.add_argument("--note", default=None)

    p = write_parser("ask", "向对侧责任主体提问并释放原领取（等待答复）")
    p.add_argument("--claim-id", type=int, required=True)
    p.add_argument("--question", required=True)
    p.add_argument("--materials-json", default=None)
    p.add_argument("--checkpoint-json", default=None)

    p = write_parser("reply", "答复对侧问题（对问题事项操作）")
    p.add_argument("--claim-id", type=int, required=True)
    p.add_argument("--answer", required=True)
    p.add_argument("--materials-json", default=None)

    p = write_parser("complete", "按工作允许的动作提交业务结果")
    p.add_argument("--claim-id", type=int, required=True)
    p.add_argument("--result-json", required=True)
    p.add_argument("--note", default=None)

    p = write_parser("late-evidence", "独立迟到补证（只追加事件，不改状态）")
    p.add_argument("--claim-id", type=int, default=None)
    p.add_argument("--evidence-json", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    global _BASE
    try:
        _BASE = _base(args)
    except WorkFailure as exc:
        print(json.dumps({
            "skill": "tf-work", "action": args.action, "result": "failed",
            "error": str(exc),
        }, ensure_ascii=False, indent=1))
        return 1
    project = _project(args)
    action = args.action
    if action in READ_ACTIONS:
        report = _report(action, project, "read")
    else:
        preview = (not args.apply) or args.dry_run
        report = _report(action, project, "preview" if preview else "apply")
        if args.apply and args.dry_run:
            report["apply_ignored_by"] = "dry-run"
    try:
        if action == "next":
            resp = _request("GET", _path(project, f"/next?limit={int(args.limit)}"))
            if resp["state"] != "success":
                return _finish(report, resp["state"], resp.get("error"))
            report["readback"] = resp["payload"]
            report["hint"] = (resp["payload"] or {}).get("hint")
            return _finish(report, "success")
        if action == "show":
            resp = _request("GET", _path(project, f"/{args.work}"))
            if resp["state"] != "success":
                return _finish(report, resp["state"], resp.get("error"))
            report["readback"] = resp["payload"]
            return _finish(report, "success")
        if action == "receipt":
            resp = _request("GET", _path(project, f"/operations/{args.operation_id}"))
            if resp["state"] != "success":
                return _finish(report, resp["state"], resp.get("error"))
            report["readback"] = resp["payload"]
            return _finish(report, "success")

        body, expected_source = _build_body(args, project)
        if expected_source:
            report["expected_revision_source"] = expected_source
        report["operation_id"] = body["operation_id"]
        target = "work/create" if action == "create" else f"work/{args.work}/{action}"
        if report["mode"] == "preview":
            report["planned_body"] = body
            report["writes"] = [{
                "target": target, "state": "skipped",
                "error": "预览模式：加 --apply 才写入",
            }]
            return _finish(report, "success")

        endpoint = _path(project, "") if action == "create" else _path(project, f"/{args.work}/{action}")
        resp = _request("POST", endpoint, body)
        if resp["state"] == "success":
            payload = resp["payload"] or {}
            report["http"] = resp["http"]
            report["writes"] = [{
                "target": target, "state": "success",
                "http": resp["http"], "value": payload,
            }]
            report["readback"] = payload
            if action == "create" and payload.get("work_id"):
                show = _request("GET", _path(project, f"/{payload['work_id']}"))
                if show["state"] == "success":
                    report["readback"] = show["payload"]
            return _finish(report, "success")
        if resp["state"] == "failed":
            report["http"] = resp["http"]
            report["writes"] = [{
                "target": target, "state": "failed",
                "http": resp["http"], "error": resp.get("error"),
            }]
            return _finish(report, "failed", resp.get("error"))
        # unknown：先按操作号回读对账，不重试写入。
        readback = _request("GET", _path(project, f"/operations/{body['operation_id']}"))
        report["http"] = resp["http"]
        report["unknown_error"] = resp.get("error")
        if readback["state"] == "success":
            receipt = readback["payload"] or {}
            if receipt.get("action") == f"work.{action}" and (
                action == "create" or receipt.get("work_id") == getattr(args, "work", None)
            ):
                report["reconciled"] = True
                report["readback"] = receipt
                report["writes"] = [{
                    "target": target, "state": "success",
                    "value": {"reconciled": True, "operation_id": body["operation_id"]},
                }]
                return _finish(report, "success")
        report["readback"] = readback.get("payload") if readback.get("state") == "success" else {}
        return _finish(report, "unknown", resp.get("error"))
    except WorkFailure as exc:
        return _finish(report, exc.state, str(exc))
    except Exception as exc:  # 兜底：不打印任何请求头或凭据
        return _finish(report, "failed", f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.exit(main())
