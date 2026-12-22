"""111/113：项目双 Agent 身份模型、角色权限与首次调用连通性记录。"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import admin, auth, bootstrap, contract_binding, dual_state
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
AGENT_KEY_SCOPES = ["init", "work", "delivery"]
ROLE_LABELS = {"dev": "开发", "test": "测试"}
DEFAULT_AGENT_SPECS = [
    {"name": "开发 Agent", "role": "dev"},
    {"name": "测试 Agent", "role": "test"},
]
DEV_ONLY_ACTIONS = {
    "version.create",
    "version.scope.append",
    "version.scope.cleanup",
    "version.spec.unlink",
    "version.carry_over",
    "version.remount",
    "version.release.preflight",
    "version.release",
    "project.delete",
    "table.create",
    "table.update",
    "table.delete",
    "field.create",
    "field.update",
    "field.delete",
}
TEST_ONLY_ACTIONS = {
    "version.test_agent.select",
    "version.test_runs.materialize",
    "version.manifest.adjust",
}
STAGE_FIELD_ROLES = {
    "版本需求设计": "dev",
    "测试设计": "test",
    "开发": "dev",
    "开发验收": "dev",
    "测试": "test",
    "测试验收": "test",
}


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _agent_id(conn: sqlite3.Connection) -> str:
    while True:
        candidate = "agent-" + secrets.token_hex(4)
        if conn.execute("SELECT 1 FROM project_agents WHERE id = ?", (candidate,)).fetchone() is None:
            return candidate


def _project_exists(conn: sqlite3.Connection, project_id: str) -> bool:
    return conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is not None


def _legacy_project_reason(conn: sqlite3.Connection, project_id: str) -> str | None:
    """143：识别已有历史业务数据/旧拓扑/迁移历史的旧项目，禁止静默身份初始化。"""
    try:
        row_count = int(conn.execute(
            "SELECT COUNT(*) FROM row_records r JOIN tables t ON t.id = r.table_id"
            " WHERE t.project_id = ?",
            (project_id,),
        ).fetchone()[0])
    except sqlite3.OperationalError:
        row_count = 0
    if row_count > 0:
        return f"旧项目已有历史业务数据（{row_count} 行）"
    try:
        if conn.execute(
            "SELECT 1 FROM project_inits WHERE project_id = ?", (project_id,)
        ).fetchone() is not None:
            return "旧项目仍使用拓扑初始化数据"
    except sqlite3.OperationalError:
        pass
    try:
        migration_count = int(conn.execute(
            "SELECT COUNT(*) FROM project_migrations WHERE project_id = ?", (project_id,)
        ).fetchone()[0])
    except sqlite3.OperationalError:
        migration_count = 0
    if migration_count > 0:
        return f"旧项目已有契约迁移历史（{migration_count} 条迁移记录）"
    return None


def _agent_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "name": row["name"],
        "role": row["role"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def list_agents(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM project_agents WHERE project_id = ? ORDER BY created_at, id",
        (project_id,),
    ).fetchall()
    return [_agent_row(row) for row in rows]


def get_agent(conn: sqlite3.Connection, project_id: str, agent_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM project_agents WHERE project_id = ? AND id = ?",
        (project_id, agent_id),
    ).fetchone()
    return _agent_row(row) if row is not None else None


def default_test_agent(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM project_agents WHERE project_id = ? AND role = 'test' AND status = 'active'"
        " ORDER BY created_at, id LIMIT 1",
        (project_id,),
    ).fetchone()
    return _agent_row(row) if row is not None else None


def init_identity_project(conn: sqlite3.Connection, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """创建/绑定目标身份项目，登记开发/测试 Agent 与独立 Key，不创建设备/入口/联测记录。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - {"name", "agents", "operation_id"})
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    contract_binding.assert_not_frozen(conn, project_id)
    existed = _project_exists(conn, project_id)
    if existed:
        current = contract_binding.binding(conn, project_id)
        if current["contract"] != contract_binding.IDENTITY_CONTRACT:
            if current["explicit"]:
                raise WriteError(
                    f"项目已绑定 {current['contract']}，未迁移到 {contract_binding.IDENTITY_CONTRACT}；"
                    "identity/init 不会静默改绑，请先执行显式契约迁移",
                    status=409, code="contract_mismatch",
                )
            legacy_reason = _legacy_project_reason(conn, project_id)
            if legacy_reason is not None:
                raise WriteError(
                    f"{legacy_reason}（未绑定 {contract_binding.IDENTITY_CONTRACT}）；"
                    "请先执行显式契约迁移，identity/init 不会静默改绑、补写新状态或改写历史语义",
                    status=409, code="contract_mismatch",
                )
    else:
        # 143：不存在项目行但遗留业务/迁移数据同样不得静默收编
        legacy_reason = _legacy_project_reason(conn, project_id)
        if legacy_reason is not None:
            raise WriteError(
                f"{legacy_reason}（未绑定 {contract_binding.IDENTITY_CONTRACT}）；"
                "请先执行显式契约迁移，identity/init 不会静默改绑、补写新状态或改写历史语义",
                status=409, code="contract_mismatch",
            )
    project_name = body.get("name")
    if not existed and (not isinstance(project_name, str) or not project_name.strip()):
        raise WriteError("项目不存在时必须提供 name（非空字符串）")
    raw_agents = body.get("agents")
    if raw_agents is None:
        specs = [dict(item) for item in DEFAULT_AGENT_SPECS]
    else:
        if not isinstance(raw_agents, list) or not raw_agents:
            raise WriteError("agents 必须是非空数组")
        specs = []
        for item in raw_agents:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
                raise WriteError("每个 Agent 需要非空 name")
            role = item.get("role")
            if role not in ("dev", "test"):
                raise WriteError("Agent role 只能是 dev 或 test")
            specs.append({"name": item["name"].strip(), "role": role})
    roles = {item["role"] for item in specs}
    if not {"dev", "test"} <= roles:
        raise WriteError("项目初始化至少需要一个开发 Agent 和一个测试 Agent")
    names = [item["name"] for item in specs]
    if len(names) != len(set(names)):
        raise WriteError("Agent 名称不能重复")
    if existed and contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT:
        for spec in specs:
            existing = conn.execute(
                "SELECT role FROM project_agents WHERE project_id = ? AND name = ?",
                (project_id, spec["name"]),
            ).fetchone()
            if existing is not None and existing["role"] != spec["role"]:
                raise WriteError(
                    f"同名 Agent {spec['name']} 角色冲突：已有 {existing['role']}，请求 {spec['role']}"
                )

    if not existed:
        conn.execute(
            "INSERT INTO projects (id, name) VALUES (?, ?)",
            (project_id, str(project_name).strip()),
        )
    contract_binding.bind_identity_project(conn, project_id)
    ensured = bootstrap.ensure_business_tables(conn, project_id)
    # 恢复/补齐业务表后同步重算计算字段，避免迁移或中断恢复项目进度为空。
    from . import calculation

    for table_row in conn.execute(
        "SELECT id FROM tables WHERE project_id = ? ORDER BY id", (project_id,)
    ).fetchall():
        if conn.execute(
            "SELECT 1 FROM fields WHERE table_id = ? AND type = 'computed' LIMIT 1",
            (table_row["id"],),
        ).fetchone() is not None:
            calculation.recompute_for_write(
                conn, table_row["id"], actor="admin", origin="human-request"
            )
    token = admin.admin_token()
    result_agents: list[dict[str, Any]] = []
    result_keys: list[dict[str, Any]] = []
    for spec in specs:
        existing = conn.execute(
            "SELECT * FROM project_agents WHERE project_id = ? AND name = ?",
            (project_id, spec["name"]),
        ).fetchone()
        if existing is not None:
            if existing["role"] != spec["role"]:
                raise WriteError(
                    f"同名 Agent {spec['name']} 角色冲突：已有 {existing['role']}，请求 {spec['role']}"
                )
            agent = _agent_row(existing)
        else:
            agent_id = _agent_id(conn)
            conn.execute(
                "INSERT INTO project_agents (id, project_id, name, role, status, created_at)"
                " VALUES (?, ?, ?, ?, 'active', ?)",
                (agent_id, project_id, spec["name"], spec["role"], _now()),
            )
            agent = {
                "id": agent_id,
                "project_id": project_id,
                "name": spec["name"],
                "role": spec["role"],
                "status": "active",
                "created_at": _now(),
            }
        result_agents.append(agent)
        key_row = conn.execute(
            "SELECT id, label, subject_id, project_id, scope, created_at, revoked_at"
            " FROM api_keys WHERE project_id = ? AND subject_id = ? AND revoked_at IS NULL"
            " ORDER BY created_at LIMIT 1",
            (project_id, agent["id"]),
        ).fetchone()
        if key_row is None:
            record, raw = auth.issue_key(
                conn,
                agent["name"],
                note="身份模型初始化签发",
                subject_id=agent["id"],
                project_id=project_id,
                scope=list(AGENT_KEY_SCOPES),
                by="admin",
                commit=False,
                origin="human-request",
                vault_token=token,
            )
            result_keys.append({
                "id": record["id"],
                "label": record["label"],
                "agent_id": agent["id"],
                "project_id": project_id,
                "role": agent["role"],
                "status": "active",
                "api_key": raw,
            })
        else:
            result_keys.append({
                "id": key_row["id"],
                "label": key_row["label"],
                "agent_id": agent["id"],
                "project_id": project_id,
                "role": agent["role"],
                "status": "active",
                "api_key": None,
            })
    conn.execute(
        "INSERT INTO write_audit (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
        " VALUES (?, NULL, 'human-request', 'identity.init', ?, NULL, 'success', NULL, ?)",
        ("admin", f"{project_id}/identity", _now()),
    )
    conn.commit()
    readiness = project_readiness(conn, project_id)
    return {
        "project_id": project_id,
        "contract": contract_binding.IDENTITY_CONTRACT,
        "agents": result_agents,
        "keys": result_keys,
        "business_tables": ensured,
        "readiness": readiness,
        "ready": readiness["ready"],
    }


