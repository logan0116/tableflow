"""受管新约的项目契约绑定。

新项目默认 board@7/protocol@4；已有 board@6/protocol@3 项目保持受管新约行为，
旧项目没有绑定行时按 board@5/protocol@2 读出。绑定只在显式迁移时改变，
不能由请求头或普通写接口降级。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from .errors import WriteError

LEGACY_CONTRACT = "board@5/protocol@2"
PREVIOUS_NEW_CONTRACT = "board@6/protocol@3"
NEW_CONTRACT = "board@7/protocol@4"
NEW_BOARD = "board@7"
NEW_PROTOCOL = "protocol@4"
IDENTITY_CONTRACT = "board@8/protocol@5"
IDENTITY_BOARD = "board@8"
IDENTITY_PROTOCOL = "protocol@5"
LEGACY_BOARD = "board@5"
LEGACY_PROTOCOL = "protocol@2"
NEW_BOARDS = {"board@6", "board@7", "board@8"}
NEW_CONTRACTS = {PREVIOUS_NEW_CONTRACT, NEW_CONTRACT, IDENTITY_CONTRACT}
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
    "migration_frozen",
    "migration_new_writes",
    "storage_unavailable",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def split_contract(value: str) -> tuple[str, str]:
    """把 ``board@7/protocol@4`` 拆成 board 与 protocol 两部分。"""
    board, sep, protocol = value.partition("/")
    if not sep:
        return board, LEGACY_PROTOCOL
    return board, protocol


def is_new_board(board: str) -> bool:
    """board@6/protocol@3 与 board@7/protocol@4 同属受管新约。"""
    return board in NEW_BOARDS


def is_new_contract(board: str, protocol: str) -> bool:
    return (
        (board == "board@6" and protocol == "protocol@3")
        or (board == NEW_BOARD and protocol == NEW_PROTOCOL)
        or (board == IDENTITY_BOARD and protocol == IDENTITY_PROTOCOL)
    )


def bind_new_project(conn: sqlite3.Connection, project_id: str) -> None:
    """新项目在创建事务内写入默认新约绑定。"""
    conn.execute(
        "INSERT INTO project_contracts"
        " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id)"
        " VALUES (?, ?, 1, '', ?, NULL)",
        (project_id, NEW_CONTRACT, _now()),
    )


def bind_identity_project(conn: sqlite3.Connection, project_id: str) -> None:
    """把项目绑定到 111-AR 目标身份契约 board@8/protocol@5（不再依赖设备入口）。"""
    now = _now()
    existing = conn.execute(
        "SELECT 1 FROM project_contracts WHERE project_id = ?", (project_id,)
    ).fetchone()
    if existing is None:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, ?, 1, '', ?, NULL, 0)",
            (project_id, IDENTITY_CONTRACT, now),
        )
        return
    row = conn.execute(
        "SELECT contract FROM project_contracts WHERE project_id = ?", (project_id,)
    ).fetchone()
    if row is not None and row["contract"] == IDENTITY_CONTRACT:
        # 同契约重复初始化只读复用既有绑定，保留迁移身份与写入代次
        return
    from .errors import WriteError

    raise WriteError(
        f"项目已绑定其他契约，不能静默改绑为 {IDENTITY_CONTRACT}；请走显式契约迁移",
        status=409,
        code="contract_mismatch",
    )


def binding(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """读项目绑定；没有绑定行代表旧项目，不补写旧项目的契约行。"""
    row = conn.execute(
        "SELECT project_id, contract, contract_revision, contract_digest,"
        " bound_at, migration_id, write_epoch FROM project_contracts"
        " WHERE project_id = ?",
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
            "write_epoch": 0,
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
        "write_epoch": row["write_epoch"],
        "explicit": True,
    }


def capabilities(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """协议入口返回当前项目契约与允许的受管动作。"""
    current = binding(conn, project_id)
    managed = is_new_contract(current["board"], current["protocol"])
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

def _project_of_write(conn: sqlite3.Connection, action: str, target: str) -> str | None:
    """从写动作与 target 找出所属项目；project.create 没有项目。"""
    if action == "project.create" or not target or target == "-":
        return None
    if action == "project.delete" or action.startswith("init."):
        return target.split("/", 1)[0]
    if action == "version.create":
        return target
    if action in ("version.scope.append", "version.scope.cleanup"):
        return target.split("/", 1)[0]
    if action in (
        "version.test_agent.select", "version.test_runs.materialize",
        "version.manifest.adjust",
    ):
        return target.split("/", 1)[0]
    if action in ("version.spec.unlink", "version.bug_found.effect", "version.release", "version.release.preflight"):
        return target.split("/", 1)[0]
    if action in ("version.carry_over", "version.remount"):
        return target.split("/", 1)[0]
    if action == "table.create":
        return target
    if action.startswith("table."):
        row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (target,)).fetchone()
        return row["project_id"] if row else None
    if action.startswith("field."):
        table_id = target
        if action in {"field.update", "field.delete"}:
            row = conn.execute("SELECT table_id FROM fields WHERE id = ?", (target,)).fetchone()
            table_id = row["table_id"] if row else None
        if not table_id:
            return None
        row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
        return row["project_id"] if row else None
    if action.startswith("row."):
        table_id = target.split("/", 1)[0]
        row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
        return row["project_id"] if row else None
    if action.startswith(("work.", "delivery.", "journey.", "successor.")):
        return target.split("/", 1)[0]
    return None


def _required_scopes(action: str) -> set[str] | None:
    """通用表/初始化写需要 init；工作/交付沿用其受管命令的既有范围。"""
    if action.startswith("work."):
        return {"work", "init"}
    if action.startswith(("delivery.", "journey.", "successor.")):
        return {"delivery", "work", "init"}
    if action.startswith("version."):
        return {"init", "work", "delivery"}
    if action == "project.delete" or action.startswith(("init.", "table.", "field.", "row.")):
        return {"init"}
    return None



def record_write(conn: sqlite3.Connection, project_id: str) -> None:
    """成功写入后累计项目写代次；用于迁移后回退判定。"""
    current = binding(conn, project_id)
    if not is_new_board(current["board"]):
        return
    conn.execute(
        "UPDATE project_contracts SET write_epoch = write_epoch + 1 WHERE project_id = ?",
        (project_id,),
    )


def assert_not_frozen(conn: sqlite3.Connection, project_id: str) -> None:
    if conn.execute(
        "SELECT 1 FROM project_migrations WHERE project_id = ? AND state = 'frozen'",
        (project_id,),
    ).fetchone():
        raise WriteError(
            "项目正在契约迁移冻结窗口，拒绝写入；说明或回执见迁移账本",
            status=409,
            code="migration_frozen",
        )


def enforce_write(
    conn: sqlite3.Connection,
    caller: Any,
    action: str,
    target: str,
    *,
    record: bool = True,
) -> None:
    """新契约项目的旧写入口拒绝：必须是绑定该项目的 API Key，并满足 action 范围。

    旧项目没有绑定行，整个检查直接跳过，保持旧行为。这里不判断 action 的业务语义；
    业务校验仍由各自领域命令执行。抛出的 WriteError 由 run_write 落失败审计。
    """
    project_id = _project_of_write(conn, action, target)
    if not project_id:
        return
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return
    assert_not_frozen(conn, project_id)
    current = binding(conn, project_id)
    if not is_new_board(current["board"]):
        return
    if getattr(caller, "key_id", None) is None or getattr(caller, "auth_mode", None) != "key":
        raise WriteError(
            "新契约项目只接受有效 API Key，不接受旧 X-Agent-Id 或未认证调用",
            status=403,
            code="old_write_rejected",
        )
    if getattr(caller, "project_id", None) != project_id:
        raise WriteError(
            f"该 API Key 未绑定项目 {project_id}，不能写新契约项目",
            status=403,
            code="forbidden",
        )
    scope = getattr(caller, "scope", None)
    required = _required_scopes(action)
    if required is not None and scope is not None and "*" not in scope and not (required & set(scope)):
        raise WriteError(
            f"该 API Key 的有效范围不含 {action} 所需权限（需要 {sorted(required)} 之一）",
            status=403,
            code="forbidden",
        )
    if current["contract"] == IDENTITY_CONTRACT:
        from . import identity

        identity.enforce_action(conn, caller, action, target)
    # 顺延仅在真正写入新账本/关系时由 carry_flow 在事务末尾记一次代次；
    # 幂等重放或失败回滚不递增。
    if record and action not in ("version.carry_over", "version.remount"):
        record_write(conn, project_id)


def reject_generic_release(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, Any],
    submitted: dict[str, Any],
    previous: dict[str, Any] | None = None,
    *,
    internal: bool = False,
) -> None:
    """新契约项目的 released 只能由发布领域命令写入。

    planned/dropped 仍按既有版本管理入口；已发布版本降级另由 release_immutable 拒绝。
    这里不依赖 stage_nodes，避免版本表暂未符合六节点结构时把发布状态绕过放行。
    """
    if internal:
        return
    row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    if row is None:
        return
    current = binding(conn, row["project_id"])
    if not is_new_board(current["board"]):
        return
    release_fields = [field for field in fields.values() if field["name"] == "发布状态"]
    for field in release_fields:
        field_id = field["id"]
        if field_id not in submitted:
            continue
        if submitted.get(field_id) == "released":
            raise WriteError(
                "新契约项目的发布状态只能由发布命令写入；通用行写不得置为 released",
                status=403,
                code="old_write_rejected",
            )
        if previous is not None and previous.get(field_id) == "released":
            raise WriteError(
                "已发布版本不能经通用行写降级或改写发布状态",
                status=403,
                code="release_immutable",
            )


def ensure_version_stage_schema(
    conn: sqlite3.Connection, table_id: str, fields: dict[str, Any]
) -> None:
    """新契约项目按 fail-closed 检查版本表六节点结构；旧项目保持现状。"""
    row = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    if row is None:
        return
    current = binding(conn, row["project_id"])
    if not is_new_board(current["board"]):
        return
    from . import version_stage

    problem = version_stage.stage_schema_problem(table_id, fields)
    if problem:
        raise WriteError(
            f"版本表六节点结构不符合新契约：{problem}",
            status=400,
            code="stage_schema_invalid",
        )
