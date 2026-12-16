#!/usr/bin/env python3
"""tf-init：项目与版本初始化（070-AR / DEP-12-BR）。

子命令：
  onboard  空项目创建项目层设备、Agent、独立Key与隔离披露，启用受管试点（不设默认对、不联测）
  project  只读查看/预览，或 --apply 保存项目名册、拓扑、隔离披露与默认分工
  version  只读预览，或 --apply 保存某版本委派修订
  connect  Agent用自身Key发起与TF平台的连通性校验
  drill    演示件 A→B→A 收发演练（send/claim/respond/ack/list）

只读动作不发写请求；写入必须显式 --apply；凭据只进 X-API-Key 头，任何输出不打印凭据。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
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


def cmd_project(args) -> int:
    project = _project_arg(args.project)
    report: dict[str, Any] = {
        "skill": "tf-init", "action": "project", "project": project,
        "mode": "read", "checks": [], "writes": [], "readback": {},
    }
    view = _get_view(project)
    payload = _load_payload(args)
    if args.show or payload is None:
        report["project_state"] = view
        report["checks"].append({"name": "项目初始化只读视图", "ok": True, "detail": f"revision={view['config_revision']}"})
        return _finish(report, "success")
    if not args.apply:
        report["mode"] = "preview"
        report["checks"].append({
            "name": "预览不写业务",
            "ok": True,
            "detail": f"当前配置修订 {view['config_revision']}；加 --apply 才写入",
        })
        report["preview"] = payload
        return _finish(report, "success")
    if not payload.get("expected_revision"):
        payload = {**payload, "expected_revision": view["config_revision"]}
    report["mode"] = "apply"
    resp = _request("POST", f"/api/agent/projects/{project}/init/project", payload)
    report["writes"].append({
        "target": f"init/{project}", "field": "project", "value": payload.get("managed_pilot"),
        "state": resp["state"], "http": resp["http"],
    })
    if resp["state"] != "success":
        return _finish(report, resp["state"], resp.get("error"))
    after = _get_view(project)
    report["readback"] = {
        "config_revision": after["config_revision"],
        "managed_pilot": after["managed_pilot"],
        "readiness": after["readiness"],
    }
    report["checks"].append({
        "name": "保存并回读", "ok": True,
        "detail": f"revision={after['config_revision']} managed_pilot={after['managed_pilot']}",
    })
    return _finish(report, "success")


def _onboard_prompt(base: str, project: str, agent: dict, role_label: str, plaintext: str) -> str:
    return "\n".join([
        f"你将在 TableFlow 项目 {project} 中作为{role_label} Agent「{agent['name']}」工作。",
        "",
        f"服务地址：{base}",
        f"项目 ID：{project}",
        f"Agent：{agent['name']}（{role_label}）",
        f"API Key：{plaintext}",
        "",
        "请先把 API Key 配到环境变量 TF_API_KEY，不要把 Key 写进代码、日志或聊天记录。",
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
            "请使用 project/version/drill 动作，或先创建新项目",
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
        api_key=agents[0]["plaintext"],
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
    report["prompts"] = [
        {
            "role": item["label"],
            "agent_id": item["agent"]["id"],
            "prompt": _onboard_prompt(_base(), project, item["agent"], item["label"], item["plaintext"]),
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


def cmd_version(args) -> int:
    project = _project_arg(args.project)
    version = args.version
    report: dict[str, Any] = {
        "skill": "tf-init", "action": "version", "project": project,
        "version": version, "mode": "preview" if not args.apply else "apply",
        "checks": [], "writes": [], "readback": {},
    }
    view = _get_view(project)
    current = view.get("versions", {}).get(version) or {}
    body = _load_payload(args) or {}
    body.setdefault("version_id", version)
    if args.use_defaults:
        body.setdefault("use_defaults", True)
    body.setdefault("use_defaults", True)
    if not body.get("expected_revision"):
        body["expected_revision"] = current.get("revision", 0)
    if not body.get("base_project_revision"):
        body["base_project_revision"] = view["config_revision"]
    if not args.apply:
        report["checks"].append({
            "name": "预览不写业务",
            "ok": True,
            "detail": f"当前版本委派修订 {body['expected_revision']}；加 --apply 才写入",
        })
        report["preview"] = body
        return _finish(report, "success")
    resp = _request("POST", f"/api/agent/projects/{project}/init/version", body)
    report["writes"].append({
        "target": f"init/{project}/{version}", "field": "version",
        "value": body.get("use_defaults"), "state": resp["state"], "http": resp["http"],
    })
    if resp["state"] != "success":
        return _finish(report, resp["state"], resp.get("error"))
    after = _get_view(project).get("versions", {}).get(version) or {}
    report["readback"] = {
        "revision": after.get("revision"), "status": after.get("status"),
        "delegation": {
            "dev_agent": after.get("dev_agent"), "dev_entry": after.get("dev_entry"),
            "test_agent": after.get("test_agent"), "test_entry": after.get("test_entry"),
        },
        "problems": after.get("problems"), "first_work": after.get("first_work"),
    }
    report["checks"].append({
        "name": "保存并回读版本委派", "ok": True,
        "detail": f"revision={after.get('revision')} status={after.get('status')}",
    })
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


def cmd_drill(args) -> int:
    project = _project_arg(args.project)
    report: dict[str, Any] = {
        "skill": "tf-init", "action": "drill", "drill_action": args.action,
        "project": project, "mode": "read" if args.action == "list" else "apply",
        "checks": [], "writes": [], "readback": {},
    }
    if args.action == "list":
        query = []
        if args.agent:
            query.append(f"agent={urllib.parse.quote(args.agent)}")
        if args.status:
            query.append(f"status={urllib.parse.quote(args.status)}")
        path = f"/api/projects/{project}/init/drills" + ("?" + "&".join(query) if query else "")
        resp = _request("GET", path)
        if resp["state"] != "success":
            return _finish(report, resp["state"], resp.get("error"))
        report["readback"] = {"drills": resp["payload"].get("drills", [])}
        report["checks"].append({"name": "查询演练回执", "ok": True, "detail": f"{len(report['readback']['drills'])} 条"})
        return _finish(report, "success")
    if not args.apply:
        report["checks"].append({"name": "写动作需要 --apply", "ok": False, "detail": "演练写动作不隐式写入"})
        return _finish(report, "failed", "演练写动作需要显式 --apply")
    if args.action == "send":
        body: dict[str, Any] = {
            "from_agent": args.from_agent, "to_agent": args.to_agent,
            "from_entry": args.from_entry, "to_entry": args.to_entry,
        }
        if args.piece is not None:
            try:
                body["piece"] = json.loads(args.piece)
            except ValueError:
                body["piece"] = args.piece
        path = f"/api/agent/projects/{project}/init/drills"
    elif args.action in ("claim", "respond", "ack"):
        if not args.drill_id:
            return _finish(report, "failed", "缺少 --drill-id")
        body = {}
        if args.entry:
            body["entry_id"] = args.entry
        if args.action == "respond":
            if args.response is None:
                return _finish(report, "failed", "respond 需要 --response（核验回执）")
            try:
                body["response"] = json.loads(args.response)
            except ValueError:
                body["response"] = args.response
        path = f"/api/agent/projects/{project}/init/drills/{args.drill_id}/{args.action}"
    else:
        return _finish(report, "failed", f"未知动作：{args.action}")
    resp = _request("POST", path, body)
    report["writes"].append({
        "target": path, "field": args.action, "state": resp["state"], "http": resp["http"],
    })
    if resp["state"] != "success":
        return _finish(report, resp["state"], resp.get("error"))
    report["readback"] = resp["payload"]
    report["checks"].append({"name": f"演练 {args.action}", "ok": True, "detail": resp["payload"].get("status") or resp["payload"].get("drill_id")})
    return _finish(report, "success")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="tf-init：项目与版本初始化")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=None, help="项目 id，默认 TF_PROJECT")

    project = sub.add_parser("project", parents=[common], help="项目初始化：只读/预览/保存")
    project.add_argument("--payload", help="项目初始化 JSON 文件")
    project.add_argument("--json", help="项目初始化 JSON 字符串")
    project.add_argument("--show", action="store_true", help="只读展示项目初始化状态")
    project.add_argument("--apply", action="store_true", help="显式写入")
    project.add_argument("--dry-run", action="store_true", help="只读预览（与不加 --apply 等价）")
    project.set_defaults(func=cmd_project)

    version = sub.add_parser("version", parents=[common], help="版本初始化：预览/保存委派")
    version.add_argument("--version", required=True, help="版本号（版本表行 id）")
    version.add_argument("--payload", help="版本委派 JSON 文件")
    version.add_argument("--json", help="版本委派 JSON 字符串")
    version.add_argument("--use-defaults", action="store_true", help="沿用项目默认分工")
    version.add_argument("--apply", action="store_true", help="显式写入")
    version.add_argument("--dry-run", action="store_true", help="只读预览（与不加 --apply 等价）")
    version.set_defaults(func=cmd_version)

    onboard = sub.add_parser("onboard", parents=[common], help="空项目一键创建项目层团队与 Key，开启受管试点（不执行联测）")
    onboard.add_argument("--payload", help="项目团队 JSON 文件（devices[].agents[]）")
    onboard.add_argument("--json", help="项目团队 JSON 字符串（devices[].agents[]）")
    onboard.add_argument("--device-name", default="本机")
    onboard.add_argument("--device-ip", default="127.0.0.1")
    onboard.add_argument("--dev-name", default="开发 Agent")
    onboard.add_argument("--test-name", default="测试 Agent")
    onboard.add_argument("--apply", action="store_true", help="显式创建拓扑、Key 与 prompt")
    onboard.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
    onboard.set_defaults(func=cmd_onboard)

    connect = sub.add_parser("connect", parents=[common], help="Agent发起自身到TF平台的连通性校验")
    connect.add_argument("--entry", default=None, help="入口 id；Agent只有一个有效入口时可省略")
    connect.add_argument("--apply", action="store_true", help="写入一条连通性校验记录")
    connect.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
    connect.set_defaults(func=cmd_connect)

    drill = sub.add_parser("drill", parents=[common], help="收件演练：send/claim/respond/ack/list")
    drill.add_argument("--action", required=True, choices=["send", "claim", "respond", "ack", "list"])
    drill.add_argument("--drill-id", default=None, help="演练记录 id")
    drill.add_argument("--from-agent", default=None)
    drill.add_argument("--to-agent", default=None)
    drill.add_argument("--from-entry", default=None)
    drill.add_argument("--to-entry", default=None)
    drill.add_argument("--entry", default=None, help="本次动作使用的入口")
    drill.add_argument("--piece", default=None, help="演示件内容（JSON 或字符串）")
    drill.add_argument("--response", default=None, help="回执/核验结果（JSON 或字符串）")
    drill.add_argument("--agent", default=None, help="list 过滤主体")
    drill.add_argument("--status", default=None, help="list 过滤状态")
    drill.add_argument("--apply", action="store_true", help="显式写入")
    drill.set_defaults(func=cmd_drill)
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


# 延迟导入：仅用到查询参数编码
import urllib.parse  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