def reissue_agent_key(conn: sqlite3.Connection, project_id: str, agent_id: str) -> dict[str, Any]:
    contract_binding.assert_not_frozen(conn, project_id)
    agent = get_agent(conn, project_id, agent_id)
    if agent is None:
        raise WriteError(f"Agent 不存在：{agent_id}", status=404)
    if agent["status"] != "active":
        raise WriteError(f"Agent 已停用：{agent_id}", status=409)
    conn.execute(
        "UPDATE api_keys SET revoked_at = ?, revoked_by = 'admin'"
        " WHERE project_id = ? AND subject_id = ? AND revoked_at IS NULL",
        (_now(), project_id, agent_id),
    )
    record, raw = auth.issue_key(
        conn,
        agent["name"],
        note="身份模型换发",
        subject_id=agent_id,
        project_id=project_id,
        scope=list(AGENT_KEY_SCOPES),
        by="admin",
        commit=False,
        origin="human-request",
        vault_token=admin.admin_token(),
    )
    conn.commit()
    return {
        "agent": agent,
        "key": {
            "id": record["id"],
            "label": record["label"],
            "agent_id": agent_id,
            "project_id": project_id,
            "role": agent["role"],
            "status": "active",
            "api_key": raw,
        },
    }


def _connectivity_rows(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT c.id, c.project_id, c.agent_id, c.key_id, c.action, c.target, c.checked_at,"
        " k.revoked_at, a.status AS agent_status"
        " FROM agent_connectivity_checks c"
        " LEFT JOIN api_keys k ON k.id = c.key_id"
        " LEFT JOIN project_agents a ON a.id = c.agent_id AND a.project_id = c.project_id"
        " WHERE c.project_id = ? ORDER BY c.id",
        (project_id,),
    ).fetchall()
    out = []
    for row in rows:
        item = {
            "id": row["id"],
            "project_id": row["project_id"],
            "agent_id": row["agent_id"],
            "key_id": row["key_id"],
            "action": row["action"],
            "target": row["target"],
            "checked_at": row["checked_at"],
        }
        item["valid"] = bool(row["revoked_at"] is None and row["agent_status"] == "active")
        out.append(item)
    return out


