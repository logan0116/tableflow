"""078 项目拓扑管理：受管理口令保护的项目级配置写。

只允许新建设备、创建 Agent（角色／所属设备）和设备绑定，并在创建 Agent 时
签发一把绑定该 Agent 与当前项目的 API Key。所有写入走管理接口、写审计并标
`human-request`；不经过 Agent 写接口，也不写六张业务表、默认分工或版本委派。
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import auth, contract_binding, init_flow
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
NAME_MAX = 64
ADMIN_ACTOR = "admin"
ADMIN_ORIGIN = "human-request"


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WriteError(f"{label}必须是非空字符串")
    value = value.strip()
    if len(value) > NAME_MAX:
        raise WriteError(f"{label}长度不能超过 {NAME_MAX}")
    return value


def _admin_caller(project_id: str) -> auth.Caller:
    """受管理口令保护的管理写使用内部 admin 身份，不伪造或使用 Agent 凭据。"""
    return auth.Caller(
        actor=ADMIN_ACTOR,
        key_id="admin",
        auth_mode="key",
        subject_id=ADMIN_ACTOR,
        project_id=project_id,
        scope=["init"],
    )


def _audit(
    conn: sqlite3.Connection,
    *,
    action: str,
    target: str,
    payload: dict[str, Any] | None,
    result: str,
    error: str | None = None,
) -> None:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True) if payload else None
    conn.execute(
        "INSERT INTO write_audit"
        " (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ADMIN_ACTOR,
            None,
            ADMIN_ORIGIN,
            action,
            target,
            text[:4000] if text else None,
            result,
            error,
            _now(),
        ),
    )


def record_key_revoke_failure(
    conn: sqlite3.Connection, key_id: str, error: str
) -> None:
    """管理口令吊销失败也留 failed 审计，口径与设备/Agent 管理写一致。"""
    conn.rollback()
    _audit(
        conn,
        action="key.revoke",
        target=key_id,
        payload=None,
        result="failed",
        error=error,
    )
    conn.commit()


def _new_id(conn: sqlite3.Connection, project_id: str, prefix: str) -> str:
    current = init_flow._load_state(conn, project_id)
    used = {item.get("id") for item in current["devices"] + current["agents"] + current["entries"]}
    while True:
        candidate = prefix + secrets.token_hex(4)
        if candidate not in used:
            return candidate


def create_device(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """新建设备（名称 + 项目内唯一 IPv4），只改项目名册。"""
    target = f"project:{project_id}/devices"
    raw_name = body.get("name") if isinstance(body.get("name"), str) else None
    raw_ip = body.get("ip") if isinstance(body.get("ip"), str) else None
    try:
        init_flow._project_exists(conn, project_id)
        contract_binding.assert_not_frozen(conn, project_id)
        name = _text(raw_name, "设备名称")
        if not init_flow.is_ipv4(raw_ip):
            raise WriteError("设备 IP 必须是点分十进制 IPv4 地址")
        current = init_flow._load_state(conn, project_id)
        if any(device.get("ip") == raw_ip for device in current["devices"]):
            raise WriteError(f"设备 IP 重复：{raw_ip}")
        device = {
            "id": _new_id(conn, project_id, "dev-"),
            "name": name,
            "ip": raw_ip,
        }
        result = init_flow.save_project_init(
            conn,
            project_id,
            {
                "expected_revision": current["config_revision"],
                "devices": [*current["devices"], device],
            },
            caller=_admin_caller(project_id),
        )
        contract_binding.record_write(conn, project_id)
        _audit(
            conn,
            action="device.create",
            target=f"{target}/{device['id']}",
            payload={"name": name, "ip": raw_ip, "revision": result["revision"]},
            result="success",
        )
        conn.commit()
        return {"device": device, "revision": result["revision"]}
    except WriteError as exc:
        conn.rollback()
        _audit(
            conn,
            action="device.create",
            target=target,
            payload={"name": raw_name, "ip": raw_ip},
            result="failed",
            error=str(exc),
        )
        conn.commit()
        raise


def create_agent(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """创建 Agent、设备绑定与 API Key；名册和密钥在同一事务内成功或失败。"""
    target = f"project:{project_id}/agents"
    raw_name = body.get("name") if isinstance(body.get("name"), str) else None
    raw_role = body.get("role")
    raw_device = body.get("device_id")
    try:
        init_flow._project_exists(conn, project_id)
        contract_binding.assert_not_frozen(conn, project_id)
        name = _text(raw_name, "Agent 名称")
        if not isinstance(raw_role, str) or raw_role not in init_flow.AGENT_ROLE_ALIASES:
            raise WriteError("Agent 角色只能是开发或测试")
        role = init_flow.AGENT_ROLE_ALIASES[raw_role]
        if not isinstance(raw_device, str) or not raw_device.strip():
            raise WriteError("创建 Agent 必须选择所属设备")
        device_id = raw_device.strip()
        current = init_flow._load_state(conn, project_id)
        device = next((item for item in current["devices"] if item.get("id") == device_id), None)
        if device is None:
            raise WriteError(f"所属设备不存在：{device_id}")
        agent_id = _new_id(conn, project_id, "agent-")
        entry_id = _new_id(conn, project_id, "entry-")
        key, plaintext = auth.issue_key(
            conn,
            name,
            note="由项目拓扑管理创建",
            subject_id=agent_id,
            project_id=project_id,
            by=ADMIN_ACTOR,
            commit=False,
            origin=ADMIN_ORIGIN,
        )
        agent = {
            "id": agent_id,
            "name": name,
            "capabilities": [role],
            "role": role,
            "device_id": device_id,
        }
        entry = {
            "id": entry_id,
            "device_id": device_id,
            "agent_id": agent_id,
            "receive_mode": "manual",
            "credential_ref": key["id"],
            "capabilities": [role],
            "active": True,
        }
        result = init_flow.save_project_init(
            conn,
            project_id,
            {
                "expected_revision": current["config_revision"],
                "agents": [*current["agents"], agent],
                "entries": [*current["entries"], entry],
            },
            caller=_admin_caller(project_id),
        )
        contract_binding.record_write(conn, project_id)
        _audit(
            conn,
            action="agent.create",
            target=f"{target}/{agent_id}",
            payload={
                "name": name,
                "role": role,
                "device_id": device_id,
                "key_id": key["id"],
                "revision": result["revision"],
            },
            result="success",
        )
        conn.commit()
        return {
            "agent": agent,
            "entry": entry,
            "key": key,
            "plaintext": plaintext,
            "revision": result["revision"],
        }
    except WriteError as exc:
        conn.rollback()
        _audit(
            conn,
            action="agent.create",
            target=target,
            payload={
                "name": raw_name,
                "role": raw_role if isinstance(raw_role, str) else None,
                "device_id": raw_device if isinstance(raw_device, str) else None,
            },
            result="failed",
            error=str(exc),
        )
        conn.commit()
        raise
