"""测试域阶段命令（090）：测试Agent选版与从闭合用例清单生成run。

- ``select_test_agent``：测试Agent接版，建立唯一测试责任；只写委派，不写节点、
  不封版、不改测试版本号。
- ``materialize_test_runs``：测试阶段把闭合的``版本.用例清单``落成
  ``版本.测试用例``的run行（id=<版本>--<用例>，state=todo）；幂等、不封版。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import contract_binding, identity, init_flow, write_service
from .errors import WriteError

SELECT_BODY_KEYS: frozenset[str] = frozenset()
RUNS_BODY_KEYS: frozenset[str] = frozenset()


def _now() -> str:
    return init_flow._now()


def _table_id(conn: sqlite3.Connection, project_id: str, name: str) -> str:
    row = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? AND name = ?", (project_id, name)
    ).fetchone()
    if row is None:
        raise WriteError(f"项目缺少表「{name}」")
    return row["id"]


def _fields(conn: sqlite3.Connection, table_id: str) -> dict[str, sqlite3.Row]:
    return {
        row["id"]: row
        for row in conn.execute("SELECT * FROM fields WHERE table_id = ?", (table_id,)).fetchall()
    }


def _field(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    return next((field for field in fields.values() if field["name"] == name), None)


def _row(conn: sqlite3.Connection, table_id: str, row_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        return None
    try:
        data = json.loads(row["data"])
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def _list(value: object) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    return [str(value)]


def _version_table(conn: sqlite3.Connection, project_id: str) -> tuple[str, dict[str, sqlite3.Row]]:
    table_id = _table_id(conn, project_id, "版本管理")
    fields = _fields(conn, table_id)
    for name in ("版本号", "发布状态", "独立需求管理", "依赖需求管理", "关联的已知bug"):
        if _field(fields, name) is None:
            raise WriteError(f"版本表缺少字段「{name}」")
    return table_id, fields


def _test_actor(conn: sqlite3.Connection, project_id: str, caller) -> tuple[str, str, dict[str, Any]]:
    if caller is None or caller.auth_mode != "key" or not caller.key_id:
        raise WriteError("测试域命令必须使用有效的项目 API Key", status=401, code="auth_required")
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403, code="forbidden")
    if contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT:
        agent = identity.resolve_agent(conn, caller, project_id)
        if agent["role"] != "test":
            raise WriteError(f"只有测试 Agent 可以执行该动作；{agent['id']} 不是测试 Agent", status=403)
        return agent["id"], "", {"config_revision": 0}
    state = init_flow._load_state(conn, project_id)
    if not state["exists"] or not state["managed_pilot"]:
        raise WriteError("项目未启用受管试点，不能执行测试域受管命令", status=403)
    subject = caller.subject_id or caller.actor
    agent = next((item for item in state["agents"] if item.get("id") == subject), None)
    if agent is None:
        raise WriteError(f"执行主体 {subject} 不在项目名册内", status=403)
    if agent.get("role") != "test":
        raise WriteError(f"只有测试 Agent 可以执行该动作；{subject} 不是测试 Agent", status=403)
    entries = [
        entry for entry in state["entries"]
        if entry.get("agent_id") == subject and entry.get("active", True)
    ]
    if len(entries) != 1:
        raise WriteError(
            f"测试 Agent {subject} 必须有且只有一个有效入口（当前 {len(entries)} 个）",
            status=400,
        )
    entry_id = entries[0]["id"]
    if not init_flow._agent_has_connectivity_proof(
        conn, project_id, state, subject, include_legacy_drills=False
    ):
        raise WriteError(
            f"测试 Agent {subject} 尚未完成到 TF 平台的连通性校验，不能选择/测试版本",
            status=400,
        )
    return subject, entry_id, state


def _node_values(fields: dict[str, sqlite3.Row], data: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"):
        field = _field(fields, name)
        out[name] = str(data.get(field["id"]) or "") if field is not None else ""
    return out


def _require_rolled_out_version(conn: sqlite3.Connection, project_id: str, version_id: str,
                                subject: str) -> tuple[str, dict[str, sqlite3.Row], dict[str, Any], dict[str, Any]]:
    table_id, fields = _version_table(conn, project_id)
    data = _row(conn, table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}")
    status_field = _field(fields, "发布状态")
    if str(data.get(status_field["id"])) != "planned":
        raise WriteError(f"版本 {version_id} 发布状态不是 planned，不能执行测试域选版/准备")
    nodes = _node_values(fields, data)
    if nodes["开发验收"] != "done":
        raise WriteError(f"版本 {version_id} 前四灯尚未完成（当前开发验收={nodes['开发验收'] or '空'}），不能选择测试Agent/开始测试")
    latest = init_flow._latest_delegation(conn, project_id, version_id)
    if latest is None or not latest.get("dev_agent"):
        raise WriteError(f"版本 {version_id} 缺少开发责任委派")
    if contract_binding.binding(conn, project_id)["contract"] != contract_binding.IDENTITY_CONTRACT:
        contributors = set(init_flow._contributions(conn, project_id, version_id))
        if subject == latest.get("dev_agent") or subject in contributors:
            raise WriteError(f"测试 Agent {subject} 已参与版本 {version_id} 开发，不得同版自验", status=403)
    return table_id, fields, data, latest


def select_test_agent(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """测试Agent选择版本，建立唯一测试责任；不写节点、不封版、不改测试版本号。"""
    if body is not None and not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body or {}) - SELECT_BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    if contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT:
        agent = identity.resolve_agent(conn, caller, project_id)
        if agent["role"] != "test":
            raise WriteError("只有测试 Agent 可以选择测试责任", status=403, code="forbidden")
        subject = agent["id"]
        table_id, fields = _version_table(conn, project_id)
        data = _row(conn, table_id, version_id)
        if data is None:
            raise WriteError(f"版本不存在：{version_id}")
        status_field = _field(fields, "发布状态")
        if str(data.get(status_field["id"])) != "planned":
            raise WriteError(f"版本 {version_id} 发布状态不是 planned，不能选择测试责任")
        nodes = _node_values(fields, data)
        if nodes["测试"] != "todo" or nodes["测试验收"] != "todo":
            raise WriteError(
                f"版本 {version_id} 已进入/完成测试阶段，不能再改选测试 Agent"
            )
        row = conn.execute(
            "SELECT status FROM deliveries WHERE project_id = ? AND version_id = ?"
            " ORDER BY created_at DESC LIMIT 1",
            (project_id, version_id),
        ).fetchone() if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='deliveries'"
        ).fetchone() else None
        if row is not None and row["status"] in ("sealed", "released"):
            raise WriteError(f"版本 {version_id} 已封存/发布，不能再改选测试 Agent", status=409)
        latest = init_flow._latest_delegation(conn, project_id, version_id)
        if latest is None or not latest.get("dev_agent"):
            raise WriteError(f"版本 {version_id} 缺少开发责任委派")
        if latest.get("test_agent") == subject:
            return {
                "version": version_id, "test_agent": subject, "test_entry": None,
                "revision": latest.get("revision"), "already": True,
            }
        if latest.get("test_agent") not in (None, "") and nodes["测试设计"] == "done":
            # ②完成后更换测试责任：退回②重新审阅，保留清单与证据
            name_to_id = {field["name"]: field["id"] for field in fields.values()}
            reset_values = {
                name_to_id[name]: "todo"
                for name in ("测试设计", "测试", "测试验收")
                if name in name_to_id
            }
            revision = int(latest.get("revision") or 0) + 1
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
                "  project_revision, source, status, created_at, created_by)"
                " VALUES (?, ?, ?, ?, ?, ?, NULL, 0, 'test_select', 'effective', ?, ?)",
                (
                    project_id, version_id, revision, latest.get("dev_agent"), latest.get("dev_entry"),
                    subject, _now(), caller.actor,
                ),
            )
            write_service.update_row(
                conn, table_id, version_id, {"values": reset_values},
                actor=caller.actor, origin=origin, key_id=caller.key_id,
                subject=subject, caller_project_id=caller.project_id,
            )
            return {
                "version": version_id, "test_agent": subject, "test_entry": None,
                "revision": revision, "already": False, "reset_stages": ["测试设计", "测试", "测试验收"],
            }
        revision = int(latest.get("revision") or 0) + 1
        conn.execute(
            "INSERT INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
            "  project_revision, source, status, created_at, created_by)"
            " VALUES (?, ?, ?, ?, ?, ?, NULL, 0, 'test_select', 'effective', ?, ?)",
            (
                project_id, version_id, revision, latest.get("dev_agent"), latest.get("dev_entry"),
                subject, _now(), caller.actor,
            ),
        )
        return {
            "version": version_id, "test_agent": subject, "test_entry": None,
            "revision": revision, "already": False,
        }
    subject, entry_id, state = _test_actor(conn, project_id, caller)
    table_id, fields, data, latest = _require_rolled_out_version(conn, project_id, version_id, subject)
    nodes = _node_values(fields, data)
    if nodes["测试"] != "todo" or nodes["测试验收"] != "todo":
        raise WriteError(
            f"版本 {version_id} 已进入/完成测试阶段（测试={nodes['测试'] or '空'}，测试验收={nodes['测试验收'] or '空'}），不能再选择测试Agent"
        )
    current_agent = latest.get("test_agent")
    current_entry = latest.get("test_entry")
    if current_agent:
        if current_agent == subject and current_entry == entry_id:
            return {
                "version": version_id, "test_agent": subject, "test_entry": entry_id,
                "revision": latest.get("revision"), "already": True,
            }
        raise WriteError(f"版本 {version_id} 已有测试责任 Agent {current_agent}，不能改选", status=409)
    # 已封存/已发布交付不允许再补选测试责任
    row = conn.execute(
        "SELECT status FROM deliveries WHERE project_id = ? AND version_id = ?"
        " ORDER BY created_at DESC LIMIT 1",
        (project_id, version_id),
    ).fetchone() if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='deliveries'"
    ).fetchone() else None
    if row is not None and row["status"] in ("sealed", "released"):
        raise WriteError(f"版本 {version_id} 已封存/发布，不能再补选测试Agent", status=409)
    revision = int(latest.get("revision") or 0) + 1
    conn.execute(
        "INSERT INTO version_delegations"
        " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
        "  project_revision, source, status, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'test_select', 'effective', ?, ?)",
        (
            project_id, version_id, revision, latest.get("dev_agent"), latest.get("dev_entry"),
            subject, entry_id, int(state.get("config_revision") or 0), _now(), caller.actor,
        ),
    )
    return {
        "version": version_id, "test_agent": subject, "test_entry": entry_id,
        "revision": revision, "already": False,
    }


def materialize_test_runs(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """测试阶段把闭合``版本.用例清单``落成run行并追加``版本.测试用例``。"""
    if body is not None and not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body or {}) - RUNS_BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    subject, entry_id, _state = _test_actor(conn, project_id, caller)
    table_id, fields, data, latest = _require_rolled_out_version(conn, project_id, version_id, subject)
    nodes = _node_values(fields, data)
    if nodes["测试验收"] != "todo":
        raise WriteError(
            f"版本 {version_id} 测试验收已推进（{nodes['测试验收'] or '空'}），不能再生成/变更执行记录"
        )
    if (
        latest.get("test_agent") != subject
        or (latest.get("test_entry") or "") != (entry_id or "")
    ):
        raise WriteError(
            f"版本 {version_id} 尚未由当前测试Agent {subject} 选择；先执行 tf-test-implement --select",
            status=403,
        )
    manifest_field = _field(fields, "用例清单")
    if manifest_field is None:
        raise WriteError("版本表缺少「用例清单」字段，无法从闭合清单生成run")
    manifest = _list(data.get(manifest_field["id"]))
    runs_field = _field(fields, "测试用例")
    if runs_field is None:
        raise WriteError("版本表缺少「测试用例」字段，无法纳入run")

    case_table_id = _table_id(conn, project_id, "测试用例")
    case_ids = {
        row[0] for row in conn.execute(
            "SELECT id FROM row_records WHERE table_id = ?", (case_table_id,)
        ).fetchall()
    }
    missing_cases = [case_id for case_id in manifest if case_id not in case_ids]
    if missing_cases:
        raise WriteError("版本用例清单引用不存在的用例：" + "、".join(missing_cases))

    run_table_id = _table_id(conn, project_id, "用例执行情况")
    run_fields = _fields(conn, run_table_id)
    for name in ("执行编号", "用例号", "用例", "执行状态"):
        if _field(run_fields, name) is None:
            raise WriteError(f"执行记录表缺少字段「{name}」")
    case_no_fid = _field(run_fields, "用例号")["id"]
    case_fid = _field(run_fields, "用例")["id"]
    state_fid = _field(run_fields, "执行状态")["id"]
    id_fid = _field(run_fields, "执行编号")["id"]

    existing_runs = _list(data.get(runs_field["id"]))
    merged = list(existing_runs)
    created: list[str] = []
    for case_id in manifest:
        run_id = f"{version_id}--{case_id}"
        existing_data = _row(conn, run_table_id, run_id)
        if existing_data is not None:
            if str(existing_data.get(case_no_fid) or "") != case_id:
                raise WriteError(
                    f"执行记录 {run_id} 的用例号与清单不一致：{existing_data.get(case_no_fid)}"
                )
            if case_id not in _list(existing_data.get(case_fid)):
                raise WriteError(f"执行记录 {run_id} 的用例关系未指向 {case_id}")
        else:
            write_service.create_row(
                conn, run_table_id, run_id,
                {"values": {
                    id_fid: run_id, case_no_fid: case_id, case_fid: [case_id], state_fid: "todo",
                }},
                actor=caller.actor, origin=origin, key_id=caller.key_id,
                subject=subject, caller_project_id=caller.project_id,
            )
            created.append(run_id)
        if run_id not in merged:
            merged.append(run_id)
    if merged != existing_runs:
        write_service.update_row(
            conn, table_id, version_id,
            {"values": {runs_field["id"]: merged}},
            actor=caller.actor, origin=origin, key_id=caller.key_id,
            subject=subject, caller_project_id=caller.project_id,
            allow_sealed_test_runs=True,
        )
    extra = [run_id for run_id in existing_runs if run_id not in {f"{version_id}--{c}" for c in manifest}]
    return {
        "version": version_id, "test_agent": subject, "manifest": manifest,
        "runs": merged, "created_runs": created, "extra_runs": extra,
    }
