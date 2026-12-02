"""059：执行证据的真实性校验。

三条约束：

1. 同一条证据只能支撑一条执行记录，重复使用视为没有证据；
2. 标记为界面验证的用例，证据不能是代码测试文件；
3. 证据只在执行记录表内比较，按字面比对，不做规范化。

只校验本次提交涉及的证据字段；不提交证据的写入不受影响。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .errors import WriteError

EVIDENCE_NAME = "证据"
MODE_NAME = "验证方式"
RESULT_NAME = "执行结果"
CODE_SUFFIXES = (".py", ".pyc", ".ts", ".tsx", ".js")


def _by_name(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    for field in fields.values():
        if field["name"] == name:
            return field
    return None


def _is_run_table(fields: dict[str, sqlite3.Row]) -> bool:
    names = {field["name"] for field in fields.values()}
    return "执行编号" in names and "执行状态" in names


def _sibling_run_tables(conn: sqlite3.Connection, table_id: str) -> list[str]:
    """同项目下的执行记录表：证据只在本项目的执行体系里比较。"""
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if row is None:
        return []
    out: list[str] = []
    for candidate in conn.execute(
        "SELECT id FROM tables WHERE project_id = ?", (row["project_id"],)
    ).fetchall():
        # 当前表自身也要参与比较：同一张表内的其他执行记录同样不能共用证据
        names = {
            field["name"]
            for field in conn.execute(
                "SELECT name FROM fields WHERE table_id = ?", (candidate["id"],)
            ).fetchall()
        }
        if "执行编号" in names and "执行状态" in names:
            out.append(candidate["id"])
    return out


def validate_row_write(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    submitted: dict[str, Any] | None = None,
) -> None:
    if not _is_run_table(fields):
        return
    submitted = submitted or merged
    evidence = _by_name(fields, EVIDENCE_NAME)
    if evidence is None:
        return
    value = merged.get(evidence["id"])
    if value in (None, ""):
        # 059：判定通过必须留下可核验的证据，空证据不能算通过。
        result = _by_name(fields, RESULT_NAME)
        if result is not None and merged.get(result["id"]) == "pass":
            raise WriteError(
                "执行结果为 pass 时必须填写证据：写清可核验的页面、日志路径或命令结论"
            )
        return
    if evidence["id"] not in submitted:
        return
    value = str(value).strip()

    # 1) 证据唯一：同项目其他执行记录不得使用同一证据
    evidence_field_name = EVIDENCE_NAME
    for sibling in _sibling_run_tables(conn, table_id):
        sibling_fields = {
            field["name"]: field
            for field in conn.execute(
                "SELECT * FROM fields WHERE table_id = ?", (sibling,)
            ).fetchall()
        }
        target = sibling_fields.get(evidence_field_name)
        if target is None:
            continue
        for other in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (sibling,)
        ).fetchall():
            if other["id"] == row_id and sibling == table_id:
                continue
            data = json.loads(other["data"]) if other["data"] else {}
            if str(data.get(target["id"]) or "").strip() == value:
                raise WriteError(
                    f"证据已被执行记录 {other['id']} 占用：{value}；"
                    "每条用例需要自己的证据，不能用同一份证据覆盖多条"
                )

    # 2) 界面类用例的证据不能是代码测试文件
    mode = _by_name(fields, MODE_NAME)
    if mode is not None and merged.get(mode["id"]) == "interface":
        if value.lower().endswith(CODE_SUFFIXES):
            raise WriteError(
                f"界面验证类用例的证据必须来自页面，不能是代码测试文件：{value}"
            )
