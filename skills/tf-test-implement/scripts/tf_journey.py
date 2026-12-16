#!/usr/bin/env python3
"""tf_journey：记录 075 用户旅程实测尝试、环境阻塞与解除（经认证 HTTP）。

只发送认证请求并输出 JSON 结果，不打印凭据。版本与交付由封版凭证确定；
首次调用前从 tf-work next 的 materials 取得 delivery_id 与当前 revision。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from _tf_common import Client, SkillFailure


def _value(raw: str | None, *, require_object: bool = False):
    if raw is None:
        return None
    path = Path(raw)
    text = path.read_text(encoding="utf-8") if path.is_file() else raw
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        value = text
    if require_object and not isinstance(value, dict):
        raise SkillFailure("环境/证据 JSON 必须是对象")
    return value


def _client() -> Client:
    return Client(
        base=os.environ.get("TF_BASE"),
        project=os.environ.get("TF_PROJECT", "tableflow"),
        agent=os.environ.get("TF_AGENT", "agent-tf-role"),
        allowed=set(),
    )


def _send(client: Client, action: str, delivery_id: str, payload: dict) -> dict:
    path = f"/api/agent/v3/projects/{client.project}/deliveries/{delivery_id}/{action}"
    return client._request("POST", path, payload)


def _read(client: Client, path: str) -> dict:
    """读取工作入口的裸载荷（HTTP 200 即成功，不要求协议信封）。

    target/checklist/journey/successors/inheritance/deployments 这六个只读
    接口直接返回数据对象；_tf_common.classify 只认 ``result=success`` 信封，
    会把成功读取误判为 failed。这里仅对 show 的 GET 放宽，写入口仍走原三态。
    """
    resp = client._request("GET", path)
    if resp.get("http") == 200 and isinstance(resp.get("payload"), dict):
        if resp["payload"].get("result") not in ("failed", "unknown"):
            resp = {**resp, "state": "success"}
            resp.pop("error", None)
    return resp


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    attempted = sub.add_parser("attempt", help="追加一次用户旅程实测尝试")
    attempted.add_argument("--delivery-id", required=True)
    attempted.add_argument("--expected-revision", type=int, required=True)
    attempted.add_argument("--operation-id", default=None,
                           help="缺省为 journey-attempt-<交付号>-<用例号或 independent>")
    attempted.add_argument("--kind", choices=["mandatory", "independent"], default="mandatory")
    attempted.add_argument("--case-id", default=None)
    attempted.add_argument("--entry", required=True, help="用户真实入口：界面/CLI/API/已安装 Skill")
    attempted.add_argument("--steps", required=True, help="JSON 数组或文本")
    attempted.add_argument("--expected", required=True)
    attempted.add_argument("--actual", required=True)
    attempted.add_argument("--outcome", choices=["pass", "fail"], required=True)
    attempted.add_argument("--evidence", required=True, help="证据 JSON/路径/文本")
    attempted.add_argument("--environment", required=True, help="环境 JSON：site/deployment_generation/launch_state/artifact_digest/reset_before/cleaned_after")
    attempted.add_argument("--internal", action="store_true", help="标记内部检查（受管用户实测会被拒绝）")
    attempted.add_argument("--verifies-attempt-id", default=None,
                           help="076：本尝试复验的原版反例/失败尝试号（后继版本用）")

    blocked = sub.add_parser("block", help="报告环境阻塞（不登记缺陷）")
    blocked.add_argument("--delivery-id", required=True)
    blocked.add_argument("--expected-revision", type=int, required=True)
    blocked.add_argument("--operation-id", default=None)
    blocked.add_argument("--case-id", default=None)
    blocked.add_argument("--reason", required=True)
    blocked.add_argument("--recovery-owner", required=True)
    blocked.add_argument("--environment", default=None, help="环境 JSON")
    blocked.add_argument("--evidence", default=None, help="证据 JSON/路径/文本")

    resolved = sub.add_parser("resolve", help="解除环境阻塞（需已恢复现场并核验同包）")
    resolved.add_argument("--delivery-id", required=True)
    resolved.add_argument("--block-id", type=int, required=True)
    resolved.add_argument("--expected-revision", type=int, required=True)
    resolved.add_argument("--operation-id", default=None)
    resolved.add_argument("--resolution", default=None, help="恢复核验 JSON")

    shown = sub.add_parser("show", help="读取目标、清单、实测记录、后继链或部署回执")
    shown.add_argument("--delivery-id", required=True)
    shown.add_argument("--what", choices=[
        "target", "checklist", "journey", "successors", "inheritance", "deployments",
    ], default="journey")

    deployed = sub.add_parser("deploy", help="076：追加实际部署、风险、回滚或后继回执（不改发布事实）")
    deployed.add_argument("--delivery-id", required=True)
    deployed.add_argument("--expected-revision", type=int, required=True)
    deployed.add_argument("--operation-id", default=None)
    deployed.add_argument("--kind", choices=["deployed", "risk", "rolled_back", "followup"],
                          required=True)
    deployed.add_argument("--target", default=None)
    deployed.add_argument("--evidence", default=None, help="证据 JSON/路径/文本")
    deployed.add_argument("--body", default=None, help="回执内容 JSON/路径/文本")
    deployed.add_argument("--successor-version-id", default=None)
    return parser


def main(argv: list[str], client: Client) -> tuple[bool, dict]:
    args = build_parser().parse_args(argv)
    if args.action == "show":
        path = (f"/api/agent/v3/projects/{client.project}/deliveries/{args.delivery_id}/"
                f"{args.what}")
        resp = _read(client, path)
        return resp.get("state") == "success", resp
    if args.action == "attempt":
        payload = {
            "operation_id": args.operation_id or (
                f"journey-attempt-{args.delivery_id}-{args.case_id or 'independent'}"
            ),
            "expected_revision": args.expected_revision,
            "kind": args.kind,
            "case_id": args.case_id,
            "entry": args.entry,
            "steps": _value(args.steps),
            "expected": args.expected,
            "actual": args.actual,
            "outcome": args.outcome,
            "evidence": _value(args.evidence),
            "environment": _value(args.environment, require_object=True),
        }
        if args.internal:
            payload["internal"] = True
        if args.verifies_attempt_id:
            payload["verifies_attempt_id"] = args.verifies_attempt_id
        resp = _send(client, "attempts", args.delivery_id, payload)
    elif args.action == "deploy":
        payload = {
            "operation_id": args.operation_id or (
                f"journey-deploy-{args.delivery_id}-{args.kind}"
            ),
            "expected_revision": args.expected_revision,
            "kind": args.kind,
        }
        for key, value in (
            ("target", args.target), ("evidence", args.evidence),
            ("body", args.body), ("successor_version_id", args.successor_version_id),
        ):
            if value is not None:
                payload[key] = _value(value) if key in ("evidence", "body") else value
        resp = _send(client, "deployments", args.delivery_id, payload)
    elif args.action == "block":
        payload = {
            "operation_id": args.operation_id or f"journey-block-{args.delivery_id}",
            "expected_revision": args.expected_revision,
            "case_id": args.case_id,
            "reason": args.reason,
            "recovery_owner": args.recovery_owner,
        }
        if args.environment is not None:
            payload["environment"] = _value(args.environment, require_object=True)
        if args.evidence is not None:
            payload["evidence"] = _value(args.evidence)
        resp = _send(client, "blocks", args.delivery_id, payload)
    else:
        payload = {
            "operation_id": args.operation_id or f"journey-resolve-{args.delivery_id}-{args.block_id}",
            "expected_revision": args.expected_revision,
            "resolution": _value(args.resolution, require_object=True) if args.resolution else {},
        }
        path = (f"/api/agent/v3/projects/{client.project}/deliveries/{args.delivery_id}/"
                f"blocks/{args.block_id}/resolve")
        resp = client._request("POST", path, payload)
    return resp.get("state") == "success", resp


def entry() -> int:
    raw = sys.argv[1:]
    client = _client()
    try:
        ok, resp = main(raw, client)
    except SkillFailure as exc:
        out = {"skill": "tf-journey", "result": "failed", "error": str(exc)}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 1
    out = {
        "skill": "tf-journey",
        "result": "success" if ok else (resp.get("state") or "failed"),
        "http": resp.get("http"),
        "payload": resp.get("payload"),
        "error": resp.get("error"),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(entry())
