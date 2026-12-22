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
        "3. 旧契约受管项目：未联测前不要创建版本；版本责任和联测条件按后续项目场景确定。"
        "（身份模型项目按 Key+角色建版，不要求旧设备/入口/联测）",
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


def _identity_prompt(base: str, project: str, agent: dict, credential_file: str, key_id: str) -> str:
    role_label = "开发" if agent.get("role") == "dev" else "测试"
    return "\n".join([
        f"你将在 TableFlow 项目 {project} 中作为{role_label} Agent「{agent['name']}」工作。",
        "",
        f"服务地址：{base}",
        f"项目 ID：{project}",
        f"Agent：{agent['name']}（{role_label}，agent_id={agent['id']}）",
        f"凭据引用：{key_id}",
        f"受控凭据文件：{credential_file}（仅本机 0600，仅本 Agent 使用，请勿转发给另一 Agent）",
        "",
        "API Key 未在报告中明文输出；请由授权用户从上述受控凭据文件读取后配到 TF_API_KEY，",
        "不要把 Key 写进代码、日志、聊天记录或本报告。",
        "如尚未安装项目 skill，请先安装全部 tf-* 技能。",
        "本 Agent 必须先运行 tf-init 查看项目身份，再用自己的 Key 执行工作。",
    ])


def cmd_identity_init(args) -> int:
    """四步启动：本地/受控初始化项目双 Agent 身份与独立 Key（不建设备拓扑）。"""
    project = _project_arg(args.project)
    report: dict[str, Any] = {
        "skill": "tf-init", "action": "init", "project": project,
        "mode": "read", "checks": [], "writes": [], "readback": {},
    }
    agents = [
        {"name": args.dev_name, "role": "dev"},
        {"name": args.test_name, "role": "test"},
    ]
    if not args.apply or args.dry_run:
        report["mode"] = "preview"
        report["planned"] = {
            "project": project, "agents": agents,
            "after_apply": "创建/复用项目并登记开发/测试 Agent 与独立 Key；不建设备/IP/入口/联测；分别输出 Prompt 与凭据文件",
        }
        report["checks"].append({"name": "预览不写业务", "ok": True, "detail": "加 --apply 才创建"})
        return _finish(report, "success")
    admin_token = _admin_token()
    report["mode"] = "apply"
    body: dict[str, Any] = {"agents": agents}
    if getattr(args, "name", None):
        body["name"] = args.name
    resp = _request(
        "POST", f"/api/admin/projects/{project}/identity/init", body,
        admin_token=admin_token,
    )
    report["writes"].append({
        "target": f"identity/{project}", "state": resp["state"], "http": resp["http"],
    })
    if resp["state"] != "success":
        return _finish(report, resp["state"], resp.get("error"))
    payload = resp["payload"] or {}
    result_agents = payload.get("agents") or []
    result_keys = payload.get("keys") or []
    key_by_role = {item.get("role"): item for item in result_keys}
    cred_dir = getattr(args, "credential_dir", None)
    if cred_dir:
        directory = Path(cred_dir).expanduser()
        directory.mkdir(parents=True, exist_ok=True)
    else:
        directory = Path(tempfile.mkdtemp(prefix="tableflow-identity-"))
    credential_files: dict[str, str] = {}
    prompts: list[dict[str, Any]] = []
    for agent in result_agents:
        role = agent.get("role")
        key_record = key_by_role.get(role) or {}
        key_id = key_record.get("id")
        if not key_id:
            raise InitFailure(f"项目身份初始化未返回 {role} Key", state="failed")
        secret = key_record.get("api_key")
        if not secret:
            revealed = _request(
                "GET",
                f"/api/admin/projects/{project}/keys/{key_id}/secret",
                admin_token=admin_token,
            )
            if revealed["state"] != "success":
                return _finish(report, revealed["state"], revealed.get("error"))
            secret = (revealed["payload"] or {}).get("secret")
        if not secret:
            raise InitFailure(f"无法取得 {role} Agent 的 Key 明文，拒绝输出合并凭据", state="failed")
        credential_file = directory / f"{role}.json"
        record = {
            "project": project,
            "role": role,
            "agent_id": agent["id"],
            "agent_name": agent["name"],
            "key_id": key_id,
            "api_key": secret,
        }
        fd = os.open(credential_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
        os.chmod(credential_file, 0o600)
        credential_files[role] = str(credential_file)
        prompts.append({
            "role": "开发" if role == "dev" else "测试",
            "agent_id": agent["id"],
            "key_id": key_id,
            "credential_file": str(credential_file),
            "prompt": _identity_prompt(_base(), project, agent, str(credential_file), key_id),
        })
    report["readback"] = {
        "project_id": project,
        "contract": payload.get("contract"),
        "agents": [{"id": a["id"], "name": a["name"], "role": a["role"]} for a in result_agents],
        "keys": [
            {"id": k.get("id"), "agent_id": k.get("agent_id"), "role": k.get("role"), "status": k.get("status")}
            for k in result_keys
        ],
        "business_tables": payload.get("business_tables"),
        "readiness": payload.get("readiness"),
        "credential_files": credential_files,
        "prompts": prompts,
    }
    report["readiness"] = payload.get("readiness")
    report["credential_files"] = credential_files
    report["prompts"] = prompts
    report["checks"].append({
        "name": "双 Agent 凭据分离", "ok": True,
        "detail": "开发与测试各有独立 0600 凭据文件与 Prompt；未生成合并凭据文件",
    })
    readiness = payload.get("readiness") or {}
    report["checks"].append({
        "name": "业务表与启动就绪",
        "ok": bool(readiness.get("ready")),
        "detail": (
            "board@8 六张业务表与字段齐全，开发 Agent 可立即建版"
            if readiness.get("ready")
            else "；".join(readiness.get("problems") or ["就绪检查未通过"])
        ),
    })
    if not readiness.get("ready"):
        return _finish(report, "failed", "；".join(readiness.get("problems") or ["就绪检查未通过"]))
    return _finish(report, "success")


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
    existing_devices = list(view.get("devices") or [])
    existing_agents = list(view.get("agents") or [])
    existing_entries = list(view.get("entries") or [])
    existing_versions = view.get("versions") or {}
    defaults = view.get("defaults") or {}
    resuming = bool(
        existing_devices or existing_agents or existing_entries
        or view.get("managed_pilot")
    )
    if resuming:
        if existing_versions:
            raise InitFailure(
                "项目已有版本，不能通过 onboard 恢复；请只对无版本的部分初始化拓扑使用 onboard",
                state="failed",
            )
        if defaults.get("dev") or defaults.get("test"):
            raise InitFailure(
                "项目已设置默认分工，不是 onboard 中断现场；拒绝覆盖既有拓扑",
                state="failed",
            )
        report["checks"].append({
            "name": "onboard 中断恢复",
            "ok": True,
            "detail": (
                f"回读已建设备 {len(existing_devices)}、Agent {len(existing_agents)}、"
                f"入口 {len(existing_entries)}；只补未建项，不重复创建"
            ),
        })
    if not args.apply or args.dry_run:
        report["mode"] = "preview"
        report["planned"] = {
            "devices": roster,
            "resume": resuming,
            "managed_pilot": True,
            "after_apply": "回读已建项并只补未建项；启用受管试点；不设置项目默认对，不执行联测",
        }
        report["checks"].append({
            "name": "预览不写业务", "ok": True,
            "detail": "加 --apply 才创建；联测不在本命令内执行",
        })
        return _finish(report, "success")

    admin_token = _admin_token()
    report["mode"] = "apply"

    # 1) 设备：已存在的按 IP/名称回读复用；缺失的才创建，避免重复。
    devices_by_ip = {str(item.get("ip")): item for item in existing_devices}
    devices_by_name = {str(item.get("name")): item for item in existing_devices}
    all_devices = list(existing_devices)
    roster_devices: list[tuple[dict[str, Any], str]] = []
    for item in roster:
        existing = devices_by_ip.get(item["ip"])
        if existing is not None:
            if str(existing.get("name")) != item["name"]:
                raise InitFailure(
                    f"设备 IP {item['ip']} 已被「{existing.get('name')}」占用，"
                    f"与本次名册「{item['name']}」冲突",
                    state="failed",
                )
            device_id = str(existing["id"])
        else:
            same_name = devices_by_name.get(item["name"])
            if same_name is not None:
                raise InitFailure(
                    f"设备「{item['name']}」已存在但 IP 为 {same_name.get('ip')}，"
                    f"与本次名册 {item['ip']} 不一致",
                    state="failed",
                )
            created = _request(
                "POST", f"/api/admin/projects/{project}/devices",
                {"name": item["name"], "ip": item["ip"]}, admin_token=admin_token,
            )
            report["writes"].append({
                "target": f"admin/{project}/devices/{item['name']}",
                "state": created["state"], "http": created["http"],
            })
            if created["state"] != "success":
                return _finish(report, created["state"], created.get("error"))
            device = created["payload"]["device"]
            device_id = device["id"]
            all_devices.append(device)
            devices_by_ip[item["ip"]] = device
            devices_by_name[item["name"]] = device
        roster_devices.append((item, device_id))

    # 2) Agent/入口/Key：按名称+角色+设备回读复用；缺失的才创建。
    all_agents = list(existing_agents)
    all_entries = list(existing_entries)
    selected_agents: list[dict[str, Any]] = []
    for item, device_id in roster_devices:
        for agent_spec in item["agents"]:
            matches = [
                agent for agent in all_agents
                if agent.get("name") == agent_spec["name"]
                and agent.get("role") == agent_spec["role"]
                and agent.get("device_id") == device_id
            ]
            if len(matches) > 1:
                raise InitFailure(
                    f"设备 {device_id} 上存在多个同名 Agent「{agent_spec['name']}」，无法确定恢复对象",
                    state="failed",
                )
            if matches:
                agent = matches[0]
                entry = next(
                    (e for e in all_entries if e.get("agent_id") == agent["id"]),
                    None,
                )
                if entry is None:
                    raise InitFailure(
                        f"已有 Agent「{agent_spec['name']}」缺少入口，无法恢复凭据与提示",
                        state="failed",
                    )
                key_id = entry.get("credential_ref")
                if not key_id:
                    raise InitFailure(
                        f"已有 Agent「{agent_spec['name']}」入口缺少凭据引用",
                        state="failed",
                    )
                revealed = _request(
                    "GET",
                    f"/api/admin/projects/{project}/keys/{key_id}/secret",
                    admin_token=admin_token,
                )
                if revealed["state"] != "success":
                    raise InitFailure(
                        f"回读已有 Agent「{agent_spec['name']}」凭据失败：{revealed.get('error')}",
                        state=revealed["state"],
                    )
                secret = revealed["payload"].get("secret")
                if not secret:
                    raise InitFailure(
                        f"已有 Agent「{agent_spec['name']}」凭据内容为空，无法生成启动提示",
                        state="failed",
                    )
                report["checks"].append({
                    "name": f"回读已有 Agent {agent_spec['name']}",
                    "ok": True,
                    "detail": f"agent={agent['id']} entry={entry['id']} key={key_id}",
                })
                selected_agents.append({
                    "role": agent_spec["role"],
                    "label": _role_label(agent_spec["role"]),
                    "device_id": device_id,
                    "agent": agent,
                    "entry": entry,
                    "key": {"id": key_id},
                    "plaintext": secret,
                })
                continue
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
            all_agents.append(payload["agent"])
            all_entries.append(payload["entry"])
            selected_agents.append({
                "role": agent_spec["role"],
                "label": _role_label(agent_spec["role"]),
                "device_id": device_id,
                **payload,
            })

    # 3) 补齐隔离披露并启用受管试点；已有拓扑作为恢复现场保留。
    after_create = _get_view(project)
    all_entries = list(after_create.get("entries") or all_entries)
    all_devices = list(after_create.get("devices") or all_devices)
    all_agents = list(after_create.get("agents") or all_agents)
    isolation = [
        {
            "entry_id": item["entry"]["id"],
            "credential": "unverified",
            "process": "shared",
            "data": "user_declared",
            "basis": "由 tf-init onboard 声明共享环境；可后续由用户更新",
        }
        for item in selected_agents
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
        "devices": [
            {"id": item.get("id"), "name": item.get("name"), "ip": item.get("ip")}
            for item in all_devices
        ],
        "agents": [
            {"id": item.get("id"), "name": item.get("name"), "role": item.get("role")}
            for item in all_agents
        ],
        "entries": [
            {"id": item.get("id"), "agent_id": item.get("agent_id"), "device_id": item.get("device_id")}
            for item in all_entries
        ],
        "selected_agent_ids": [item["agent"]["id"] for item in selected_agents],
        "defaults": after.get("defaults"),
        "isolation": after.get("isolation"),
        "managed_pilot": after.get("managed_pilot"),
        "resumed": resuming,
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
        for item in selected_agents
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
        for item in selected_agents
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
    parser = argparse.ArgumentParser(description="tf-init：项目与版本初始化", epilog="身份模型新契约 board@8/protocol@5：开发/测试双状态（开发状态/测试状态）、显式顺延跨版本对象；旧契约 board@5/6/7 只读兼容。")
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

    identity_init = sub.add_parser(
        "init", parents=[common],
        help="四步启动：本地/受控创建项目双 Agent 身份与独立 Key（不建设备拓扑）",
    )
    identity_init.add_argument("--name", default=None, help="项目名称（项目不存在时必填）")
    identity_init.add_argument("--dev-name", default="开发 Agent")
    identity_init.add_argument("--test-name", default="测试 Agent")
    identity_init.add_argument("--credential-dir", default=None,
                               help="分别写入 dev.json/test.json 的受控目录（0600/0700；不生成合并文件）")
    identity_init.add_argument("--apply", action="store_true", help="显式创建/复用身份与凭据文件")
    identity_init.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
    identity_init.set_defaults(func=cmd_identity_init)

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
