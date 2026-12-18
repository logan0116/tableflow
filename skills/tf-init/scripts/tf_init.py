#!/usr/bin/env python3
"""tf-init：项目与版本初始化（070-AR / DEP-12-BR）。

子命令：
  onboard  空项目创建项目层设备、Agent、独立Key与隔离披露，启用受管试点（不设默认对、不联测）
  connect  Agent用自身Key发起与TF平台的连通性校验

旧 project/version/drill 已清退；版本只由 tf-dev-plan 创建。

只读动作不发写请求；写入必须显式 --apply；凭据只进 X-API-Key 头，任何输出不打印凭据。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
import urllib.error
import urllib.request
from typing import Any

EXIT = {"success": 0, "failed": 1, "unknown": 2}


class InitFailure(Exception):
    def __init__(self, message: str, *, state: str = "failed"):
        super().__init__(message)
        self.state = state


def _base() -> str:
    base = (os.environ.get("TF_BASE") or "").strip()
    if not base:
        raise InitFailure("未设置 TF_BASE（看板实例地址），拒绝运行")
    return base.rstrip("/")


def _project_arg(value: str | None) -> str:
    return value or os.environ.get("TF_PROJECT", "tableflow")


def _admin_token() -> str:
    token = (os.environ.get("TF_ADMIN_TOKEN") or os.environ.get("TABLEFLOW_ADMIN_TOKEN") or "").strip()
    if not token:
        raise InitFailure("未设置 TF_ADMIN_TOKEN（或 TABLEFLOW_ADMIN_TOKEN），拒绝执行管理写")
    return token


def _request(
    method: str, path: str, body: dict | None = None, *,
    api_key: str | None = None, admin_token: str | None = None,
) -> dict[str, Any]:
    headers = {
        "Accept": "application/json",
        "X-Agent-Id": os.environ.get("TF_AGENT", "agent-tf-role"),
        "X-Origin": os.environ.get("TF_ORIGIN", "agent"),
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if admin_token:
        headers["X-Admin-Token"] = admin_token
    effective_key = api_key if api_key is not None else (os.environ.get("TF_API_KEY") or "")
    if effective_key:
        headers["X-API-Key"] = effective_key
    req = urllib.request.Request(_base() + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", "replace")
            payload = json.loads(raw) if raw else {}
            return {"http": resp.status, "state": "success", "payload": payload}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        if exc.code in (400, 401, 404, 405, 422):
            state = "failed"
        else:
            state = "unknown"
        error = (payload or {}).get("error") if isinstance(payload, dict) else None
        return {
            "http": exc.code, "state": state, "payload": payload,
            "error": error or f"HTTP {exc.code}",
        }
    except Exception as exc:  # 连接中断/超时：不能确认是否已离开客户端
        return {"http": 0, "state": "unknown", "payload": None, "error": f"{type(exc).__name__}: {exc}"}


def _load_payload(args) -> dict[str, Any] | None:
    if getattr(args, "payload", None):
        with open(args.payload, encoding="utf-8") as handle:
            data = json.load(handle)
    elif getattr(args, "json", None):
        data = json.loads(args.json)
    else:
        return None
    if not isinstance(data, dict):
        raise InitFailure("payload 必须是 JSON 对象")
    return data


def _get_view(project: str) -> dict[str, Any]:
    resp = _request("GET", f"/api/projects/{project}/init")
    if resp["state"] != "success":
        raise InitFailure(f"读取项目初始化失败：{resp['error']}", state=resp["state"])
    return resp["payload"]


def _write_json(report: dict) -> None:
    print(json.dumps(report, ensure_ascii=False, indent=2))


def _finish(report: dict, state: str, error: str | None = None) -> int:
    report["result"] = state
    if error:
        report["error"] = error
    _write_json(report)
    return EXIT.get(state, 1)


def _onboard_prompt(base: str, project: str, agent: dict, role_label: str,
                    credential_file: str, key_id: str | None = None) -> str:
    return "\n".join([
        f"你将在 TableFlow 项目 {project} 中作为{role_label} Agent「{agent['name']}」工作。",
        "",
        f"服务地址：{base}",
        f"项目 ID：{project}",
        f"Agent：{agent['name']}（{role_label}，agent_id={agent['id']}）",
        f"凭据引用：{key_id or '-'}",
        f"受控凭据文件：{credential_file}（仅本机 0600，一次性交付，请勿转发）",
        "",
        "API Key 未在报告中明文输出；请由授权用户从上述受控凭据文件按 agent_id 读取后配到 TF_API_KEY，",
        "不要把 Key 写进代码、日志、聊天记录或本报告。",
        "如果本机尚未安装项目 skill，请先安装 tf-init 和 tf-work。",
        "1. 用 tf-init 查看项目名册、入口与当前联测状态；",
        "2. 运行 tf-init connect --apply，完成本Agent到TF平台的连通性校验；不要与其他Agent直接交互；",
        "3. 未联测前不要创建版本；版本责任和联测条件按后续项目场景确定。",
    ])


def _onboard_roster(args) -> list[dict[str, Any]]:
    """项目层的设备与Agent名册；设备可以没有Agent，Agent只能挂在一台设备上。"""
    payload = _load_payload(args)
    if payload is None:
        payload = {
            "devices": [
                {
                    "name": args.device_name,
                    "ip": args.device_ip,
                    "agents": [
                        {"name": args.dev_name, "role": "dev"},
                        {"name": args.test_name, "role": "test"},
                    ],
                }
            ]
        }
    devices = payload.get("devices")
    if not isinstance(devices, list) or not devices:
        raise InitFailure("名册 devices 必须是非空数组")
    roles = {"dev": "dev", "开发": "dev", "test": "test", "测试": "test"}
    out: list[dict[str, Any]] = []
    counts = {"dev": 0, "test": 0}
    for raw_device in devices:
        if not isinstance(raw_device, dict):
            raise InitFailure("设备项必须是对象")
        name = raw_device.get("name")
        ip = raw_device.get("ip")
        if not isinstance(name, str) or not name.strip():
            raise InitFailure("每台设备必须有非空名称")
        if not isinstance(ip, str) or not ip.strip():
            raise InitFailure(f"设备「{name}」必须有 IP")
        raw_agents = raw_device.get("agents", [])
        if not isinstance(raw_agents, list):
            raise InitFailure(f"设备「{name}」的 agents 必须是数组")
        agents: list[dict[str, str]] = []
        for raw_agent in raw_agents:
            if not isinstance(raw_agent, dict):
                raise InitFailure(f"设备「{name}」的 Agent 项必须是对象")
            agent_name = raw_agent.get("name")
            role_raw = raw_agent.get("role")
            if not isinstance(agent_name, str) or not agent_name.strip():
                raise InitFailure(f"设备「{name}」上的 Agent 必须有非空名称")
            role = roles.get(role_raw) if isinstance(role_raw, str) else None
            if role is None:
                raise InitFailure(
                    f"Agent「{agent_name}」的 role 只能是开发/dev 或 测试/test"
                )
            counts[role] += 1
            agents.append({"name": agent_name.strip(), "role": role})
        out.append({"name": name.strip(), "ip": ip.strip(), "agents": agents})
    if not counts["dev"] or not counts["test"]:
        raise InitFailure("P4：项目初始化至少需要一个开发Agent和一个测试Agent")
    return out


def _role_label(role: str) -> str:
    return "开发" if role == "dev" else "测试"


def cmd_onboard(args) -> int:
    project = _project_arg(args.project)
    report: dict[str, Any] = {
        "skill": "tf-init", "action": "onboard", "project": project,
        "mode": "read", "checks": [], "writes": [], "readback": {},
    }
    roster = _onboard_roster(args)
    view = _get_view(project)
    report["checks"].append({
        "name": "项目初始化只读视图", "ok": True,
        "detail": f"initialized={view['initialized']} revision={view['config_revision']}",
    })
    if view["managed_pilot"] or view["agents"] or view["devices"] or view["entries"]:
        raise InitFailure(
            "项目已有拓扑或已启用受管试点，onboard 只用于空项目；"
            "旧 project/version 动作已清退；请先创建新项目再 onboard",
            state="failed",
        )
    if not args.apply or args.dry_run:
        report["mode"] = "preview"
        report["planned"] = {
            "devices": roster,
            "managed_pilot": True,
            "after_apply": "创建设备、Agent、独立Key与隔离披露；启用受管试点；不设置项目默认对，不执行联测",
        }
        report["checks"].append({
            "name": "预览不写业务", "ok": True,
            "detail": "加 --apply 才创建；联测不在本命令内执行",
        })
        return _finish(report, "success")

    admin_token = _admin_token()
    report["mode"] = "apply"
    devices: list[dict[str, Any]] = []
    agents: list[dict[str, Any]] = []
    for item in roster:
        device = _request(
            "POST", f"/api/admin/projects/{project}/devices",
            {"name": item["name"], "ip": item["ip"]}, admin_token=admin_token,
        )
        report["writes"].append({
            "target": f"admin/{project}/devices/{item['name']}", "state": device["state"], "http": device["http"],
        })
        if device["state"] != "success":
            return _finish(report, device["state"], device.get("error"))
        device_id = device["payload"]["device"]["id"]
        devices.append({"id": device_id, "name": item["name"], "ip": item["ip"]})
        for agent_spec in item["agents"]:
            created = _request(
                "POST", f"/api/admin/projects/{project}/agents",
                {
                    "name": agent_spec["name"],
                    "role": agent_spec["role"],
                    "device_id": device_id,
                },
                admin_token=admin_token,
            )
            report["writes"].append({
                "target": f"admin/{project}/agents/{agent_spec['name']}",
                "state": created["state"], "http": created["http"],
            })
            if created["state"] != "success":
                return _finish(report, created["state"], created.get("error"))
            payload = created["payload"]
            agents.append({
                "role": agent_spec["role"],
                "label": _role_label(agent_spec["role"]),
                "device_id": device_id,
                **payload,
            })

    after_create = _get_view(project)
    isolation = [
        {
            "entry_id": item["entry"]["id"],
            "credential": "unverified",
            "process": "shared",
            "data": "user_declared",
            "basis": "由 tf-init onboard 声明共享环境；可后续由用户更新",
        }
        for item in agents
    ]
    saved = _request(
        "POST", f"/api/agent/projects/{project}/init/project",
        {
            "expected_revision": after_create["config_revision"],
            "isolation": isolation,
            "managed_pilot": True,
        },
        admin_token=admin_token,
    )
    report["writes"].append({
        "target": f"init/{project}/project", "state": saved["state"], "http": saved["http"],
    })
    if saved["state"] != "success":
        return _finish(report, saved["state"], saved.get("error"))

    after = _get_view(project)
    report["readback"] = {
        "config_revision": after["config_revision"],
        "devices": devices,
        "agents": [{"id": item["agent"]["id"], "name": item["agent"]["name"], "role": item["agent"]["role"]} for item in agents],
        "entries": [
            {"id": item["entry"]["id"], "agent_id": item["entry"]["agent_id"], "device_id": item["device_id"]}
            for item in agents
        ],
        "defaults": after.get("defaults"),
        "isolation": after.get("isolation"),
        "managed_pilot": after.get("managed_pilot"),
    }
    credential_records = [
        {
            "role": item["role"],
            "label": item["label"],
            "agent_id": item["agent"]["id"],
            "agent_name": item["agent"]["name"],
            "entry_id": item["entry"]["id"],
            "key_id": (item.get("key") or {}).get("id"),
            "credential_ref": item["entry"].get("credential_ref"),
            "api_key": item["plaintext"],
        }
        for item in agents
    ]
    credential_file: Path
    if getattr(args, "credential_file", None):
        credential_file = Path(args.credential_file).expanduser()
        credential_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(credential_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"project": project, "credentials": credential_records}, handle,
                      ensure_ascii=False, indent=2)
        os.chmod(credential_file, 0o600)
    else:
        fd, name = tempfile.mkstemp(prefix="tableflow-onboard-", suffix=".json")
        credential_file = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"project": project, "credentials": credential_records}, handle,
                      ensure_ascii=False, indent=2)
        os.chmod(credential_file, 0o600)
    report["credential_file"] = str(credential_file)
    report["prompts"] = [
        {
            "role": item["label"],
            "agent_id": item["agent"]["id"],
            "entry_id": item["entry"]["id"],
            "key_id": (item.get("key") or {}).get("id"),
            "credential_ref": item["entry"].get("credential_ref"),
            "credential_file": str(credential_file),
            "prompt": _onboard_prompt(
                _base(), project, item["agent"], item["label"], str(credential_file),
                (item.get("key") or {}).get("id"),
            ),
        }
        for item in agents
    ]
    report["checks"].append({
        "name": "联测未执行", "ok": True,
        "detail": "onboard 停在 prompt；prompt 交给谁、在哪里执行由用户决定",
    })
    report["checks"].append({
        "name": "P3：受管试点创建即启用", "ok": after.get("managed_pilot") is True,
        "detail": f"managed_pilot={after.get('managed_pilot')}",
    })
    report["next_step"] = "把各 Agent 的启动 prompt 交给对应 Agent；联测按后续版本场景安排"
    return _finish(report, "success")


def cmd_connect(args) -> int:
    project = _project_arg(args.project)
    report: dict[str, Any] = {
        "skill": "tf-init", "action": "connect", "project": project,
        "mode": "read", "checks": [], "writes": [], "readback": {},
    }
    if not args.apply or args.dry_run:
        report["mode"] = "preview"
        report["planned"] = {
            "agent": "由 TF_API_KEY 识别",
            "entry": args.entry or "当前Agent唯一有效入口",
        }
        report["checks"].append({
            "name": "预览不写业务",
            "ok": True,
            "detail": "加 --apply 才实际发起Agent到TF平台的连通性校验",
        })
        return _finish(report, "success")
    body = {"entry_id": args.entry} if args.entry else {}
    resp = _request("POST", f"/api/agent/projects/{project}/init/connectivity", body)
    report["mode"] = "apply"
    report["writes"].append({
        "target": f"init/{project}/connectivity",
        "field": "agent_connectivity",
        "state": resp["state"], "http": resp["http"],
    })
    if resp["state"] != "success":
        return _finish(report, resp["state"], resp.get("error"))
    data = resp.get("payload") or {}
    report["readback"] = data
    report["checks"].append({
        "name": "Agent连通性校验已记录",
        "ok": True,
        "detail": (
            f"agent={data.get('agent_id')} entry={data.get('entry_id')} "
            f"key={data.get('key_id')} checked_at={data.get('checked_at')}"
        ),
    })
    return _finish(report, "success")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="tf-init：项目与版本初始化")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=None, help="项目 id，默认 TF_PROJECT")

    onboard = sub.add_parser("onboard", parents=[common], help="空项目一键创建项目层团队与 Key，开启受管试点（不执行联测）")
    onboard.add_argument("--payload", help="项目团队 JSON 文件（devices[].agents[]）")
    onboard.add_argument("--json", help="项目团队 JSON 字符串（devices[].agents[]）")
    onboard.add_argument("--device-name", default="本机")
    onboard.add_argument("--device-ip", default="127.0.0.1")
    onboard.add_argument("--dev-name", default="开发 Agent")
    onboard.add_argument("--test-name", default="测试 Agent")
    onboard.add_argument("--credential-file", default=None,
                         help="一次性凭据文件路径（0600；省略时写入系统临时受控文件）")
    onboard.add_argument("--apply", action="store_true", help="显式创建拓扑、Key 与 prompt")
    onboard.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
    onboard.set_defaults(func=cmd_onboard)

    connect = sub.add_parser("connect", parents=[common], help="Agent发起自身到TF平台的连通性校验")
    connect.add_argument("--entry", default=None, help="入口 id；Agent只有一个有效入口时可省略")
    connect.add_argument("--apply", action="store_true", help="写入一条连通性校验记录")
    connect.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
    connect.set_defaults(func=cmd_connect)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    if getattr(args, "dry_run", False):
        args.apply = False
    try:
        return args.func(args)
    except InitFailure as exc:
        _write_json({"skill": "tf-init", "action": args.command, "result": exc.state, "error": str(exc)})
        return EXIT.get(exc.state, 1)
    except Exception as exc:  # noqa: BLE001 - 不把凭据/请求头带进输出
        _write_json({"skill": "tf-init", "action": args.command, "result": "failed", "error": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
