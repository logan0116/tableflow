"""075 同机独立用户实测与反例（DEP-17-BR）。

- 每次用户旅程尝试独立追加：绑定断言、交付摘要、环境、测试主体与证据；
  原清单与旧尝试只读，后一次成功不能覆盖前一次失败。
- 环境阻塞单独记录，不登记产品缺陷；未解决前第六灯不能通过。
- 确认一次用户可见产品错误时同事务完成：原版永久否决、缺陷登记、
  指向开发主体（A）的修复待办；重放不重复，后续成功不能改判。
- 仅在存在封版交付的版本上生效；未封版旧项目保持旧规则。
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import delivery_flow as df, init_flow, version_stage, work_flow
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
ATTEMPT_KEYS = frozenset({
    "operation_id", "expected_revision", "kind", "case_id", "entry", "steps",
    "expected", "actual", "outcome", "evidence", "environment", "user",
    "initial_state", "forbidden", "runtime", "internal", "assertion", "note",
    "verifies_attempt_id",
})
BLOCK_KEYS = frozenset({
    "operation_id", "expected_revision", "case_id", "reason", "environment",
    "recovery_owner", "evidence",
})
RESOLVE_KEYS = frozenset({"operation_id", "expected_revision", "resolution"})


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _load(raw: object, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(str(raw))
    except (TypeError, ValueError):
        return default


def _dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return bool(value.strip())
    return bool(value)


def _require_test_subject(conn: sqlite3.Connection, project_id: str, version_id: str, subject: str) -> dict[str, Any]:
    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = work_flow._delegation_info(conn, project_id, version_id, cache)
    if info["status"] != "effective":
        problems = "；".join(info.get("problems") or [info["status"]])
        raise WriteError(f"版本 {version_id} 当前委派不可执行实测：{problems}", status=409)
    test_agent = info.get("test_agent")
    if subject != test_agent:
        raise WriteError(
            f"本次实测只能由本版验收主体 {test_agent} 提交（当前凭据主体 {subject}）",
            status=403,
        )
    return info


def _manifest_cases(manifest: dict[str, Any]) -> list[str]:
    raw = manifest.get("acceptance_minimum")
    ids: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item.strip():
                ids.append(item.strip())
            elif isinstance(item, dict) and isinstance(item.get("case_id"), str):
                ids.append(item["case_id"])
    if not ids:
        cases = manifest.get("cases")
        if isinstance(cases, dict):
            ids = [str(key) for key in cases]
    return sorted(dict.fromkeys(ids))


def _environment_problems(delivery_row: sqlite3.Row, environment: object) -> list[str]:
    problems: list[str] = []
    if not isinstance(environment, dict) or not environment:
        return ["environment 必须给出现场、部署代次、包摘要、复原与清理核验"]
    digest = df._normalize_digest(environment.get("artifact_digest"))
    if digest is None or digest != delivery_row["artifact_digest"]:
        problems.append(
            f"实测现场包摘要与封版不一致（现场 {environment.get('artifact_digest')}，封版 {delivery_row['artifact_digest']}）"
        )
    for key in ("site", "deployment_generation", "launch_state"):
        if not isinstance(environment.get(key), str) or not environment[key].strip():
            problems.append(f"environment.{key} 必须是非空字符串")
    if not _truthy(environment.get("reset_before")):
        problems.append("实测前未核验现场复原（environment.reset_before）")
    if not _truthy(environment.get("cleaned_after")):
        problems.append("实测后未核验清理（environment.cleaned_after）")
    return problems


def _require_sealed_delivery(
    conn: sqlite3.Connection, project_id: str, delivery_id: str
) -> sqlite3.Row:
    row = df._delivery_row(conn, project_id, delivery_id)
    if row["status"] not in ("sealed", "released"):
        raise WriteError(
            f"交付 {delivery_id} 当前状态为 {row['status']}，不再接受新的实测尝试",
            status=409,
        )
    artifact_path = df._resolve_artifact(row["artifact_ref"])
    if not artifact_path.is_file() or not os.access(artifact_path, os.R_OK):
        raise WriteError(f"封存制品不可取用：{row['artifact_ref']}", status=409)
    current, _size = df._sha256_file(artifact_path)
    if current != row["artifact_digest"]:
        raise WriteError("封存制品摘要已变化，禁止继续实测；请恢复原包或另开新版本", status=409)
    return row


def _field_by_name(fields: dict[str, sqlite3.Row], name: str):
    return next((f for f in fields.values() if f["name"] == name), None)


def _bug_table(conn: sqlite3.Connection, project_id: str):
    tables = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? ORDER BY id", (project_id,)
    ).fetchall()
    for table in tables:
        fields = df._fields(conn, table["id"])
        names = {f["name"] for f in fields.values()}
        if {"编号", "标题", "状态", "证据", "发现版本号"} <= names:
            return table["id"], fields
    return None, None


def _case_table(conn: sqlite3.Connection, project_id: str):
    tables = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? ORDER BY id", (project_id,)
    ).fetchall()
    for table in tables:
        fields = df._fields(conn, table["id"])
        names = {f["name"] for f in fields.values()}
        if {"用例号", "用例名"} <= names:
            return table["id"], fields
    return None, None


def _enum_default(field: sqlite3.Row, preferred: tuple[str, ...]) -> str | None:
    options = _load(field["options"], {})
    items = options.get("items") if isinstance(options, dict) else options
    values = [item.get("value") for item in items if isinstance(item, dict)] if isinstance(items, list) else []
    for value in preferred:
        if value in values:
            return value
    return values[0] if values else None


def _attempt_view(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "attempt_id": row["attempt_id"],
        "delivery_id": row["delivery_id"],
        "version_id": row["version_id"],
        "case_id": row["case_id"],
        "kind": row["kind"],
        "subject_id": row["subject_id"],
        "actor": row["actor"],
        "entry": row["entry"],
        "assertion": _load(row["assertion"], {}),
        "environment": _load(row["environment"], {}),
        "observed": _load(row["observed"], {}),
        "outcome": row["outcome"],
        "evidence": _load(row["evidence"], row["evidence"]),
        "delivery_digest": row["delivery_digest"],
        "manifest_digest": row["manifest_digest"],
        "created_at": row["created_at"],
    }


def _attempts(conn: sqlite3.Connection, delivery_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM journey_attempts WHERE delivery_id = ? ORDER BY id", (delivery_id,)
    ).fetchall()
    return [_attempt_view(row) for row in rows]


def _blocks(conn: sqlite3.Connection, delivery_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM journey_blocks WHERE delivery_id = ? ORDER BY id", (delivery_id,)
    ).fetchall()
    return [
        {
            "block_id": row["id"],
            "delivery_id": row["delivery_id"],
            "case_id": row["case_id"],
            "reason": row["reason"],
            "environment": _load(row["environment"], {}),
            "recovery_owner": row["recovery_owner"],
            "status": row["status"],
            "subject_id": row["subject_id"],
            "created_at": row["created_at"],
            "resolved_at": row["resolved_at"],
            "resolution": _load(row["resolution"], row["resolution"]),
        }
        for row in rows
    ]


def _veto(conn: sqlite3.Connection, delivery_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM delivery_vetoes WHERE delivery_id = ?", (delivery_id,)
    ).fetchone()
    if row is None:
        return None
    return {
        "delivery_id": row["delivery_id"],
        "version_id": row["version_id"],
        "defect_id": row["defect_id"],
        "attempt_id": row["attempt_id"],
        "reason": row["reason"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
    }


def _validate_assertion(body: dict[str, Any]) -> dict[str, Any] | None:
    problems: list[str] = []
    for key in ("entry", "steps", "expected", "actual"):
        value = body.get(key)
        if isinstance(value, str):
            if not value.strip():
                problems.append(f"{key} 不能为空")
        elif isinstance(value, list) and key == "steps":
            if not value or any(not isinstance(s, str) or not s.strip() for s in value):
                problems.append("steps 必须是非空字符串数组")
        else:
            problems.append(f"{key} 必须是非空字符串" + ("或字符串数组" if key == "steps" else ""))
    return None if not problems else problems  # type: ignore[return-value]


def _assertion_problems(body: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for key in ("entry", "expected", "actual"):
        value = body.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{key} 必须是非空字符串")
    steps = body.get("steps")
    if isinstance(steps, list):
        if not steps or any(not isinstance(s, str) or not s.strip() for s in steps):
            problems.append("steps 必须是非空字符串数组")
    elif not isinstance(steps, str) or not steps.strip():
        problems.append("steps 必须是非空字符串或字符串数组")
    return problems


def _evidence_problems(evidence: object) -> list[str]:
    if evidence is None:
        return ["缺少证据（evidence）"]
    if isinstance(evidence, str):
        return [] if evidence.strip() else ["证据不能为空"]
    if isinstance(evidence, (list, dict)):
        return [] if evidence else ["证据不能为空"]
    return ["evidence 必须是字符串、数组或对象"]


def _case_snapshot(manifest: dict[str, Any], case_id: str | None) -> dict[str, Any]:
    if not case_id:
        return {}
    cases = manifest.get("cases")
    if isinstance(cases, dict) and isinstance(cases.get(case_id), dict):
        return cases[case_id]
    return {}


def _relation_value(value: object) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, str)]
    return []


def _create_defect(
    conn: sqlite3.Connection, project_id: str, delivery_row: sqlite3.Row,
    attempt_id: str, body: dict[str, Any], finding_key: str, subject: str,
    caller, origin: str, manifest: dict[str, Any],
) -> str | None:
    table_id, fields = _bug_table(conn, project_id)
    if table_id is None or fields is None:
        return None
    bug_id = "BUG-J-" + hashlib.sha256(
        f"{delivery_row['id']}:{finding_key}".encode("utf-8")
    ).hexdigest()[:10]
    if conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (table_id, bug_id)
    ).fetchone():
        return bug_id
    values: dict[str, Any] = {}
    case_id = body.get("case_id") if isinstance(body.get("case_id"), str) else None

    def put(name: str, value: object) -> None:
        field = _field_by_name(fields, name)
        if field is not None:
            values[field["id"]] = value

    steps = body.get("steps")
    if isinstance(steps, list):
        steps = "；".join(str(s) for s in steps)
    evidence = body.get("evidence")
    env = body.get("environment") if isinstance(body.get("environment"), dict) else {}
    put("编号", bug_id)
    put("标题", f"[{delivery_row['version_id']}] 用户实测失败 · {case_id or '独立反例'}")
    put("状态", "open")
    severity = _field_by_name(fields, "严重度")
    if severity is not None:
        put("严重度", _enum_default(severity, ("critical", "major", "minor", "blocker")))
    source = _field_by_name(fields, "来源")
    if source is not None:
        put("来源", _enum_default(source, ("test", "manual")))
    put("发现版本号", [delivery_row["version_id"]])
    case_snap = _case_snapshot(manifest, case_id)
    specs = _relation_value(case_snap.get("来源独立需求") or case_snap.get("来源规格"))
    if specs:
        put("关联规格", specs)
    if case_id:
        case_table, _cfields = _case_table(conn, project_id)
        if case_table and conn.execute(
            "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?",
            (case_table, case_id),
        ).fetchone():
            put("关联用例", [case_id])
    evidence_text = (
        f"用户实测失败；用例={case_id or '独立反例'}；入口={body.get('entry')}；"
        f"步骤={steps}；期望={body.get('expected')}；实际={body.get('actual')}；"
        f"证据={json.dumps(evidence, ensure_ascii=False)}；"
        f"环境={json.dumps(env, ensure_ascii=False)}；尝试={attempt_id}"
    )
    put("证据", evidence_text)
    put("剩余事项", "修复后由新版本重新走版本初始化并复验原反例与适用回归")
    delegation = manifest.get("delegation") or {}
    dev_agent = (delegation.get("delegation") or {}).get("dev_agent")
    if dev_agent:
        put("负责人", dev_agent)
    from . import write_service

    write_service.create_row(
        conn, table_id, bug_id, {"values": values}, actor=subject, origin=origin,
        key_id=caller.key_id, subject=subject, caller_project_id=caller.project_id,
    )
    return bug_id


def _create_fix_work(
    conn: sqlite3.Connection, project_id: str, delivery_row: sqlite3.Row,
    bug_id: str | None, attempt_id: str, body: dict[str, Any], manifest: dict[str, Any],
) -> str:
    token = hashlib.sha256(
        f"{delivery_row['id']}:{bug_id or attempt_id}".encode("utf-8")
    ).hexdigest()[:12]
    work_id = f"W-fix-{token}"
    if conn.execute("SELECT 1 FROM work_items WHERE id = ?", (work_id,)).fetchone():
        return work_id
    delegation = manifest.get("delegation") or {}
    dev_agent = (delegation.get("delegation") or {}).get("dev_agent") or "开发主体"
    now = _now()
    materials = [{
        "kind": "defect_reproduction",
        "defect_id": bug_id,
        "delivery_id": delivery_row["id"],
        "version_id": delivery_row["version_id"],
        "attempt_id": attempt_id,
        "case_id": body.get("case_id"),
        "steps": body.get("steps"),
        "expected": body.get("expected"),
        "actual": body.get("actual"),
        "evidence": body.get("evidence"),
        "environment": body.get("environment"),
        "artifact_digest": delivery_row["artifact_digest"],
    }]
    conn.execute(
        "INSERT INTO work_items"
        " (id, project_id, version_id, kind, title, summary, required_role, status,"
        "  source, materials, allowed_actions, checkpoint, priority, revision,"
        "  created_at, created_by, updated_at, updated_by)"
        " VALUES (?, ?, ?, 'work', ?, ?, 'dev', 'ready', 'defect_fix', ?, ?, ?, 1,"
        "  1, ?, 'system', ?, 'system')",
        (
            work_id, project_id, delivery_row["version_id"],
            f"修复 {delivery_row['version_id']} 缺陷 {bug_id or '用户实测失败'}",
            f"B 实测确认用户可见缺陷；按原反例修复并交新版本复验（责任主体：{dev_agent}）",
            _dumps(materials),
            _dumps(["claim", "renew", "unclaim", "checkpoint", "ask"]),
            _dumps({"defect_id": bug_id, "attempt_id": attempt_id}),
            now, now,
        ),
    )
    conn.execute(
        "INSERT INTO work_events"
        " (work_id, kind, author_subject, author_actor, key_id, body, created_at)"
        " VALUES (?, 'created', 'system', 'system', NULL, ?, ?)",
        (
            work_id,
            _dumps({
                "source": "defect_fix", "defect_id": bug_id,
                "attempt_id": attempt_id, "version_id": delivery_row["version_id"],
            }),
            now,
        ),
    )
    return work_id


def _defect_candidate(  # P33：旅程失败只返回缺陷候选/确认信息，不自动登记/否决/继任
    conn: sqlite3.Connection, project_id: str, delivery_row: sqlite3.Row,
    attempt_id: str, body: dict[str, Any], manifest: dict[str, Any],
    case_id: str | None,
) -> dict[str, Any]:
    """098 A7-A：旅程失败只返回可交给tf-register预览确认的缺陷候选，不写业务行。"""
    table_id, fields = _bug_table(conn, project_id)
    severity_value = "major"
    source_value = "test"
    if fields is not None:
        severity = _field_by_name(fields, "严重度")
        if severity is not None:
            severity_value = _enum_default(severity, ("critical", "major", "minor", "blocker")) or "major"
        source = _field_by_name(fields, "来源")
        if source is not None:
            source_value = _enum_default(source, ("test", "manual")) or "test"
    steps = body.get("steps")
    if isinstance(steps, list):
        steps = "；".join(str(s) for s in steps)
    evidence = body.get("evidence")
    env = body.get("environment") if isinstance(body.get("environment"), dict) else {}
    case_snap = _case_snapshot(manifest, case_id)
    specs = _relation_value(case_snap.get("来源独立需求") or case_snap.get("来源规格"))
    evidence_text = (
        f"用户实测失败；用例={case_id or '独立反例'}；入口={body.get('entry')}；"
        f"步骤={steps}；期望={body.get('expected')}；实际={body.get('actual')}；"
        f"证据={json.dumps(evidence, ensure_ascii=False)}；"
        f"环境={json.dumps(env, ensure_ascii=False)}；尝试={attempt_id}"
    )
    delegation = manifest.get("delegation") or {}
    dev_agent = (delegation.get("delegation") or {}).get("dev_agent")
    return {
        "type": "bug",
        "title": f"[{delivery_row['version_id']}] 用户实测失败 · {case_id or '独立反例'}",
        "severity": severity_value,
        "source": source_value,
        "found_version": delivery_row["version_id"],
        "evidence": evidence_text,
        "case_id": case_id,
        "attempt_id": attempt_id,
        "delivery_id": delivery_row["id"],
        "specs": specs,
        "owner": dev_agent or None,
        "requires_confirmation": True,
        "next_step": "请用 tf-register 预览确认单并带确认号 --confirm 登记；本接口不自动登记、不派修、不建继任版本、不写永久否决",
    }


def _sync_run_row(
    conn: sqlite3.Connection, project_id: str, delivery_row: sqlite3.Row,
    case_id: str | None, outcome: str, attempt_id: str, subject: str, origin: str,
    caller, evidence: object, vetoed: bool,
) -> None:
    """run 仍表示单项进度；逐次尝试已独立追加，后一次成功不能覆盖前一次失败。"""
    if not case_id:
        return
    version_id = delivery_row["version_id"]
    table_id, vfields = df._version_table(conn, project_id)
    runs_field = _field_by_name(vfields, "测试用例")
    if runs_field is None or runs_field["type"] != "relation":
        return
    run_table = df._relation_target(runs_field)
    if not run_table:
        return
    run_id = f"{version_id}--{case_id}"
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (run_table, run_id)
    ).fetchone()
    if row is None:
        return
    old = _load(row["data"], {}) or {}
    fields = df._fields(conn, run_table)
    state_field = _field_by_name(fields, "执行状态")
    result_field = _field_by_name(fields, "执行结果")
    evidence_field = _field_by_name(fields, "证据")
    executor_field = _field_by_name(fields, "执行人")
    time_field = _field_by_name(fields, "执行时间")
    if state_field is None or result_field is None:
        return
    current_result = old.get(result_field["id"])
    if current_result == "fail" or (vetoed and outcome == "pass"):
        # 失败后重跑成功只追加新尝试，不改写 run 的失败结论。
        return
    summary = (
        f"用户实测 {outcome}（{attempt_id}）；"
        f"证据={json.dumps(evidence, ensure_ascii=False)[:800]}"
    )
    values: dict[str, Any] = {
        state_field["id"]: "done",
        result_field["id"]: outcome,
    }
    if evidence_field is not None:
        values[evidence_field["id"]] = summary
    if executor_field is not None:
        values[executor_field["id"]] = subject
    if time_field is not None:
        values[time_field["id"]] = _now()
    from . import write_service

    write_service.update_row(
        conn, run_table, run_id, {"values": values}, actor=subject, origin=origin,
        key_id=caller.key_id, subject=subject, caller_project_id=caller.project_id,
        internal=True,
    )


def record_attempt(
    conn: sqlite3.Connection, project_id: str, delivery_id: str,
    body: dict[str, Any], *, caller, origin: str = "agent",
) -> dict[str, Any]:
    subject = df.require_delivery_caller(caller, project_id, "提交用户实测")
    df._project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = df._begin_operation(
        conn, project_id, body, ATTEMPT_KEYS, "journey.attempt", delivery_id, subject
    )
    if replay is not None:
        return replay
    row = _require_sealed_delivery(conn, project_id, delivery_id)
    df._check_revision(int(row["revision"]), expected, "交付")
    _require_test_subject(conn, project_id, row["version_id"], subject)
    manifest = df._load(row["manifest"], {})
    kind = body.get("kind") or "mandatory"
    if kind not in ("mandatory", "independent"):
        raise WriteError("kind 只能是 mandatory 或 independent")
    outcome = body.get("outcome")
    if outcome not in ("pass", "fail"):
        raise WriteError("outcome 只能是 pass 或 fail；环境阻塞请用 blocks 入口，模拟/跳过不能通过")
    if body.get("internal") is True or (
        isinstance(body.get("environment"), dict)
        and body["environment"].get("internal") is True
    ):
        raise WriteError("内部检查/模拟不能作为用户旅程实测", status=403)
    assertion_problems = _assertion_problems(body)
    evidence_problems = _evidence_problems(body.get("evidence"))
    env_problems = _environment_problems(row, body.get("environment"))
    problems = assertion_problems + evidence_problems + env_problems
    mandatory = _manifest_cases(manifest)
    case_id = body.get("case_id")
    if kind == "mandatory":
        if not isinstance(case_id, str) or not case_id.strip():
            problems.append("mandatory 尝试必须给出 case_id")
        elif case_id.strip() not in mandatory:
            problems.append(f"case_id {case_id} 不在封版的最低验收清单中")
    else:
        case_id = case_id.strip() if isinstance(case_id, str) and case_id.strip() else None
    if problems:
        raise WriteError("实测尝试不能成立：" + "；".join(problems))
    case_id = case_id.strip() if isinstance(case_id, str) else None
    environment = body.get("environment") or {}
    assertion = {
        "user": body.get("user"),
        "initial_state": body.get("initial_state"),
        "entry": body.get("entry"),
        "steps": body.get("steps"),
        "expected": body.get("expected"),
        "forbidden": body.get("forbidden"),
        "runtime": body.get("runtime") or {
            "site": environment.get("site"),
            "deployment_generation": environment.get("deployment_generation"),
            "launch_state": environment.get("launch_state"),
        },
        "verifies_attempt_id": body.get("verifies_attempt_id"),
    }
    observed = {"actual": body.get("actual"), "note": body.get("note")}
    attempt_id = "A-" + hashlib.sha256(
        f"{delivery_id}:{operation_id}".encode("utf-8")
    ).hexdigest()[:12]
    now = _now()
    conn.execute(
        "INSERT INTO journey_attempts"
        " (attempt_id, project_id, version_id, delivery_id, case_id, kind, subject_id,"
        "  actor, entry, assertion, environment, observed, outcome, evidence,"
        "  delivery_digest, manifest_digest, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            attempt_id, project_id, row["version_id"], delivery_id, case_id, kind,
            subject, caller.actor, str(body.get("entry")), _dumps(assertion),
            _dumps(environment), _dumps(observed), outcome,
            _dumps(body.get("evidence")), row["artifact_digest"],
            row["manifest_digest"], now,
        ),
    )
    defect_id = None
    fix_work_id = None
    successor = None
    verified_links: list[dict[str, Any]] = []
    vetoed = False
    defect_candidate: dict[str, Any] | None = None
    if outcome == "fail":
        # 098 A7-A：只返回缺陷候选/确认信息；不自动登记、不派修、不建继任、不写 veto。
        defect_candidate = _defect_candidate(
            conn, project_id, row, attempt_id, body, manifest, case_id
        )
    else:
        existing_veto = _veto(conn, delivery_id)
        vetoed = existing_veto is not None
        from . import successor_flow

        verified_links = successor_flow.mark_verified(
            conn, project_id, row, attempt_id, body, caller=caller
        )
    _sync_run_row(
        conn, project_id, row, case_id, outcome, attempt_id, subject, origin,
        caller, body.get("evidence"), vetoed,
    )
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, 'attempt', ?, ?, ?, ?)",
        (
            delivery_id, subject, caller.actor,
            _dumps({
                "attempt_id": attempt_id, "case_id": case_id, "kind": kind,
                "outcome": outcome, "vetoed": vetoed,
                "defect_id": defect_id, "fix_work_id": fix_work_id,
                "requires_confirmation": bool(defect_candidate),
                "defect_candidate": defect_candidate,
            }),
            now,
        ),
    )
    new_revision = int(row["revision"]) + 1
    cur = conn.execute(
        "UPDATE deliveries SET revision = ? WHERE id = ? AND revision = ?",
        (new_revision, delivery_id, int(row["revision"])),
    )
    if cur.rowcount != 1:
        raise WriteError("交付修订冲突：请重新读取当前状态", status=409)
    result = {
        "attempt_id": attempt_id,
        "delivery_id": delivery_id,
        "version_id": row["version_id"],
        "case_id": case_id,
        "kind": kind,
        "outcome": outcome,
        "subject_id": subject,
        "entry": body.get("entry"),
        "revision": new_revision,
        "manifest_digest": row["manifest_digest"],
        "artifact_digest": row["artifact_digest"],
        "vetoed": vetoed,
        "defect_id": defect_id,
        "fix_work_id": fix_work_id,
        "successor": successor,
        "verified_successor_links": verified_links,
        "requires_confirmation": bool(defect_candidate),
        "defect_candidate": defect_candidate,
        "post_release": row["status"] == "released",
    }
    df._store_operation(
        conn, project_id, operation_id, "journey.attempt", fingerprint, subject, result
    )
    return result


def report_block(
    conn: sqlite3.Connection, project_id: str, delivery_id: str,
    body: dict[str, Any], *, caller, origin: str = "agent",
) -> dict[str, Any]:
    subject = df.require_delivery_caller(caller, project_id, "报告环境阻塞")
    df._project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = df._begin_operation(
        conn, project_id, body, BLOCK_KEYS, "journey.block", delivery_id, subject
    )
    if replay is not None:
        return replay
    row = df._delivery_row(conn, project_id, delivery_id)
    df._check_revision(int(row["revision"]), expected, "交付")
    _require_test_subject(conn, project_id, row["version_id"], subject)
    reason = body.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise WriteError("阻塞必须给出 reason")
    recovery_owner = body.get("recovery_owner")
    if not isinstance(recovery_owner, str) or not recovery_owner.strip():
        raise WriteError("阻塞必须明确恢复责任方（recovery_owner）")
    environment = body.get("environment")
    if environment is None:
        environment = {}
    if not isinstance(environment, dict):
        raise WriteError("environment 必须是对象")
    case_id = body.get("case_id")
    if case_id is not None and not isinstance(case_id, str):
        raise WriteError("case_id 必须是字符串或省略")
    now = _now()
    cursor = conn.execute(
        "INSERT INTO journey_blocks"
        " (project_id, delivery_id, version_id, case_id, subject_id, actor, reason,"
        "  environment, recovery_owner, status, created_at, operation_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)",
        (
            project_id, delivery_id, row["version_id"], case_id, subject,
            caller.actor, reason.strip(), _dumps(environment),
            recovery_owner.strip(), now, operation_id,
        ),
    )
    block_id = int(cursor.lastrowid)
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, 'blocked', ?, ?, ?, ?)",
        (
            delivery_id, subject, caller.actor,
            _dumps({
                "block_id": block_id, "case_id": case_id,
                "recovery_owner": recovery_owner.strip(),
                "reason": reason.strip(), "defect_recorded": False,
            }),
            now,
        ),
    )
    new_revision = int(row["revision"]) + 1
    conn.execute(
        "UPDATE deliveries SET revision = ? WHERE id = ? AND revision = ?",
        (new_revision, delivery_id, int(row["revision"])),
    )
    result = {
        "block_id": block_id,
        "delivery_id": delivery_id,
        "version_id": row["version_id"],
        "status": "open",
        "recovery_owner": recovery_owner.strip(),
        "case_id": case_id,
        "defect_recorded": False,
        "revision": new_revision,
        "manifest_digest": row["manifest_digest"],
    }
    df._store_operation(
        conn, project_id, operation_id, "journey.block", fingerprint, subject, result
    )
    return result


def resolve_block(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, block_id: int,
    body: dict[str, Any], *, caller,
) -> dict[str, Any]:
    subject = df.require_delivery_caller(caller, project_id, "解除环境阻塞")
    df._project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = df._begin_operation(
        conn, project_id, body, RESOLVE_KEYS, "journey.resolve", f"{delivery_id}/{block_id}", subject
    )
    if replay is not None:
        return replay
    row = df._delivery_row(conn, project_id, delivery_id)
    df._check_revision(int(row["revision"]), expected, "交付")
    _require_test_subject(conn, project_id, row["version_id"], subject)
    block = conn.execute(
        "SELECT * FROM journey_blocks WHERE id = ? AND project_id = ? AND delivery_id = ?",
        (block_id, project_id, delivery_id),
    ).fetchone()
    if block is None:
        raise WriteError(f"阻塞不存在：{block_id}", status=404)
    if block["status"] != "open":
        raise WriteError(f"阻塞 {block_id} 已解除", status=409)
    now = _now()
    conn.execute(
        "UPDATE journey_blocks SET status = 'resolved', resolved_at = ?, resolution = ?"
        " WHERE id = ?",
        (now, _dumps(body.get("resolution") or {}), block_id),
    )
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, 'block_resolved', ?, ?, ?, ?)",
        (
            delivery_id, subject, caller.actor,
            _dumps({"block_id": block_id, "resolution": body.get("resolution") or {}}),
            now,
        ),
    )
    new_revision = int(row["revision"]) + 1
    conn.execute(
        "UPDATE deliveries SET revision = ? WHERE id = ? AND revision = ?",
        (new_revision, delivery_id, int(row["revision"])),
    )
    result = {
        "block_id": block_id, "delivery_id": delivery_id, "status": "resolved",
        "revision": new_revision,
    }
    df._store_operation(
        conn, project_id, operation_id, "journey.resolve", fingerprint, subject, result
    )
    return result


def get_target(conn: sqlite3.Connection, project_id: str, delivery_id: str, caller) -> dict[str, Any]:
    df.require_delivery_caller(caller, project_id, "读取目标修订")
    row = df._delivery_row(conn, project_id, delivery_id)
    manifest = df._load(row["manifest"], {})
    return {
        "delivery_id": delivery_id,
        "version_id": row["version_id"],
        "target_revision": {
            "source": manifest.get("source"),
            "promises": manifest.get("promises"),
            "frozen_at": manifest.get("frozen_at"),
        },
        "artifact_digest": row["artifact_digest"],
        "manifest_digest": row["manifest_digest"],
    }


def get_checklist(conn: sqlite3.Connection, project_id: str, delivery_id: str, caller) -> dict[str, Any]:
    df.require_delivery_caller(caller, project_id, "读取最低验收清单")
    row = df._delivery_row(conn, project_id, delivery_id)
    manifest = df._load(row["manifest"], {})
    return {
        "delivery_id": delivery_id,
        "version_id": row["version_id"],
        "acceptance_minimum": manifest.get("acceptance_minimum"),
        "cases": manifest.get("cases"),
        "manifest_digest": row["manifest_digest"],
    }


def get_journey(conn: sqlite3.Connection, project_id: str, delivery_id: str, caller) -> dict[str, Any]:
    df.require_delivery_caller(caller, project_id, "读取交付实测记录")
    row = df._delivery_row(conn, project_id, delivery_id)
    manifest = df._load(row["manifest"], {})
    attempts = _attempts(conn, delivery_id)
    blocks = _blocks(conn, delivery_id)
    veto = _veto(conn, delivery_id)
    mandatory = _manifest_cases(manifest)
    case_status: dict[str, Any] = {}
    for case_id in mandatory:
        related = [a for a in attempts if a["case_id"] == case_id and a["kind"] == "mandatory"]
        case_status[case_id] = {
            "required": True,
            "attempts": len(related),
            "passed": any(a["outcome"] == "pass" for a in related),
            "failed": any(a["outcome"] == "fail" for a in related),
        }
    return {
        "delivery_id": delivery_id,
        "version_id": row["version_id"],
        "status": row["status"],
        "revision": int(row["revision"]),
        "manifest_digest": row["manifest_digest"],
        "artifact_digest": row["artifact_digest"],
        "mandatory_cases": mandatory,
        "case_status": case_status,
        "attempts": attempts,
        "blocks": blocks,
        "open_blocks": [b for b in blocks if b["status"] == "open"],
        "veto": veto,
    }


def validate_version_write(
    conn: sqlite3.Connection, table_id: str, row_id: str,
    fields: dict[str, sqlite3.Row], merged: dict[str, Any], previous: dict[str, Any],
) -> None:
    """版本「测试验收」置 done 前：封版版本必须满足用户实测门槛（DEP-17）。"""
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        return
    project_id = df._project_of_table(conn, table_id)
    if project_id is None:
        return
    accept_field = next((f for f, key in nodes if key == "test_accept"), None)
    if accept_field is None:
        return
    if merged.get(accept_field["id"]) != "done" or previous.get(accept_field["id"]) == "done":
        return
    delivery_row = df._delivery_by_version(conn, project_id, row_id)
    if delivery_row is None:
        return
    _require_gate(conn, delivery_row)


def delivery_eligibility_problems(
    conn: sqlite3.Connection, delivery_row: sqlite3.Row
) -> list[str]:
    """R01/P35：⑥与交付/版本两个发布入口共用的交付资格判定（只读）。"""
    delivery_id = delivery_row["id"]
    problems: list[str] = []
    if _veto(conn, delivery_id) is not None:
        problems.append(
            f"版本 {delivery_row['version_id']} 已确认产品缺陷并永久否决："
            "后续成功不能改判，测试验收与发布不得通过；须由新正式版本修复复验"
        )
    unresolved = conn.execute(
        "SELECT COUNT(*) FROM journey_blocks WHERE delivery_id = ? AND status = 'open'",
        (delivery_id,),
    ).fetchone()[0]
    if unresolved:
        problems.append(
            f"存在 {unresolved} 个未解决环境阻塞：保留原待验项，恢复同包并复核前不能通过测试验收/发布"
        )
    attempts = conn.execute(
        "SELECT * FROM journey_attempts WHERE delivery_id = ? ORDER BY id", (delivery_id,)
    ).fetchall()
    failed = [a for a in attempts if a["outcome"] == "fail"]
    if failed:
        detail = "、".join(
            f"{a['attempt_id']}（{a['case_id'] or '独立反例'}/{a['kind']}）"
            for a in failed
        )
        problems.append(
            f"存在失败尝试：{detail}；失败尝试保留并阻断验收/发布，确认缺陷后须由新版本复验"
        )
    manifest = df._load(delivery_row["manifest"], {})
    mandatory = _manifest_cases(manifest)
    if not mandatory:
        problems.append("封版验收清单为空：空集或不完整旅程不能通过测试验收")
    elif not failed:
        for case_id in mandatory:
            mine = [
                a for a in attempts
                if a["kind"] == "mandatory" and a["case_id"] == case_id
            ]
            passed = [
                a for a in mine
                if a["outcome"] == "pass"
                and _load(a["evidence"], None)
                and _load(a["evidence"], None) not in ([], {}, "")
                and _environment_problems(delivery_row, _load(a["environment"], {})) == []
            ]
            if not passed:
                problems.append(f"{case_id} 缺少有效用户实测通过证据")
    try:
        if df._sha256_bytes(df._canonical(manifest).encode("utf-8")) != delivery_row["manifest_digest"]:
            problems.append("封版清单内容与原始摘要不一致，拒绝发布/验收")
    except Exception:  # noqa: BLE001
        problems.append("封版清单内容无法核对原始摘要，拒绝发布/验收")
    try:
        artifact_ref = delivery_row["artifact_ref"]
        artifact_digest = delivery_row["artifact_digest"]
        path = df._resolve_artifact(artifact_ref)
        if not path.is_file() or not os.access(path, os.R_OK):
            problems.append(f"归档原件缺失或不可读：{artifact_ref}")
        else:
            current_digest, _size = df._sha256_file(path)
            if current_digest != artifact_digest:
                problems.append(
                    "归档原件摘要已变化：发布只能提升封存成品，重新签名或打包必须开新版本"
                )
    except WriteError as exc:
        problems.append(f"归档原件不可取用：{exc}")
    return problems


def _require_gate(conn: sqlite3.Connection, delivery_row: sqlite3.Row) -> None:
    problems = delivery_eligibility_problems(conn, delivery_row)
    if problems:
        raise WriteError(
            "测试验收被拒绝：" + "；".join(problems)
            + "。不得用代码、数据库、模拟、跳过、审批或空清单替代",
            status=409,
        )


def _require_gate_legacy(conn: sqlite3.Connection, delivery_row: sqlite3.Row) -> None:
    delivery_id = delivery_row["id"]
    if _veto(conn, delivery_id) is not None:
        raise WriteError(
            f"版本 {delivery_row['version_id']} 已确认产品缺陷并永久否决："
            "后续成功不能改判，测试验收不得通过；须由新正式版本修复复验",
            status=409,
        )
    unresolved = conn.execute(
        "SELECT COUNT(*) FROM journey_blocks WHERE delivery_id = ? AND status = 'open'",
        (delivery_id,),
    ).fetchone()[0]
    if unresolved:
        raise WriteError(
            f"存在 {unresolved} 个未解决环境阻塞：保留原待验项，恢复同包并复核前不能通过测试验收",
            status=409,
        )
    manifest = df._load(delivery_row["manifest"], {})
    mandatory = _manifest_cases(manifest)
    if not mandatory:
        raise WriteError("封版验收清单为空：空集或不完整旅程不能通过测试验收", status=409)
    attempts = conn.execute(
        "SELECT * FROM journey_attempts WHERE delivery_id = ? ORDER BY id", (delivery_id,)
    ).fetchall()
    problems: list[str] = []
    for case_id in mandatory:
        mine = [
            a for a in attempts
            if a["kind"] == "mandatory" and a["case_id"] == case_id
        ]
        failed = [a for a in mine if a["outcome"] == "fail"]
        if failed:
            problems.append(f"{case_id} 存在失败尝试")
            continue
        passed = [
            a for a in mine
            if a["outcome"] == "pass"
            and _load(a["evidence"], None)
            and _load(a["evidence"], None) not in ([], {}, "")
            and _environment_problems(delivery_row, _load(a["environment"], {})) == []
        ]
        if not passed:
            problems.append(f"{case_id} 缺少有效用户实测通过证据")
    if problems:
        raise WriteError(
            "测试验收被拒绝：" + "；".join(problems)
            + "。不得用代码、数据库、模拟、跳过、审批或空清单替代",
            status=409,
        )
