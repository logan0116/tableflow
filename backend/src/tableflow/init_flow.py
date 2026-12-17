"""070 项目与版本初始化（受管试点，兼容新增；旧项目行为不变）。

- 项目名册：设备、Agent 主体、入口、受限凭据引用、能力、默认分工、配置修订；
  名称/颜色/设备不授予职责。保存按配置修订乐观并发，重放同状态不增修订。
- 版本委派：第一灯前把默认分工或显式指派固定为本版委派修订（主体、职责、入口、
  项目修订、来源、时间）；配置变更只影响后续新建版本，单版覆盖只影响该版。
- 收件演练：演示件 A→B→A 回执，不点灯、不占版本号；事件表保留历史作者。
- 受管试点边界：仅 enabled 的试点项目在创建/更新版本与推进灯时校验有效委派、
  当前执行主体与凭据；旧项目沿用 board@5 原判定。
- 写请求全部经 write_service.run_write 落 write_audit；凭据明文绝不入库/回显。
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import version_stage
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
ISOLATION_STATES = frozenset({"unverified", "user_declared", "shared", "verified"})
ROLE_LABELS = {"dev": "开发", "test": "验收"}
AGENT_ROLE_ALIASES = {
    "dev": "dev",
    "test": "test",
    "开发": "dev",
    "测试": "test",
}
NODE_ROLES = {
    "plan": "dev",
    "test_design": "dev",
    "dev": "dev",
    "dev_accept": "dev",
    "test": "test",
    "test_accept": "test",
}
ALLOWED_SETTINGS = frozenset({"coordinator", "archive", "test_site"})
PROJECT_PAYLOAD_KEYS = frozenset({
    "expected_revision", "agents", "devices", "entries", "isolation",
    "defaults", "settings", "managed_pilot", "operation_id",
})
VERSION_PAYLOAD_KEYS = frozenset({
    "version_id", "dev_agent", "dev_entry", "test_agent", "test_entry",
    "use_defaults", "expected_revision", "base_project_revision", "operation_id",
})
DRILL_SEND_KEYS = frozenset({
    "from_agent", "to_agent", "from_entry", "to_entry", "piece", "operation_id",
})


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def is_ipv4(value: object) -> bool:
    """点分十进制 IPv4，逐段 0–255；只接受标准四段形式。"""
    if not isinstance(value, str):
        return False
    parts = value.split(".")
    return len(parts) == 4 and all(
        part.isdigit() and 0 <= int(part) <= 255 for part in parts
    )


def _loads(raw: object, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(str(raw))
    except (TypeError, ValueError):
        return default


def _dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _require_key(caller, project_id: str, purpose: str) -> str:
    """受管初始化写入必须使用有效 API Key（首次管理授权来自项目外渠道）。"""
    if caller is None or caller.key_id is None or caller.auth_mode != "key":
        raise WriteError(
            f"{purpose}需要有效 API Key：受管初始化不接受旧 X-Agent-Id 标签"
            "（管理授权来自项目外已有渠道）"
        )
    if caller.project_id and caller.project_id != project_id:
        raise WriteError(f"该凭据属于项目 {caller.project_id}，不能用于项目 {project_id}")
    if caller.scope is not None and "*" not in caller.scope and "init" not in caller.scope:
        raise WriteError("该凭据的有效范围不含初始化写操作（需要 scope 含 init）")
    return caller.subject_id or caller.actor


def _project_exists(conn: sqlite3.Connection, project_id: str) -> None:
    row = conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise WriteError(f"项目不存在：{project_id}")


def _load_state(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM project_inits WHERE project_id = ?", (project_id,)
    ).fetchone()
    if row is None:
        return {
            "exists": False,
            "project_id": project_id,
            "config_revision": 0,
            "managed_pilot": False,
            "agents": [],
            "devices": [],
            "entries": [],
            "isolation": [],
            "defaults": {},
            "settings": {},
            "updated_at": None,
            "updated_by": None,
        }
    return {
        "exists": True,
        "project_id": project_id,
        "config_revision": int(row["config_revision"]),
        "managed_pilot": bool(row["managed_pilot"]),
        "agents": _loads(row["agents"], []),
        "devices": _loads(row["devices"], []),
        "entries": _loads(row["entries"], []),
        "isolation": _loads(row["isolation"], []),
        "defaults": _loads(row["defaults"], {}),
        "settings": _loads(row["settings"], {}),
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
    }


def _drills(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM init_drills WHERE project_id = ? ORDER BY created_at, id",
        (project_id,),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append({
            "id": row["id"],
            "project_id": row["project_id"],
            "from_agent": row["from_agent"],
            "to_agent": row["to_agent"],
            "from_entry": row["from_entry"],
            "to_entry": row["to_entry"],
            "piece": _loads(row["piece"], None),
            "status": row["status"],
            "claimed_by": row["claimed_by"],
            "claimed_entry": row["claimed_entry"],
            "claimed_key_id": row["claimed_key_id"],
            "claimed_at": row["claimed_at"],
            "response": _loads(row["response"], None),
            "responded_at": row["responded_at"],
            "acknowledged_at": row["acknowledged_at"],
            "created_at": row["created_at"],
            "created_by": row["created_by"],
        })
    return out


def _drill_events(conn: sqlite3.Connection, drill_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM init_drill_events WHERE drill_id = ? ORDER BY id", (drill_id,)
    ).fetchall()
    return [
        {
            "kind": row["kind"],
            "subject_id": row["subject_id"],
            "entry_id": row["entry_id"],
            "key_id": row["key_id"],
            "detail": _loads(row["detail"], row["detail"]),
            "at": row["created_at"],
        }
        for row in rows
    ]


def _add_event(
    conn: sqlite3.Connection,
    drill_id: str,
    kind: str,
    *,
    subject_id: str,
    entry_id: str | None,
    key_id: str | None,
    detail: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO init_drill_events"
        " (drill_id, kind, subject_id, entry_id, key_id, detail, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            drill_id, kind, subject_id, entry_id, key_id,
            json.dumps(detail or {}, ensure_ascii=False), _now(),
        ),
    )


def _verified_entries(drills: list[dict[str, Any]]) -> set[str]:
    """已联测入口：存在完成（acknowledged）的演练，入口在收发两端任一侧。"""
    verified: set[str] = set()
    for drill in drills:
        if drill["status"] == "acknowledged":
            verified.add(drill["from_entry"])
            verified.add(drill["to_entry"])
    return verified


def _entry_verification(entry: dict, verified: set[str]) -> str:
    if not entry.get("active", True):
        return "invalid"
    return "verified" if entry["id"] in verified else "not_drilled"


def _connectivity_view(
    conn: sqlite3.Connection,
    project_id: str,
    state: dict[str, Any],
) -> tuple[list[dict[str, Any]], set[str]]:
    """当前连通性记录视图：最新一条按Agent/Key/入口归组，并返回仍有效的入口。

    只有项目匹配、Key未吊销且属于该Agent、入口启用并与当前设备一致时，
    连通性记录才有效；旧演练的 verified 集合另行兼容并入。
    """
    rows = conn.execute(
        "SELECT id, project_id, agent_id, key_id, entry_id, device_id, checked_at"
        " FROM init_connectivity_checks WHERE project_id = ? ORDER BY id",
        (project_id,),
    ).fetchall()
    if not rows:
        return [], set()
    key_ids = sorted({row["key_id"] for row in rows})
    placeholders = ",".join("?" for _ in key_ids)
    keys = {
        row["id"]: row
        for row in conn.execute(
            "SELECT id, project_id, subject_id, revoked_at FROM api_keys"
            f" WHERE id IN ({placeholders})",
            key_ids,
        ).fetchall()
    }
    agents_by_id = {agent["id"]: agent for agent in state["agents"]}
    entries_by_id = {entry["id"]: entry for entry in state["entries"]}
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    valid_entries: set[str] = set()
    for row in rows:
        agent = agents_by_id.get(row["agent_id"])
        entry = entries_by_id.get(row["entry_id"])
        key = keys.get(row["key_id"])
        valid = bool(
            key is not None
            and key["project_id"] == project_id
            and key["subject_id"] == row["agent_id"]
            and not key["revoked_at"]
            and agent is not None
            and entry is not None
            and entry.get("agent_id") == row["agent_id"]
            and entry.get("active", True)
            and entry.get("credential_ref") == row["key_id"]
            and entry.get("device_id")
            and entry.get("device_id") == row["device_id"]
            and agent.get("device_id") == row["device_id"]
        )
        item = {
            "id": row["id"],
            "agent_id": row["agent_id"],
            "key_id": row["key_id"],
            "entry_id": row["entry_id"],
            "device_id": row["device_id"],
            "checked_at": row["checked_at"],
            "valid": valid,
        }
        latest[(row["agent_id"], row["key_id"], row["entry_id"])] = item
        if valid:
            valid_entries.add(row["entry_id"])
    return list(latest.values()), valid_entries


def _agent_has_connectivity_proof(
    conn: sqlite3.Connection,
    project_id: str,
    state: dict[str, Any],
    agent_id: str,
    *,
    include_legacy_drills: bool = True,
) -> bool:
    """Agent是否已有当前联测证明：新连通性记录或旧已确认演练。"""
    _, connectivity_entries = _connectivity_view(conn, project_id, state)
    legacy_entries = (
        _verified_entries(_drills(conn, project_id)) if include_legacy_drills else set()
    )
    active_entries = {
        entry["id"]
        for entry in state["entries"]
        if entry.get("agent_id") == agent_id and entry.get("active", True)
    }
    return bool(active_entries & (connectivity_entries | legacy_entries))


def _isolation_view(state: dict, verified: set[str]) -> list[dict[str, Any]]:
    entries = {e["id"]: e for e in state["entries"]}
    records = {item.get("entry_id"): item for item in state["isolation"]}
    out: list[dict[str, Any]] = []
    for entry_id, entry in entries.items():
        rec = records.get(entry_id)
        if rec is None:
            continue
        credential = rec.get("credential", "unverified")
        process = rec.get("process", "unverified")
        data = rec.get("data", "unverified")
        out.append({
            "entry_id": entry_id,
            "agent_id": entry.get("agent_id"),
            "credential": credential,
            "process": process,
            "data": data,
            "basis": rec.get("basis"),
            "independent_proven": (
                credential == "verified" and process == "verified" and data == "verified"
            ),
            "entry_verification": _entry_verification(entry, verified),
        })
    return out


def _defaults_valid(entry_by_id: dict[str, dict], agents_by_id: dict[str, dict],
                    defaults: dict, role: str) -> tuple[str | None, str | None, str | None]:
    item = defaults.get(role) if isinstance(defaults, dict) else None
    if not isinstance(item, dict):
        return None, None, f"缺少{R0(role)}默认责任"
    agent = item.get("agent_id")
    entry_id = item.get("entry_id")
    if not agent or not entry_id:
        return None, None, f"缺少{R0(role)}默认责任"
    entry = entry_by_id.get(entry_id)
    if agent not in agents_by_id or entry is None or entry.get("agent_id") != agent:
        return agent, entry_id, f"{R0(role)}默认入口/主体无效"
    return agent, entry_id, None


def R0(role: str) -> str:
    return ROLE_LABELS.get(role, role)


def _project_readiness(
    state: dict[str, Any], drills: list[dict[str, Any]], verified: set[str]
) -> dict[str, Any]:
    agents_by_id = {a["id"]: a for a in state["agents"]}
    entries_by_id = {e["id"]: e for e in state["entries"]}
    defaults = state.get("defaults") or {}
    problems: list[str] = []
    if not state.get("exists"):
        problems.append("项目尚未初始化")
    path_states: dict[str, dict[str, Any]] = {}
    resolved: dict[str, tuple[str | None, str | None]] = {}
    for role in ("dev", "test"):
        agent, entry_id, problem = _defaults_valid(entries_by_id, agents_by_id, defaults, role)
        resolved[role] = (agent, entry_id)
        if problem:
            path_states[role] = {"state": "未编组", "agent_id": agent, "entry_id": entry_id}
            continue
        entry = entries_by_id[entry_id]
        if not entry.get("active", True):
            path_states[role] = {"state": "授权无效", "agent_id": agent, "entry_id": entry_id}
        elif entry_id not in verified:
            path_states[role] = {"state": "未联测", "agent_id": agent, "entry_id": entry_id}
        else:
            claimed = any(
                d["status"] in ("claimed", "responded")
                and d["claimed_by"] == agent
                and d["claimed_entry"] == entry_id
                for d in drills
            )
            state_label = "已接手" if claimed else "等待启动"
            path_states[role] = {
                "state": state_label, "agent_id": agent, "entry_id": entry_id,
            }
    dev_agent, dev_entry = resolved["dev"]
    test_agent, test_entry = resolved["test"]
    drill_ok = any(
        d["status"] == "acknowledged"
        and {d["from_agent"], d["to_agent"]} == {dev_agent, test_agent}
        and {d["from_entry"], d["to_entry"]} == {dev_entry, test_entry}
        for d in drills
    ) if (dev_agent and test_agent and dev_agent != test_agent) else False
    return {
        "topology_complete": not problems,
        "problems": problems,
        "defaults_resolved": {
            "dev": {"agent_id": dev_agent, "entry_id": dev_entry},
            "test": {"agent_id": test_agent, "entry_id": test_entry},
        },
        "paths": path_states,
        "drill_completed": drill_ok,
    }


def _normalize_agents(raw: object) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise WriteError("agents 必须是数组")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise WriteError("agents 的每一项必须是对象")
        agent_id = item.get("id")
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise WriteError("agents 每项必须有非空 id（稳定主体标识）")
        agent_id = agent_id.strip()
        if agent_id in seen:
            raise WriteError(f"agents 的 id 重复：{agent_id}")
        seen.add(agent_id)
        name = item.get("name")
        if name is not None and not isinstance(name, str):
            raise WriteError(f"agent {agent_id} 的 name 必须是字符串")
        caps = item.get("capabilities") or []
        if not isinstance(caps, list) or any(not isinstance(c, str) for c in caps):
            raise WriteError(f"agent {agent_id} 的 capabilities 必须是字符串数组")
        role_raw = item.get("role")
        if role_raw is not None:
            if not isinstance(role_raw, str) or role_raw not in AGENT_ROLE_ALIASES:
                raise WriteError(f"agent {agent_id} 的 role 只能是开发或测试")
            role = AGENT_ROLE_ALIASES[role_raw]
        else:
            role = None
        device_id = item.get("device_id")
        if device_id is not None:
            if not isinstance(device_id, str) or not device_id.strip():
                raise WriteError(f"agent {agent_id} 的 device_id 必须是非空字符串或省略")
            device_id = device_id.strip()
        rec = {
            "id": agent_id,
            "name": (name or agent_id).strip(),
            "capabilities": sorted(dict.fromkeys(caps)),
        }
        if role is not None:
            rec["role"] = role
        if device_id is not None:
            rec["device_id"] = device_id
        out.append(rec)
    return out


def _normalize_devices(raw: object) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise WriteError("devices 必须是数组")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    seen_ips: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise WriteError("devices 的每一项必须是对象")
        device_id = item.get("id")
        if not isinstance(device_id, str) or not device_id.strip():
            raise WriteError("devices 每项必须有非空 id")
        device_id = device_id.strip()
        if device_id in seen:
            raise WriteError(f"devices 的 id 重复：{device_id}")
        seen.add(device_id)
        name = item.get("name")
        if name is not None and not isinstance(name, str):
            raise WriteError(f"device {device_id} 的 name 必须是字符串")
        ip = item.get("ip")
        if ip is not None:
            if not is_ipv4(ip):
                raise WriteError(f"device {device_id} 的 ip 必须是合法 IPv4 地址")
            if ip in seen_ips:
                raise WriteError(f"设备 IP 重复：{ip}")
            seen_ips.add(ip)
        rec = {"id": device_id, "name": (name or device_id).strip()}
        if ip is not None:
            rec["ip"] = ip
        out.append(rec)
    return out


def _normalize_entries(
    raw: object, agents: list[dict], devices: list[dict]
) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise WriteError("entries 必须是数组")
    agent_ids = {a["id"] for a in agents}
    device_ids = {d["id"] for d in devices}
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise WriteError("entries 的每一项必须是对象")
        entry_id = item.get("id")
        if not isinstance(entry_id, str) or not entry_id.strip():
            raise WriteError("entries 每项必须有非空 id")
        entry_id = entry_id.strip()
        if entry_id in seen:
            raise WriteError(f"entries 的 id 重复：{entry_id}")
        seen.add(entry_id)
        device_id = item.get("device_id")
        agent_id = item.get("agent_id")
        if device_id not in device_ids:
            raise WriteError(f"入口 {entry_id} 引用的设备不存在：{device_id}")
        if agent_id not in agent_ids:
            raise WriteError(f"入口 {entry_id} 引用的主体不存在：{agent_id}")
        credential_ref = item.get("credential_ref")
        if credential_ref is not None:
            if not isinstance(credential_ref, str) or not credential_ref.strip():
                raise WriteError(f"入口 {entry_id} 的 credential_ref 必须是非空引用字符串")
            if credential_ref.strip().startswith("tfk_"):
                raise WriteError(
                    f"入口 {entry_id} 只能保存受限凭据引用，禁止保存密钥明文"
                )
        caps = item.get("capabilities") or []
        if not isinstance(caps, list) or any(not isinstance(c, str) for c in caps):
            raise WriteError(f"入口 {entry_id} 的 capabilities 必须是字符串数组")
        active = item.get("active", True)
        if not isinstance(active, bool):
            raise WriteError(f"入口 {entry_id} 的 active 必须是布尔值")
        receive_mode = item.get("receive_mode") or "manual"
        if not isinstance(receive_mode, str):
            raise WriteError(f"入口 {entry_id} 的 receive_mode 必须是字符串")
        out.append({
            "id": entry_id,
            "device_id": device_id,
            "agent_id": agent_id,
            "receive_mode": receive_mode,
            "credential_ref": credential_ref.strip() if isinstance(credential_ref, str) else None,
            "capabilities": sorted(dict.fromkeys(caps)),
            "active": active,
        })
    return out


def _normalize_isolation(raw: object, entries: list[dict]) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise WriteError("isolation 必须是数组")
    entry_ids = {e["id"] for e in entries}
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise WriteError("isolation 的每一项必须是对象")
        entry_id = item.get("entry_id")
        if entry_id not in entry_ids:
            raise WriteError(f"isolation 引用的入口不存在：{entry_id}")
        if entry_id in seen:
            raise WriteError(f"isolation 的 entry_id 重复：{entry_id}")
        seen.add(entry_id)
        for key in ("credential", "process", "data"):
            value = item.get(key)
            if value not in ISOLATION_STATES:
                raise WriteError(
                    f"isolation.{key} 只能是 {sorted(ISOLATION_STATES)} 之一，当前 {value!r}"
                )
        basis = item.get("basis")
        if basis is not None and not isinstance(basis, str):
            raise WriteError("isolation.basis 必须是字符串")
        out.append({
            "entry_id": entry_id,
            "credential": item["credential"],
            "process": item["process"],
            "data": item["data"],
            "basis": basis or "",
        })
    return out


def _normalize_defaults(
    raw: object, agents: list[dict], entries: list[dict], fallback: dict
) -> dict[str, Any]:
    if raw is None:
        return dict(fallback or {})
    if not isinstance(raw, dict):
        raise WriteError("defaults 必须是对象")
    unknown = sorted(set(raw) - {"dev", "test"})
    if unknown:
        raise WriteError(f"defaults 含未知职责键：{unknown}")
    agent_ids = {a["id"] for a in agents}
    entry_by_id = {e["id"]: e for e in entries}
    out: dict[str, Any] = {}
    for role in ("dev", "test"):
        item = raw.get(role)
        if item is None:
            out[role] = None
            continue
        if not isinstance(item, dict):
            raise WriteError(f"defaults.{role} 必须是对象或 null")
        agent_id = item.get("agent_id")
        entry_id = item.get("entry_id")
        if not isinstance(agent_id, str) or not isinstance(entry_id, str):
            raise WriteError(f"defaults.{role} 需要 agent_id 与 entry_id")
        if agent_id not in agent_ids:
            raise WriteError(f"defaults.{role} 引用的主体不存在：{agent_id}")
        entry = entry_by_id.get(entry_id)
        if entry is None or entry.get("agent_id") != agent_id:
            raise WriteError(f"defaults.{role} 引用的入口与主体不匹配：{entry_id}")
        if not entry.get("active", True):
            raise WriteError(f"defaults.{role} 不能选已停用入口：{entry_id}")
        out[role] = {"agent_id": agent_id, "entry_id": entry_id}
    return out


def _normalize_settings(raw: object, fallback: dict) -> dict[str, str]:
    if raw is None:
        return dict(fallback or {})
    if not isinstance(raw, dict):
        raise WriteError("settings 必须是对象")
    unknown = sorted(set(raw) - ALLOWED_SETTINGS)
    if unknown:
        raise WriteError(f"settings 含未知键：{unknown}（只允许 {sorted(ALLOWED_SETTINGS)}）")
    out: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(value, str):
            raise WriteError(f"settings.{key} 必须是字符串")
        out[key] = value
    return out


def _semantic_state(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "managed_pilot": bool(state["managed_pilot"]),
        "agents": sorted(state["agents"], key=lambda item: item["id"]),
        "devices": sorted(state["devices"], key=lambda item: item["id"]),
        "entries": sorted(state["entries"], key=lambda item: item["id"]),
        "isolation": sorted(state["isolation"], key=lambda item: item["entry_id"]),
        "defaults": state.get("defaults") or {},
        "settings": state.get("settings") or {},
    }


def _check_operation(
    conn: sqlite3.Connection, project_id: str, operation_id: object, action: str
) -> dict[str, Any] | None:
    if operation_id is None:
        return None
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise WriteError("operation_id 必须是非空字符串")
    row = conn.execute(
        "SELECT action, result FROM init_operations"
        " WHERE project_id = ? AND operation_id = ?",
        (project_id, operation_id),
    ).fetchone()
    if row is None:
        return None
    if row["action"] != action:
        raise WriteError(f"operation_id 已用于其他动作：{action}")
    return _loads(row["result"], {})


def _store_operation(
    conn: sqlite3.Connection, project_id: str, operation_id: object,
    action: str, result: dict[str, Any],
) -> None:
    if not operation_id:
        return
    conn.execute(
        "INSERT OR REPLACE INTO init_operations"
        " (project_id, operation_id, action, result, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (project_id, str(operation_id), action, _dumps(result), _now()),
    )


def save_project_init(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any],
    *,
    caller,
) -> dict[str, Any]:
    """保存项目初始化（名册、拓扑、默认分工、隔离披露、试点开关）。"""
    _project_exists(conn, project_id)
    subject = _require_key(caller, project_id, "项目初始化写入")
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - PROJECT_PAYLOAD_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    action = "init.project.save"
    replay = _check_operation(conn, project_id, body.get("operation_id"), action)
    if replay is not None:
        return replay

    current = _load_state(conn, project_id)
    expected = body.get("expected_revision")
    if current["exists"]:
        if expected is None:
            raise WriteError("保存已有项目初始化必须带 expected_revision（核对配置修订）")
        if isinstance(expected, bool) or not isinstance(expected, int):
            raise WriteError("expected_revision 必须是整数")
        if expected != current["config_revision"]:
            raise WriteError(
                f"项目配置修订冲突：当前是 {current['config_revision']}，提交基于 {expected}；"
                "请重新读取最新配置后再提交"
            )
    elif expected not in (None, 0):
        raise WriteError(f"项目尚未初始化，expected_revision 应为 0 或省略，当前 {expected}")

    agents = (
        _normalize_agents(body["agents"]) if "agents" in body else current["agents"]
    )
    devices = (
        _normalize_devices(body["devices"]) if "devices" in body else current["devices"]
    )
    entries = (
        _normalize_entries(body["entries"], agents, devices)
        if "entries" in body
        else current["entries"]
    )
    # 改了名册后仍要保证旧条目引用有效（缺省时沿用已存列表）
    if "agents" in body or "devices" in body or "entries" in body:
        entries = _normalize_entries(entries, agents, devices)
    device_ids = {device["id"] for device in devices}
    for agent in agents:
        bound_device = agent.get("device_id")
        if not bound_device:
            raise WriteError(f"P1：agent {agent['id']} 缺少设备归属")
        if bound_device not in device_ids:
            raise WriteError(
                f"agent {agent['id']} 的所属设备不存在：{bound_device}"
            )
    isolation = (
        _normalize_isolation(body["isolation"], entries)
        if "isolation" in body
        else current["isolation"]
    )
    if "isolation" in body or "entries" in body:
        isolation = _normalize_isolation(isolation, entries)
    defaults = _normalize_defaults(
        body.get("defaults") if "defaults" in body else current.get("defaults"),
        agents, entries, current.get("defaults") or {},
    )
    settings = _normalize_settings(
        body.get("settings") if "settings" in body else current.get("settings"),
        current.get("settings") or {},
    )
    # P2：新项目开启受管试点不依赖项目默认对或联测。
    managed = body.get("managed_pilot", current["managed_pilot"])
    if not isinstance(managed, bool):
        raise WriteError("managed_pilot 必须是布尔值")

    new_state = {
        "managed_pilot": managed,
        "agents": agents,
        "devices": devices,
        "entries": entries,
        "isolation": isolation,
        "defaults": defaults,
        "settings": settings,
    }
    # 默认开发/验收不能是同一主体（即使未启用试点也直接拒绝）
    if defaults.get("dev") and defaults.get("test"):
        if defaults["dev"]["agent_id"] == defaults["test"]["agent_id"]:
            raise WriteError("默认开发与默认验收必须是不同主体：同一主体不得同版自验")

    if current["exists"] and _semantic_state(current) == _semantic_state(new_state):
        result = {
            "project_id": project_id,
            "revision": current["config_revision"],
            "changed": False,
            "managed_pilot": current["managed_pilot"],
        }
        _store_operation(conn, project_id, body.get("operation_id"), action, result)
        return result

    new_revision = current["config_revision"] + 1 if not current["exists"] else current["config_revision"] + 1
    now = _now()
    conn.execute(
        "INSERT INTO project_inits"
        " (project_id, config_revision, managed_pilot, agents, devices, entries,"
        "  isolation, defaults, settings, updated_at, updated_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(project_id) DO UPDATE SET"
        " config_revision = excluded.config_revision,"
        " managed_pilot = excluded.managed_pilot,"
        " agents = excluded.agents, devices = excluded.devices,"
        " entries = excluded.entries, isolation = excluded.isolation,"
        " defaults = excluded.defaults, settings = excluded.settings,"
        " updated_at = excluded.updated_at, updated_by = excluded.updated_by",
        (
            project_id, new_revision, int(managed), _dumps(agents),
            _dumps(devices), _dumps(entries), _dumps(isolation),
            _dumps(defaults), _dumps(settings), now, subject,
        ),
    )
    result = {
        "project_id": project_id,
        "revision": new_revision,
        "changed": True,
        "managed_pilot": managed,
    }
    _store_operation(conn, project_id, body.get("operation_id"), action, result)
    return result


def _version_id_exists(conn: sqlite3.Connection, project_id: str, version_id: str) -> bool:
    tables = conn.execute(
        "SELECT id FROM tables WHERE project_id = ?", (project_id,)
    ).fetchall()
    for table in tables:
        fields = version_stage._table_fields(conn, table["id"])
        if version_stage.stage_nodes(fields) is None:
            continue
        row = conn.execute(
            "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?",
            (table["id"], version_id),
        ).fetchone()
        if row is not None:
            return True
    return False


def _contributions(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> list[str]:
    rows = conn.execute(
        "SELECT subject_id FROM version_contributions"
        " WHERE project_id = ? AND version_id = ? AND role = 'dev'"
        " ORDER BY subject_id",
        (project_id, version_id),
    ).fetchall()
    return [row["subject_id"] for row in rows]


def _record_contribution(
    conn: sqlite3.Connection, project_id: str, version_id: str, subject_id: str
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO version_contributions"
        " (project_id, version_id, subject_id, role, created_at)"
        " VALUES (?, ?, ?, 'dev', ?)",
        (project_id, version_id, subject_id, _now()),
    )


def _latest_delegation(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM version_delegations"
        " WHERE project_id = ? AND version_id = ?"
        " ORDER BY revision DESC LIMIT 1",
        (project_id, version_id),
    ).fetchone()
    if row is None:
        return None
    return {
        "revision": int(row["revision"]),
        "dev_agent": row["dev_agent"],
        "dev_entry": row["dev_entry"],
        "test_agent": row["test_agent"],
        "test_entry": row["test_entry"],
        "project_revision": int(row["project_revision"]),
        "source": row["source"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
    }


def _delegation_state(
    state: dict[str, Any],
    drills: list[dict[str, Any]],
    verified: set[str],
    row: dict[str, Any] | None,
    contributors: set[str],
) -> dict[str, Any]:
    if row is None:
        return {
            "status": "uninitialized",
            "problems": ["版本尚未初始化分工"],
            "roles": {},
            "first_work": None,
        }
    agents_by_id = {a["id"]: a for a in state["agents"]}
    entries_by_id = {e["id"]: e for e in state["entries"]}
    problems: list[str] = []
    roles: dict[str, dict[str, Any]] = {}
    missing = False
    invalid = False
    unverified = False
    conflict = False
    # 083：新版本由开发Agent创建，只写开发责任；测试责任由后续场景选择。
    # source=creator 且测试责任尚未写入时，允许前四灯以开发责任推进。
    test_optional = (
        row.get("source") == "creator"
        and not row.get("test_agent")
        and not row.get("test_entry")
    )
    for role in ("dev", "test"):
        agent_id = row.get(f"{role}_agent")
        entry_id = row.get(f"{role}_entry")
        if not agent_id or not entry_id:
            if role == "test" and test_optional:
                roles[role] = {"agent_id": None, "entry_id": None, "state": "待选择"}
                continue
            missing = True
            problems.append(f"缺少{R0(role)}责任")
            roles[role] = {"agent_id": agent_id, "entry_id": entry_id, "state": "未编组"}
            continue
        entry = entries_by_id.get(entry_id)
        if agent_id not in agents_by_id or entry is None or entry.get("agent_id") != agent_id:
            invalid = True
            problems.append(f"{R0(role)}入口/主体无效或已停用，版本需接替")
            roles[role] = {"agent_id": agent_id, "entry_id": entry_id, "state": "授权无效"}
            continue
        if not entry.get("active", True):
            invalid = True
            problems.append(f"{R0(role)}入口已停用，版本需接替")
            roles[role] = {"agent_id": agent_id, "entry_id": entry_id, "state": "需接替"}
            continue
        if entry_id not in verified:
            unverified = True
            problems.append(f"{R0(role)}入口未联测")
            roles[role] = {"agent_id": agent_id, "entry_id": entry_id, "state": "未联测"}
            continue
        claimed = any(
            d["status"] in ("claimed", "responded")
            and d["claimed_by"] == agent_id
            and d["claimed_entry"] == entry_id
            for d in drills
        )
        roles[role] = {
            "agent_id": agent_id,
            "entry_id": entry_id,
            "state": "已接手" if claimed else "等待启动",
        }
    dev_agent, test_agent = row.get("dev_agent"), row.get("test_agent")
    if dev_agent and test_agent and dev_agent == test_agent:
        conflict = True
        problems.append("开发与验收为同一主体：同一交付两域必须分属不同主体")
    if test_agent and test_agent in contributors:
        conflict = True
        problems.append(f"验收主体 {test_agent} 已参与本版开发贡献，禁止同版自验")
    if missing:
        status = "incomplete"
    elif invalid:
        status = "needs_replacement"
    elif conflict:
        status = "conflict"
    elif unverified:
        status = "unverified"
    elif test_optional:
        status = "dev_ready"
    else:
        status = "effective"
    first_work = None
    if status in ("effective", "dev_ready"):
        first_work = {
            "role": "dev",
            "agent_id": dev_agent,
            "entry_id": row.get("dev_entry"),
        }
    return {
        "status": status,
        "problems": problems,
        "roles": roles,
        "first_work": first_work,
    }


def project_view(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    """只读项目初始化视图：名册、拓扑、隔离披露、演练、版本委派与开工原因。"""
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return None
    state = _load_state(conn, project_id)
    drills = _drills(conn, project_id)
    connectivity, connectivity_entries = _connectivity_view(conn, project_id, state)
    verified = _verified_entries(drills) | connectivity_entries
    entries_out = []
    iso_by_entry = {item.get("entry_id"): item for item in state["isolation"]}
    for entry in state["entries"]:
        rec = iso_by_entry.get(entry["id"])
        entries_out.append({
            **entry,
            "verification": _entry_verification(entry, verified),
            "isolation": rec,
        })
    versions: dict[str, Any] = {}
    version_ids = [
        row["version_id"]
        for row in conn.execute(
            "SELECT DISTINCT version_id FROM version_delegations"
            " WHERE project_id = ? ORDER BY version_id",
            (project_id,),
        ).fetchall()
    ]
    for version_id in version_ids:
        row = _latest_delegation(conn, project_id, version_id)
        contributors = set(_contributions(conn, project_id, version_id))
        computed = _delegation_state(state, drills, verified, row, contributors)
        versions[version_id] = {
            **(row or {}),
            **computed,
            "contributions": sorted(contributors),
        }
    return {
        "project_id": project_id,
        "initialized": state["exists"],
        "config_revision": state["config_revision"],
        "managed_pilot": state["managed_pilot"],
        "agents": state["agents"],
        "devices": state["devices"],
        "entries": entries_out,
        "isolation": _isolation_view(state, verified),
        "defaults": state.get("defaults") or {},
        "settings": state.get("settings") or {},
        "connectivity": connectivity,
        "readiness": _project_readiness(state, drills, verified),
        "drills": [{**d, "events": _drill_events(conn, d["id"])} for d in drills],
        "versions": versions,
        "updated_at": state["updated_at"],
        "updated_by": state["updated_by"],
    }


def record_connectivity_check(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any],
    *,
    caller,
) -> dict[str, Any]:
    """记录一次Agent→TF平台连通性校验；Agent用自身项目Key发起。"""
    _project_exists(conn, project_id)
    if (
        caller is None
        or caller.key_id is None
        or caller.auth_mode != "key"
        or caller.project_id != project_id
    ):
        raise WriteError("P6：连通性校验必须由Agent自己的项目Key发起")
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"entry_id"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    state = _load_state(conn, project_id)
    agent_id = caller.subject_id
    agent = next(
        (item for item in state["agents"] if item.get("id") == agent_id),
        None,
    )
    if not isinstance(agent_id, str) or agent is None:
        raise WriteError("P6：当前API Key没有对应的项目Agent")
    active_entries = [
        entry
        for entry in state["entries"]
        if entry.get("agent_id") == agent_id and entry.get("active", True)
    ]
    requested = body.get("entry_id")
    if requested is not None:
        if not isinstance(requested, str) or not requested.strip():
            raise WriteError("entry_id 必须是非空字符串")
        entry = next((item for item in active_entries if item["id"] == requested), None)
        if entry is None:
            raise WriteError("所选入口不属于当前Agent或已停用")
    else:
        if len(active_entries) == 1:
            entry = active_entries[0]
        elif not active_entries:
            raise WriteError("当前Agent没有有效入口，无法完成连通性校验")
        else:
            raise WriteError("当前Agent有多个有效入口，请用 entry_id 明确选择")
    if entry.get("credential_ref") != caller.key_id:
        raise WriteError("P6：当前项目Key未绑定到所选入口")
    device_id = entry.get("device_id")
    if not device_id or agent.get("device_id") != device_id:
        raise WriteError("P6：当前Agent、入口与设备归属不一致")
    checked_at = _now()
    cursor = conn.execute(
        "INSERT INTO init_connectivity_checks"
        " (project_id, agent_id, key_id, entry_id, device_id, checked_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (project_id, agent_id, caller.key_id, entry["id"], device_id, checked_at),
    )
    return {
        "check_id": cursor.lastrowid,
        "project_id": project_id,
        "agent_id": agent_id,
        "key_id": caller.key_id,
        "entry_id": entry["id"],
        "device_id": device_id,
        "checked_at": checked_at,
    }


def save_version_init(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any],
    *,
    caller,
) -> dict[str, Any]:
    """保存某版本的委派修订：解析默认分工或显式指派，并按修订回读。"""
    _project_exists(conn, project_id)
    subject = _require_key(caller, project_id, "版本初始化写入")
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - VERSION_PAYLOAD_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    version_id = body.get("version_id")
    if not isinstance(version_id, str) or not version_id.strip():
        raise WriteError("version_id 必须是非空字符串")
    version_id = version_id.strip()
    action = "init.version.save"
    replay = _check_operation(conn, project_id, body.get("operation_id"), action)
    if replay is not None:
        return replay
    from . import delivery_flow

    delivery_flow.reject_version_change(conn, project_id, version_id)

    state = _load_state(conn, project_id)
    if not state["exists"]:
        raise WriteError("项目尚未初始化：先完成项目初始化（项目名册与默认分工）")
    if not _version_id_exists(conn, project_id, version_id):
        raise WriteError(f"版本不存在：{project_id}/{version_id}（先建立六灯全 todo 的版本草稿）")

    defaults = state.get("defaults") or {}
    use_defaults = body.get("use_defaults", True)
    if not isinstance(use_defaults, bool):
        raise WriteError("use_defaults 必须是布尔值")
    assigned: dict[str, tuple[str | None, str | None]] = {}
    entries_by_agent: dict[str, list[dict]] = {}
    for entry in state["entries"]:
        if entry.get("active", True):
            entries_by_agent.setdefault(entry["agent_id"], []).append(entry)
    for role in ("dev", "test"):
        agent_given = f"{role}_agent" in body
        entry_given = f"{role}_entry" in body
        agent_id = body.get(f"{role}_agent") if agent_given else None
        entry_id = body.get(f"{role}_entry") if entry_given else None
        if not agent_given and not entry_given and use_defaults:
            default = defaults.get(role)
            if isinstance(default, dict):
                agent_id = default.get("agent_id")
                entry_id = default.get("entry_id")
        if agent_given and not entry_given and agent_id:
            candidates = entries_by_agent.get(agent_id, [])
            if len(candidates) == 1:
                entry_id = candidates[0]["id"]
            elif len(candidates) > 1:
                raise WriteError(
                    f"主体 {agent_id} 有多个可用入口，请显式指定 {role}_entry"
                )
        if agent_id is not None and (not isinstance(agent_id, str) or not agent_id.strip()):
            raise WriteError(f"{role}_agent 必须是非空字符串或 null")
        if entry_id is not None and (not isinstance(entry_id, str) or not entry_id.strip()):
            raise WriteError(f"{role}_entry 必须是非空字符串或 null")
        assigned[role] = (agent_id.strip() if isinstance(agent_id, str) else None,
                          entry_id.strip() if isinstance(entry_id, str) else None)
    dev_agent, dev_entry = assigned["dev"]
    test_agent, test_entry = assigned["test"]

    agents_by_id = {a["id"]: a for a in state["agents"]}
    entries_by_id = {e["id"]: e for e in state["entries"]}
    for role, (agent_id, entry_id) in assigned.items():
        if agent_id is None and entry_id is None:
            continue
        if agent_id is None or entry_id is None:
            raise WriteError(f"{R0(role)}委派需要同时给出主体与入口")
        if agent_id not in agents_by_id:
            raise WriteError(f"{R0(role)}委派引用的主体不存在：{agent_id}")
        entry = entries_by_id.get(entry_id)
        if entry is None or entry.get("agent_id") != agent_id:
            raise WriteError(f"{R0(role)}委派引用的入口与主体不匹配：{entry_id}")
        if not entry.get("active", True):
            raise WriteError(f"{R0(role)}委派不能使用已停用入口：{entry_id}")
    if dev_agent and test_agent and dev_agent == test_agent:
        raise WriteError("开发与验收必须由不同主体承担：同一主体不得同版自验")

    latest = _latest_delegation(conn, project_id, version_id)
    current_revision = latest["revision"] if latest else 0
    contributors = set(_contributions(conn, project_id, version_id))
    if test_agent and test_agent in contributors:
        raise WriteError(
            f"主体 {test_agent} 已参与本版开发贡献，不得改为本版验收；请选其他合格主体"
        )
    expected = body.get("expected_revision")
    if latest is not None:
        if expected is None:
            raise WriteError("更新版本委派必须带 expected_revision（核对委派修订）")
        if isinstance(expected, bool) or not isinstance(expected, int):
            raise WriteError("expected_revision 必须是整数")
        if expected != current_revision:
            raise WriteError(
                f"版本委派修订冲突：当前是 {current_revision}，提交基于 {expected}；"
                "旧修订不得覆盖新分工，请重新预览差异"
            )
    elif expected not in (None, 0):
        raise WriteError(f"版本尚未初始化分工，expected_revision 应为 0 或省略，当前 {expected}")
    base_project_revision = body.get("base_project_revision")
    if base_project_revision is not None:
        if isinstance(base_project_revision, bool) or not isinstance(base_project_revision, int):
            raise WriteError("base_project_revision 必须是整数")
        if base_project_revision != state["config_revision"]:
            raise WriteError(
                f"项目配置已修订到 {state['config_revision']}，提交基于 {base_project_revision}；"
                "请重新预览差异后再提交"
            )

    if (
        latest is not None
        and latest["dev_agent"] == dev_agent
        and latest["dev_entry"] == dev_entry
        and latest["test_agent"] == test_agent
        and latest["test_entry"] == test_entry
        and latest["project_revision"] == state["config_revision"]
    ):
        drills = _drills(conn, project_id)
        verified = _verified_entries(drills)
        computed = _delegation_state(state, drills, verified, latest, contributors)
        result = {
            "version_id": version_id,
            "revision": latest["revision"],
            "changed": False,
            "delegation": {
                "dev_agent": dev_agent, "dev_entry": dev_entry,
                "test_agent": test_agent, "test_entry": test_entry,
                "project_revision": state["config_revision"],
                "source": latest["source"],
            },
            **computed,
        }
        _store_operation(conn, project_id, body.get("operation_id"), action, result)
        return result
    if latest is not None and (
        latest["dev_agent"] == dev_agent
        and latest["dev_entry"] == dev_entry
        and latest["test_agent"] == test_agent
        and latest["test_entry"] == test_entry
    ):
        # 职责完全相同但项目配置已修订：视为重复提交，保持同一有效委派与修订
        drills = _drills(conn, project_id)
        verified = _verified_entries(drills)
        computed = _delegation_state(state, drills, verified, latest, contributors)
        result = {
            "version_id": version_id,
            "revision": latest["revision"],
            "changed": False,
            "delegation": {
                "dev_agent": dev_agent, "dev_entry": dev_entry,
                "test_agent": test_agent, "test_entry": test_entry,
                "project_revision": latest["project_revision"],
                "source": latest["source"],
            },
            **computed,
        }
        _store_operation(conn, project_id, body.get("operation_id"), action, result)
        return result

    source = "explicit"
    if use_defaults:
        def_match = True
        for role, agent_id, entry_id in (
            ("dev", dev_agent, dev_entry), ("test", test_agent, test_entry)
        ):
            default = defaults.get(role) or {}
            if default.get("agent_id") != agent_id or default.get("entry_id") != entry_id:
                def_match = False
        if def_match and dev_agent and test_agent:
            source = "project_default"
    new_revision = current_revision + 1
    drills = _drills(conn, project_id)
    verified = _verified_entries(drills)
    new_row = {
        "revision": new_revision,
        "dev_agent": dev_agent,
        "dev_entry": dev_entry,
        "test_agent": test_agent,
        "test_entry": test_entry,
        "project_revision": state["config_revision"],
        "source": source,
        "created_at": _now(),
        "created_by": subject,
    }
    now = new_row["created_at"]
    conn.execute(
        "INSERT INTO version_delegations"
        " (project_id, version_id, revision, dev_agent, dev_entry,"
        "  test_agent, test_entry, project_revision, source, status,"
        "  created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id, version_id, new_revision, dev_agent, dev_entry,
            test_agent, test_entry, state["config_revision"], source, "effective",
            now, subject,
        ),
    )
    if dev_agent:
        _record_contribution(conn, project_id, version_id, dev_agent)
    computed = _delegation_state(
        state, drills, verified, new_row, set(_contributions(conn, project_id, version_id))
    )
    conn.execute(
        "UPDATE version_delegations SET status = ?"
        " WHERE project_id = ? AND version_id = ? AND revision = ?",
        (computed["status"], project_id, version_id, new_revision),
    )
    result = {
        "version_id": version_id,
        "revision": new_revision,
        "changed": True,
        "delegation": {
            "dev_agent": dev_agent, "dev_entry": dev_entry,
            "test_agent": test_agent, "test_entry": test_entry,
            "project_revision": state["config_revision"],
            "source": source,
        },
        **computed,
    }
    _store_operation(conn, project_id, body.get("operation_id"), action, result)
    # 071：版本委派生效时生成唯一开发首项待办（与本次保存同事务）。
    from . import work_flow

    work_flow.ensure_initial_work(conn, project_id, version_id)
    return result


# ---------- 收件演练 ----------

def _find_entry(state: dict, entry_id: str) -> dict | None:
    return next((e for e in state["entries"] if e["id"] == entry_id), None)


def send_drill(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    """发送演示件（A 发出后退出由 B 领取）。"""
    _project_exists(conn, project_id)
    subject = _require_key(caller, project_id, "收件演练")
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - DRILL_SEND_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    action = "init.drill.send"
    replay = _check_operation(conn, project_id, body.get("operation_id"), action)
    if replay is not None:
        return replay
    state = _load_state(conn, project_id)
    if not state["exists"]:
        raise WriteError("项目尚未初始化：先保存项目名册与默认分工")
    from_agent, to_agent = body.get("from_agent"), body.get("to_agent")
    from_entry, to_entry = body.get("from_entry"), body.get("to_entry")
    for name, value in (
        ("from_agent", from_agent), ("to_agent", to_agent),
        ("from_entry", from_entry), ("to_entry", to_entry),
    ):
        if not isinstance(value, str) or not value.strip():
            raise WriteError(f"{name} 必须是非空字符串")
    if subject != from_agent.strip():
        raise WriteError(
            f"演示件发送者必须是当前执行主体 {from_agent}，当前凭据主体为 {subject}"
        )
    fe, te = _find_entry(state, from_entry.strip()), _find_entry(state, to_entry.strip())
    if fe is None or not fe.get("active", True) or fe.get("agent_id") != from_agent.strip():
        raise WriteError(f"发送入口无效或不属于主体 {from_agent}")
    if te is None or not te.get("active", True) or te.get("agent_id") != to_agent.strip():
        raise WriteError(f"接收入口无效或不属于主体 {to_agent}")
    piece = body.get("piece")
    if piece is None:
        piece = {"nonce": secrets.token_hex(8), "note": "演示件"}
    drill_id = "drill-" + secrets.token_hex(4)
    while conn.execute(
        "SELECT 1 FROM init_drills WHERE id = ?", (drill_id,)
    ).fetchone():
        drill_id = "drill-" + secrets.token_hex(4)
    now = _now()
    conn.execute(
        "INSERT INTO init_drills"
        " (id, project_id, from_agent, to_agent, from_entry, to_entry,"
        "  piece, status, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 'sent', ?, ?)",
        (
            drill_id, project_id, from_agent.strip(), to_agent.strip(),
            from_entry.strip(), to_entry.strip(),
            json.dumps(piece, ensure_ascii=False), now, subject,
        ),
    )
    _add_event(
        conn, drill_id, "sent", subject_id=subject,
        entry_id=from_entry.strip(), key_id=caller.key_id,
        detail={"to_agent": to_agent.strip(), "to_entry": to_entry.strip()},
    )
    result = {"drill_id": drill_id, "status": "sent"}
    _store_operation(conn, project_id, body.get("operation_id"), action, result)
    return result


def _load_drill(conn: sqlite3.Connection, project_id: str, drill_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM init_drills WHERE id = ? AND project_id = ?",
        (drill_id, project_id),
    ).fetchone()
    if row is None:
        raise WriteError(f"演练记录不存在：{drill_id}")
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "from_agent": row["from_agent"],
        "to_agent": row["to_agent"],
        "from_entry": row["from_entry"],
        "to_entry": row["to_entry"],
        "piece": _loads(row["piece"], None),
        "status": row["status"],
        "claimed_by": row["claimed_by"],
        "claimed_entry": row["claimed_entry"],
        "claimed_key_id": row["claimed_key_id"],
        "claimed_at": row["claimed_at"],
        "response": _loads(row["response"], None),
        "responded_at": row["responded_at"],
        "acknowledged_at": row["acknowledged_at"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
    }


def claim_drill(
    conn: sqlite3.Connection, project_id: str, drill_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    subject = _require_key(caller, project_id, "收件演练取件")
    body = body or {}
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"entry_id"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    state = _load_state(conn, project_id)
    drill = _load_drill(conn, project_id, drill_id)
    if subject != drill["to_agent"]:
        raise WriteError(
            f"取件主体不符：演示件发往 {drill['to_agent']}，当前凭据主体为 {subject}"
        )
    entry_id = body.get("entry_id") or drill["to_entry"]
    if not isinstance(entry_id, str) or not entry_id.strip():
        raise WriteError("entry_id 必须是非空字符串")
    entry_id = entry_id.strip()
    entry = _find_entry(state, entry_id)
    if entry is None or entry.get("agent_id") != subject:
        raise WriteError(f"入口 {entry_id} 不存在或不属于主体 {subject}")
    if not entry.get("active", True):
        raise WriteError(f"入口 {entry_id} 已停用，旧执行权失效；请用新入口重验后接续")
    if drill["status"] == "sent":
        now = _now()
        conn.execute(
            "UPDATE init_drills SET status = 'claimed', claimed_by = ?,"
            " claimed_entry = ?, claimed_key_id = ?, claimed_at = ? WHERE id = ?",
            (subject, entry_id, caller.key_id, now, drill_id),
        )
        _add_event(
            conn, drill_id, "claimed", subject_id=subject,
            entry_id=entry_id, key_id=caller.key_id,
        )
    elif drill["status"] in ("claimed", "responded"):
        old_entry = _find_entry(state, drill["claimed_entry"] or "")
        old_active = bool(old_entry and old_entry.get("active", True))
        if drill["claimed_entry"] == entry_id:
            pass  # 同学入口重复领取：幂等
        elif not old_active:
            # 旧入口已停用（撤权/换绑）：新入口重验后接续未结工作，历史事件保留
            now = _now()
            conn.execute(
                "UPDATE init_drills SET status = 'claimed', claimed_by = ?,"
                " claimed_entry = ?, claimed_key_id = ?, claimed_at = ?,"
                " response = NULL, responded_at = NULL, acknowledged_at = NULL"
                " WHERE id = ?",
                (subject, entry_id, caller.key_id, now, drill_id),
            )
            _add_event(
                conn, drill_id, "reclaimed", subject_id=subject,
                entry_id=entry_id, key_id=caller.key_id,
                detail={"previous_entry": drill["claimed_entry"]},
            )
        else:
            raise WriteError(
                f"演示件已被入口 {drill['claimed_entry']} 领取，旧执行权仍有效时不得重复领取"
            )
    elif drill["status"] == "acknowledged":
        if drill["claimed_entry"] != entry_id:
            raise WriteError("演示件已确认完成，不能再换入口领取")
    return _load_drill(conn, project_id, drill_id)


def respond_drill(
    conn: sqlite3.Connection, project_id: str, drill_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    subject = _require_key(caller, project_id, "收件演练回执")
    body = body or {}
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"response", "entry_id"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    response = body.get("response")
    if response is None:
        raise WriteError("response 必须给出核验结果/回执")
    state = _load_state(conn, project_id)
    drill = _load_drill(conn, project_id, drill_id)
    if subject != drill["to_agent"]:
        raise WriteError(
            f"回执主体不符：演示件由 {drill['to_agent']} 接收，当前凭据主体为 {subject}"
        )
    entry_id = body.get("entry_id") or drill["claimed_entry"]
    if not isinstance(entry_id, str) or not entry_id.strip():
        raise WriteError("entry_id 必须是非空字符串")
    entry_id = entry_id.strip()
    entry = _find_entry(state, entry_id)
    if entry is None or entry.get("agent_id") != subject:
        raise WriteError(f"入口 {entry_id} 不存在或不属于主体 {subject}")
    if not entry.get("active", True):
        raise WriteError(f"入口 {entry_id} 已停用，旧执行权失效；请用新入口重验后接续")
    if drill["status"] != "claimed":
        raise WriteError(f"演示件当前状态为 {drill['status']}，需先领取后才能回执")
    if drill["claimed_entry"] != entry_id:
        raise WriteError(
            f"演示件由入口 {drill['claimed_entry']} 领取，当前入口 {entry_id} 不能代回执"
        )
    now = _now()
    conn.execute(
        "UPDATE init_drills SET status = 'responded', response = ?, responded_at = ?"
        " WHERE id = ?",
        (json.dumps(response, ensure_ascii=False), now, drill_id),
    )
    _add_event(
        conn, drill_id, "responded", subject_id=subject,
        entry_id=entry_id, key_id=caller.key_id,
        detail={"response": response},
    )
    return _load_drill(conn, project_id, drill_id)


def ack_drill(
    conn: sqlite3.Connection, project_id: str, drill_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    subject = _require_key(caller, project_id, "收件演练确认")
    body = body or {}
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"entry_id", "note"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    state = _load_state(conn, project_id)
    drill = _load_drill(conn, project_id, drill_id)
    if subject != drill["from_agent"]:
        raise WriteError(
            f"确认主体不符：演示件由 {drill['from_agent']} 发出，当前凭据主体为 {subject}"
        )
    entry_id = body.get("entry_id") or drill["from_entry"]
    if not isinstance(entry_id, str) or not entry_id.strip():
        raise WriteError("entry_id 必须是非空字符串")
    entry_id = entry_id.strip()
    entry = _find_entry(state, entry_id)
    if entry is None or entry.get("agent_id") != subject:
        raise WriteError(f"入口 {entry_id} 不存在或不属于主体 {subject}")
    if not entry.get("active", True):
        raise WriteError(f"入口 {entry_id} 已停用，旧执行权失效；请用新入口重验后接续")
    if drill["status"] == "acknowledged":
        return drill
    if drill["status"] != "responded":
        raise WriteError(
            f"演示件当前状态为 {drill['status']}，需等接收方回执后才能确认"
        )
    now = _now()
    conn.execute(
        "UPDATE init_drills SET status = 'acknowledged', acknowledged_at = ?"
        " WHERE id = ?",
        (now, drill_id),
    )
    note = body.get("note")
    _add_event(
        conn, drill_id, "acknowledged", subject_id=subject,
        entry_id=entry_id, key_id=caller.key_id,
        detail={"note": note} if note else {},
    )
    # 071：演练补齐后版本委派可能刚变为生效，补生成唯一首项待办。
    from . import work_flow

    work_flow.ensure_initial_works(conn, project_id)
    return _load_drill(conn, project_id, drill_id)


def list_drills(
    conn: sqlite3.Connection, project_id: str, *, agent: str | None = None,
    status: str | None = None,
) -> dict[str, Any] | None:
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return None
    drills = _drills(conn, project_id)
    if agent:
        drills = [d for d in drills if agent in (d["from_agent"], d["to_agent"], d["claimed_by"])]
    if status:
        drills = [d for d in drills if d["status"] == status]
    for drill in drills:
        drill["events"] = _drill_events(conn, drill["id"])
    return {"project_id": project_id, "drills": drills}


# ---------- 受管试点写侧校验（版本创建 / 灯推进） ----------

def _project_id_of_table(conn: sqlite3.Connection, table_id: str) -> str | None:
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    return row["project_id"] if row is not None else None


def validate_version_write(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    previous: dict[str, Any],
    *,
    creating: bool,
    key_id: str | None,
    subject: str | None,
    actor: str,
    caller_project_id: str | None = None,
) -> None:
    """受管试点版本的创建与非 todo 推进校验；旧项目（无试点行/未启用）直接放行。"""
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        return
    project_id = _project_id_of_table(conn, table_id)
    if project_id is None:
        return
    state = _load_state(conn, project_id)
    if not state["exists"] or not state["managed_pilot"]:
        return
    if key_id is None:
        raise WriteError(
            "受管试点写入必须使用有效 API Key：拒绝旧 X-Agent-Id 标签回退"
        )
    if caller_project_id and caller_project_id != project_id:
        raise WriteError(f"该凭据属于项目 {caller_project_id}，不能写入项目 {project_id}")
    key_row = conn.execute(
        "SELECT subject_id, project_id FROM api_keys WHERE id = ?", (key_id,)
    ).fetchone()
    if key_row is None:
        raise WriteError("受管试点写入凭据无效")
    if key_row["project_id"] and key_row["project_id"] != project_id:
        raise WriteError(
            f"该凭据属于项目 {key_row['project_id']}，不能写入项目 {project_id}"
        )
    executor = subject or key_row["subject_id"] or actor

    if creating:
        progressed = [
            field["name"]
            for field, _key in nodes
            if merged.get(field["id"]) not in (None, "", "todo")
        ]
        if progressed:
            raise WriteError(
                "受管试点：创建版本时六节灯必须全部 todo，不得夹带进度："
                + "、".join(progressed)
            )
        if not _agent_has_connectivity_proof(conn, project_id, state, executor):
            raise WriteError(
                "P5：当前Agent未完成Agent到TF平台的连通性校验，不得创建版本"
            )
        return

    changed: list[tuple[str, sqlite3.Row]] = []
    for field, key in nodes:
        if key is None:
            continue
        new_value = merged.get(field["id"])
        if new_value == previous.get(field["id"]):
            continue
        if new_value not in ("doing", "done"):
            continue
        changed.append((key, field))
    if not changed:
        return

    drills = _drills(conn, project_id)
    _, connectivity_entries = _connectivity_view(conn, project_id, state)
    verified = _verified_entries(drills) | connectivity_entries
    latest = _latest_delegation(conn, project_id, row_id)
    contributors = set(_contributions(conn, project_id, row_id))
    computed = _delegation_state(state, drills, verified, latest, contributors)
    roles_changed = {NODE_ROLES[key] for key, _field in changed}
    if "test" in roles_changed:
        allowed_statuses = {"effective"}
        insufficient = (
            "测试责任尚未确定；测试Agent选择版本不在本版，"
            "第5、6灯暂不能推进"
        )
    else:
        allowed_statuses = {"effective", "dev_ready"}
        insufficient = "版本当前委派不可开工"
    if computed["status"] not in allowed_statuses:
        detail = "；".join(computed["problems"]) or computed["status"]
        raise WriteError(
            f"受管试点：版本 {row_id} {insufficient}"
            f"（{computed['status']}）：{detail}"
        )
    for key, field in changed:
        role = NODE_ROLES[key]
        expected_agent = latest.get(f"{role}_agent")
        if expected_agent is None:
            raise WriteError(
                f"受管试点：版本 {row_id} 缺少「{R0(role)}」责任，不得推进「{field['name']}」"
            )
        if executor != expected_agent:
            raise WriteError(
                f"受管试点：当前执行主体 {executor} 与版本 {row_id} 的"
                f"「{R0(role)}」委派 {expected_agent} 不符，不得推进「{field['name']}」"
            )
    # 开发侧推进记录贡献，后续任何验收委派都不能落到开发贡献者身上
    if any(NODE_ROLES[key] == "dev" for key, _field in changed):
        _record_contribution(conn, project_id, row_id, executor)
