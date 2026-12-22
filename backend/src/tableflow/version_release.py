"""版本发布领域命令（095，场景2/12缺陷修复）。  # P31：released只能经发布命令写入

board@6 项目的 `发布状态=released` 只能由发布命令写入；tf-release 在完成
发布条件/版本号/干净树/git tag/GitHub Release 校验后调用本命令写看板。
这里再次校验六节点全部 done 且本版发现数为 0，写 released 与发布时间。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any

from . import contract_binding, dual_state, version_stage, write_service
from .errors import WriteError

_BODY_KEYS: frozenset[str] = frozenset()


def _version_table(conn: sqlite3.Connection, project_id: str) -> tuple[str, dict[str, sqlite3.Row]]:
    rows = conn.execute(
        'SELECT id FROM tables WHERE project_id = ? ORDER BY "order" ASC, id ASC',
        (project_id,),
    ).fetchall()
    for row in rows:
        fields = write_service._fields_map(conn, row["id"])
        if version_stage.stage_nodes(fields) is not None:
            return row["id"], fields
    raise WriteError("项目缺少六节点版本表")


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


def _check_common(
    conn: sqlite3.Connection, project_id: str, version_id: str, table_id: str,
    fields: dict[str, sqlite3.Row], data: dict[str, Any],
) -> tuple[sqlite3.Row | None, dict[str, Any] | None]:
    status_field = _field(fields, "发布状态")
    if status_field is None:
        raise WriteError("版本表缺少「发布状态」字段")
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        raise WriteError("版本表缺少六节点结构")
    coverage = version_stage.manifest_release_coverage_problems(
        conn, fields, data, version_id
    )
    if coverage:
        raise WriteError(
            "发布条件不成立：当前清单有效执行覆盖不足：" + "；".join(coverage)
        )
    by_key = {key: field for field, key in nodes if key is not None}
    for key in ("plan", "test_design", "dev", "dev_accept", "test", "test_accept"):
        field = by_key.get(key)
        if field is None or data.get(field["id"]) != "done":
            raise WriteError(f"发布条件不成立：六节点未全部 done（{field['name'] if field else key}）")
    problem = version_stage.found_bug_problem(conn, table_id, version_id, fields, data)
    if problem:
        raise WriteError(f"发布条件不成立：{problem}")
    project_row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    if (
        project_row is not None
        and contract_binding.binding(conn, project_row["project_id"])["contract"]
        == contract_binding.IDENTITY_CONTRACT
    ):
        dual_problems = dual_state.version_release_problems(
            conn, fields, data, project_id=project_row["project_id"], version_id=version_id
        )
        if dual_problems:
            raise WriteError("发布条件不成立：" + "；".join(dual_problems))
    from . import delivery_flow

    delivery = delivery_flow._delivery_by_version(conn, project_id, version_id)
    if delivery is not None:
        from . import journey_flow

        problems = journey_flow.delivery_eligibility_problems(conn, delivery)
        if problems:
            raise WriteError("发布条件不成立：" + "；".join(problems), status=409)
    return status_field, delivery


def preflight_version_release(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """R02：只读发布预检，tf-release 在打标签/创建 GitHub Release 前调用。"""
    if body is not None and not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body or {}) - _BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    if caller is None or getattr(caller, "key_id", None) is None:
        raise WriteError("发布预检必须使用有效项目 API Key", status=401)
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403)
    table_id, fields = _version_table(conn, project_id)
    data = _row(conn, table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    status_field = _field(fields, "发布状态")
    if status_field is None:
        raise WriteError("版本表缺少「发布状态」字段")
    dangling = version_stage.dangling_reference_problems(
        conn, table_id, version_id, fields, data
    )
    if dangling:
        raise WriteError(
            "发布条件不成立：版本范围/本版发现存在悬空引用：" + "；".join(dangling),
            status=409,
            code="dangling_reference",
        )
    status = data.get(status_field["id"])
    if status in ("planned", "released"):
        problem = version_stage.found_bug_problem(conn, table_id, version_id, fields, data)
        if problem:
            raise WriteError(f"发布条件不成立：{problem}", status=409)
    if status == "released":
        return {"version": version_id, "release_ready": True, "already": True}
    if status != "planned":
        raise WriteError(f"Version {version_id} 发布状态为 {status or '空'}，不能发布")
    status_field, delivery = _check_common(conn, project_id, version_id, table_id, fields, data)
    if delivery is not None and delivery["status"] != "sealed":
        raise WriteError(f"交付状态为 {delivery['status']}，不能发布版本", status=409)
    return {
        "version": version_id, "release_ready": True, "already": False,
        "delivery_id": delivery["id"] if delivery is not None else None,
    }


def release_version(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    if body is not None and not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body or {}) - _BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    if caller is None or getattr(caller, "key_id", None) is None:
        raise WriteError("发布版本必须使用有效项目 API Key", status=401)
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403)
    table_id, fields = _version_table(conn, project_id)
    data = _row(conn, table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    status_field = _field(fields, "发布状态")
    if status_field is None:
        raise WriteError("版本表缺少「发布状态」字段")
    dangling = version_stage.dangling_reference_problems(
        conn, table_id, version_id, fields, data
    )
    if dangling:
        raise WriteError(
            "发布条件不成立：版本范围/本版发现存在悬空引用：" + "；".join(dangling),
            status=409,
            code="dangling_reference",
        )
    status = data.get(status_field["id"])
    if status in ("planned", "released"):
        problem = version_stage.found_bug_problem(conn, table_id, version_id, fields, data)
        if problem:
            raise WriteError(f"发布条件不成立：{problem}", status=409)
    if status == "released":
        return {"version": version_id, "already": True, "release_status": "released"}
    if status != "planned":
        raise WriteError(f"Version {version_id} 发布状态为 {status or '空'}，不能发布")
    status_field, delivery = _check_common(conn, project_id, version_id, table_id, fields, data)
    if delivery is not None and delivery["status"] != "sealed":
        raise WriteError(f"交付状态为 {delivery['status']}，不能发布版本", status=409)
    values: dict[str, Any] = {status_field["id"]: "released"}
    date_field = _field(fields, "发布时间")
    release_date = None
    if date_field is not None:
        release_date = date.today().isoformat()
        values[date_field["id"]] = release_date
    subject = getattr(caller, "subject_id", None) or getattr(caller, "actor", None)
    write_service.update_row(
        conn, table_id, version_id, {"values": values},
        actor=getattr(caller, "actor", None) or getattr(caller, "subject_id", None) or "-",
        origin=origin, key_id=caller.key_id, subject=subject,
        caller_project_id=getattr(caller, "project_id", None), internal=True,
    )
    result: dict[str, Any] = {
        "version": version_id, "already": False, "release_status": "released",
        "release_date": release_date,
    }
    if delivery is not None:
        from . import successor_flow

        new_revision = int(delivery["revision"]) + 1
        conn.execute(
            "UPDATE deliveries SET status = 'released', revision = ?"
            " WHERE id = ? AND revision = ?",
            (new_revision, delivery["id"], int(delivery["revision"])),
        )
        released_links = successor_flow.on_release(
            conn, project_id, delivery["id"], caller=caller, origin=origin,
            subject=subject,
        )
        now = __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds")
        conn.execute(
            "INSERT INTO delivery_events"
            " (delivery_id, kind, subject_id, actor, body, created_at)"
            " VALUES (?, 'released', ?, ?, ?, ?)",
            (
                delivery["id"], subject, getattr(caller, "actor", None) or subject,
                json.dumps({
                    "artifact_digest": delivery["artifact_digest"],
                    "manifest_digest": delivery["manifest_digest"],
                    "version_id": version_id,
                    "note": "version.release",
                }, ensure_ascii=False),
                now,
            ),
        )
        result.update({
            "delivery_id": delivery["id"],
            "delivery_status": "released",
            "delivery_revision": new_revision,
            "successor_links_released": released_links,
        })
    return result
