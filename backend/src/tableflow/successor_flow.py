"""076 后继承接、范围继承与下版复验（DEP-18-BR）。

- 075 确认缺陷时，同事务把唯一派修任务绑定到同线首个可编辑后继；没有则自动建立
  一份六灯全 todo 的修复草案，并把继承范围、原最低清单与原反例写入链接。
- 后继重新初始化责任主体后才能走六灯；旧版执行与批准不被复用。
- 原版否决、原交付内容不变；后继 B 实际重验通过后链接记录 verified，发布后关闭缺陷。
- 已发布版本的新故障只追加风险、后继责任与部署/回滚回执，不重写发布事实。
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import delivery_flow as df, version_stage
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
VERSION_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
DEPLOYMENT_KEYS = frozenset({
    "operation_id", "expected_revision", "kind", "target", "evidence",
    "body", "note", "successor_version_id",
})
DEPLOYMENT_KINDS = frozenset({"deployed", "risk", "rolled_back", "followup"})


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _manifest_case_ids(manifest: dict[str, Any]) -> list[str]:
    raw = manifest.get("acceptance_minimum")
    ids: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item.strip():
                ids.append(item.strip())
            elif isinstance(item, dict) and isinstance(item.get("case_id"), str):
                ids.append(item["case_id"])
    if not ids and isinstance(manifest.get("cases"), dict):
        ids = [str(key) for key in manifest["cases"]]
    return sorted(dict.fromkeys(ids))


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


def _version_parts(version_id: str) -> tuple[int, int, int] | None:
    match = VERSION_RE.match(str(version_id))
    if not match:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def _version_rows(conn: sqlite3.Connection, project_id: str):
    table_id, fields = df._version_table(conn, project_id)
    rows = conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
    ).fetchall()
    out = []
    for row in rows:
        data = _load(row["data"], {}) or {}
        out.append((row["id"], df._normalized(fields, data), fields))
    return table_id, fields, out


def _field_by_name(fields: dict[str, sqlite3.Row], name: str):
    return next((f for f in fields.values() if f["name"] == name), None)


def _has_delivery(conn: sqlite3.Connection, project_id: str, version_id: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
        (project_id, version_id),
    ).fetchone() is not None


def _choose_successor(conn: sqlite3.Connection, project_id: str, source_version: str):
    table_id, fields, rows = _version_rows(conn, project_id)
    source = _version_parts(source_version)
    status_field = _field_by_name(fields, "发布状态")
    if source is None or status_field is None:
        return None, None, []
    status_name = status_field["name"]
    same_line = []
    for row_id, values, _fields in rows:
        parts = _version_parts(row_id)
        if parts is None or parts[:2] != source[:2] or parts <= source:
            continue
        same_line.append((parts, row_id, values))
    same_line.sort(key=lambda item: item[0])
    editable = None
    for parts, row_id, values in same_line:
        if values.get(status_name) == "planned" and not _has_delivery(
            conn, project_id, row_id
        ):
            editable = row_id
            break
    if editable is not None:
        return table_id, editable, same_line
    highest = max((source[2], *[item[0][2] for item in same_line]))
    next_patch = highest + 1
    return table_id, f"v{source[0]}.{source[1]}.{next_patch}", same_line


def _create_draft(
    conn: sqlite3.Connection, project_id: str, table_id: str, fields: dict[str, sqlite3.Row],
    version_id: str, defect_id: str | None, source_version: str, manifest: dict[str, Any],
    *, caller, origin: str, subject: str,
) -> None:
    if conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (table_id, version_id)
    ).fetchone():
        return
    values: dict[str, Any] = {}
    delegation = (manifest.get("delegation") or {}).get("delegation") or {}
    dev_agent = delegation.get("dev_agent")
    for field, key in (version_stage.stage_nodes(fields) or []):
        if key:
            values[field["id"]] = "todo"
    for name, value in (
        ("版本号", version_id),
        ("发布状态", "planned"),
        ("负责人", dev_agent),
        ("变更说明", f"修复 {source_version} 缺陷 {defect_id or '用户实测失败'}"),
    ):
        field = _field_by_name(fields, name)
        if field is not None and value is not None:
            values[field["id"]] = value
    if defect_id:
        known = _field_by_name(fields, "关联的已知bug")
        if known is not None:
            values[known["id"]] = [defect_id]
    from . import write_service

    write_service.create_row(
        conn, table_id, version_id, {"values": values}, actor=caller.actor,
        origin=origin, key_id=caller.key_id, subject=subject,
        caller_project_id=caller.project_id,
        allow_version_create=True,
    )


def _scope_nonempty(conn: sqlite3.Connection, project_id: str, version_id: str, fields: dict[str, sqlite3.Row]) -> list[str]:
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
        (df._version_table(conn, project_id)[0], version_id),
    ).fetchone()
    if row is None:
        return []
    data = _load(row["data"], {}) or {}
    out: list[str] = []
    for field in fields.values():
        if field["type"] != "relation":
            continue
        if field["name"] not in ("独立需求管理", "依赖需求管理", "关联的已知bug", "测试用例"):
            continue
        value = data.get(field["id"])
        if isinstance(value, list) and value:
            out.append(field["name"])
    return out


def _sealed_affected(
    conn: sqlite3.Connection, project_id: str, source_version: str
) -> list[dict[str, Any]]:
    source = _version_parts(source_version)
    if source is None:
        return []
    rows = conn.execute(
        "SELECT id, version_id, status, manifest_digest FROM deliveries"
        " WHERE project_id = ? ORDER BY created_at, id", (project_id,),
    ).fetchall()
    out = []
    for row in rows:
        parts = _version_parts(row["version_id"])
        if parts is None or parts[:2] != source[:2] or parts <= source:
            continue
        out.append({
            "version_id": row["version_id"], "delivery_id": row["id"],
            "status": row["status"], "manifest_digest": row["manifest_digest"],
        })
    return out


def _inheritance(
    conn: sqlite3.Connection, project_id: str, source_row: sqlite3.Row,
    manifest: dict[str, Any], attempt_id: str | None,
) -> dict[str, Any]:
    requirements: list[dict[str, Any]] = []
    scope = manifest.get("scope") or {}
    rows = manifest.get("rows") or {}
    for role, kind in (("specs", "spec"), ("deps", "dep"), ("known_bugs", "known_bug")):
        item = scope.get(role) if isinstance(scope, dict) else None
        if not isinstance(item, dict):
            continue
        snapshots = rows.get(role) if isinstance(rows.get(role), dict) else {}
        for ref in item.get("ids") or []:
            if isinstance(ref, str):
                requirements.append({
                    "kind": kind, "id": ref, "table_id": item.get("table_id"),
                    "snapshot": snapshots.get(ref),
                })
    attempts = conn.execute(
        "SELECT * FROM journey_attempts WHERE delivery_id = ?"
        " AND (outcome = 'fail' OR kind = 'independent') ORDER BY id",
        (source_row["id"],),
    ).fetchall()
    counterexamples = [
        {
            "attempt_id": row["attempt_id"], "case_id": row["case_id"],
            "kind": row["kind"], "outcome": row["outcome"],
            "subject_id": row["subject_id"], "entry": row["entry"],
            "assertion": _load(row["assertion"], {}),
            "observed": _load(row["observed"], {}),
            "environment": _load(row["environment"], {}),
            "evidence": _load(row["evidence"], row["evidence"]),
            "created_at": row["created_at"],
        }
        for row in attempts
    ]
    if attempt_id and not any(item["attempt_id"] == attempt_id for item in counterexamples):
        row = conn.execute(
            "SELECT * FROM journey_attempts WHERE attempt_id = ?", (attempt_id,),
        ).fetchone()
        if row is not None:
            counterexamples.append({
                "attempt_id": row["attempt_id"], "case_id": row["case_id"],
                "kind": row["kind"], "outcome": row["outcome"],
                "subject_id": row["subject_id"], "entry": row["entry"],
                "assertion": _load(row["assertion"], {}),
                "observed": _load(row["observed"], {}),
                "environment": _load(row["environment"], {}),
                "evidence": _load(row["evidence"], row["evidence"]),
                "created_at": row["created_at"],
            })
    return {
        "source": {
            "delivery_id": source_row["id"], "version_id": source_row["version_id"],
            "manifest_digest": source_row["manifest_digest"],
            "artifact_digest": source_row["artifact_digest"],
            "source_commit": (manifest.get("source") or {}).get("source_commit"),
            "default_line": (manifest.get("source") or {}).get("default_line"),
            "base_line": (manifest.get("source") or {}).get("base_line"),
        },
        "requirements": requirements,
        "acceptance_minimum": manifest.get("acceptance_minimum"),
        "original_checklist": manifest.get("cases") or {},
        "original_counterexamples": counterexamples,
        "applicable_regression": _manifest_case_ids(manifest),
        "excluded": [],
        "affected_sealed_versions": _sealed_affected(
            conn, project_id, source_row["version_id"]
        ),
    }


def _link_view(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "link_id": row["id"],
        "project_id": row["project_id"],
        "source_delivery_id": row["source_delivery_id"],
        "source_version_id": row["source_version_id"],
        "successor_version_id": row["successor_version_id"],
        "defect_id": row["defect_id"],
        "fix_work_id": row["fix_work_id"],
        "status": row["status"],
        "created_successor": bool(row["created_successor"]),
        "scope_conflict": bool(row["scope_conflict"]),
        "revision": int(row["revision"]),
        "inheritance": _load(row["inheritance"], {}),
        "scope_review": _load(row["scope_review"], {}),
        "created_at": row["created_at"],
        "created_by": row["created_by"],
        "verified_at": row["verified_at"],
        "verification_attempt_id": row["verification_attempt_id"],
        "verification_delivery_id": row["verification_delivery_id"],
        "released_at": row["released_at"],
    }


def ensure_successor(
    conn: sqlite3.Connection, project_id: str, source_row: sqlite3.Row,
    defect_id: str | None, fix_work_id: str | None, attempt_id: str | None,
    *, caller, origin: str, subject: str,
) -> dict[str, Any] | None:
    """同事务绑定或建立同线首个可编辑后继；重放返回同一链接。"""
    if defect_id is None:
        return None
    existing = conn.execute(
        "SELECT * FROM successor_links WHERE project_id = ? AND source_delivery_id = ?"
        " AND defect_id = ?", (project_id, source_row["id"], defect_id),
    ).fetchone()
    if existing is not None:
        return _link_view(existing)
    manifest = _load(source_row["manifest"], {})
    table_id, fields, rows = _version_rows(conn, project_id)
    source_version = source_row["version_id"]
    source = _version_parts(source_version)
    if source is None or table_id is None:
        return None
    success_table, successor, same_line = _choose_successor(conn, project_id, source_version)
    if successor is None:
        return None
    created = not any(item[1] == successor for item in same_line)
    if created:
        _create_draft(
            conn, project_id, table_id, fields, successor, defect_id, source_version,
            manifest, caller=caller, origin=origin, subject=subject,
        )
    conflict_fields = _scope_nonempty(conn, project_id, successor, fields)
    inheritance = _inheritance(conn, project_id, source_row, manifest, attempt_id)
    scope_review = {
        "needed": bool(conflict_fields),
        "reason": (
            "后继已有原计划范围：" + "、".join(conflict_fields)
            + "；保留派修并交由范围裁决，不覆盖已有计划" if conflict_fields else ""
        ),
        "existing_scope": conflict_fields,
    }
    now = _now()
    cursor = conn.execute(
        "INSERT INTO successor_links"
        " (project_id, source_delivery_id, source_version_id, successor_version_id,"
        "  defect_id, fix_work_id, status, created_successor, scope_conflict,"
        "  revision, inheritance, scope_review, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, 'bound', ?, ?, 1, ?, ?, ?, ?)",
        (
            project_id, source_row["id"], source_version, successor, defect_id,
            fix_work_id, int(created), int(bool(conflict_fields)),
            _dumps(inheritance), _dumps(scope_review), now, subject,
        ),
    )
    link_id = int(cursor.lastrowid)
    if fix_work_id:
        _bind_fix_work(
            conn, fix_work_id, link_id, successor, created, conflict_fields,
            inheritance, source_row, attempt_id,
        )
    if defect_id:
        _set_fixed_version(
            conn, project_id, defect_id, successor, caller=caller,
            origin=origin, subject=subject,
        )
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, 'successor_bound', ?, ?, ?, ?)",
        (
            source_row["id"], subject, caller.actor,
            _dumps({
                "link_id": link_id, "successor_version_id": successor,
                "defect_id": defect_id, "fix_work_id": fix_work_id,
                "created_successor": created,
                "scope_conflict": bool(conflict_fields),
                "affected_sealed_versions": inheritance.get("affected_sealed_versions"),
            }),
            now,
        ),
    )
    row = conn.execute("SELECT * FROM successor_links WHERE id = ?", (link_id,)).fetchone()
    return _link_view(row)


def _bind_fix_work(
    conn: sqlite3.Connection, work_id: str, link_id: int, successor: str,
    created: bool, conflict_fields: list[str], inheritance: dict[str, Any],
    source_row: sqlite3.Row, attempt_id: str | None,
) -> None:
    row = conn.execute("SELECT * FROM work_items WHERE id = ?", (work_id,)).fetchone()
    if row is None:
        return
    materials = _load(row["materials"], [])
    if not isinstance(materials, list):
        materials = []
    extra = {
        "successor_version_id": successor,
        "successor_link_id": link_id,
        "successor_created": created,
        "scope_conflict": bool(conflict_fields),
        "scope_review": conflict_fields,
        "inheritance": inheritance,
    }
    materials = [m for m in materials if not (isinstance(m, dict) and m.get("kind") == "successor")]
    materials.append({"kind": "successor", **extra})
    title = f"修复 {successor}（{source_row['version_id']} 缺陷）"
    summary = (
        "B 实测确认的缺陷；先为后继版本重新执行版本初始化，再按原反例与适用回归修复并送验。"
        if created else
        "B 实测确认的缺陷；已绑定同线可编辑后继，请按原反例与适用回归修复并送验。"
    )
    conn.execute(
        "UPDATE work_items SET title = ?, summary = ?, materials = ?, updated_at = ?,"
        " updated_by = 'system', revision = revision + 1 WHERE id = ?",
        (title, summary, _dumps(materials), _now(), work_id),
    )
    conn.execute(
        "INSERT INTO work_events"
        " (work_id, kind, author_subject, author_actor, key_id, body, created_at)"
        " VALUES (?, 'successor_bound', 'system', 'system', NULL, ?, ?)",
        (
            work_id,
            _dumps({
                "successor_version_id": successor, "successor_link_id": link_id,
                "attempt_id": attempt_id, "source_version_id": source_row["version_id"],
            }),
            _now(),
        ),
    )


def _set_fixed_version(
    conn: sqlite3.Connection, project_id: str, defect_id: str, successor: str,
    *, caller, origin: str, subject: str,
) -> None:
    from . import write_service

    table_id, fields = df._bug_table(conn, project_id) if hasattr(df, "_bug_table") else (None, None)
    # 兼容：缺陷表按名称探测（与 journey_flow 同一口径）。
    if table_id is None:
        tables = conn.execute(
            "SELECT id FROM tables WHERE project_id = ? ORDER BY id", (project_id,)
        ).fetchall()
        for table in tables:
            candidate = df._fields(conn, table["id"])
            names = {f["name"] for f in candidate.values()}
            if {"编号", "标题", "状态", "证据", "发现版本号"} <= names:
                table_id, fields = table["id"], candidate
                break
    if table_id is None or fields is None:
        return
    fixed = _field_by_name(fields, "解决版本号")
    if fixed is None:
        return
    if not conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (table_id, defect_id)
    ).fetchone():
        return
    try:
        write_service.update_row(
            conn, table_id, defect_id,
            {"values": {fixed["id"]: [successor]}}, actor=caller.actor, origin=origin,
            key_id=caller.key_id, subject=subject, caller_project_id=caller.project_id,
            internal=True,
        )
    except WriteError:
        # 已存在更晚解决版本时不覆盖原记录；后继链本身仍是事实来源。
        pass


def inheritance_for_version(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> list[dict[str, Any]] | None:
    rows = conn.execute(
        "SELECT * FROM successor_links WHERE project_id = ? AND successor_version_id = ?"
        " ORDER BY id", (project_id, version_id),
    ).fetchall()
    if not rows:
        return None
    return [_link_view(row) for row in rows]


def mark_verified(
    conn: sqlite3.Connection, project_id: str, delivery_row: sqlite3.Row,
    attempt_id: str, body: dict[str, Any], *, caller,
) -> list[dict[str, Any]]:
    links = conn.execute(
        "SELECT * FROM successor_links WHERE project_id = ? AND successor_version_id = ?"
        " AND status = 'bound'", (project_id, delivery_row["version_id"]),
    ).fetchall()
    verified: list[dict[str, Any]] = []
    now = _now()
    verifies = body.get("verifies_attempt_id")
    case_id = body.get("case_id")
    for link in links:
        inheritance = _load(link["inheritance"], {})
        originals = inheritance.get("original_counterexamples") or []
        original_ids = {
            item.get("attempt_id") for item in originals if isinstance(item, dict)
        }
        original_cases = set()
        for item in originals:
            if isinstance(item, dict) and isinstance(item.get("case_id"), str):
                original_cases.add(item["case_id"])
        raw_min = inheritance.get("acceptance_minimum")
        if isinstance(raw_min, list):
            original_cases.update(x for x in raw_min if isinstance(x, str))
        if isinstance(inheritance.get("original_checklist"), dict):
            original_cases.update(inheritance["original_checklist"].keys())
        matched = (
            (isinstance(verifies, str) and verifies in original_ids)
            or (isinstance(case_id, str) and case_id in original_cases)
        )
        if not matched:
            continue
        cur = conn.execute(
            "UPDATE successor_links SET status = 'verified', verified_at = ?,"
            " verification_attempt_id = ?, verification_delivery_id = ?,"
            " revision = revision + 1 WHERE id = ? AND status = 'bound'",
            (now, attempt_id, delivery_row["id"], link["id"]),
        )
        if not cur.rowcount:
            continue
        verified.append(_link_view(conn.execute(
            "SELECT * FROM successor_links WHERE id = ?", (link["id"],)
        ).fetchone()))
    return verified


def release_blockers(
    conn: sqlite3.Connection, project_id: str, delivery_id: str
) -> list[str]:
    row = df._delivery_row(conn, project_id, delivery_id)
    links = conn.execute(
        "SELECT * FROM successor_links WHERE project_id = ? AND successor_version_id = ?"
        " AND status != 'released'", (project_id, row["version_id"]),
    ).fetchall()
    problems = []
    for link in links:
        if link["status"] != "verified":
            problems.append(
                f"后继缺陷 {link['defect_id']} 尚未完成独立复验"
                f"（链接 {link['id']}，原版 {link['source_version_id']}）"
            )
    return problems


def on_release(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, *,
    caller, origin: str, subject: str,
) -> list[dict[str, Any]]:
    row = df._delivery_row(conn, project_id, delivery_id)
    links = conn.execute(
        "SELECT * FROM successor_links WHERE project_id = ? AND successor_version_id = ?"
        " AND status = 'verified'", (project_id, row["version_id"]),
    ).fetchall()
    out = []
    now = _now()
    for link in links:
        conn.execute(
            "UPDATE successor_links SET status = 'released', released_at = ?,"
            " revision = revision + 1 WHERE id = ? AND status = 'verified'",
            (now, link["id"]),
        )
        if link["defect_id"]:
            _close_defect(conn, project_id, link["defect_id"], row["version_id"], caller=caller,
                          origin=origin, subject=subject)
        out.append({
            "link_id": link["id"], "defect_id": link["defect_id"],
            "successor_version_id": row["version_id"], "status": "released",
            "released_at": now,
        })
    return out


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


def _close_defect(
    conn: sqlite3.Connection, project_id: str, defect_id: str, successor: str,
    *, caller, origin: str, subject: str,
) -> None:
    from . import write_service

    table_id, fields = _bug_table(conn, project_id)
    if table_id is None or fields is None:
        return
    if not conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (table_id, defect_id)
    ).fetchone():
        return
    values: dict[str, Any] = {}
    status_field = _field_by_name(fields, "状态")
    if status_field is not None:
        values[status_field["id"]] = "closed"
    fixed = _field_by_name(fields, "解决版本号")
    if fixed is not None:
        values[fixed["id"]] = [successor]
    evidence = _field_by_name(fields, "证据")
    if evidence is not None:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, defect_id),
        ).fetchone()
        old = (_load(row["data"], {}) or {}).get(evidence["id"]) if row else ""
        line = f"后继版本 {successor} 独立复验通过并实际发布，缺陷关闭。"
        if line not in str(old or ""):
            values[evidence["id"]] = (str(old or "") + "\n" + line).strip()
    try:
        write_service.update_row(
            conn, table_id, defect_id, {"values": values}, actor=caller.actor,
            origin=origin, key_id=caller.key_id, subject=subject,
            caller_project_id=caller.project_id, internal=True,
        )
    except WriteError:
        pass


def get_successors(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, caller
) -> dict[str, Any]:
    df.require_delivery_caller(caller, project_id, "读取后继去向")
    row = df._delivery_row(conn, project_id, delivery_id)
    rows = conn.execute(
        "SELECT * FROM successor_links WHERE project_id = ? AND source_delivery_id = ?"
        " ORDER BY id", (project_id, delivery_id),
    ).fetchall()
    return {
        "delivery_id": delivery_id, "version_id": row["version_id"],
        "status": row["status"], "links": [_link_view(r) for r in rows],
    }


def get_inheritance(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, caller
) -> dict[str, Any]:
    df.require_delivery_caller(caller, project_id, "读取后继继承范围")
    row = df._delivery_row(conn, project_id, delivery_id)
    links = inheritance_for_version(conn, project_id, row["version_id"]) or []
    return {
        "delivery_id": delivery_id, "version_id": row["version_id"],
        "links": links, "status": row["status"],
    }


def record_deployment(
    conn: sqlite3.Connection, project_id: str, delivery_id: str,
    body: dict[str, Any], *, caller, origin: str = "agent",
) -> dict[str, Any]:
    subject = df.require_delivery_caller(caller, project_id, "追加部署或风险回执")
    df._project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = df._begin_operation(
        conn, project_id, body, DEPLOYMENT_KEYS, "successor.deployment",
        delivery_id, subject,
    )
    if replay is not None:
        return replay
    row = df._delivery_row(conn, project_id, delivery_id)
    df._check_revision(int(row["revision"]), expected, "交付")
    kind = body.get("kind")
    if kind not in DEPLOYMENT_KINDS:
        raise WriteError(
            "kind 只能是 deployed / risk / rolled_back / followup"
        )
    target = body.get("target")
    if target is not None and not isinstance(target, str):
        raise WriteError("target 必须是字符串")
    for key in ("evidence", "body"):
        value = body.get(key)
        if value is not None:
            try:
                json.dumps(value, ensure_ascii=False)
            except (TypeError, ValueError) as exc:
                raise WriteError(f"{key} 不是可序列化 JSON") from exc
    now = _now()
    receipt_id = "RCPT-" + hashlib.sha256(
        f"{delivery_id}:{operation_id}".encode("utf-8")
    ).hexdigest()[:12]
    conn.execute(
        "INSERT INTO deployment_receipts"
        " (receipt_id, project_id, delivery_id, version_id, kind, subject_id,"
        "  actor, target, evidence, body, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            receipt_id, project_id, delivery_id, row["version_id"], kind, subject,
            caller.actor, target, _dumps(body.get("evidence") or {}),
            _dumps({
                "body": body.get("body"),
                "note": body.get("note"),
                "successor_version_id": body.get("successor_version_id"),
            }),
            now,
        ),
    )
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            delivery_id, f"deployment_{kind}", subject, caller.actor,
            _dumps({
                "receipt_id": receipt_id, "kind": kind, "target": target,
                "successor_version_id": body.get("successor_version_id"),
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
        "receipt_id": receipt_id, "delivery_id": delivery_id,
        "version_id": row["version_id"], "kind": kind,
        "status": row["status"], "revision": new_revision,
        "manifest_digest": row["manifest_digest"],
        "artifact_digest": row["artifact_digest"],
        "successor_version_id": body.get("successor_version_id"),
    }
    df._store_operation(
        conn, project_id, operation_id, "successor.deployment", fingerprint, subject, result
    )
    return result


def get_deployments(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, caller
) -> dict[str, Any]:
    df.require_delivery_caller(caller, project_id, "读取部署与风险回执")
    row = df._delivery_row(conn, project_id, delivery_id)
    receipts = conn.execute(
        "SELECT * FROM deployment_receipts WHERE project_id = ? AND delivery_id = ?"
        " ORDER BY id", (project_id, delivery_id),
    ).fetchall()
    return {
        "delivery_id": delivery_id, "version_id": row["version_id"],
        "status": row["status"], "released": row["status"] == "released",
        "receipts": [
            {
                "receipt_id": item["receipt_id"], "kind": item["kind"],
                "subject_id": item["subject_id"], "actor": item["actor"],
                "target": item["target"], "evidence": _load(item["evidence"], {}),
                "body": _load(item["body"], {}), "created_at": item["created_at"],
            }
            for item in receipts
        ],
    }
