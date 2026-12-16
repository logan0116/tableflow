"""v1.15.0：board@6 版本表的六节点结构必须 fail-closed。"""

from __future__ import annotations

import json
import sqlite3

import pytest

from tableflow import contract_binding, write_service
from tableflow.db import connect_write, init_schema
from tableflow.errors import WriteError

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


def _setup(db, table_id: str = "p-ver") -> tuple[sqlite3.Connection, str]:
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES ('p', '新项目')")
    contract_binding.bind_new_project(conn, "p")
    conn.execute(
        "INSERT INTO tables (id, project_id, name, \"order\", kind) VALUES (?, 'p', '版本', 1, 'board')",
        (table_id,),
    )
    for index, name in enumerate(STAGE_NAMES, start=2):
        conn.execute(
            "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
            " VALUES (?, ?, ?, 'enum', ?, ?, 1)",
            (f"p-stage-{index}", table_id, name, STAGE_OPTIONS, index),
        )
    conn.execute(
        "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
        " VALUES ('p-note', ?, '说明', 'text', NULL, 10, 1)",
        (table_id,),
    )
    row = {f"p-stage-{index}": "todo" for index in range(2, 8)}
    row["p-note"] = ""
    conn.execute(
        "INSERT INTO row_records (table_id, id, data) VALUES (?, 'v1', ?)",
        (table_id, json.dumps(row, ensure_ascii=False)),
    )
    conn.commit()
    return conn, table_id


def _patch_note(conn, table_id: str):
    return write_service.update_row(
        conn, table_id, "v1", {"values": {"p-note": "ok"}},
        actor="tester",
    )


def test_valid_stage_schema_allows_write(tmp_path):
    conn, table_id = _setup(tmp_path / "valid.db")
    try:
        assert _patch_note(conn, table_id) == "v1"
    finally:
        conn.close()


def test_extra_same_domain_enum_blocks_write(tmp_path):
    conn, table_id = _setup(tmp_path / "extra.db")
    try:
        conn.execute(
            "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
            " VALUES ('p-extra', ?, '额外阶段', 'enum', ?, 20, 1)",
            (table_id, STAGE_OPTIONS),
        )
        conn.commit()
        with pytest.raises(WriteError) as exc:
            _patch_note(conn, table_id)
        assert exc.value.code == "stage_schema_invalid"
        assert "额外阶段" in str(exc.value)
        with sqlite3.connect(tmp_path / "extra.db") as check:
            assert json.loads(
                check.execute(
                    "SELECT data FROM row_records WHERE table_id = ? AND id = 'v1'",
                    (table_id,),
                ).fetchone()[0]
            )["p-note"] == ""
    finally:
        conn.close()


def test_missing_duplicate_and_wrong_type_stage_fields_block_write(tmp_path):
    for case in ("missing", "duplicate", "wrong_type"):
        conn, table_id = _setup(tmp_path / f"{case}.db")
        try:
            if case == "missing":
                conn.execute("DELETE FROM fields WHERE id = 'p-stage-2'")
            elif case == "duplicate":
                conn.execute(
                    "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
                    " VALUES ('p-dup', ?, '开发', 'enum', ?, 30, 1)",
                    (table_id, STAGE_OPTIONS),
                )
            else:
                conn.execute(
                    "UPDATE fields SET type = 'text', options = NULL WHERE id = 'p-stage-4'"
                )
            conn.commit()
            with pytest.raises(WriteError) as exc:
                _patch_note(conn, table_id)
            assert exc.value.code == "stage_schema_invalid", case
        finally:
            conn.close()


def test_non_version_table_with_one_stage_domain_stays_writable(tmp_path):
    conn, _ = _setup(tmp_path / "other.db")
    try:
        conn.execute(
            "INSERT INTO tables (id, project_id, name, \"order\", kind) VALUES ('p-other', 'p', '其它', 2, 'board')"
        )
        conn.execute(
            "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
            " VALUES ('o-status', 'p-other', '状态', 'enum', ?, 1, 1)",
            (STAGE_OPTIONS,),
        )
        conn.execute(
            "INSERT INTO row_records (table_id, id, data) VALUES ('p-other', 'O1', ?)",
            (json.dumps({"o-status": "todo"}),),
        )
        conn.commit()
        assert write_service.update_row(
            conn, "p-other", "O1", {"values": {"o-status": "done"}},
            actor="tester",
        ) == "O1"
    finally:
        conn.close()
