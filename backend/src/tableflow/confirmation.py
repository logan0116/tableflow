"""登记确认单绑定与批写事务校验（157-AR）。

确认单由登记技能生成：确认号覆盖登记内容、目标、受影响版本基线、后续步骤与
操作摘要。真正的业务写入进入同一事务后，服务端重新读取当前目标行/版本行，
与确认单绑定的快照逐字段比对；任何内容、目标或版本状态变化都整批拒绝，
由 write_service.run_write 回滚并保留脱敏失败审计。

不新增业务表/必填字段/契约；复用既有 write_audit 记录已验证/已失败的确认号，
使旧确认在冲突失败后即使业务状态恢复原值也不能重新生效。
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from typing import Any

from . import contract_binding
from .errors import WriteError

CONFIRMATION_AUDIT_ACTION = "row.batch"
_CONFIRM_ID_RE = re.compile(r'"confirmation_id"\s*:\s*"([^"]+)"')
_OPS_DIGEST_RE = re.compile(r'"operations_digest"\s*:\s*"([^"]+)"')


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()[:12]


def operations_digest(operations: Any) -> str:
    """按操作内容计算摘要；字段顺序归一化，重复/增删操作均改变摘要。"""
    if not isinstance(operations, list):
        operations = []
    normalized = []
    for op in operations:
        if not isinstance(op, dict):
            normalized.append(op)
            continue
        normalized.append({
            "op": op.get("op"),
            "table_id": op.get("table_id"),
            "row_id": op.get("row_id"),
            "values": op.get("values"),
        })
    return digest(normalized)


def _decode(raw: Any) -> Any:
    if raw is None:
        return None
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return raw
    return raw


def snapshot_row(conn: sqlite3.Connection, table_id: str, row_id: str) -> dict[str, Any] | None:
    """与读表接口一致的可见字段快照（字段名 -> 值，含已落库计算值/覆盖值）。

    客户端确认单保存同一快照；服务端在写事务内重算当前快照并比较，
    因此无需新增版本号字段，也能覆盖所有可见字段（含计算字段与关系）。
    """
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
        (table_id, row_id),
    ).fetchone()
    if row is None:
        return None
    raw = _decode(row["data"])
    raw = raw if isinstance(raw, dict) else {}
    fields = conn.execute(
        'SELECT id, name, type FROM fields WHERE table_id = ? AND visible = 1'
        ' ORDER BY "order" ASC, id ASC',
        (table_id,),
    ).fetchall()
    computed_ids = [str(f["id"]) for f in fields if f["type"] == "computed"]
    computed: dict[str, sqlite3.Row] = {}
    if computed_ids:
        placeholders = ",".join("?" for _ in computed_ids)
        for item in conn.execute(
            "SELECT field_id, value, override_value FROM computed_values"
            f" WHERE table_id = ? AND row_id = ? AND field_id IN ({placeholders})",
            (table_id, row_id, *computed_ids),
        ).fetchall():
            computed[str(item["field_id"])] = item
    out: dict[str, Any] = {}
    for field in fields:
        fid = str(field["id"])
        if field["type"] == "computed":
            stored = computed.get(fid)
            if stored is None:
                out[str(field["name"])] = None
            else:
                raw_value = (
                    stored["override_value"]
                    if stored["override_value"] is not None
                    else stored["value"]
                )
                out[str(field["name"])] = _decode(raw_value)
        else:
            out[str(field["name"])] = raw.get(fid)
    return out


def _prior_audits(conn: sqlite3.Connection, confirmation_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT agent_id, result, payload FROM write_audit"
        " WHERE action = ? AND payload LIKE ? ORDER BY rowid ASC",
        (CONFIRMATION_AUDIT_ACTION, f"%{confirmation_id}%"),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        payload = row["payload"] or ""
        match = _CONFIRM_ID_RE.search(payload)
        if not match or match.group(1) != confirmation_id:
            continue
        ops_match = _OPS_DIGEST_RE.search(payload)
        out.append({
            "agent_id": row["agent_id"],
            "result": row["result"],
            "ops_digest": ops_match.group(1) if ops_match else None,
        })
    return out


def _confirmation_parts(body: dict[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any]] | None:
    conf = body.get("confirmation")
    if conf is None:
        return None
    if not isinstance(conf, dict):
        raise WriteError("确认单绑定格式非法：confirmation 必须是对象", status=409, code="confirmation_conflict")
    cid = conf.get("confirmation_id")
    binding = conf.get("binding")
    if not isinstance(cid, str) or not cid.strip() or not isinstance(binding, dict):
        raise WriteError(
            "确认单缺少确认号或完整绑定（内容/目标/版本基线）；请重新预览并重新确认；本次未写入",
            status=409, code="confirmation_conflict",
        )
    return conf, cid, binding


def confirmation_replay(
    conn: sqlite3.Connection,
    body: dict[str, Any],
    *,
    actor: str,
    operations: Any,
) -> dict[str, Any] | None:
    """已成功确认单的幂等重放：同主体、同操作摘要时只读返回既有结果，不重复写入。"""
    try:
        parts = _confirmation_parts(body)
    except WriteError:
        return None
    if parts is None:
        return None
    conf, cid, binding = parts
    if digest(binding) != cid:
        return None
    op_digest = operations_digest(operations)
    if conf.get("operations_digest") != op_digest or binding.get("operations_digest") != op_digest:
        return None
    audits = _prior_audits(conn, cid)
    if any(item["result"] == "failed" for item in audits):
        return None
    for item in audits:
        if item["result"] == "success" and item["agent_id"] == actor and item["ops_digest"] == op_digest:
            return {
                "idempotent_replay": True,
                "operations": [
                    {
                        "op": op.get("op"),
                        "table_id": op.get("table_id"),
                        "row_id": op.get("row_id"),
                        "state": "success",
                    }
                    for op in (operations if isinstance(operations, list) else [])
                    if isinstance(op, dict)
                ],
            }
    return None


def _diff_summary(expected: dict[str, Any], actual: dict[str, Any]) -> tuple[list[str], str, str]:
    keys = sorted(set(expected) | set(actual))
    changed = [key for key in keys if expected.get(key) != actual.get(key)]
    return (
        changed,
        digest(expected),
        digest(actual),
    )


def _conflict(detail: str) -> WriteError:
    return WriteError(
        "确认单已过期（不一致）：" + detail
        + "；请重新读取最新业务状态、重新预览并重新确认；本次整批未写入任何业务数据",
        status=409,
        code="confirmation_conflict",
    )


def validate_confirmation(
    conn: sqlite3.Connection,
    body: dict[str, Any],
    operations: Any,
    *,
    actor: str,
) -> str:
    """写事务内校验确认单绑定；返回 none/ok/replay，冲突抛 WriteError。"""
    parts = _confirmation_parts(body)
    if parts is None:
        return "none"
    conf, cid, binding = parts
    if digest(binding) != cid or conf.get("operations_digest") != binding.get("operations_digest"):
        targets = binding.get("targets") if isinstance(binding.get("targets"), list) else []
        versions = binding.get("versions") if isinstance(binding.get("versions"), list) else []
        objects = [
            f"{item.get('table_id')}/{item.get('row_id')}"
            for item in targets if isinstance(item, dict) and item.get("row_id")
        ] + [
            f"{item.get('table_id')}/{(item.get('row_id') or item.get('version'))}"
            for item in versions if isinstance(item, dict) and (item.get("row_id") or item.get("version"))
        ]
        raise _conflict(
            f"确认号 {cid} 与服务端重算的内容/目标/版本基线绑定摘要不一致；"
            f"受影响对象 {'、'.join(objects) or '未知'}"
        )
    op_digest = operations_digest(operations)
    if conf.get("operations_digest") != op_digest or binding.get("operations_digest") != op_digest:
        raise _conflict(
            f"确认号 {cid} 绑定的操作摘要与实际提交的批写操作不一致"
        )
    audits = _prior_audits(conn, cid)
    failed = [item for item in audits if item["result"] == "failed"]
    if failed:
        raise _conflict(
            f"确认号 {cid} 已因冲突/失败失效，旧确认不可重试生效（即使当前状态恢复）"
        )
    successes = [item for item in audits if item["result"] == "success"]
    for item in successes:
        if item["agent_id"] == actor and item["ops_digest"] == op_digest:
            return "replay"
        raise _conflict(
            f"确认号 {cid} 已被其他主体/其他操作使用，不能再次写入"
        )

    ops = operations if isinstance(operations, list) else []
    targets = binding.get("targets")
    versions = binding.get("versions")
    if targets is None:
        targets = []
    if versions is None:
        versions = []
    if not isinstance(targets, list) or not isinstance(versions, list):
        raise _conflict(f"确认号 {cid} 的目标/版本基线绑定格式非法")
    op_keys: dict[tuple[str, str, str], int] = {}
    for op in ops:
        if not isinstance(op, dict):
            raise _conflict(f"确认号 {cid} 的目标操作格式非法")
        key = (str(op.get("op") or ""), str(op.get("table_id") or ""), str(op.get("row_id") or ""))
        op_keys[key] = op_keys.get(key, 0) + 1
    target_keys: dict[tuple[str, str, str], int] = {}
    for target in targets:
        if not isinstance(target, dict):
            raise _conflict(f"确认号 {cid} 的目标绑定格式非法")
        key = (
            str(target.get("op") or ""),
            str(target.get("table_id") or ""),
            str(target.get("row_id") or ""),
        )
        target_keys[key] = target_keys.get(key, 0) + 1
        op, table_id, row_id = key
        if not table_id or not row_id:
            raise _conflict(f"确认号 {cid} 存在缺少目标对象编号的绑定")
        exists = conn.execute(
            "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone() is not None
        expect_exists = bool(target.get("expect_exists"))
        if not expect_exists:
            if exists:
                raise _conflict(
                    f"目标 {table_id}/{row_id} 预期不存在但当前已存在（对象已变化）"
                )
            continue
        if not exists:
            raise _conflict(f"目标 {table_id}/{row_id} 预期存在但当前缺失（对象已删除/不存在）")
        expected_snapshot = target.get("snapshot")
        if not isinstance(expected_snapshot, dict):
            raise _conflict(f"目标 {table_id}/{row_id} 缺少确认快照，不能校验")
        actual_snapshot = snapshot_row(conn, table_id, row_id)
        if actual_snapshot is None:
            raise _conflict(f"目标 {table_id}/{row_id} 当前不存在")
        changed, expected_digest, actual_digest = _diff_summary(expected_snapshot, actual_snapshot)
        if changed:
            raise _conflict(
                f"目标 {table_id}/{row_id} 字段 {changed[:12]} 已变化"
                f"（预期基线 {expected_digest}，实际基线 {actual_digest}）"
            )
    if op_keys != target_keys:
        raise _conflict(
            f"确认号 {cid} 绑定的目标集合与提交的批写操作不一致"
        )
    for version in versions:
        if not isinstance(version, dict):
            raise _conflict(f"确认号 {cid} 的版本基线格式非法")
        table_id = str(version.get("table_id") or "")
        version_id = str(version.get("row_id") or version.get("version") or "")
        if not table_id or not version_id:
            raise _conflict(f"确认号 {cid} 的版本基线缺少版本对象标识")
        expected_snapshot = version.get("snapshot")
        if not isinstance(expected_snapshot, dict):
            raise _conflict(f"版本 {table_id}/{version_id} 缺少确认基线快照")
        actual_snapshot = snapshot_row(conn, table_id, version_id)
        if actual_snapshot is None:
            raise _conflict(f"版本 {table_id}/{version_id} 预期存在但当前缺失（版本不存在）")
        changed, expected_digest, actual_digest = _diff_summary(expected_snapshot, actual_snapshot)
        if changed:
            raise _conflict(
                f"版本 {table_id}/{version_id} 字段 {changed[:12]} 已变化"
                f"（预期基线 {expected_digest}，实际基线 {actual_digest}）"
            )
    return "ok"

def confirmation_status(
    conn: sqlite3.Connection,
    project_id: str,
    confirmation_id: str,
    *,
    actor: str | None = None,
) -> dict[str, Any]:
    """FIX-156-002/157-002：按既有写审计查询确认单状态（只读、不新增表/字段）。

    返回 failed（失败审计优先，旧确认永久失效）、success（含原始确认内容/
    request_digest 供同主体同请求幂等重放核对）或 none。只返回属于目标项目的
    写审计记录；凭据/口令不在 payload 中，也绝不在此回显。
    """
    identity_model = (
        contract_binding.binding(conn, project_id)["contract"]
        == contract_binding.IDENTITY_CONTRACT
    )
    rows = conn.execute(
        "SELECT agent_id, result, payload FROM write_audit"
        " WHERE action = ? AND payload LIKE ? ORDER BY rowid ASC",
        (CONFIRMATION_AUDIT_ACTION, f"%{confirmation_id}%"),
    ).fetchall()
    records: list[dict[str, Any]] = []
    for row in rows:
        raw = row["payload"]
        if not raw:
            continue
        try:
            body = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(body, dict):
            continue
        conf = body.get("confirmation")
        if not isinstance(conf, dict) or conf.get("confirmation_id") != confirmation_id:
            continue
        binding = conf.get("binding") if isinstance(conf.get("binding"), dict) else {}
        table_ids: set[str] = set()
        for target in binding.get("targets") or []:
            if isinstance(target, dict) and target.get("table_id"):
                table_ids.add(str(target["table_id"]))
        for version in binding.get("versions") or []:
            if isinstance(version, dict) and version.get("table_id"):
                table_ids.add(str(version["table_id"]))
        for operation in body.get("operations") or []:
            if isinstance(operation, dict) and operation.get("table_id"):
                table_ids.add(str(operation["table_id"]))
        belongs = False
        if table_ids:
            placeholders = ",".join("?" for _ in table_ids)
            belongs = conn.execute(
                f"SELECT 1 FROM tables WHERE project_id = ? AND id IN ({placeholders}) LIMIT 1",
                (project_id, *sorted(table_ids)),
            ).fetchone() is not None
        else:
            belongs = True
        if not belongs:
            continue
        records.append({
            "agent_id": str(row["agent_id"] or ""),
            "result": str(row["result"] or ""),
            "operations_digest": conf.get("operations_digest"),
            "binding_digest": binding.get("operations_digest"),
            "request_digest": binding.get("request_digest"),
            "content": binding.get("content") if isinstance(binding.get("content"), list) else [],
        })
    failed = [item for item in records if item["result"] == "failed"]
    success = [item for item in records if item["result"] == "success"]
    if failed:
        rec = failed[0]
        return {
            "confirmation_id": confirmation_id,
            "status": "failed",
            "identity_model": identity_model,
            "agent_id": rec["agent_id"],
            "actor_matches": rec["agent_id"] == actor if actor is not None else None,
            "request_digest": rec["request_digest"],
            "operations_digest": rec["operations_digest"],
        }
    if success:
        matched = next(
            (item for item in success if actor is None or item["agent_id"] == actor),
            None,
        )
        if matched is None:
            rec = success[0]
            return {
                "confirmation_id": confirmation_id,
                "status": "success",
                "identity_model": identity_model,
                "agent_id": rec["agent_id"],
                "actor_matches": False,
                "request_digest": rec["request_digest"],
                "operations_digest": rec["operations_digest"],
                "content": rec["content"],
            }
        return {
            "confirmation_id": confirmation_id,
            "status": "success",
            "identity_model": identity_model,
            "agent_id": matched["agent_id"],
            "actor_matches": True,
            "request_digest": matched["request_digest"],
            "operations_digest": matched["operations_digest"],
            "content": matched["content"],
        }
    return {
        "confirmation_id": confirmation_id,
        "status": "none",
        "identity_model": identity_model,
        "agent_id": None,
        "actor_matches": False,
        "request_digest": None,
        "operations_digest": None,
        "content": [],
    }
