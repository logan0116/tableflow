"""071 工作收件与双向接续（独立于会话的待办、领取代次、问答与操作回执）。

- 工作项、领取、事件、操作回执落在独立四张表，不改变 board@5 六表语义。
- 读取（next/show）不占用任务；按 API Key 主体与最新有效版本委派判定可办工作。
- 领取有唯一有效代次与时限；超时、改派或撤权后旧执行权失效，旧领取不能提交结论。
- 业务写要求稳定 operation_id 与 expected_revision；同键同请求返回首次结果，
  同键异请求 409；操作回执可按工作或操作号取回。
- 提问生成对侧责任主体的可领取事项；答复使原责任主体恢复续办，不点灯。
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import contract_binding, init_flow
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
ROLE_LABEL = {"dev": "开发", "test": "验收"}
ROLES = ("dev", "test")
DEFAULT_TTL = 1800
MAX_TTL = 86400
OPEN_STATUSES = ("ready", "claimed", "waiting_answer", "blocked")
DEFAULT_WORK_ACTIONS = ["claim", "renew", "unclaim", "checkpoint", "ask"]
DEFAULT_QUESTION_ACTIONS = ["claim", "renew", "unclaim", "reply", "checkpoint"]
ALLOWED_ACTIONS = frozenset({
    "claim", "renew", "unclaim", "checkpoint", "ask", "reply", "complete",
    "late-evidence",
})
CREATE_KEYS = frozenset({
    "version_id", "required_role", "title", "summary", "materials",
    "allowed_actions", "checkpoint", "priority", "operation_id",
    "expected_revision",
})
ACTION_KEYS: dict[str, frozenset[str]] = {
    "claim": frozenset({"operation_id", "expected_revision", "ttl_seconds"}),
    "renew": frozenset({
        "operation_id", "expected_revision", "claim_id", "ttl_seconds",
    }),
    "unclaim": frozenset({
        "operation_id", "expected_revision", "claim_id", "checkpoint", "note",
    }),
    "checkpoint": frozenset({
        "operation_id", "expected_revision", "claim_id", "checkpoint", "note",
    }),
    "ask": frozenset({
        "operation_id", "expected_revision", "claim_id", "question",
        "materials", "checkpoint",
    }),
    "reply": frozenset({
        "operation_id", "expected_revision", "claim_id", "answer", "materials",
    }),
    "complete": frozenset({
        "operation_id", "expected_revision", "claim_id", "result", "note",
    }),
    "late-evidence": frozenset({
        "operation_id", "expected_revision", "claim_id", "evidence",
    }),
}


# ---------- 基础工具 ----------

def _now_dt() -> datetime:
    return datetime.now(TZ)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _now() -> str:
    return _iso(_now_dt())


def _parse_dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=TZ)
    return parsed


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


def _subject(caller) -> str:
    return (getattr(caller, "subject_id", None) or getattr(caller, "actor", None) or "").strip()


def require_work_caller(caller, project_id: str, purpose: str = "工作操作") -> str:
    """工作待办按认证主体归属，必须使用有效 API Key（不接受旧标签回退）。"""
    if caller is None or getattr(caller, "key_id", None) is None or getattr(caller, "auth_mode", None) != "key":
        raise WriteError(f"{purpose}需要有效 API Key（工作待办按认证主体归属）")
    if caller.project_id and caller.project_id != project_id:
        raise WriteError(f"该凭据属于项目 {caller.project_id}，不能用于项目 {project_id}")
    if caller.scope is not None and "*" not in caller.scope and not ({"work", "init"} & set(caller.scope)):
        raise WriteError("该凭据的有效范围不含工作待办操作（需要 scope 含 work）")
    subject = _subject(caller)
    if not subject:
        raise WriteError("凭据缺少主体标识（subject_id 或 label）")
    return subject


def _project_exists(conn: sqlite3.Connection, project_id: str) -> None:
    row = conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise WriteError(f"项目不存在：{project_id}", status=404)


def _delegation_info(
    conn: sqlite3.Connection, project_id: str, version_id: str | None,
    cache: dict[tuple[str, str | None], dict[str, Any]],
) -> dict[str, Any]:
    key = (project_id, version_id)
    if key in cache:
        return cache[key]
    if not version_id:
        info = {
            "status": "uninitialized", "problems": ["工作缺少版本信息，无法解析责任主体"],
            "revision": 0, "dev_agent": None, "test_agent": None,
            "dev_entry": None, "test_entry": None, "roles": {},
        }
        cache[key] = info
        return info
    # 128-AR：身份模型项目没有旧 project_inits/设备/入口，按身份项目 Agent 与
    # version_delegations 解析当前责任；迁移项目遗留的旧拓扑记录不作为阻断。
    if (
        contract_binding.binding(conn, project_id)["contract"]
        == contract_binding.IDENTITY_CONTRACT
    ):
        row = init_flow._latest_delegation(conn, project_id, version_id)
        if row is None:
            info = {
                "status": "uninitialized",
                "problems": [f"版本 {version_id} 尚未初始化分工"],
                "revision": 0, "dev_agent": None, "test_agent": None,
                "dev_entry": None, "test_entry": None, "roles": {},
            }
            cache[key] = info
            return info
        dev_agent = row.get("dev_agent")
        test_agent = row.get("test_agent")
        problems: list[str] = []

        def _agent_active(agent_id: object, wanted_role: str) -> bool:
            if not isinstance(agent_id, str) or not agent_id:
                return False
            agent_row = conn.execute(
                "SELECT role, status FROM project_agents WHERE project_id = ? AND id = ?",
                (project_id, agent_id),
            ).fetchone()
            return (
                agent_row is not None
                and agent_row["role"] == wanted_role
                and agent_row["status"] == "active"
            )

        if not dev_agent or not _agent_active(dev_agent, "dev"):
            status = "incomplete" if not dev_agent else "needs_replacement"
            problems.append("缺少有效开发责任主体")
        elif test_agent and not _agent_active(test_agent, "test"):
            status = "needs_replacement"
            problems.append("测试责任主体无效或已停用")
        elif test_agent and test_agent == dev_agent:
            status = "conflict"
            problems.append("开发与测试为同一主体：同一交付两域必须分属不同主体")
        elif test_agent:
            status = "effective"
        else:
            status = "dev_ready"
        roles = {
            "dev": {
                "agent_id": dev_agent, "entry_id": None,
                "state": "已绑定" if dev_agent and _agent_active(dev_agent, "dev") else "未编组",
            },
            "test": {
                "agent_id": test_agent, "entry_id": None,
                "state": (
                    "已绑定" if test_agent and _agent_active(test_agent, "test")
                    else "待选择"
                ),
            },
        }
        info = {
            "status": status,
            "problems": problems,
            "revision": int(row["revision"]),
            "dev_agent": dev_agent,
            "test_agent": test_agent,
            "dev_entry": None,
            "test_entry": None,
            "roles": roles,
        }
        cache[key] = info
        return info
    state = init_flow._load_state(conn, project_id)
    if not state["exists"]:
        info = {
            "status": "uninitialized",
            "problems": ["项目尚未初始化：先保存项目名册与默认分工"],
            "revision": 0, "dev_agent": None, "test_agent": None,
            "dev_entry": None, "test_entry": None, "roles": {},
        }
        cache[key] = info
        return info
    drills = init_flow._drills(conn, project_id)
    _, connectivity_entries = init_flow._connectivity_view(conn, project_id, state)
    verified = init_flow._verified_entries(drills) | connectivity_entries
    row = init_flow._latest_delegation(conn, project_id, version_id)
    if row is None:
        info = {
            "status": "uninitialized",
            "problems": [f"版本 {version_id} 尚未初始化分工"],
            "revision": 0, "dev_agent": None, "test_agent": None,
            "dev_entry": None, "test_entry": None, "roles": {},
        }
        cache[key] = info
        return info
    contributors = set(init_flow._contributions(conn, project_id, version_id))
    computed = init_flow._delegation_state(state, drills, verified, row, contributors)
    info = {
        "status": computed["status"],
        "problems": list(computed["problems"]),
        "revision": int(row["revision"]),
        "dev_agent": row.get("dev_agent"),
        "test_agent": row.get("test_agent"),
        "dev_entry": row.get("dev_entry"),
        "test_entry": row.get("test_entry"),
        "roles": computed.get("roles") or {},
    }
    cache[key] = info
    return info


def _role_subject(info: dict[str, Any], role: str) -> str | None:
    status = info.get("status")
    if status == "effective":
        value = info.get(f"{role}_agent")
        return value if isinstance(value, str) and value else None
    if status == "dev_ready" and role == "dev":
        value = info.get("dev_agent")
        return value if isinstance(value, str) and value else None
    else:
        return None


def _role_entry(info: dict[str, Any], role: str) -> str | None:
    return info.get(f"{role}_entry")


# ---------- 行与视图 ----------

def _work_row(conn: sqlite3.Connection, project_id: str, work_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM work_items WHERE id = ? AND project_id = ?",
        (work_id, project_id),
    ).fetchone()
    if row is None:
        raise WriteError(f"工作不存在：{work_id}", status=404)
    return row


def _claims(conn: sqlite3.Connection, work_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM work_claims WHERE work_id = ? ORDER BY attempt, id",
        (work_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _effective_active_claim(
    claims: list[dict[str, Any]], info: dict[str, Any], role: str, now: datetime
) -> dict[str, Any] | None:
    assignee = _role_subject(info, role)
    if assignee is None:
        return None
    for claim in reversed(claims):
        if not claim["active"] or claim["released_at"]:
            continue
        if claim["subject_id"] != assignee:
            continue
        if _parse_dt(claim["expires_at"]) <= now:
            continue
        return claim
    return None


def _claim_view(claim: dict[str, Any]) -> dict[str, Any]:
    return {
        "claim_id": claim["id"],
        "attempt": claim["attempt"],
        "subject_id": claim["subject_id"],
        "actor": claim["actor"],
        "entry_id": claim["entry_id"],
        "claimed_at": claim["claimed_at"],
        "expires_at": claim["expires_at"],
    }


def _logical_status(row: sqlite3.Row, active_claim: dict[str, Any] | None) -> str:
    status = row["status"]
    if status == "claimed" and active_claim is None:
        return "ready"
    if status == "ready" and active_claim is not None:
        return "claimed"
    return status


def _work_events(conn: sqlite3.Connection, work_id: str, limit: int = 100) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM work_events WHERE work_id = ? ORDER BY id DESC LIMIT ?",
        (work_id, limit),
    ).fetchall()
    out = []
    for row in reversed(rows):
        out.append({
            "id": row["id"],
            "kind": row["kind"],
            "author_subject": row["author_subject"],
            "author_actor": row["author_actor"],
            "body": _loads(row["body"], {}),
            "created_at": row["created_at"],
        })
    return out


def _work_operations(
    conn: sqlite3.Connection, project_id: str, work_id: str, *, with_result: bool = True
) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM work_operations WHERE project_id = ? AND work_id = ?"
        " ORDER BY rowid DESC LIMIT 100",
        (project_id, work_id),
    ).fetchall()
    out = []
    for row in rows:
        item = {
            "operation_id": row["operation_id"],
            "action": row["action"],
            "work_id": row["work_id"],
            "subject_id": row["subject_id"],
            "created_at": row["created_at"],
        }
        if with_result:
            item["result"] = _loads(row["result"], {})
        out.append(item)
    return out


def _last_operation(
    conn: sqlite3.Connection, project_id: str, work_id: str
) -> dict[str, Any] | None:
    rows = _work_operations(conn, project_id, work_id, with_result=True)
    return rows[0] if rows else None


def _work_view(
    conn: sqlite3.Connection, row: sqlite3.Row, info: dict[str, Any], now: datetime,
    *, events: bool = False, operations: bool = False,
) -> dict[str, Any]:
    claims = _claims(conn, row["id"])
    active = _effective_active_claim(claims, info, row["required_role"], now)
    status = _logical_status(row, active)
    assignee = _role_subject(info, row["required_role"])
    view: dict[str, Any] = {
        "id": row["id"],
        "project_id": row["project_id"],
        "version_id": row["version_id"],
        "kind": row["kind"],
        "title": row["title"],
        "summary": row["summary"],
        "required_role": row["required_role"],
        "status": status,
        "blocking": row["kind"] == "question",
        "source": row["source"],
        "parent_id": row["parent_id"],
        "materials": _loads(row["materials"], []),
        "allowed_actions": _loads(row["allowed_actions"], []),
        "checkpoint": _loads(row["checkpoint"], {}),
        "result": _loads(row["result"], None),
        "waiting_reason": row["waiting_reason"],
        "priority": row["priority"],
        "revision": row["revision"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
        "closed_at": row["closed_at"],
        "assignee": assignee,
        "assignment": {
            "role": row["required_role"],
            "subject_id": assignee,
            "entry_id": _role_entry(info, row["required_role"]) if assignee else None,
        },
        "claim": _claim_view(active) if active else None,
        "delegation": {
            "status": info["status"],
            "revision": info["revision"],
            "problems": info["problems"],
        },
        "last_operation": _last_operation(conn, row["project_id"], row["id"]),
    }
    if events:
        view["events"] = _work_events(conn, row["id"])
    if operations:
        view["operations"] = _work_operations(conn, row["project_id"], row["id"])
    return view


def _brief(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "work_id": item["id"],
        "title": item["title"],
        "kind": item["kind"],
        "required_role": item["required_role"],
        "assignee": item["assignee"],
        "status": item["status"],
        "waiting_reason": item["waiting_reason"],
        "revision": item["revision"],
    }


# ---------- 读取：next / show / 操作回执 / 人侧摘要 ----------

def next_view(
    conn: sqlite3.Connection, project_id: str, caller, *, limit: int = 20
) -> dict[str, Any]:
    """按认证主体查询就绪、本人未结、待答复与配置缺口；无领取副作用。"""
    subject = require_work_caller(caller, project_id, "工作查询")
    _project_exists(conn, project_id)
    now = _now_dt()
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    rows = conn.execute(
        "SELECT * FROM work_items WHERE project_id = ?"
        " AND status NOT IN ('done', 'cancelled')"
        " ORDER BY priority ASC, created_at ASC, id ASC",
        (project_id,),
    ).fetchall()
    gaps: list[dict[str, Any]] = []
    gap_seen: set[tuple[Any, Any, str]] = set()
    actionable: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    waiting: list[dict[str, Any]] = []
    others: list[dict[str, Any]] = []

    def add_gap(version_id: object, work_id: object, problem: str) -> None:
        key = (version_id, work_id, problem)
        if key in gap_seen:
            return
        gap_seen.add(key)
        gaps.append({
            "version_id": version_id, "work_id": work_id, "problem": problem,
        })

    for row in rows:
        info = _delegation_info(conn, project_id, row["version_id"], cache)
        view = _work_view(conn, row, info, now)
        role = row["required_role"]
        if info["status"] not in ("effective", "dev_ready") or (
            info["status"] == "dev_ready" and role == "test"
        ):
            for problem in info["problems"] or ["版本委派未生效"]:
                add_gap(row["version_id"], row["id"], problem)
            continue
        assignee = _role_subject(info, role)
        if not assignee:
            add_gap(row["version_id"], row["id"], f"缺少{ROLE_LABEL.get(role, role)}责任主体")
            continue
        status = view["status"]
        if assignee != subject:
            others.append(_brief(view))
            continue
        if status == "claimed":
            # 先恢复，再领取：本人已有有效领取时直接展示续办回执。
            actionable.append(((0, row["priority"], row["created_at"], row["id"]), view))
        elif status == "waiting_answer":
            waiting.append(view)
        elif status in ("ready", "blocked"):
            key = 1 if row["kind"] == "question" else 2
            actionable.append(((key, row["priority"], row["created_at"], row["id"]), view))
        elif row["kind"] == "question":
            key = 1
            actionable.append(((key, row["priority"], row["created_at"], row["id"]), view))

    actionable.sort(key=lambda pair: pair[0])
    items = [item for _, item in actionable[:limit]]
    next_item = items[0] if items else None
    if next_item is not None:
        hint = f"下一项：{next_item['title']}（{next_item['id']}）；先 claim 取得执行权。"
    elif waiting:
        reason = waiting[0].get("waiting_reason") or "等待对方答复"
        hint = f"{reason}（工作 {waiting[0]['id']}）；请启动对应 Agent。"
    elif gaps:
        hint = "配置缺口：" + gaps[0]["problem"]
    elif others:
        other = others[0]
        label = ROLE_LABEL.get(other["required_role"], other["required_role"])
        hint = f"等待{label} Agent {other['assignee']} 处理 {other['work_id']}；请启动对应 Agent。"
    else:
        hint = "当前没有可办工作。"
    return {
        "project_id": project_id,
        "caller": {
            "subject_id": subject,
            "actor": caller.actor,
            "key_id": caller.key_id,
        },
        "next": next_item,
        "items": items,
        "waiting": waiting,
        "others": others,
        "configuration_gaps": gaps,
        "hint": hint,
        "counts": {
            "actionable": len(actionable),
            "waiting": len(waiting),
            "others": len(others),
            "gaps": len(gaps),
        },
    }


def show_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, caller
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "工作查看")
    _project_exists(conn, project_id)
    row = _work_row(conn, project_id, work_id)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    claims = _claims(conn, work_id)
    allowed = (
        _role_subject(info, row["required_role"]) == subject
        or any(claim["subject_id"] == subject for claim in claims)
    )
    if not allowed:
        raise WriteError("无权查看该工作：只有当前责任主体或曾领取的执行主体可查看", status=403)
    now = _now_dt()
    return _work_view(conn, row, info, now, events=True, operations=True)


def get_operation(
    conn: sqlite3.Connection, project_id: str, operation_id: str, caller
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "操作回执查询")
    _project_exists(conn, project_id)
    row = conn.execute(
        "SELECT * FROM work_operations WHERE project_id = ? AND operation_id = ?",
        (project_id, operation_id),
    ).fetchone()
    if row is None:
        raise WriteError(f"操作号不存在：{operation_id}", status=404)
    if row["subject_id"] and row["subject_id"] != subject:
        raise WriteError("该操作回执属于其他主体，当前凭据不能查看", status=403)
    return {
        "operation_id": row["operation_id"],
        "action": row["action"],
        "work_id": row["work_id"],
        "subject_id": row["subject_id"],
        "created_at": row["created_at"],
        "result": _loads(row["result"], {}),
    }


def project_work_summary(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    """人侧只读摘要：开放工作、责任主体、等待原因与配置缺口。"""
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return None
    now = _now_dt()
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    rows = conn.execute(
        "SELECT * FROM work_items WHERE project_id = ?"
        " ORDER BY priority ASC, created_at ASC, id ASC",
        (project_id,),
    ).fetchall()
    items: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    gap_seen: set[tuple[Any, str]] = set()
    counts = {"open": 0, "claimed": 0, "waiting_answer": 0, "ready": 0, "done": 0}
    for row in rows:
        info = _delegation_info(conn, project_id, row["version_id"], cache)
        view = _work_view(conn, row, info, now)
        status = view["status"]
        if status in ("done", "cancelled"):
            counts["done"] += 1
            continue
        counts["open"] += 1
        if status == "claimed":
            counts["claimed"] += 1
        elif status == "waiting_answer":
            counts["waiting_answer"] += 1
        else:
            counts["ready"] += 1
        if info["status"] not in ("effective", "dev_ready") or (
            info["status"] == "dev_ready" and row["required_role"] == "test"
        ):
            for problem in info["problems"] or ["版本委派未生效"]:
                key = (row["version_id"], problem)
                if key not in gap_seen:
                    gap_seen.add(key)
                    gaps.append({"version_id": row["version_id"], "problem": problem})
        items.append(_brief(view))
    return {
        "project_id": project_id,
        "generated_at": _iso(now),
        "counts": counts,
        "items": items,
        "configuration_gaps": gaps,
    }


# ---------- 操作号幂等与修订 ----------

def _fingerprint(
    action: str, project_id: str, work_id: str | None, body: dict[str, Any]
) -> str:
    payload = {
        "action": action,
        "project_id": project_id,
        "work_id": work_id,
        "body": body,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _begin_operation(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any],
    allowed: frozenset[str], action: str, work_id: str | None, subject: str,
) -> tuple[str, int, str, dict[str, Any] | None]:
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}；{action} 只接受 {sorted(allowed)}")
    operation_id = body.get("operation_id")
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise WriteError("operation_id 必须是非空字符串")
    operation_id = operation_id.strip()
    if len(operation_id) > 64:
        raise WriteError("operation_id 不能超过 64 字符")
    expected = body.get("expected_revision")
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise WriteError("expected_revision 必须是整数")
    fingerprint = _fingerprint(action, project_id, work_id, body)
    row = conn.execute(
        "SELECT * FROM work_operations WHERE project_id = ? AND operation_id = ?",
        (project_id, operation_id),
    ).fetchone()
    if row is not None:
        if (
            row["action"] != action
            or row["fingerprint"] != fingerprint
            or (row["subject_id"] and row["subject_id"] != subject)
        ):
            raise WriteError(
                f"operation_id 冲突：{operation_id} 已用于其他请求、工作或主体"
                "（同键异体必须换新操作号）",
                status=409,
            )
        return operation_id, expected, fingerprint, _loads(row["result"], {})
    return operation_id, expected, fingerprint, None


def _store_operation(
    conn: sqlite3.Connection, project_id: str, operation_id: str, action: str,
    fingerprint: str, work_id: str | None, subject: str, result: dict[str, Any],
) -> None:
    conn.execute(
        "INSERT INTO work_operations"
        " (project_id, operation_id, action, fingerprint, work_id, subject_id,"
        "  result, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id, operation_id, action, fingerprint, work_id, subject,
            _dumps(result), _now(),
        ),
    )


def _check_revision(actual: int, expected: int, label: str = "工作") -> None:
    if actual != expected:
        raise WriteError(
            f"{label}修订冲突：当前是 {actual}，提交基于 {expected}；"
            "请重新读取当前状态后再提交",
            status=409,
        )


def _require_actor_for_role(
    subject: str, info: dict[str, Any], role: str, label: str
) -> str:
    if info["status"] not in ("effective", "dev_ready") or (
        info["status"] == "dev_ready" and role == "test"
    ):
        problems = "；".join(info["problems"]) or "版本委派未生效"
        raise WriteError(f"配置缺口：{problems}", status=409)
    assignee = _role_subject(info, role)
    if assignee != subject:
        raise WriteError(
            f"{label}只能由当前本版{ROLE_LABEL.get(role, role)}责任主体执行"
            f"（当前为 {assignee or '未编组'}，凭据主体为 {subject}）",
            status=403,
        )
    return assignee


def _require_action_allowed(row: sqlite3.Row, action: str) -> None:
    if action in ("claim", "renew", "unclaim"):
        return
    allowed = _loads(row["allowed_actions"], [])
    if not isinstance(allowed, list):
        allowed = []
    if action not in allowed:
        raise WriteError(
            f"工作 {row['id']} 不允许动作「{action}」；允许：{allowed or '仅领取/归还'}",
            status=403,
        )


def _ttl_seconds(body: dict[str, Any]) -> int:
    raw = body.get("ttl_seconds", DEFAULT_TTL)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise WriteError("ttl_seconds 必须是整数")
    if raw < 1 or raw > MAX_TTL:
        raise WriteError(f"ttl_seconds 必须在 1–{MAX_TTL} 之间")
    return raw


def _materials(value: object, label: str = "materials") -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise WriteError(f"{label} 必须是数组")
    for item in value:
        if not isinstance(item, (str, dict)):
            raise WriteError(f"{label} 每项必须是字符串或对象")
    return value


def _checkpoint_value(value: object, label: str = "checkpoint") -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise WriteError(f"{label} 必须是对象")
    return value


def _merge_checkpoint(existing: object, update: dict[str, Any]) -> dict[str, Any]:
    base = _loads(existing, {})
    if not isinstance(base, dict):
        base = {}
    if update:
        base = {**base, **update}
    return base


def _event(
    conn: sqlite3.Connection, work_id: str, kind: str, *, subject: str,
    actor: str, key_id: str | None, body: dict[str, Any] | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO work_events"
        " (work_id, kind, author_subject, author_actor, key_id, body, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (work_id, kind, subject, actor, key_id, _dumps(body or {}), _now()),
    )
    return int(cursor.lastrowid)


def _release_claim(
    conn: sqlite3.Connection, claim_id: int, reason: str, now_iso: str
) -> None:
    conn.execute(
        "UPDATE work_claims SET active = 0, released_at = ?, release_reason = ?"
        " WHERE id = ? AND active = 1",
        (now_iso, reason, claim_id),
    )


def _expire_claims(
    conn: sqlite3.Connection, project_id: str, cache: dict[tuple[str, str | None], dict[str, Any]],
    now: datetime,
) -> None:
    """把超时或失去委派授权的有效领取置为失效；不改变工作修订号。"""
    rows = conn.execute(
        "SELECT c.*, w.required_role, w.version_id, w.status AS work_status"
        " FROM work_claims c JOIN work_items w ON w.id = c.work_id"
        " WHERE w.project_id = ? AND c.active = 1",
        (project_id,),
    ).fetchall()
    now_iso = _iso(now)
    for claim in rows:
        info = _delegation_info(conn, project_id, claim["version_id"], cache)
        assignee = _role_subject(info, claim["required_role"])
        expired = _parse_dt(claim["expires_at"]) <= now
        ineligible = assignee != claim["subject_id"]
        if not expired and not ineligible:
            continue
        reason = "expired" if expired else "reassigned"
        conn.execute(
            "UPDATE work_claims SET active = 0, released_at = ?, release_reason = ?"
            " WHERE id = ?",
            (now_iso, reason, claim["id"]),
        )
        if claim["work_status"] == "claimed":
            conn.execute(
                "UPDATE work_items SET status = 'ready', waiting_reason = NULL,"
                " updated_at = ? WHERE id = ? AND status = 'claimed'",
                (now_iso, claim["work_id"]),
            )
        _event(
            conn, claim["work_id"], "claim_expired", subject=claim["subject_id"],
            actor=claim["actor"], key_id=None,
            body={
                "claim_id": claim["id"], "attempt": claim["attempt"],
                "reason": reason,
            },
        )


def _require_claim(
    conn: sqlite3.Connection, work_id: str, claim_id: object, subject: str,
    now: datetime,
) -> dict[str, Any]:
    if isinstance(claim_id, bool) or not isinstance(claim_id, int):
        raise WriteError("claim_id 必须是整数")
    row = conn.execute(
        "SELECT * FROM work_claims WHERE id = ? AND work_id = ?",
        (claim_id, work_id),
    ).fetchone()
    if row is None:
        raise WriteError(f"领取记录不存在：{claim_id}", status=404)
    claim = dict(row)
    if claim["subject_id"] != subject:
        raise WriteError("该领取不属于当前执行主体", status=403)
    if not claim["active"] or claim["released_at"]:
        raise WriteError("领取已失效：执行权已终止、超时或已归还", status=409)
    if _parse_dt(claim["expires_at"]) <= now:
        raise WriteError("领取已过期：执行权已终止，请重新领取", status=409)
    return claim


# ---------- 初始首项（版本委派生效时按确定性工作号生成） ----------

def ensure_initial_work(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> str | None:
    work_id = f"W-first-{project_id}-{version_id}"
    if conn.execute("SELECT 1 FROM work_items WHERE id = ?", (work_id,)).fetchone():
        return None
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, version_id, cache)
    if info["status"] not in ("effective", "dev_ready") or not info.get("dev_agent"):
        return None
    now = _now()
    conn.execute(
        "INSERT INTO work_items"
        " (id, project_id, version_id, kind, title, summary, required_role,"
        "  status, source, materials, allowed_actions, checkpoint, priority,"
        "  revision, created_at, created_by, updated_at, updated_by)"
        " VALUES (?, ?, ?, 'work', ?, ?, 'dev', 'ready', 'version_init',"
        "  '[]', ?, '{}', 10, 1, ?, 'system', ?, 'system')",
        (
            work_id, project_id, version_id,
            f"完成 {version_id} 的开发交付",
            "版本初始化已生效：按本版委派由开发主体推进前四灯（本待办不自动点灯）。",
            _dumps(DEFAULT_WORK_ACTIONS), now, now,
        ),
    )
    _event(
        conn, work_id, "created", subject="system", actor="system", key_id=None,
        body={"source": "version_init", "version_id": version_id},
    )
    return work_id


def ensure_initial_works(conn: sqlite3.Connection, project_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT version_id FROM version_delegations WHERE project_id = ?",
        (project_id,),
    ).fetchall()
    created = []
    for row in rows:
        work_id = ensure_initial_work(conn, project_id, row["version_id"])
        if work_id:
            created.append(work_id)
    return created


# ---------- 写动作 ----------

def create_work(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "工作受理")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, CREATE_KEYS, "work.create", None, subject
    )
    if replay is not None:
        return replay
    version_id = body.get("version_id")
    if not isinstance(version_id, str) or not version_id.strip():
        raise WriteError("version_id 必须是非空字符串")
    version_id = version_id.strip()
    role = body.get("required_role")
    if role not in ROLES:
        raise WriteError("required_role 只能是 dev 或 test")
    title = body.get("title")
    if not isinstance(title, str) or not title.strip():
        raise WriteError("title 必须是非空字符串")
    title = title.strip()
    summary = body.get("summary", "")
    if not isinstance(summary, str):
        raise WriteError("summary 必须是字符串")
    materials = _materials(body.get("materials"))
    checkpoint = _checkpoint_value(body.get("checkpoint"))
    priority = body.get("priority", 100)
    if isinstance(priority, bool) or not isinstance(priority, int) or not (0 <= priority <= 10000):
        raise WriteError("priority 必须是 0–10000 的整数")
    actions = body.get("allowed_actions")
    if actions is None:
        actions = list(DEFAULT_WORK_ACTIONS)
        if body.get("complete") is True:
            actions.append("complete")
    if not isinstance(actions, list) or any(not isinstance(a, str) for a in actions):
        raise WriteError("allowed_actions 必须是字符串数组")
    unknown_actions = sorted(set(actions) - ALLOWED_ACTIONS)
    if unknown_actions:
        raise WriteError(f"allowed_actions 含未知动作：{unknown_actions}")
    actions = list(dict.fromkeys(actions))

    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, version_id, cache)
    if info["status"] not in ("effective", "dev_ready") or (
        info["status"] == "dev_ready" and role == "test"
    ):
        problems = "；".join(info["problems"]) or "版本委派未生效"
        raise WriteError(f"配置缺口：{problems}", status=409)
    _check_revision(info["revision"], expected, "版本委派")
    assignee = _role_subject(info, role)
    if subject not in {info.get("dev_agent"), info.get("test_agent")}:
        raise WriteError("只有本版当前委派主体可以受理交接并保存待办", status=403)
    if not assignee:
        raise WriteError(f"缺少{ROLE_LABEL.get(role, role)}责任主体", status=409)
    work_id = "W-" + secrets.token_hex(4)
    while conn.execute("SELECT 1 FROM work_items WHERE id = ?", (work_id,)).fetchone():
        work_id = "W-" + secrets.token_hex(4)
    now = _now()
    conn.execute(
        "INSERT INTO work_items"
        " (id, project_id, version_id, kind, title, summary, required_role,"
        "  status, source, materials, allowed_actions, checkpoint, priority,"
        "  revision, created_at, created_by, updated_at, updated_by)"
        " VALUES (?, ?, ?, 'work', ?, ?, ?, 'ready', 'handoff', ?, ?, ?, ?,"
        "  1, ?, ?, ?, ?)",
        (
            work_id, project_id, version_id, title, summary, role,
            _dumps(materials), _dumps(actions), _dumps(checkpoint), priority,
            now, subject, now, subject,
        ),
    )
    _event(
        conn, work_id, "created", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={"version_id": version_id, "required_role": role, "title": title},
    )
    result = {
        "work_id": work_id,
        "status": "ready",
        "revision": 1,
        "required_role": role,
        "assignee": assignee,
        "assignee_entry": _role_entry(info, role),
    }
    _store_operation(
        conn, project_id, operation_id, "work.create", fingerprint, work_id,
        subject, result,
    )
    return result


def claim_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "领取工作")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["claim"], "work.claim", work_id, subject
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "领取")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    claims = _claims(conn, work_id)
    active = _effective_active_claim(claims, info, row["required_role"], now)
    if active is not None:
        raise WriteError(
            f"领取冲突：工作 {work_id} 当前已由 {active['subject_id']} 持有"
            f"（代次 {active['attempt']}，到期 {active['expires_at']}）",
            status=409,
        )
    _check_revision(row["revision"], expected)
    if row["status"] not in ("ready", "blocked"):
        raise WriteError(
            f"工作 {work_id} 当前状态为 {row['status']}，不可领取", status=409
        )
    ttl = _ttl_seconds(body)
    now_iso = _iso(now)
    expires_at = _iso(now + timedelta(seconds=ttl))
    attempt = conn.execute(
        "SELECT COALESCE(MAX(attempt), 0) + 1 AS next FROM work_claims WHERE work_id = ?",
        (work_id,),
    ).fetchone()["next"]
    update = conn.execute(
        "UPDATE work_items SET status = 'claimed', waiting_reason = NULL,"
        " revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (now_iso, subject, work_id, row["revision"]),
    )
    if update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    try:
        cursor = conn.execute(
            "INSERT INTO work_claims"
            " (work_id, attempt, subject_id, actor, key_id, entry_id,"
            "  claimed_at, expires_at, active)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)",
            (
                work_id, attempt, subject, caller.actor, caller.key_id,
                _role_entry(info, row["required_role"]), now_iso, expires_at,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise WriteError("领取冲突：当前工作已有有效领取", status=409) from exc
    claim_id = int(cursor.lastrowid)
    new_revision = row["revision"] + 1
    _event(
        conn, work_id, "claimed", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={
            "claim_id": claim_id, "attempt": attempt, "expires_at": expires_at,
        },
    )
    result = {
        "work_id": work_id,
        "status": "claimed",
        "claim_id": claim_id,
        "attempt": attempt,
        "expires_at": expires_at,
        "revision": new_revision,
    }
    _store_operation(
        conn, project_id, operation_id, "work.claim", fingerprint, work_id,
        subject, result,
    )
    return result


def renew_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "续期领取")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["renew"], "work.renew", work_id, subject
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "续期")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    _check_revision(row["revision"], expected)
    claim = _require_claim(conn, work_id, body.get("claim_id"), subject, now)
    ttl = _ttl_seconds(body)
    now_iso = _iso(now)
    expires_at = _iso(now + timedelta(seconds=ttl))
    conn.execute(
        "UPDATE work_claims SET expires_at = ? WHERE id = ?",
        (expires_at, claim["id"]),
    )
    update = conn.execute(
        "UPDATE work_items SET revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (now_iso, subject, work_id, row["revision"]),
    )
    if update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    _event(
        conn, work_id, "renewed", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={"claim_id": claim["id"], "attempt": claim["attempt"], "expires_at": expires_at},
    )
    result = {
        "work_id": work_id,
        "status": "claimed",
        "claim_id": claim["id"],
        "attempt": claim["attempt"],
        "expires_at": expires_at,
        "revision": row["revision"] + 1,
    }
    _store_operation(
        conn, project_id, operation_id, "work.renew", fingerprint, work_id,
        subject, result,
    )
    return result


def unclaim_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "归还工作")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["unclaim"], "work.unclaim", work_id, subject
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "归还")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    _check_revision(row["revision"], expected)
    claim = _require_claim(conn, work_id, body.get("claim_id"), subject, now)
    checkpoint_update = _checkpoint_value(body.get("checkpoint"))
    note = body.get("note")
    if note is not None and not isinstance(note, str):
        raise WriteError("note 必须是字符串")
    now_iso = _iso(now)
    if checkpoint_update:
        merged = _merge_checkpoint(row["checkpoint"], checkpoint_update)
        conn.execute(
            "UPDATE work_items SET checkpoint = ? WHERE id = ?",
            (_dumps(merged), work_id),
        )
        _event(
            conn, work_id, "checkpoint", subject=subject, actor=caller.actor,
            key_id=caller.key_id,
            body={"checkpoint": checkpoint_update, "note": note},
        )
    _release_claim(conn, claim["id"], "returned", now_iso)
    update = conn.execute(
        "UPDATE work_items SET status = 'ready', waiting_reason = NULL,"
        " revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (now_iso, subject, work_id, row["revision"]),
    )
    if update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    _event(
        conn, work_id, "returned", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={"claim_id": claim["id"], "attempt": claim["attempt"], "note": note},
    )
    result = {
        "work_id": work_id,
        "status": "ready",
        "claim_id": claim["id"],
        "revision": row["revision"] + 1,
    }
    _store_operation(
        conn, project_id, operation_id, "work.unclaim", fingerprint, work_id,
        subject, result,
    )
    return result


def checkpoint_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "保存检查点")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["checkpoint"], "work.checkpoint",
        work_id, subject,
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "保存检查点")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    _require_action_allowed(row, "checkpoint")
    _check_revision(row["revision"], expected)
    claim = _require_claim(conn, work_id, body.get("claim_id"), subject, now)
    checkpoint_update = _checkpoint_value(body.get("checkpoint"))
    if not checkpoint_update:
        raise WriteError("checkpoint 必须是非空对象")
    note = body.get("note")
    if note is not None and not isinstance(note, str):
        raise WriteError("note 必须是字符串")
    merged = _merge_checkpoint(row["checkpoint"], checkpoint_update)
    now_iso = _iso(now)
    update = conn.execute(
        "UPDATE work_items SET checkpoint = ?, revision = revision + 1,"
        " updated_at = ?, updated_by = ? WHERE id = ? AND revision = ?",
        (_dumps(merged), now_iso, subject, work_id, row["revision"]),
    )
    if update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    _event(
        conn, work_id, "checkpoint", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={"checkpoint": checkpoint_update, "note": note, "claim_id": claim["id"]},
    )
    result = {
        "work_id": work_id,
        "status": row["status"],
        "checkpoint": merged,
        "revision": row["revision"] + 1,
    }
    _store_operation(
        conn, project_id, operation_id, "work.checkpoint", fingerprint, work_id,
        subject, result,
    )
    return result


def ask_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "提问")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["ask"], "work.ask", work_id, subject
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    if row["kind"] == "question":
        raise WriteError("问答事项不能再次发起提问；请直接答复或补证", status=400)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "提问")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    _require_action_allowed(row, "ask")
    _check_revision(row["revision"], expected)
    claim = _require_claim(conn, work_id, body.get("claim_id"), subject, now)
    question = body.get("question")
    if not isinstance(question, str) or not question.strip():
        raise WriteError("question 必须是非空字符串")
    question = question.strip()
    materials = _materials(body.get("materials"))
    checkpoint_update = _checkpoint_value(body.get("checkpoint"))
    other_role = "test" if row["required_role"] == "dev" else "dev"
    other_subject = _role_subject(info, other_role)
    if not other_subject:
        raise WriteError(
            f"配置缺口：缺少{ROLE_LABEL.get(other_role, other_role)}责任主体，无法派发问题",
            status=409,
        )
    now_iso = _iso(now)
    question_id = "W-" + secrets.token_hex(4)
    while conn.execute("SELECT 1 FROM work_items WHERE id = ?", (question_id,)).fetchone():
        question_id = "W-" + secrets.token_hex(4)
    conn.execute(
        "INSERT INTO work_items"
        " (id, project_id, version_id, kind, title, summary, required_role,"
        "  status, source, parent_id, materials, allowed_actions, checkpoint,"
        "  priority, revision, created_at, created_by, updated_at, updated_by)"
        " VALUES (?, ?, ?, 'question', ?, ?, ?, 'ready', 'question', ?, ?, ?,"
        "  '{}', ?, 1, ?, ?, ?, ?)",
        (
            question_id, project_id, row["version_id"],
            f"答复：{row['title']}", question, other_role, row["id"],
            _dumps(materials), _dumps(DEFAULT_QUESTION_ACTIONS),
            row["priority"], now_iso, subject, now_iso, subject,
        ),
    )
    _event(
        conn, question_id, "question", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={
            "question": question, "parent_work_id": work_id,
            "materials": materials, "requester": subject,
        },
    )
    merged_checkpoint = _merge_checkpoint(row["checkpoint"], checkpoint_update)
    _release_claim(conn, claim["id"], "asked", now_iso)
    update = conn.execute(
        "UPDATE work_items SET status = 'waiting_answer', waiting_reason = ?,"
        " checkpoint = ?, revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (
            f"等待 {other_subject} 答复 {question_id}", _dumps(merged_checkpoint),
            now_iso, subject, work_id, row["revision"],
        ),
    )
    if update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    _event(
        conn, work_id, "asked", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={
            "question_work_id": question_id, "question": question,
            "materials": materials, "checkpoint": checkpoint_update,
        },
    )
    new_revision = row["revision"] + 1
    result = {
        "work_id": work_id,
        "status": "waiting_answer",
        "question_work_id": question_id,
        "assignee": other_subject,
        "revision": new_revision,
    }
    _store_operation(
        conn, project_id, operation_id, "work.ask", fingerprint, work_id,
        subject, result,
    )
    return result


def reply_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "答复")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["reply"], "work.reply", work_id, subject
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    if row["kind"] != "question":
        raise WriteError("reply 只能答复问题事项（kind=question）", status=400)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "答复")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    _require_action_allowed(row, "reply")
    _check_revision(row["revision"], expected)
    claim = _require_claim(conn, work_id, body.get("claim_id"), subject, now)
    answer = body.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise WriteError("answer 必须是非空字符串")
    answer = answer.strip()
    materials = _materials(body.get("materials"))
    parent_id = row["parent_id"]
    if not parent_id:
        raise WriteError("问题事项缺少原工作引用", status=409)
    parent = conn.execute(
        "SELECT * FROM work_items WHERE id = ? AND project_id = ?",
        (parent_id, project_id),
    ).fetchone()
    if parent is None:
        raise WriteError(f"原工作不存在：{parent_id}", status=409)
    if parent["status"] != "waiting_answer":
        raise WriteError(
            f"原工作 {parent_id} 当前状态为 {parent['status']}，不在等待答复",
            status=409,
        )
    now_iso = _iso(now)
    _release_claim(conn, claim["id"], "replied", now_iso)
    child_update = conn.execute(
        "UPDATE work_items SET status = 'done', result = ?, closed_at = ?,"
        " revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (
            _dumps({"answer": answer, "materials": materials}), now_iso,
            now_iso, subject, work_id, row["revision"],
        ),
    )
    if child_update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    _event(
        conn, work_id, "replied", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={
            "answer": answer, "materials": materials, "claim_id": claim["id"],
            "parent_work_id": parent_id,
        },
    )
    parent_update = conn.execute(
        "UPDATE work_items SET status = 'ready', waiting_reason = NULL,"
        " revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (now_iso, subject, parent_id, parent["revision"]),
    )
    if parent_update.rowcount != 1:
        raise WriteError("原工作修订冲突：请重新读取后重试", status=409)
    _event(
        conn, parent_id, "reply", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={
            "question_work_id": work_id, "answer": answer,
            "materials": materials,
        },
    )
    result = {
        "work_id": work_id,
        "status": "done",
        "revision": row["revision"] + 1,
        "parent_work_id": parent_id,
        "parent_status": "ready",
        "parent_revision": parent["revision"] + 1,
    }
    _store_operation(
        conn, project_id, operation_id, "work.reply", fingerprint, work_id,
        subject, result,
    )
    return result


def complete_work(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    subject = require_work_caller(caller, project_id, "完成工作")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["complete"], "work.complete",
        work_id, subject,
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    if row["kind"] == "question":
        raise WriteError("问题事项请用 reply 答复", status=400)
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = _delegation_info(conn, project_id, row["version_id"], cache)
    _require_actor_for_role(subject, info, row["required_role"], "完成")
    now = _now_dt()
    _expire_claims(conn, project_id, cache, now)
    row = _work_row(conn, project_id, work_id)
    _require_action_allowed(row, "complete")
    _check_revision(row["revision"], expected)
    claim = _require_claim(conn, work_id, body.get("claim_id"), subject, now)
    if "result" not in body:
        raise WriteError("complete 必须给出 result（业务结果）")
    result_value = body.get("result")
    note = body.get("note")
    if note is not None and not isinstance(note, str):
        raise WriteError("note 必须是字符串")
    now_iso = _iso(now)
    _release_claim(conn, claim["id"], "completed", now_iso)
    update = conn.execute(
        "UPDATE work_items SET status = 'done', result = ?, closed_at = ?,"
        " revision = revision + 1, updated_at = ?, updated_by = ?"
        " WHERE id = ? AND revision = ?",
        (_dumps(result_value), now_iso, now_iso, subject, work_id, row["revision"]),
    )
    if update.rowcount != 1:
        raise WriteError("工作修订冲突：请重新读取当前状态", status=409)
    _event(
        conn, work_id, "completed", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={"result": result_value, "note": note, "claim_id": claim["id"]},
    )
    result = {
        "work_id": work_id,
        "status": "done",
        "revision": row["revision"] + 1,
    }
    _store_operation(
        conn, project_id, operation_id, "work.complete", fingerprint, work_id,
        subject, result,
    )
    return result


def late_evidence(
    conn: sqlite3.Connection, project_id: str, work_id: str, body: dict[str, Any],
    *, caller,
) -> dict[str, Any]:
    """迟到风险的独立补证路径：只追加事件，不改变当前状态与修订号。"""
    subject = require_work_caller(caller, project_id, "迟到补证")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, ACTION_KEYS["late-evidence"], "work.late-evidence",
        work_id, subject,
    )
    if replay is not None:
        return replay
    row = _work_row(conn, project_id, work_id)
    if "evidence" not in body or body.get("evidence") is None:
        raise WriteError("late-evidence 必须给出 evidence")
    claims = _claims(conn, work_id)
    mine = [claim for claim in claims if claim["subject_id"] == subject]
    if not mine:
        raise WriteError(
            "迟到补证只接受该工作曾经的领取主体；当前凭据主体没有领取记录",
            status=403,
        )
    claim_id = body.get("claim_id")
    if claim_id is not None:
        if isinstance(claim_id, bool) or not isinstance(claim_id, int):
            raise WriteError("claim_id 必须是整数")
        matched = [claim for claim in mine if claim["id"] == claim_id]
        if not matched:
            raise WriteError(f"领取记录 {claim_id} 不属于当前主体或本工作", status=403)
    _check_revision(row["revision"], expected)
    event_id = _event(
        conn, work_id, "late_evidence", subject=subject, actor=caller.actor,
        key_id=caller.key_id,
        body={"evidence": body.get("evidence"), "claim_id": claim_id},
    )
    result = {"work_id": work_id, "late": True, "event_id": event_id}
    _store_operation(
        conn, project_id, operation_id, "work.late-evidence", fingerprint,
        work_id, subject, result,
    )
    return result
