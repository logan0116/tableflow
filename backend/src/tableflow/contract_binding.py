"""受管新约的项目契约绑定（v1.15.0 / DEP-20-BR）。

新项目默认 board@6/protocol@3；旧项目没有绑定行时按 board@5/protocol@2 读出，
保持旧行为。绑定只在显式迁移时改变，不能由请求头或普通写接口降级。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

LEGACY_CONTRACT = "board@5/protocol@2"
NEW_CONTRACT = "board@6/protocol@3"
NEW_BOARD = "board@6"
NEW_PROTOCOL = "protocol@3"
LEGACY_BOARD = "board@5"
LEGACY_PROTOCOL = "protocol@2"
NEW_ACTIONS = ["init", "work", "delivery", "release"]
CAPABILITY_ERROR_CODES = [
    "auth_required",
    "forbidden",
    "contract_mismatch",
    "old_write_rejected",
    "invalid_request",
    "not_found",
    "revision_conflict",
    "operation_conflict",
    "release_ineligible",
    "release_immutable",
    "stage_schema_invalid",
    "storage_unavailable",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def split_contract(value: str) -> tuple[str, str]:
    """把 ``board@6/protocol@3`` 拆成 board 与 protocol 两部分。"""
    board, sep, protocol = value.partition("/")
    if not sep:
        return board, LEGACY_PROTOCOL
    return board, protocol


def bind_new_project(conn: sqlite3.Connection, project_id: str) -> None:
    """新项目在创建事务内写入默认新约绑定。"""
    conn.execute(
        "INSERT INTO project_contracts"
        " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id)"
        " VALUES (?, ?, 1, '', ?, NULL)",
        (project_id, NEW_CONTRACT, _now()),
    )


def binding(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """读项目绑定；没有绑定行代表旧项目，不补写旧项目的契约行。"""
    row = conn.execute(
        "SELECT project_id, contract, contract_revision, contract_digest,"
        " bound_at, migration_id FROM project_contracts WHERE project_id = ?",
        (project_id,),
    ).fetchone()
    if row is None:
        return {
            "project_id": project_id,
            "contract": LEGACY_CONTRACT,
            "board": LEGACY_BOARD,
            "protocol": LEGACY_PROTOCOL,
            "revision": 0,
            "digest": "",
            "bound_at": None,
            "migration_id": None,
            "explicit": False,
        }
    board, protocol = split_contract(str(row["contract"]))
    return {
        "project_id": project_id,
        "contract": row["contract"],
        "board": board,
        "protocol": protocol,
        "revision": row["contract_revision"],
        "digest": row["contract_digest"] or "",
        "bound_at": row["bound_at"],
        "migration_id": row["migration_id"],
        "explicit": True,
    }


def capabilities(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """协议入口返回当前项目契约与允许的受管动作。"""
    current = binding(conn, project_id)
    managed = current["board"] == NEW_BOARD and current["protocol"] == NEW_PROTOCOL
    return {
        "contract": current["board"],
        "contract_id": current["contract"],
        "protocol": current["protocol"],
        "contract_revision": current["revision"],
        "contract_digest": current["digest"],
        "managed": managed,
        "mode": "managed" if managed else "legacy",
        "actions": list(NEW_ACTIONS) if managed else [],
        "error_codes": list(CAPABILITY_ERROR_CODES),
        "bound_at": current["bound_at"],
        "migration_id": current["migration_id"],
    }
