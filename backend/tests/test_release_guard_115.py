"""v1.15.0：board@6 项目的 released 只能经发布命令写入。"""

from __future__ import annotations

import json
import sqlite3

import pytest

from tableflow import contract_binding, write_service
from tableflow.db import connect_write, init_schema
from tableflow.errors import WriteError

STATUS_OPTIONS = json.dumps(
    [
        {"value": "planned", "label": "待发布", "tone": "neutral"},
        {"value": "released", "label": "已发布", "tone": "success"},
        {"value": "dropped", "label": "放弃", "tone": "danger"},
    ],
    ensure_ascii=False,
)
STAGE_OPTIONS = json.dumps(
    [
        {"value": "todo", "label": "待办", "tone": "neutral"},
        {"value": "doing", "label": "进行中", "tone": "info"},
        {"value": "done", "label": "已完成", "tone": "success"},
        {"value": "failed", "label": "未通过", "tone": "danger"},
    ],
    ensure_ascii=False,
)
STAGE_NAMES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


def _version_project(db, project_id: str, *, managed: bool) -> sqlite3.Connection:
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES (?, ?)", (project_id, project_id))
    if managed:
        contract_binding.bind_new_project(conn, project_id)
    conn.execute(
        "INSERT INTO tables (id, project_id, name, \"order\", kind) VALUES (?, ?, '版本', 1, 'board')",
        (f"{project_id}-ver", project_id),
    )
    conn.execute(
        "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
        " VALUES (?, ?, '发布状态', 'enum', ?, 1, 1)",
        (f"{project_id}-status", f"{project_id}-ver", STATUS_OPTIONS),
    )
    for index, name in enumerate(STAGE_NAMES, start=2):
        conn.execute(
            "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
            " VALUES (?, ?, ?, 'enum', ?, ?, 1)",
            (f"{project_id}-stage-{index}", f"{project_id}-ver", name, STAGE_OPTIONS, index),
        )
    row_values = {f"{project_id}-status": "planned"}
    row_values.update(
        {f"{project_id}-stage-{index}": "todo" for index in range(2, 8)}
    )
    conn.execute(
        "INSERT INTO row_records (table_id, id, data) VALUES (?, 'v1', ?)",
        (f"{project_id}-ver", json.dumps(row_values)),
    )
    conn.commit()
    return conn


def _update(conn, project_id: str, row_id: str, status: str, *, internal: bool = False):
    return write_service.update_row(
        conn,
        f"{project_id}-ver",
        row_id,
        {"values": {f"{project_id}-status": status}},
        actor="tester",
        internal=internal,
    )


def _create(conn, project_id: str, row_id: str, status: str):
    return write_service.create_row(
        conn,
        f"{project_id}-ver",
        row_id,
        {"values": {f"{project_id}-status": status}},
        actor="tester",
    )


def test_managed_project_rejects_generic_released_and_allows_planned_or_dropped(tmp_path):
    conn = _version_project(tmp_path / "managed.db", "p", managed=True)
    try:
        with pytest.raises(WriteError) as exc:
            _update(conn, "p", "v1", "released")
        assert exc.value.status == 403
        assert exc.value.code == "old_write_rejected"
        data = json.loads(
            conn.execute("SELECT data FROM row_records WHERE table_id = 'p-ver' AND id = 'v1'").fetchone()[0]
        )
        assert data["p-status"] == "planned"

        assert _update(conn, "p", "v1", "dropped") == "v1"
        data = json.loads(
            conn.execute("SELECT data FROM row_records WHERE table_id = 'p-ver' AND id = 'v1'").fetchone()[0]
        )
        assert data["p-status"] == "dropped"
    finally:
        conn.close()


def test_managed_project_rejects_generic_creation_with_released(tmp_path):
    conn = _version_project(tmp_path / "create.db", "p", managed=True)
    try:
        with pytest.raises(WriteError) as exc:
            _create(conn, "p", "v2", "released")
        assert exc.value.status == 403
        assert exc.value.code == "old_write_rejected"
        assert conn.execute(
            "SELECT 1 FROM row_records WHERE table_id = 'p-ver' AND id = 'v2'"
        ).fetchone() is None
    finally:
        conn.close()


def test_release_command_internal_path_can_set_released(tmp_path):
    conn = _version_project(tmp_path / "internal.db", "p", managed=True)
    try:
        assert _update(conn, "p", "v1", "released", internal=True) == "v1"
        data = json.loads(
            conn.execute("SELECT data FROM row_records WHERE table_id = 'p-ver' AND id = 'v1'").fetchone()[0]
        )
        assert data["p-status"] == "released"
        with pytest.raises(WriteError) as exc:
            _update(conn, "p", "v1", "planned")
        assert exc.value.status == 403
        assert exc.value.code == "release_immutable"
    finally:
        conn.close()


def test_legacy_project_keeps_generic_released_behavior(tmp_path):
    conn = _version_project(tmp_path / "legacy.db", "p-old", managed=False)
    try:
        assert _update(conn, "p-old", "v1", "released") == "v1"
    finally:
        conn.close()
