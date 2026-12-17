"""bug发现版本对版本的副作用（094，场景2遗留项）。

登记新bug且发现版本最后一灯为绿色（测试验收=done）时：
- 最后一灯转红：测试验收=failed；
- 版本废弃：发布状态=dropped，写关闭理由/关闭时间；
- 允许 planned / sealed / released 版本执行（封版/已发布也改状态）；
- 只改上述字段，保留六节点其余项、范围、用例清单、run、测试版本号、缺陷关联；
- released→planned 仍禁止；本命令不用于普通关闭。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import version_stage, write_service
from .errors import WriteError

_BODY_KEYS = frozenset({"reason"})


def _now() -> str:
    return write_service._now() if hasattr(write_service, "_now") else __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds")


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


def bug_found_effect(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    body: dict[str, Any] | None,
    *,
    caller,
    origin: str = "agent",
) -> dict[str, Any]:
    """新bug登记后：最后一灯done→failed、发布状态→dropped并留关闭理由/时间。"""
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - _BODY_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    reason = str(body.get("reason") or "").strip()
    if not reason:
        raise WriteError("bug转红/废弃版本必须给 reason（关闭理由）")
    if caller is None or getattr(caller, "key_id", None) is None:
        raise WriteError("bug转红/废弃版本必须使用有效项目 API Key", status=401)
    if getattr(caller, "project_id", None) and caller.project_id != project_id:
        raise WriteError(f"该 API Key 未绑定项目 {project_id}", status=403)
    table_id, fields = _version_table(conn, project_id)
    data = _row(conn, table_id, version_id)
    if data is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    by_name = {field["name"]: field for field in fields.values()}
    last = by_name.get("测试验收")
    status_field = by_name.get("发布状态")
    if last is None or status_field is None:
        raise WriteError("版本表缺少「测试验收」或「发布状态」字段")
    current_last = data.get(last["id"])
    if current_last != "done":
        return {
            "version": version_id, "changed": False,
            "reason": f"测试验收={current_last or '空'}，非绿色，不触发转红/废弃",
            "fields": {},
        }
    current_status = data.get(status_field["id"])
    if current_status not in ("planned", "released", "dropped"):
        raise WriteError(f"版本 {version_id} 发布状态异常：{current_status or '空'}")
    at_text = __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds")
    values: dict[str, Any] = {last["id"]: "failed"}
    if current_status != "dropped":
        values[status_field["id"]] = "dropped"
    reason_field = by_name.get("关闭理由")
    at_field = by_name.get("关闭时间")
    if reason_field is not None:
        values[reason_field["id"]] = reason
    if at_field is not None:
        values[at_field["id"]] = at_text
    changes = []
    merged = dict(data)
    for field_id, new_value in values.items():
        old_value = merged.get(field_id)
        if old_value == new_value:
            continue
        merged[field_id] = new_value
        changes.append((field_id, old_value, new_value))
    if not changes:
        return {"version": version_id, "changed": False, "reason": "已是目标状态", "fields": {}}
    conn.execute(
        "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
        (json.dumps(merged, ensure_ascii=False), table_id, version_id),
    )
    actor = getattr(caller, "actor", None) or getattr(caller, "subject_id", None) or "-"
    changed_names = []
    for field_id, old_value, new_value in changes:
        field = fields[field_id]
        changed_names.append(field["name"])
        write_service._record_change(
            conn, actor=actor, origin=origin, table_id=table_id, row_id=version_id,
            field_id=field_id, field_name=field["name"], old_value=old_value,
            new_value=new_value, change_kind="update", reason=reason,
        )
    from . import calculation

    calculation.recompute_for_write(conn, table_id, actor=actor, origin=origin)
    return {
        "version": version_id,
        "changed": True,
        "test_accept": "failed",
        "release_status": "dropped",
        "fields": changed_names,
        "reason": reason,
    }
