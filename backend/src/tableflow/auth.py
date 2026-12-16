"""调用者身份与 API key（013 兼容期 + 090-13 强制模式）。

模式由环境变量 `TABLEFLOW_AUTH_MODE` 决定：
- `legacy`（默认，兼容期）：带 `X-API-Key` 按 key 识别；不带 key 回退 `X-Agent-Id`。
- `enforced`（生产）：写请求必须带有效 `X-API-Key`，`X-Agent-Id` 不再被信任；
  缺 key → 401，无效/已吊销 key → 401。读接口不鉴权（现状设计不变）。

安全约束：`api_keys` 的鉴权只使用 SHA-256 摘要；v1.16.0 起，管理页创建的项目
Agent Key 额外保存由管理口令保护的可解密密文，供管理员在项目内重复复制明文；
密文与明文都不进审计/日志。签发/吊销本身也落 `write_audit`，审计可倒查。
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from . import key_vault
from .errors import AuthError, WriteError

TZ = timezone(timedelta(hours=8))
KEY_PREFIX = "tfk_"
KEY_ID_PREFIX = "k-"
KEY_LABEL_MAX = 64
NOTE_MAX = 200
AUTH_MODE_ENV = "TABLEFLOW_AUTH_MODE"
AUTH_MODES = ("legacy", "enforced")


def auth_mode() -> str:
    """鉴权模式：`legacy`（默认）或 `enforced`。

    配置非法时直接抛错，避免"以为收紧了、实际还在兼容"。
    """
    raw = (os.environ.get(AUTH_MODE_ENV) or "").strip().lower()
    if not raw:
        return "legacy"
    if raw not in AUTH_MODES:
        raise RuntimeError(
            f"{AUTH_MODE_ENV} 只能是 {'/'.join(AUTH_MODES)}，当前 {raw!r}"
        )
    return raw


def has_active_key(conn: sqlite3.Connection) -> bool:
    """是否至少有一把未吊销的 key；enforced 模式下无 key 时写接口全拒。"""
    row = conn.execute(
        "SELECT 1 FROM api_keys WHERE revoked_at IS NULL LIMIT 1"
    ).fetchone()
    return row is not None



def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Caller:
    """一次写请求解析出的调用者。"""

    actor: str
    key_id: str | None
    auth_mode: str  # "key" | "agent-id"
    subject_id: str | None = None
    project_id: str | None = None
    scope: list[str] | None = None


def hash_key(raw: str) -> str:
    """key 明文 → 存储摘要；不存明文。"""
    return hashlib.sha256(raw.strip().encode("utf-8")).hexdigest()


def _new_key_id(conn: sqlite3.Connection) -> str:
    while True:
        candidate = KEY_ID_PREFIX + secrets.token_hex(4)
        exists = conn.execute(
            "SELECT 1 FROM api_keys WHERE id = ?", (candidate,)
        ).fetchone()
        if exists is None:
            return candidate


def _audit_key_event(
    conn: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    target: str,
    result: str,
    error: str | None = None,
    origin: str = "agent",
) -> None:
    conn.execute(
        "INSERT INTO write_audit"
        " (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (actor, None, origin, action, target, None, result, error, _now()),
    )


def _key_record(row: sqlite3.Row) -> dict[str, Any]:
    scope = row["scope"] if "scope" in row.keys() else None
    return {
        "id": row["id"],
        "label": row["label"],
        "note": row["note"],
        "subject_id": row["subject_id"] if "subject_id" in row.keys() else None,
        "project_id": row["project_id"] if "project_id" in row.keys() else None,
        "scope": json.loads(scope) if scope else None,
        "created_at": row["created_at"],
        "revoked_at": row["revoked_at"],
        "revoked_by": row["revoked_by"],
        "secret_available": (
            bool(row["secret_blob"])
            if "secret_blob" in row.keys()
            else bool(row["has_secret"]) if "has_secret" in row.keys() else False
        ),
    }


def issue_key(
    conn: sqlite3.Connection,
    label: str,
    *,
    note: str | None = None,
    subject_id: str | None = None,
    project_id: str | None = None,
    scope: list[str] | None = None,
    by: str = "cli",
    commit: bool = True,
    origin: str = "agent",
    vault_token: str | None = None,
) -> tuple[dict[str, Any], str]:
    """签发一把 key：返回（不含明文的记录, 明文）。明文只此一次。"""
    if not isinstance(label, str) or not label.strip():
        raise WriteError("key 的 label（调用者身份）必须是非空字符串")
    label = label.strip()
    if len(label) > KEY_LABEL_MAX:
        raise WriteError(f"key 的 label 长度不能超过 {KEY_LABEL_MAX}")
    if note is not None and (not isinstance(note, str) or len(note) > NOTE_MAX):
        raise WriteError(f"key 的 note 必须是不超过 {NOTE_MAX} 字的字符串")
    if subject_id is not None and (not isinstance(subject_id, str) or not subject_id.strip()):
        raise WriteError("key 的 subject_id 必须是非空字符串或省略")
    if project_id is not None and (not isinstance(project_id, str) or not project_id.strip()):
        raise WriteError("key 的 project_id 必须是非空字符串或省略")
    if scope is not None and (
        not isinstance(scope, list)
        or any(not isinstance(item, str) or not item.strip() for item in scope)
    ):
        raise WriteError("key 的 scope 必须是字符串数组或省略")
    subject_id = subject_id.strip() if isinstance(subject_id, str) else None
    project_id = project_id.strip() if isinstance(project_id, str) else None
    scope_text = json.dumps(scope, ensure_ascii=False) if scope is not None else None
    raw = KEY_PREFIX + secrets.token_urlsafe(24)
    key_id = _new_key_id(conn)
    created_at = _now()
    secret_blob = key_vault.seal(vault_token, raw) if vault_token else None
    conn.execute(
        "INSERT INTO api_keys"
        " (id, key_hash, label, note, subject_id, project_id, scope, created_at, secret_blob)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (key_id, hash_key(raw), label, note, subject_id, project_id, scope_text, created_at, secret_blob),
    )
    _audit_key_event(
        conn,
        actor=by,
        action="key.issue",
        target=key_id,
        result="success",
        origin=origin,
    )
    if commit:
        conn.commit()
    return (
        {
            "id": key_id,
            "label": label,
            "note": note,
            "subject_id": subject_id,
            "project_id": project_id,
            "scope": list(scope) if scope is not None else None,
            "created_at": created_at,
            "revoked_at": None,
            "revoked_by": None,
            "secret_available": bool(vault_token),
        },
        raw,
    )


def revoke_key(
    conn: sqlite3.Connection,
    key_id: str,
    *,
    by: str = "cli",
    origin: str = "agent",
    commit: bool = True,
    project_id: str | None = None,
) -> dict[str, Any]:
    """吊销一把 key；已吊销或不存在都失败（幂等由调用方判断）。"""
    row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone()
    if row is None:
        raise WriteError(f"API key 不存在：{key_id}")
    if project_id is not None and row["project_id"] != project_id:
        raise WriteError(f"API key {key_id} 不属于当前项目")
    if row["revoked_at"] is not None:
        raise WriteError(f"API key 已吊销：{key_id}（{row['revoked_at']}）")
    revoked_at = _now()
    conn.execute(
        "UPDATE api_keys SET revoked_at = ?, revoked_by = ? WHERE id = ?",
        (revoked_at, by, key_id),
    )
    _audit_key_event(
        conn,
        actor=by,
        action="key.revoke",
        target=key_id,
        result="success",
        origin=origin,
    )
    if commit:
        conn.commit()
    updated = conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone()
    return _key_record(updated)


def list_keys(
    conn: sqlite3.Connection, project_id: str | None = None
) -> list[dict[str, Any]]:
    """列出 key（不含摘要与明文）；给 project_id 时只列该项目的 Key。"""
    sql = (
        "SELECT id, label, note, subject_id, project_id, scope,"
        " created_at, revoked_at, revoked_by,"
        " secret_blob IS NOT NULL AS has_secret"
        " FROM api_keys"
    )
    params: tuple[Any, ...] = ()
    if project_id is not None:
        sql += " WHERE project_id = ?"
        params = (project_id,)
    sql += " ORDER BY created_at, id"
    rows = conn.execute(sql, params).fetchall()
    return [_key_record(row) for row in rows]


def reveal_key(
    conn: sqlite3.Connection,
    key_id: str,
    vault_token: str,
    *,
    project_id: str | None = None,
) -> str:
    """在管理口令保护下取回同一把 Key 的明文，供项目内重复复制。"""
    row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone()
    if row is None:
        raise WriteError(f"API key 不存在：{key_id}")
    if project_id is not None and row["project_id"] != project_id:
        raise WriteError(f"API key {key_id} 不属于当前项目")
    if row["revoked_at"] is not None:
        raise WriteError(f"API key 已吊销：{key_id}")
    blob = row["secret_blob"] if "secret_blob" in row.keys() else None
    if not blob:
        raise WriteError("该 API Key 签发时未保存密文，只能重新签发")
    try:
        return key_vault.unseal(vault_token, blob)
    except key_vault.KeyVaultError as exc:
        raise WriteError(str(exc)) from exc


def list_audit(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    """最近的写审计（含 key 标识），供 CLI 审计查询。"""
    rows = conn.execute(
        "SELECT id, created_at, agent_id, key_id, origin, action, target, result, error"
        " FROM write_audit ORDER BY id DESC LIMIT ?",
        (max(1, int(limit)),),
    ).fetchall()
    return [dict(row) for row in rows]


def resolve_caller(
    conn: sqlite3.Connection,
    *,
    api_key: str | None = None,
    agent_id: str | None = None,
    allow_legacy: bool = True,
) -> Caller:
    """解析调用者：key 优先；`allow_legacy=False` 时不再接受 `X-Agent-Id`。"""
    raw = (api_key or "").strip()
    if raw:
        row = conn.execute(
            "SELECT id, label, revoked_at, subject_id, project_id, scope"
            " FROM api_keys WHERE key_hash = ?",
            (hash_key(raw),),
        ).fetchone()
        if row is None:
            raise AuthError("无效的 API key")
        if row["revoked_at"] is not None:
            raise AuthError(f"API key 已吊销：{row['id']}")
        scope = None
        if row["scope"]:
            try:
                loaded = json.loads(row["scope"])
            except ValueError:
                loaded = None
            if isinstance(loaded, list):
                scope = [str(item) for item in loaded]
        return Caller(
            actor=row["label"],
            key_id=row["id"],
            auth_mode="key",
            subject_id=row["subject_id"],
            project_id=row["project_id"],
            scope=scope,
        )
    if not allow_legacy:
        raise AuthError(
            f"已启用强制鉴权（{AUTH_MODE_ENV}=enforced）：写请求必须带 X-API-Key"
        )
    legacy = (agent_id or "").strip()
    if legacy:
        return Caller(actor=legacy, key_id=None, auth_mode="agent-id")
    raise WriteError("缺少调用者身份：X-API-Key 或 X-Agent-Id 至少给一个")
