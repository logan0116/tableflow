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

from . import version_stage, write_service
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
    status = data.get(status_field["id"])
    if status == "released":
        return {"version": version_id, "already": True, "release_status": "released"}
    if status != "planned":
        raise WriteError(f"Version {version_id} 发布状态为 {status or '空'}，不能发布")
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        raise WriteError("版本表缺少六节点结构")
    by_key = {key: field for field, key in nodes if key is not None}
    for key in ("plan", "test_design", "dev", "dev_accept", "test", "test_accept"):
        field = by_key.get(key)
        if field is None or data.get(field["id"]) != "done":
            raise WriteError(f"发布条件不成立：六节点未全部 done（{field['name'] if field else key}）")
    found_field = _field(fields, "本版发现数")
    if found_field is not None and found_field["id"] in data:
        try:
            found = int(data.get(found_field["id"]) or 0)
        except (TypeError, ValueError):
            found = 0
        if found != 0:
            raise WriteError(f"发布条件不成立：本版发现数为 {found}")
    values: dict[str, Any] = {status_field["id"]: "released"}
    date_field = _field(fields, "发布时间")
    if date_field is not None:
        values[date_field["id"]] = date.today().isoformat()
    write_service.update_row(
        conn, table_id, version_id, {"values": values},
        actor=getattr(caller, "actor", None) or getattr(caller, "subject_id", None) or "-",
        origin=origin, key_id=caller.key_id,
        subject=getattr(caller, "subject_id", None) or getattr(caller, "actor", None),
        caller_project_id=getattr(caller, "project_id", None), internal=True,
    )
    return {"version": version_id, "already": False, "release_status": "released",
            "release_date": values.get(date_field["id"]) if date_field is not None else None}