def identity_view(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    current = contract_binding.binding(conn, project_id)
    agents = list_agents(conn, project_id)
    keys_rows = auth.list_keys(conn, project_id=project_id)
    role_by_agent = {item["id"]: item["role"] for item in agents}
    keys = [
        {
            "id": item["id"],
            "label": item["label"],
            "project_id": item["project_id"],
            "agent_id": item["subject_id"],
            "role": role_by_agent.get(item["subject_id"]),
            "scope": item["scope"],
            "status": "revoked" if item.get("revoked_at") else "active",
            "created_at": item.get("created_at"),
            "revoked_at": item.get("revoked_at"),
        }
        for item in keys_rows
        if item["subject_id"] in role_by_agent
    ]
    readiness = project_readiness(conn, project_id)
    return {
        "project_id": project_id,
        "contract": current["contract"],
        "identity_model": current["contract"] == contract_binding.IDENTITY_CONTRACT,
        "agents": agents,
        "keys": keys,
        "connectivity_checks": _connectivity_rows(conn, project_id),
        "business_tables_ready": readiness["business_tables_ready"],
        "ready": readiness["ready"],
        "readiness": readiness,
    }


def project_readiness(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """127：身份项目启动就绪检查；缺表/字段/Agent/Key 时 fail-closed。"""
    current = contract_binding.binding(conn, project_id)
    tables = bootstrap.business_readiness(conn, project_id)
    problems: list[str] = []
    if current["contract"] != contract_binding.IDENTITY_CONTRACT:
        problems.append(
            f"项目契约不是 {contract_binding.IDENTITY_CONTRACT}：{current['contract']}"
        )
    problems.extend(tables["problems"])
    agents = list_agents(conn, project_id)
    active_roles = {item["role"] for item in agents if item["status"] == "active"}
    for role in ("dev", "test"):
        if role not in active_roles:
            problems.append(f"缺少活跃{ROLE_LABELS[role]} Agent")
    for agent in agents:
        if agent["status"] != "active":
            continue
        key_row = conn.execute(
            "SELECT 1 FROM api_keys WHERE project_id = ? AND subject_id = ?"
            " AND revoked_at IS NULL LIMIT 1",
            (project_id, agent["id"]),
        ).fetchone()
        if key_row is None:
            problems.append(f"Agent「{agent['name']}」缺少有效 API Key")
    return {
        "ready": not problems,
        "contract": current["contract"],
        "identity_model": current["contract"] == contract_binding.IDENTITY_CONTRACT,
        "business_tables_ready": tables["tables_ready"],
        "missing_tables": tables["missing_tables"],
        "missing_fields": tables["missing_fields"],
        "problems": problems,
    }


def resolve_agent(conn: sqlite3.Connection, caller: Any, project_id: str) -> dict[str, Any]:
    if getattr(caller, "auth_mode", None) != "key" or not getattr(caller, "key_id", None):
        raise WriteError("新身份项目只接受有效 API Key", status=403, code="auth_required")
    if getattr(caller, "project_id", None) != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403, code="forbidden")
    agent = get_agent(conn, project_id, getattr(caller, "subject_id", None) or "")
    if agent is None:
        raise WriteError("API Key 未绑定项目内有效 Agent", status=403, code="forbidden")
    if agent["status"] != "active":
        raise WriteError(f"Agent 已停用：{agent['id']}", status=403, code="forbidden")
    return agent


def _table_project(conn: sqlite3.Connection, table_id: str) -> str | None:
    row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    return row["project_id"] if row is not None else None


def _field_project(conn: sqlite3.Connection, field_id: str) -> str | None:
    row = conn.execute(
        "SELECT t.project_id FROM fields f JOIN tables t ON t.id = f.table_id WHERE f.id = ?",
        (field_id,),
    ).fetchone()
    return row["project_id"] if row is not None else None


def _target_project(conn: sqlite3.Connection, action: str, target: str) -> str | None:
    if action == "project.create" or not target or target == "-":
        return None
    head = target.split("/", 1)[0]
    if action.startswith("row."):
        return _table_project(conn, head)
    if action in ("table.create", "table.update", "table.delete", "table.recompute"):
        return _table_project(conn, head)
    if action.startswith("field."):
        return _field_project(conn, head)
    if action.startswith("version."):
        return head
    if action.startswith("init."):
        return head
    if action.startswith("work."):
        return head
    return head if _project_exists(conn, head) else None


def enforce_action(conn: sqlite3.Connection, caller: Any, action: str, target: str) -> None:
    project_id = _target_project(conn, action, target)
    if not project_id:
        return
    current = contract_binding.binding(conn, project_id)
    if current["contract"] != contract_binding.IDENTITY_CONTRACT:
        return
    agent = resolve_agent(conn, caller, project_id)
    role = agent["role"]
    if action in DEV_ONLY_ACTIONS and role != "dev":
        raise WriteError(
            f"角色 {role} 无权执行开发专属动作 {action}（仅开发 Agent）",
            status=403, code="forbidden",
        )
    if action in TEST_ONLY_ACTIONS and role != "test":
        raise WriteError(
            f"角色 {role} 无权执行测试专属动作 {action}（仅测试 Agent）",
            status=403, code="forbidden",
        )
    if action in ("table.recompute",):
        return
    if action.startswith("row."):
        table_id = target.split("/", 1)[0]
        row = conn.execute("SELECT name FROM tables WHERE id = ?", (table_id,)).fetchone()
        name = row["name"] if row is not None else ""
        if name in ("测试用例", "用例执行情况") and role != "test":
            raise WriteError(
                f"角色 {role} 对 {name} 只读；仅测试 Agent 可写用例/执行记录",
                status=403, code="forbidden",
            )


def _table_names(conn: sqlite3.Connection, table_id: str) -> tuple[str, dict[str, str]]:
    row = conn.execute("SELECT name, project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    if row is None:
        return "", {}
    fields = {
        item["name"]: item["id"]
        for item in conn.execute(
            "SELECT id, name FROM fields WHERE table_id = ?", (table_id,)
        ).fetchall()
    }
    return row["name"], fields


def _latest_delegation(conn: sqlite3.Connection, project_id: str, version_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM version_delegations WHERE project_id = ? AND version_id = ?"
        " ORDER BY revision DESC LIMIT 1",
        (project_id, version_id),
    ).fetchone()
    return dict(row) if row is not None else None


def _field_name_map(fields: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for fid, field in fields.items():
        try:
            name = field["name"]
        except Exception:
            name = getattr(field, "get", lambda _k, _d=None: None)("name")
        if name:
            out[name] = fid
    return out


def _legacy_caller_role(
    conn: sqlite3.Connection,
    project_id: str,
    key_row: sqlite3.Row | None,
    *,
    subject: str | None,
) -> str | None:
    """旧契约/未迁移项目调用者角色：沿用既有名册/入口映射，不新增业务字段。

    已配置的 project_agents / project_inits 名册与入口凭据映射优先；
    旧夹具未配置角色时仅对明确带有开发/测试语义的凭据标签做保守识别，
    其余保持旧契约兼容（返回 None，不误伤历史兼容键）。
    """
    subject_id = str(subject or (key_row["subject_id"] if key_row is not None else "") or "")
    label = str(key_row["label"] if key_row is not None else "") or ""
    key_id = str(key_row["id"] if key_row is not None else "") or ""

    if subject_id:
        row = conn.execute(
            "SELECT role FROM project_agents WHERE project_id = ? AND id = ? AND status = 'active'",
            (project_id, subject_id),
        ).fetchone()
        if row is not None and row["role"] in ("dev", "test"):
            return str(row["role"])
    try:
        init = conn.execute(
            "SELECT agents, entries FROM project_inits WHERE project_id = ?", (project_id,)
        ).fetchone()
    except sqlite3.OperationalError:
        init = None
    if init is not None:
        try:
            agents = json.loads(init["agents"] or "[]")
        except (TypeError, ValueError):
            agents = []
        try:
            entries = json.loads(init["entries"] or "[]")
        except (TypeError, ValueError):
            entries = []
        by_id = {
            str(item.get("id")): item
            for item in agents
            if isinstance(item, dict) and item.get("id")
        }
        matched: dict[str, Any] | None = None
        if key_id and entries:
            for entry in entries:
                if isinstance(entry, dict) and entry.get("credential_ref") == key_id:
                    matched = by_id.get(str(entry.get("agent_id") or ""))
                    if matched is not None:
                        break
        if matched is None and subject_id:
            matched = by_id.get(subject_id)
        if matched is None and label:
            matched = next(
                (item for item in agents if isinstance(item, dict) and item.get("name") == label),
                None,
            )
        if matched is not None:
            role = str(matched.get("role") or "").strip().lower()
            if role in ("dev", "test"):
                return role
            if role in ("开发",):
                return "dev"
            if role in ("测试", "验收"):
                return "test"
            caps = matched.get("capabilities") or []
            if isinstance(caps, list):
                if "dev" in caps and "test" not in caps:
                    return "dev"
                if "test" in caps and "dev" not in caps:
                    return "test"

    text = f"{subject_id} {label}".lower()
    if any(token in text for token in ("开发", "dev")):
        return "dev"
    if any(token in text for token in ("测试", "验收", "test", "qa")):
        return "test"
    return None


def _bug_link_forbidden(table_id: str, row_id: str, role: str | None, agent_id: str) -> WriteError:
    role_label = {"dev": "dev/开发主体", "test": "test/测试主体"}.get(role or "", role or "未核实角色")
    return WriteError(
        f"缺陷关联用例由测试主体维护；当前角色 {role_label}（{agent_id or '-'}）对 "
        f"{table_id}/{row_id or '-'} 的字段「关联用例」只读，修改动作被拒绝，"
        "本次未写入任何字段（需测试主体角色与凭据）",
        status=403,
        code="forbidden",
    )


def validate_row_write(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, Any],
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    key_id: str | None,
    subject: str | None,
    creating: bool,
    row_id: str | None = None,
    allow_version_scope_update: bool = False,
    derived_stage_resets: frozenset[str] = frozenset(),
    submitted: dict[str, Any] | None = None,
) -> None:
    row = conn.execute("SELECT name, project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    if row is None:
        return
    project_id = row["project_id"]
    table_name = row["name"]
    is_identity = (
        contract_binding.binding(conn, project_id)["contract"]
        == contract_binding.IDENTITY_CONTRACT
    )
    key_row = conn.execute(
        "SELECT id, label, subject_id, project_id FROM api_keys WHERE id = ?", (key_id,)
    ).fetchone() if key_id else None
    agent: dict[str, Any] | None = None
    role: str | None = None
    if is_identity:
        if not key_id:
            raise WriteError("新身份项目写入必须使用有效 API Key", status=403, code="auth_required")
        if key_row is None or key_row["project_id"] != project_id:
            raise WriteError("API Key 无效或不属于当前项目", status=403, code="forbidden")
        agent = get_agent(conn, project_id, (subject or key_row["subject_id"]) or "")
        if agent is None or agent["status"] != "active":
            raise WriteError("API Key 未绑定有效 Agent", status=403, code="forbidden")
        role = str(agent["role"])
    else:
        if key_row is not None and key_row["project_id"] not in (None, project_id):
            # 旧契约保持原跨项目兼容，不在此新增拒绝；角色解析只使用本项目名册。
            role = _legacy_caller_role(conn, project_id, None, subject=subject)
        else:
            role = _legacy_caller_role(conn, project_id, key_row, subject=subject)

    # FIX-156-001：缺陷「关联用例」仅测试主体维护；必须在双状态分支/旧契约兼容前校验，
    # 不得因双状态字段早退或旧契约无身份模型而绕过；旧契约未配置角色的历史兼容键保持原行为。
    if "缺陷" in str(table_name):
        name_to_id = _field_name_map(fields)
        link_fid = name_to_id.get("关联用例")
        if link_fid and (
            merged.get(link_fid) != previous.get(link_fid)
            or (submitted is not None and link_fid in submitted)
        ):
            if role != "test" and (is_identity or role is not None):
                raise _bug_link_forbidden(table_id, row_id or "", role, subject or (key_row["subject_id"] if key_row is not None else "") or "")
    if not is_identity:
        return
    assert agent is not None and role is not None
    # 117/118：双状态对象表按字段归属校验开发/测试状态
    if dual_state.validate_row_write(
        conn, table_id, fields,
        merged=merged, previous=previous, agent=agent, creating=creating,
        submitted=submitted, row_id=row_id,
    ):
        return
    # 六灯字段按责任人校验
    if table_name == "版本管理":
        if creating:
            return
        name_to_id = _field_name_map(fields)
        delegation = _latest_delegation(conn, project_id, row_id or "")
        if delegation is not None:
            if role == "dev" and delegation.get("dev_agent") not in (None, agent["id"]):
                raise WriteError(
                    f"当前开发 Agent {agent['id']} 不是版本 {row_id} 的开发责任主体",
                    status=403, code="forbidden",
                )
            if role == "test" and delegation.get("test_agent") not in (None, agent["id"]):
                raise WriteError(
                    f"当前测试 Agent {agent['id']} 不是版本 {row_id} 的测试责任主体",
                    status=403, code="forbidden",
                )
        for name, owner in STAGE_FIELD_ROLES.items():
            fid = name_to_id.get(name)
            if fid and merged.get(fid) != previous.get(fid):
                if allow_version_scope_update and merged.get(fid) == "todo":
                    continue
                if name in derived_stage_resets and merged.get(fid) == "todo":
                    continue
                if role != owner:
                    raise WriteError(
                        f"灯位「{name}」仅{ROLE_LABELS[owner]} Agent 可写；当前角色 {ROLE_LABELS[role]}",
                        status=403, code="forbidden",
                    )
                if owner == "test" and delegation is not None:
                    if delegation.get("status") != "effective":
                        raise WriteError(
                            f"版本 {row_id} 的测试责任委派未生效（status={delegation.get('status')}），"
                            "不能推进测试灯位",
                            status=403, code="forbidden",
                        )
                    if delegation.get("test_agent") != agent["id"]:
                        raise WriteError(
                            f"版本 {row_id} 尚未建立当前测试 Agent {agent['id']} 的唯一测试责任，不能推进测试灯位",
                            status=403, code="forbidden",
                        )
        manifest_fid = name_to_id.get("用例清单")
        if manifest_fid and (
            merged.get(manifest_fid) != previous.get(manifest_fid)
            or (submitted is not None and manifest_fid in submitted)
        ):
            if role != "test":
                raise WriteError(
                    "版本用例清单仅测试 Agent 可维护；开发 Agent 只读",
                    status=403, code="forbidden",
                )
            if delegation is None or delegation.get("test_agent") != agent["id"]:
                raise WriteError(
                    f"版本 {row_id} 尚未由当前测试 Agent {agent['id']} 建立测试责任，不能维护用例清单",
                    status=403, code="forbidden",
                )
        runs_fid = name_to_id.get("测试用例")
        if runs_fid and merged.get(runs_fid) != previous.get(runs_fid):
            if role != "test" or delegation is None or delegation.get("test_agent") != agent["id"]:
                raise WriteError(
                    "版本执行记录关联仅当前测试责任 Agent 可维护",
                    status=403, code="forbidden",
                )
        test_fid = name_to_id.get("测试")
        if (
            test_fid
            and merged.get(test_fid) == "doing"
            and previous.get(test_fid) != "doing"
        ):
            # DEP-27 FR-001：进入⑤前即按有效范围/顺延/对象开发状态重核，
            # 不要求对象测试状态全部 passed，也不要求⑥已完成。
            probe_merged = dict(merged)
            probe_merged[test_fid] = "done"
            probe_previous = dict(previous)
            probe_previous[test_fid] = "todo"
            dual_state.raise_if_problems(
                dual_state.version_stage_problems(
                    conn, fields, probe_merged,
                    merged=probe_merged, previous=probe_previous,
                    project_id=project_id, version_id=row_id,
                )
            )
        dual_state.raise_if_problems(
            dual_state.version_stage_problems(
                conn, fields, merged, merged=merged, previous=previous,
                project_id=project_id, version_id=row_id,
            )
        )
        status_fid = name_to_id.get("发布状态")
        if (
            status_fid
            and merged.get(status_fid) != previous.get(status_fid)
            and merged.get(status_fid) == "dropped"
        ):
            close_problems = dual_state.version_release_problems(
                conn, fields, merged, project_id=project_id, version_id=row_id
            )
            if close_problems:
                raise WriteError(
                    "关闭版本前需对未闭环对象显式顺延（填写目标版本与原因）或按规则处置："
                    + "；".join(close_problems)
                )
        return
    if table_name == "测试用例" or table_name == "用例执行情况":
        if role != "test":
            raise WriteError(
                f"角色 {role} 对 {table_name} 只读；仅测试 Agent 可写用例/执行记录",
                status=403, code="forbidden",
            )
        if table_name == "用例执行情况":
            version_id = str(row_id or "").split("--", 1)[0]
            delegation = _latest_delegation(conn, project_id, version_id)
            if delegation is None or delegation.get("test_agent") != agent["id"]:
                raise WriteError(
                    f"版本 {version_id} 的执行记录仅当前测试责任 Agent 可写",
                    status=403, code="forbidden",
                )
        return
    if table_name in ("独立规格需求", "依赖变更需求"):
        if not creating and role != "dev":
            raise WriteError(
                f"角色 {role} 不能修改 {table_name} 的开发状态；仅开发 Agent 可写",
                status=403, code="forbidden",
            )
        return
    if table_name == "缺陷":
        # 开发可登记/修复，但不能把状态置为 closed；只有测试 Agent 能关闭。
        name_to_id = {}
        for fid, field in fields.items():
            try:
                fname = field["name"]
            except Exception:
                fname = getattr(field, "get", lambda _k, _d=None: None)("name")
            if fname:
                name_to_id[fname] = fid
        link_fid = name_to_id.get("关联用例")
        if link_fid and (
            merged.get(link_fid) != previous.get(link_fid)
            or (submitted is not None and link_fid in submitted)
        ):
            if role != "test":
                raise WriteError(
                    "缺陷关联用例由测试主体维护；当前角色对缺陷关联用例只读（需测试主体角色与凭据）",
                    status=403, code="forbidden",
                )
        status_fid = name_to_id.get("状态")
        if status_fid and merged.get(status_fid) != previous.get(status_fid):
            new_status = merged.get(status_fid)
            if role == "dev" and new_status == "closed":
                raise WriteError(
                    "缺陷只能由测试 Agent 关闭；开发 Agent 只能标记修复/待验",
                    status=403, code="forbidden",
                )
        if role == "test" and creating:
            return
        return


def record_successful_call(
    conn: sqlite3.Connection, *, key_id: str | None, action: str, target: str
) -> None:
    if not key_id:
        return
    row = conn.execute(
        "SELECT k.project_id, k.subject_id FROM api_keys k WHERE k.id = ? AND k.revoked_at IS NULL",
        (key_id,),
    ).fetchone()
    if row is None or not row["project_id"]:
        return
    project_id = row["project_id"]
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        return
    agent = get_agent(conn, project_id, row["subject_id"] or "")
    if agent is None or agent["status"] != "active":
        return
    exists = conn.execute(
        "SELECT 1 FROM agent_connectivity_checks"
        " WHERE project_id = ? AND agent_id = ? AND key_id = ? LIMIT 1",
        (project_id, agent["id"], key_id),
    ).fetchone()
    if exists is not None:
        return
    conn.execute(
        "INSERT INTO agent_connectivity_checks"
        " (project_id, agent_id, key_id, action, target, checked_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (project_id, agent["id"], key_id, action, target, _now()),
    )
