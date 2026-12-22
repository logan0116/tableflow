"""Agent 写服务：表 / 字段 / 行的 CRUD + 审计 + 三态 + 业务变更记录。

每次写入（成功、失败、未知）都在同一或后续事务里落一条 `write_audit`；
行数据的字段级变化另落 `business_changes`（业务留痕），两者同事务、互不替代。

v0.3.0（002）：
- 字段 options 结构化校验：enum tone、number 格式、datetime with_time、relation 同项目/单向、constraints。
- 行 id 为业务编号（`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`），表内唯一、创建后不可变。
- 字段级约束在落库前校验；失败不落库，只留失败审计。

v0.3.0（003）：
- 新增 `type=computed`：配置在字段创建/更新时校验，值由 `calculation` 在写事务内重算并落库。
- 计算字段不接受直接写入；行 PATCH 支持 `overrides`（人工覆盖，带原因、可清除）。

v0.6.2（013）：
- 写请求的调用者身份由 `auth` 解析，`run_write` 把 `key_id` 落进 `write_audit`；
  无 key 的旧调用（`X-Agent-Id`）行为不变。
- 新建行时，负责人字段缺省由调用者身份填充（仅 key 鉴权的调用者；
  旧调用不改写数据，避免把工具名写进"负责人"）。

v0.6.0 缺陷修复（t9）：
- V060-04：更新行只校验本次提交的关系字段“目标行必须存在”；
  存量悬空引用不再锁死无关字段的编辑，显式提交悬空值仍 400。

v0.7.0（020）：
- 执行记录表（`run`）的写侧协议由 `run_protocol` 校验：`state`/`result` 必须一致
  （`todo`→result 空、`done`→result 非空），行 id 必须是 `<版本号>--<用例号>`，
  执行清单不得重复或跨版本收录；不一致一律 400 且零写入，信封不变（protocol@2）。

v0.7.0（025）：
- 版本表六节点（`ver.stage.*`）的串行推进与节点闸门一致性由 `version_stage` 校验：
  前序未 done（或有 failed）时后序不得推进；「开发验收/测试/测试验收」置 done 还要求
  本版规格 accepted、用例全部执行、缺陷清零与变更回归通过；违反即 400 且零写入。
"""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from . import (
    board_rules,
    calculation,
    change_flow,
    confirmation,
    contract_binding,
    delivery_flow,
    evidence_integrity,
    identity,
    init_flow,
    run_protocol,
    spec_lifecycle,
    stage_evidence,
    version_alive,
    version_stage,
)
from .errors import WriteError

logger = logging.getLogger("tableflow")

TZ = timezone(timedelta(hours=8))
FIELD_TYPES = {"text", "number", "datetime", "enum", "relation", "computed", "boolean"}
TONES = {"neutral", "info", "success", "warning", "danger"}
ORIGINS = {"agent", "human-request", "seed"}
CONSTRAINT_KEYS = {"required", "min", "max", "enum_strict", "relation_must_exist"}
ROW_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
ORDER_MAX = 100000
# 负责人字段识别：字段 id 以 -owner 结尾（契约字段 id 规则 <前缀>-<v|i|d>-<短名>），
# 退一步认名称恰为"负责人"的文本字段。多义时不猜，交人工填。
OWNER_FIELD_SUFFIX = "-owner"
OWNER_FIELD_NAME = "负责人"


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _audit_row(
    conn: sqlite3.Connection,
    agent_id: str,
    origin: str,
    action: str,
    target: str,
    payload: str | None,
    result: str,
    error: str | None = None,
    *,
    key_id: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO write_audit"
        " (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            agent_id,
            key_id,
            origin,
            action,
            target,
            payload[:20000] if payload else None,
            result,
            error,
            _now(),
        ),
    )


def record_auth_failure(
    conn: sqlite3.Connection,
    *,
    agent_id: str,
    origin: str,
    action: str,
    target: str,
    payload: str | None,
    error: str,
) -> None:
    """鉴权失败也留痕：key 无效/缺失时写一条 failed 审计（无 key 标识可记）。"""
    _audit_row(
        conn,
        agent_id or "-",
        origin if origin in ORIGINS else "agent",
        action,
        target,
        payload,
        "failed",
        error,
    )
    conn.commit()


def _commit_quietly(conn: sqlite3.Connection) -> None:
    """失败审计的提交：审计写不进去不能掩盖原始错误。"""
    try:
        conn.commit()
    except sqlite3.Error:
        pass


def run_write(
    conn: sqlite3.Connection,
    *,
    agent_id: str,
    action: str,
    target: str,
    payload: str | None,
    operation: Callable[[], Any],
    origin: str = "agent",
    key_id: str | None = None,
) -> Any:
    """执行一次写入并保证留下审计记录；`key_id` 标识本次请求由哪把 key 发起。"""
    if not agent_id:
        _audit_row(conn, "-", "agent", action, target, payload, "failed", "缺少 X-Agent-Id")
        conn.commit()
        raise WriteError("缺少 X-Agent-Id")

    if origin not in ORIGINS:
        _audit_row(
            conn,
            agent_id,
            "agent",
            action,
            target,
            payload,
            "failed",
            f"X-Origin 必须是 {sorted(ORIGINS)} 之一",
            key_id=key_id,
        )
        conn.commit()
        raise WriteError(f"X-Origin 必须是 {sorted(ORIGINS)} 之一")

    try:
        result = operation()
        skip_success_audit = (
            isinstance(result, dict) and bool(result.get("_skip_success_audit"))
        )
        if not skip_success_audit:
            identity.record_successful_call(
                conn, key_id=key_id, action=action, target=target
            )
            _audit_row(conn, agent_id, origin, action, target, payload, "success", key_id=key_id)
    except WriteError as exc:
        conn.rollback()
        _audit_row(conn, agent_id, origin, action, target, payload, "failed", str(exc), key_id=key_id)
        _commit_quietly(conn)
        raise
    except sqlite3.Error as exc:
        conn.rollback()
        # 090-30：数据库错误原文只进日志，不回显给调用方。
        logger.exception("写失败（数据库）：action=%s target=%s", action, target)
        _audit_row(
            conn, agent_id, origin, action, target, payload, "failed",
            "数据库错误（详情见服务日志）", key_id=key_id,
        )
        _commit_quietly(conn)
        raise WriteError("数据库错误（详情见服务日志）") from exc
    except Exception as exc:  # noqa: BLE001 - 兜底，保证审计
        conn.rollback()
        logger.exception("写失败（未预期）：action=%s target=%s", action, target)
        _audit_row(
            conn, agent_id, origin, action, target, payload, "failed",
            "未预期错误（详情见服务日志）", key_id=key_id,
        )
        _commit_quietly(conn)
        raise WriteError("未预期错误（详情见服务日志）") from exc
    try:
        conn.commit()
    except sqlite3.Error as exc:
        # 提交阶段失败无法断言"未落库"：可能已提交、也可能只落了一半。
        # 按 failed 让调用方重试会重复写入，必须返回 unknown。
        raise WriteError(f"提交结果未知，请先回读确认：{exc}", unknown=True) from exc
    return result


def _payload_text(body: dict[str, Any] | None) -> str | None:
    return json.dumps(body, ensure_ascii=False) if body is not None else None


# 请求体允许的顶层键（protocol@2，012-AR 的 P-019 由“忽略多余键”改为“拒绝”）：
# 写错形状静默 success 比报错危险得多——2026-11-19 一次 PATCH 把字段名放在顶层、
# 返回 success 却一字未写，读回才发现（BUG-03 同期发现）。
BODY_KEYS: dict[str, frozenset[str]] = {
    "project.create": frozenset({"id", "name"}),
    "table.create": frozenset({"id", "name", "order", "kind"}),
    "table.update": frozenset({"name", "order", "kind"}),
    "field.create": frozenset({"id", "name", "type", "options", "order", "visible"}),
    "field.update": frozenset({"name", "type", "options", "order", "visible"}),
    "row.create": frozenset({"id", "values", "link_bug"}),
    "row.update": frozenset({"values", "overrides"}),
}


def _reject_unknown_keys(action: str, body: dict[str, Any]) -> None:
    """拒绝请求体里不认识的顶层键；整请求失败，不做部分写入。"""
    allowed = BODY_KEYS[action]
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise WriteError(
            f"请求体含未知顶层键：{unknown}；{action} 只接受 {sorted(allowed)}"
        )


def _require_name(body: dict[str, Any]) -> str:
    name = body.get("name")
    if not isinstance(name, str) or not name.strip():
        raise WriteError("name 必须是非空字符串")
    return name.strip()


def _require_int(value: Any, label: str, *, minimum: int = 0, maximum: int = ORDER_MAX) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WriteError(f"{label} 必须是整数")
    if value < minimum or value > maximum:
        raise WriteError(f"{label} 必须在 {minimum}–{maximum} 之间")
    return value


def _require_table_kind(value: Any) -> str:
    """board@4 表级分类：board 进导航，detail 不进导航。"""
    if value not in ("board", "detail"):
        raise WriteError("kind 只能是 board 或 detail")
    return value


def _require_visible(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if not isinstance(value, int) or value not in (0, 1):
        raise WriteError("visible 只能是 0 或 1")
    return value


def _next_order(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...]) -> int:
    row = conn.execute(sql, params).fetchone()
    return int(row[0] or 0) + 1


# 057/059：系统按语义维护的字段，不接受人工直接改写（内部同步用 internal=True 绕过）。
SYSTEM_MAINTAINED_FIELDS = frozenset({"本版发现"})

# 057：发现与解决版本是单值——一条缺陷只属于一个发现版本，也只在一个版本解决。
SINGLE_VALUE_RELATIONS = frozenset({"发现版本号", "解决版本号"})

# 被技能与校验按名称引用的字段：改名会让同步静默停止，删除会拆掉校验。
SEMANTIC_FIELDS = frozenset({
    "发现版本号", "解决版本号", "本版发现", "本版发现数",
    "关联用例", "执行编号", "执行状态", "执行结果", "证据", "验证方式",
})


def _reject_system_maintained(fields: dict[str, sqlite3.Row], values: dict[str, Any]) -> None:
    """系统维护的字段不接受人工直接写入，否则会与缺陷侧形成两个真相。"""
    for field_id in values:
        field = fields.get(field_id)
        if field is not None and field["name"] in SYSTEM_MAINTAINED_FIELDS:
            raise WriteError(
                f"字段「{field['name']}」由系统维护，不接受直接改写；"
                "请改缺陷的发现版本，本版发现集合会随之更新"
            )


# 缺陷的发现版本只在创建时设定：一条缺陷属于哪一版是历史事实，改了就是改写历史。
IMMUTABLE_FIELDS = frozenset({"发现版本号"})

# 068：版本的待清缺陷集合。本版发现的缺陷由 ver.found 表达，不进这个集合；
# 两个集合同时计入会让已修复比与是否清空重复统计同一件事。
CLEARING_BUG_FIELD_NAMES = frozenset({"关联的已知bug", "Bug管理"})


def _reject_found_bug_mounting(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
    version_id: str,
) -> None:
    """拒把发现版本等于本版的缺陷挂进待清集合。"""
    for field_id, new_value in values.items():
        field = fields.get(field_id)
        if field is None or field["type"] != "relation":
            continue
        if field["name"] not in CLEARING_BUG_FIELD_NAMES:
            continue
        options = _loads(field["options"])
        target_table = options.get("table_id") if isinstance(options, dict) else None
        if not isinstance(target_table, str):
            continue
        found_field = conn.execute(
            'SELECT id FROM fields WHERE table_id = ? AND name = ? ORDER BY "order" LIMIT 1',
            (target_table, "发现版本号"),
        ).fetchone()
        if found_field is None:
            continue
        bug_ids = new_value if isinstance(new_value, list) else [new_value]
        for bug_id in bug_ids:
            if not isinstance(bug_id, str):
                continue
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
                (target_table, bug_id),
            ).fetchone()
            if row is None:
                continue
            data = _loads(row["data"]) or {}
            found = data.get(found_field["id"])
            found_ids = found if isinstance(found, list) else [found]
            if version_id in found_ids:
                raise WriteError(
                    f"缺陷 {bug_id} 的发现版本就是 {version_id}，已由本版发现表达；"
                    f"「{field['name']}」只收需要在本版清零的既有缺陷"
                )
            # 153/155：即使缺陷发现版本字段为空或历史数据不一致，只要本版
            # 「本版发现」关系仍引用该缺陷，也不得改挂进关联的已知bug绕过。
            try:
                vtable = conn.execute(
                    "SELECT table_id FROM fields WHERE id = ?", (field["id"],)
                ).fetchone()
                vrow = (
                    conn.execute(
                        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
                        (vtable["table_id"], version_id),
                    ).fetchone()
                    if vtable is not None else None
                )
                if vrow is not None:
                    vdata = _loads(vrow["data"]) or {}
                    vfound = next(
                        (f for f in fields.values() if f["name"] == "本版发现"), None
                    )
                    if vfound is not None:
                        raw = vdata.get(vfound["id"])
                        linked = _relation_ids_of(raw)
                        if bug_id in linked:
                            raise WriteError(
                                f"缺陷 {bug_id} 当前仍在本版本 {version_id} 「本版发现」中，"
                                f"不得改挂「{field['name']}」绕过发现关系"
                            )
            except sqlite3.OperationalError:
                pass



def _reject_immutable_edit(
    fields: dict[str, sqlite3.Row], values: dict[str, Any], old_values: dict[str, Any]
) -> None:
    """创建后不可修改的字段：有值即锁定，填错只能删除重建。"""
    for field_id in values:
        field = fields.get(field_id)
        if field is None or field["name"] not in IMMUTABLE_FIELDS:
            continue
        old = old_values.get(field_id) or []
        new = values.get(field_id) or []
        if list(old) != list(new):
            raise WriteError(
                f"字段「{field['name']}」只在创建时设定，之后不能修改："
                "缺陷属于哪一版是历史事实，改写它等于改写历史；"
                "填错了请删除该缺陷后重建"
            )


def _loads(raw: Any) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value == []


# ---------- 字段 options 校验 ----------

def _enum_items(options: Any) -> list[dict[str, Any]]:
    if isinstance(options, dict):
        items = options.get("items")
    else:
        items = options
    return items if isinstance(items, list) else []


def _validate_color(color: Any, field_label: str) -> None:
    if not isinstance(color, dict):
        raise WriteError(f"{field_label} 的 color 必须是 {{bg,fg}} 对象")
    for key in ("bg", "fg"):
        value = color.get(key)
        if not isinstance(value, str) or not value.strip():
            raise WriteError(f"{field_label} 的 color.{key} 必须是非空字符串")


def _validate_enum_options(options: Any) -> Any:
    if options is None:
        raise WriteError("enum 字段必须提供 options")
    if isinstance(options, dict):
        if not isinstance(options.get("items"), list):
            raise WriteError("enum 的 options.items 必须是数组")
        items = options["items"]
    elif isinstance(options, list):
        items = options
    else:
        raise WriteError("enum 的 options 必须是数组或 {items:[...]} 对象")
    if not items:
        raise WriteError("enum 的 options 不能为空")
    seen: set[str] = set()
    for option in items:
        if not isinstance(option, dict):
            raise WriteError("enum 的 options 项必须是对象")
        value = option.get("value")
        label = option.get("label")
        if not isinstance(value, str) or not value.strip():
            raise WriteError("enum 的 options 项必须含非空 value")
        if not isinstance(label, str) or not label.strip():
            raise WriteError(f"enum 选项 {value} 必须含非空 label")
        tone = option.get("tone")
        if tone is None:
            raise WriteError(f"enum 选项 {value} 必须含 tone")
        if tone not in TONES:
            raise WriteError(f"enum 选项 {value} 的 tone 必须是 {sorted(TONES)} 之一")
        if value in seen:
            raise WriteError(f"enum 的 options 出现重复 value：{value}")
        seen.add(value)
        if "color" in option and option["color"] is not None:
            _validate_color(option["color"], f"enum 选项 {value}")
    return options


def _validate_constraints_spec(options: Any, field_type: str) -> None:
    if not isinstance(options, dict):
        return
    constraints = options.get("constraints")
    if constraints is None:
        return
    if not isinstance(constraints, dict):
        raise WriteError("options.constraints 必须是对象")
    for key in ("required", "enum_strict", "relation_must_exist"):
        if key in constraints and not isinstance(constraints[key], bool):
            raise WriteError(f"constraints.{key} 必须是布尔值")
    for key in ("min", "max"):
        if key in constraints:
            value = constraints[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise WriteError(f"constraints.{key} 必须是数字")
    if "min" in constraints and "max" in constraints:
        if constraints["min"] > constraints["max"]:
            raise WriteError("constraints.min 不能大于 constraints.max")
    if field_type != "number" and ("min" in constraints or "max" in constraints):
        raise WriteError("constraints.min/max 仅适用于 number 字段")
    # 未知键忽略（为 003 的 human_request / allow_override 预留），不阻断写入。


def _validate_number_options(options: Any) -> Any:
    if options is None:
        return None
    if not isinstance(options, dict):
        raise WriteError("number 的 options 必须是对象")
    if "decimals" in options:
        decimals = options["decimals"]
        if isinstance(decimals, bool) or not isinstance(decimals, int):
            raise WriteError("number.decimals 必须是 0–6 的整数")
        if not 0 <= decimals <= 6:
            raise WriteError("number.decimals 必须在 0–6 之间")
    if "percent" in options and not isinstance(options["percent"], bool):
        raise WriteError("number.percent 必须是布尔值")
    if "unit" in options:
        unit = options["unit"]
        if not isinstance(unit, str) or len(unit) > 8:
            raise WriteError("number.unit 必须是长度 ≤8 的字符串")
    return options


def _validate_datetime_options(options: Any) -> Any:
    if options is None:
        return None
    if not isinstance(options, dict):
        raise WriteError("datetime 的 options 必须是对象")
    if "with_time" in options and not isinstance(options["with_time"], bool):
        raise WriteError("datetime.with_time 必须是布尔值")
    return options


def _reverse_relation_exists(
    conn: sqlite3.Connection, table_id: str, target_table_id: str, exclude_field_id: str | None
) -> bool:
    if target_table_id == table_id:
        return False
    project = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if project is None:
        return False
    rows = conn.execute(
        """
        SELECT f.id, f.table_id, f.options
        FROM fields f JOIN tables t ON t.id = f.table_id
        WHERE t.project_id = ? AND f.type = 'relation'
        """,
        (project["project_id"],),
    ).fetchall()
    for row in rows:
        if exclude_field_id is not None and row["id"] == exclude_field_id:
            continue
        options = _loads(row["options"])
        if not isinstance(options, dict):
            continue
        if row["table_id"] == target_table_id and options.get("table_id") == table_id:
            return True
    return False


# 057：允许成对关联的表组合（按表 id 后缀识别语义）。
BIDIRECTIONAL_ALLOWED: frozenset[tuple[str, str]] = frozenset({
    ("bug", "ver"),
    ("ver", "bug"),
    # 085：用户自建bug路径双向——case.来源bug + bug.关联用例；语义不同。
    ("bug", "case"),
    ("case", "bug"),
})


def _table_kind(table_id: str) -> str:
    return str(table_id).rsplit("-", 1)[-1]


def _validate_default_spec(
    table_id: str,
    field_type: str,
    options: Any,
    field_name: str | None,
) -> None:
    """字段默认值的配置期校验（v1.6.3）。只在 options 显式声明 default 时生效。"""
    if not isinstance(options, dict) or "default" not in options:
        return
    value = options["default"]
    label = field_name or "未命名字段"
    if field_type in ("relation", "computed"):
        raise WriteError(f"字段「{label}」的类型 {field_type} 不支持 default")
    if field_name in SYSTEM_MAINTAINED_FIELDS:
        raise WriteError(f"字段「{label}」由系统维护，不能声明 default")
    if _table_kind(table_id) == "run" and field_name == "执行结果":
        # run.result 必须为空：默认值会破坏 run_state_result_consistency。
        raise WriteError("字段「执行结果」必须为空，不能声明 default")
    if field_type == "enum":
        allowed = {
            item.get("value")
            for item in _enum_items(options)
            if isinstance(item, dict) and isinstance(item.get("value"), str)
        }
        if not isinstance(value, str) or value not in allowed:
            raise WriteError(
                f"字段「{label}」的 default={value!r} 不在枚举取值内：{sorted(allowed)}"
            )
        return
    if field_type == "number":
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise WriteError(f"字段「{label}」的 default 必须是有限数字，收到 {value!r}")
        constraints = options.get("constraints")
        if isinstance(constraints, dict):
            if "min" in constraints and value < constraints["min"]:
                raise WriteError(f"字段「{label}」的 default 不能小于 {constraints['min']}")
            if "max" in constraints and value > constraints["max"]:
                raise WriteError(f"字段「{label}」的 default 不能大于 {constraints['max']}")
        return
    if field_type == "datetime":
        if not isinstance(value, str):
            raise WriteError(
                f"字段「{label}」的 default 必须是 ISO 时间字符串，收到 {type(value).__name__}"
            )
        try:
            datetime.fromisoformat(value)
        except ValueError:
            raise WriteError(f"字段「{label}」的 default 不是合法 ISO 时间：{value!r}") from None
        return
    if field_type == "text":
        if not isinstance(value, str):
            raise WriteError(
                f"字段「{label}」的 default 必须是文本，收到 {type(value).__name__}"
            )
        return
    if field_type == "boolean":
        if not isinstance(value, bool):
            raise WriteError(
                f"字段「{label}」的 default 必须是布尔值，收到 {type(value).__name__}"
            )
        return
    raise WriteError(f"字段「{label}」的类型 {field_type} 不支持 default")


def _validate_options(
    conn: sqlite3.Connection,
    table_id: str,
    field_type: str,
    options: Any,
    *,
    field_id: str | None = None,
    field_name: str | None = None,
) -> Any:
    if field_type == "enum":
        options = _validate_enum_options(options)
        _validate_constraints_spec(options, field_type)
        _validate_default_spec(table_id, field_type, options, field_name)
        return options

    if field_type == "computed":
        options = calculation.validate_computed_options(
            conn, table_id, options, field_id=field_id
        )
        _validate_default_spec(table_id, field_type, options, field_name)
        return options

    if field_type == "relation":
        if not isinstance(options, dict) or not isinstance(options.get("table_id"), str):
            raise WriteError('relation 的 options 必须形如 {"table_id": "..."}')
        target = options["table_id"]
        target_row = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (target,)
        ).fetchone()
        if target_row is None:
            raise WriteError(f"relation 的目标表不存在：{target}")
        current = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (table_id,)
        ).fetchone()
        if current is None or target_row["project_id"] != current["project_id"]:
            raise WriteError("relation 的目标表必须与当前表同属一个项目")
        # 057：缺陷与版本之间允许成对关联——缺陷记发现/解决版本，版本记待清集合。
        # 两者语义不同（时间位置与工作范围），不是同一条边的双向复制。
        if (
            _reverse_relation_exists(conn, table_id, target, field_id)
            and (_table_kind(table_id), _table_kind(target)) not in BIDIRECTIONAL_ALLOWED
        ):
            raise WriteError("禁止双向关联：目标表已存在指向当前表的 relation 字段")
        _validate_constraints_spec(options, field_type)
        _validate_default_spec(table_id, field_type, options, field_name)
        return options

    if field_type == "number":
        options = _validate_number_options(options)
        _validate_constraints_spec(options, field_type)
        _validate_default_spec(table_id, field_type, options, field_name)
        return options

    if field_type == "datetime":
        options = _validate_datetime_options(options)
        _validate_constraints_spec(options, field_type)
        _validate_default_spec(table_id, field_type, options, field_name)
        return options

    if field_type == "boolean":
        if options is not None and not isinstance(options, dict):
            raise WriteError("boolean 的 options 必须是对象或 null")
        _validate_constraints_spec(options, field_type)
        _validate_default_spec(table_id, field_type, options, field_name)
        return options

    if options is not None and not isinstance(options, dict):
        raise WriteError("text 的 options 必须是对象或 null")
    _validate_constraints_spec(options, field_type)
    _validate_default_spec(table_id, field_type, options, field_name)
    return options


# ---------- 项目 ----------

def create_project(conn: sqlite3.Connection, body: dict[str, Any]) -> str:
    _reject_unknown_keys("project.create", body)
    name = _require_name(body)
    project_id = body.get("id") or f"p-{uuid.uuid4().hex[:8]}"
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
        raise WriteError(f"项目 id 已存在：{project_id}")
    conn.execute("INSERT INTO projects (id, name) VALUES (?, ?)", (project_id, name))
    contract_binding.bind_new_project(conn, project_id)
    return project_id


def delete_project(conn: sqlite3.Connection, project_id: str) -> str:
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        raise WriteError("项目不存在")
    delivery_flow.validate_project_delete(conn, project_id)
    table_ids = [
        row["id"]
        for row in conn.execute("SELECT id FROM tables WHERE project_id = ?", (project_id,)).fetchall()
    ]
    for table_id in table_ids:
        calculation.delete_values_for_table(conn, table_id)
        # business_changes 是追加式审计：删项目不擦除字段级追溯链（090-16）。
        conn.execute("DELETE FROM row_records WHERE table_id = ?", (table_id,))
        conn.execute("DELETE FROM fields WHERE table_id = ?", (table_id,))
    conn.execute("DELETE FROM tables WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    return project_id


# ---------- 表格 ----------

def create_table(conn: sqlite3.Connection, project_id: str, body: dict[str, Any]) -> str:
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        raise WriteError("项目不存在")
    _reject_unknown_keys("table.create", body)
    name = _require_name(body)
    table_id = body.get("id") or f"t-{uuid.uuid4().hex[:8]}"
    order = body.get("order")
    if order is None:
        order = _next_order(
            conn, 'SELECT max("order") FROM tables WHERE project_id = ?', (project_id,)
        )
    else:
        order = _require_int(order, "order")
    kind = _require_table_kind(body.get("kind", "board"))
    if conn.execute("SELECT 1 FROM tables WHERE id = ?", (table_id,)).fetchone():
        raise WriteError(f"表格 id 已存在：{table_id}")
    conn.execute(
        'INSERT INTO tables (id, project_id, name, "order", kind) VALUES (?, ?, ?, ?, ?)',
        (table_id, project_id, name, int(order), kind),
    )
    return table_id


def update_table(conn: sqlite3.Connection, table_id: str, body: dict[str, Any]) -> str:
    if conn.execute("SELECT 1 FROM tables WHERE id = ?", (table_id,)).fetchone() is None:
        raise WriteError("表格不存在")
    _reject_unknown_keys("table.update", body)
    if "name" in body:
        conn.execute("UPDATE tables SET name = ? WHERE id = ?", (_require_name(body), table_id))
    if "order" in body:
        conn.execute(
            'UPDATE tables SET "order" = ? WHERE id = ?',
            (_require_int(body["order"], "order"), table_id),
        )
    if "kind" in body:
        conn.execute(
            "UPDATE tables SET kind = ? WHERE id = ?",
            (_require_table_kind(body["kind"]), table_id),
        )
    return table_id


def delete_table(conn: sqlite3.Connection, table_id: str) -> str:
    if conn.execute("SELECT 1 FROM tables WHERE id = ?", (table_id,)).fetchone() is None:
        raise WriteError("表格不存在")
    delivery_flow.validate_table_delete(conn, table_id)
    references = calculation.relations_to_table(conn, table_id)
    if references:
        names = "、".join(f"{ref['table_id']}.{ref['name']}" for ref in references)
        raise WriteError(f"表格仍被 relation 字段引用，请先删除：{names}")
    fields = _fields_map(conn, table_id)
    if run_protocol.is_run_table(fields) and conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? LIMIT 1", (table_id,)
    ).fetchone():
        raise WriteError("执行记录表是验收证据，非空时不可整表删除")
    calculation.delete_values_for_table(conn, table_id)
    # 保留 business_changes：删表不擦审计（090-16）。
    conn.execute("DELETE FROM row_records WHERE table_id = ?", (table_id,))
    conn.execute("DELETE FROM fields WHERE table_id = ?", (table_id,))
    conn.execute("DELETE FROM tables WHERE id = ?", (table_id,))
    return table_id


# ---------- 字段 ----------

def create_field(
    conn: sqlite3.Connection,
    table_id: str,
    body: dict[str, Any],
    *,
    actor: str = "-",
    origin: str = "agent",
) -> str:
    if conn.execute("SELECT 1 FROM tables WHERE id = ?", (table_id,)).fetchone() is None:
        raise WriteError("表格不存在")
    _reject_unknown_keys("field.create", body)
    name = _require_name(body)
    field_type = body.get("type")
    if field_type not in FIELD_TYPES:
        raise WriteError(f"type 必须是 {sorted(FIELD_TYPES)} 之一")
    field_id = body.get("id") or f"f-{uuid.uuid4().hex[:8]}"
    options = _validate_options(
        conn, table_id, field_type, body.get("options"),
        field_id=field_id, field_name=name,
    )
    order = body.get("order")
    if order is None:
        order = _next_order(
            conn, 'SELECT max("order") FROM fields WHERE table_id = ?', (table_id,)
        )
    else:
        order = _require_int(order, "order")
    visible = _require_visible(body.get("visible", 1))
    if conn.execute("SELECT 1 FROM fields WHERE id = ?", (field_id,)).fetchone():
        raise WriteError(f"字段 id 已存在：{field_id}")
    conn.execute(
        'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            field_id,
            table_id,
            name,
            field_type,
            json.dumps(options, ensure_ascii=False) if options is not None else None,
            int(order),
            visible,
        ),
    )
    if field_type == "computed":
        calculation.recompute_table(conn, table_id, actor=actor, origin=origin)
    return field_id


def update_field(
    conn: sqlite3.Connection,
    field_id: str,
    body: dict[str, Any],
    *,
    actor: str = "-",
    origin: str = "agent",
) -> str:
    field = conn.execute(
        "SELECT table_id, name, type, options FROM fields WHERE id = ?", (field_id,)
    ).fetchone()
    if field is None:
        raise WriteError("字段不存在")
    _reject_unknown_keys("field.update", body)

    new_name = body.get("name")
    if new_name and new_name != field["name"] and field["name"] in SEMANTIC_FIELDS:
        raise WriteError(
            f"字段「{field['name']}」被 057/058/059 的同步与校验按名称引用，不能改名；"
            "改名会让本版发现聚合或证据校验静默停止"
        )

    if "type" in body or "options" in body:
        field_type = body.get("type", field["type"])
        if field_type not in FIELD_TYPES:
            raise WriteError(f"type 必须是 {sorted(FIELD_TYPES)} 之一")
        if field["type"] == "computed" and field_type != "computed":
            references = calculation.references_to_field(conn, field_id)
            if references:
                names = "、".join(ref["name"] for ref in references)
                raise WriteError(f"字段仍被计算字段引用，不能改为非计算字段：{names}")
            calculation.delete_values_for_field(conn, field_id)
        options = body["options"] if "options" in body else _loads(field["options"])
        options = _validate_options(
            conn, field["table_id"], field_type, options,
            field_id=field_id, field_name=body.get("name") or field["name"],
        )
        conn.execute(
            'UPDATE fields SET type = ?, options = ? WHERE id = ?',
            (
                field_type,
                json.dumps(options, ensure_ascii=False) if options is not None else None,
                field_id,
            ),
        )

    if "name" in body:
        conn.execute("UPDATE fields SET name = ? WHERE id = ?", (_require_name(body), field_id))
    if "order" in body:
        conn.execute(
            'UPDATE fields SET "order" = ? WHERE id = ?',
            (_require_int(body["order"], "order"), field_id),
        )
    if "visible" in body:
        conn.execute(
            "UPDATE fields SET visible = ? WHERE id = ?",
            (_require_visible(body["visible"]), field_id),
        )
    # 被引用字段的类型/options 变化后，重新校验引用它的计算字段配置。
    for reference in calculation.references_to_field(conn, field_id):
        computed_field = conn.execute(
            "SELECT table_id, options FROM fields WHERE id = ?", (reference["field_id"],)
        ).fetchone()
        if computed_field is None:
            continue
        calculation.validate_computed_options(
            conn,
            computed_field["table_id"],
            _loads(computed_field["options"]),
            field_id=reference["field_id"],
        )
    calculation.recompute_for_write(
        conn, field["table_id"], actor=actor, origin=origin
    )
    return field_id


def delete_field(
    conn: sqlite3.Connection,
    field_id: str,
    *,
    actor: str = "-",
    origin: str = "agent",
) -> str:
    field = conn.execute(
        "SELECT table_id, name FROM fields WHERE id = ?", (field_id,)
    ).fetchone()
    if field is None:
        raise WriteError("字段不存在")
    if field["name"] in SEMANTIC_FIELDS:
        raise WriteError(
            f"字段「{field['name']}」被 057/058/059 的同步与校验按名称引用，不能删除"
        )
    references = calculation.references_to_field(conn, field_id)
    if references:
        names = "、".join(ref["name"] for ref in references)
        raise WriteError(f"字段仍被计算字段引用，不能删除：{names}")
    calculation.delete_values_for_field(conn, field_id)
    conn.execute("DELETE FROM fields WHERE id = ?", (field_id,))
    calculation.recompute_for_write(
        conn, field["table_id"], actor=actor, origin=origin
    )
    return field_id


# ---------- 业务变更记录 ----------

def _encode_value(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _record_change(
    conn: sqlite3.Connection,
    *,
    actor: str,
    origin: str,
    table_id: str,
    row_id: str,
    field_id: str,
    field_name: str,
    old_value: Any,
    new_value: Any,
    change_kind: str,
    reason: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO business_changes"
        " (occurred_at, actor, origin, table_id, row_id, field_id, field_name,"
        "  old_value, new_value, change_kind, reason)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            _now(),
            actor,
            origin,
            table_id,
            row_id,
            field_id,
            field_name,
            _encode_value(old_value),
            _encode_value(new_value),
            change_kind,
            reason,
        ),
    )


# ---------- 数据行 ----------

def _fields_map(conn: sqlite3.Connection, table_id: str) -> dict[str, sqlite3.Row]:
    # `order` 供 025 的六节点识别兜底排序用（字段 id 解析不出语义键时按契约顺序判定串行）。
    rows = conn.execute(
        'SELECT id, name, type, options, "order" FROM fields WHERE table_id = ?', (table_id,)
    ).fetchall()
    return {row["id"]: row for row in rows}


def _field_default(field: sqlite3.Row) -> tuple[bool, Any]:
    options = _loads(field["options"])
    if isinstance(options, dict) and "default" in options:
        return True, options["default"]
    return False, None


def _missing_defaults(
    fields: dict[str, sqlite3.Row], present: dict[str, Any]
) -> dict[str, Any]:
    """整行里缺少键的字段按其 default 补齐；键存在但为空不补。"""
    out: dict[str, Any] = {}
    for field_id, field in fields.items():
        if field_id in present:
            continue
        has_default, value = _field_default(field)
        if has_default:
            out[field_id] = value
    return out


def _owner_field(fields: dict[str, sqlite3.Row]) -> sqlite3.Row | None:
    """识别本表的负责人字段；多义时不猜（返回 None），交人工填。"""
    by_id = [
        field
        for field in fields.values()
        if field["type"] == "text" and field["id"].endswith(OWNER_FIELD_SUFFIX)
    ]
    candidates = by_id or [
        field
        for field in fields.values()
        if field["type"] == "text" and field["name"] == OWNER_FIELD_NAME
    ]
    if len(candidates) != 1:
        return None
    return candidates[0]


def _fill_owner(fields: dict[str, sqlite3.Row], values: dict[str, Any], caller: str) -> dict[str, Any]:
    """新建行时负责人缺省由调用者身份填充；已有值/显式值优先。"""
    owner = _owner_field(fields)
    if owner is None or not _is_empty(values.get(owner["id"])):
        return values
    return {**values, owner["id"]: caller}


def _validate_row_id(row_id: Any) -> str:
    if not isinstance(row_id, str) or not ROW_ID_RE.match(row_id):
        raise WriteError("行 id 必须是业务编号，匹配 ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
    return row_id


def _validate_scalar_type(field: sqlite3.Row, value: Any) -> None:
    """text/number/datetime 的运行时类型：非字符串文本、非数字数字、非 ISO 时间一律拒收。

    历史脏数据不受影响（只校验本次提交的 values，不校验合并后的整行）。
    """
    if _is_empty(value):
        return
    kind = field["type"]
    name = field["name"]
    if kind == "text":
        if not isinstance(value, str):
            raise WriteError(f"字段「{name}」必须是文本，收到 {type(value).__name__}")
        return
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise WriteError(f"字段「{name}」必须是数字，收到 {value!r}")
        if not math.isfinite(value):
            raise WriteError(f"字段「{name}」必须是有限数字，收到 {value!r}")
        return
    if kind == "datetime":
        if not isinstance(value, str):
            raise WriteError(f"字段「{name}」必须是 ISO 时间字符串，收到 {type(value).__name__}")
        try:
            datetime.fromisoformat(value)
        except ValueError:
            raise WriteError(f"字段「{name}」不是合法 ISO 时间：{value!r}") from None
        return
    if kind == "boolean":
        if not isinstance(value, bool):
            raise WriteError(f"字段「{name}」必须是布尔值，收到 {value!r}")


def _validate_values(
    conn: sqlite3.Connection, table_id: str, fields: dict[str, sqlite3.Row], values: dict[str, Any]
) -> None:
    if not isinstance(values, dict):
        raise WriteError("values 必须是对象")
    unknown = set(values) - set(fields)
    if unknown:
        raise WriteError(f"未知字段键：{sorted(unknown)}")
    computed_keys = [key for key, field in fields.items() if field["type"] == "computed" and key in values]
    if computed_keys:
        raise WriteError(f"计算字段不能直接写入：{sorted(computed_keys)}")
    for key, value in values.items():
        field = fields[key]
        _validate_scalar_type(field, value)
        if field["type"] == "enum" and not _is_empty(value):
            items = _enum_items(_loads(field["options"]))
            allowed = [item.get("value") for item in items if isinstance(item, dict)]
            if allowed and value not in allowed:
                raise WriteError(
                    f"字段「{field['name']}」的值不在枚举范围内：{value!r}；合法取值：{allowed}"
                )
        if field["type"] != "relation":
            continue
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise WriteError(f"relation 字段 {key} 的值必须是字符串数组")
        if field["name"] in SINGLE_VALUE_RELATIONS and len(value) > 1:
            raise WriteError(
                f"字段「{field['name']}」只允许一个值，本次给了 {len(value)} 个："
                "发现与解决版本是单值，一条缺陷只属于一个版本"
            )


def _validate_row_constraints(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
    *,
    relation_field_ids: set[str] | None = None,
) -> None:
    """校验行值约束。

    `relation_field_ids` 非空时只校验这些字段的“关联目标必须存在”：
    更新行只校验本次提交的关系字段，存量悬空引用不阻断无关字段的编辑（V060-04）。
    必填/min/max/enum 仍按合并后的整行校验，保证行始终合法。
    """
    for field_id, field in fields.items():
        options = _loads(field["options"])
        if not isinstance(options, dict):
            continue
        constraints = options.get("constraints")
        if not isinstance(constraints, dict):
            continue
        value = values.get(field_id)
        if constraints.get("required") and _is_empty(value):
            raise WriteError(f"字段「{field['name']}」必填")
        if field["type"] == "number" and not _is_empty(value):
            # 非数字值不参与 min/max 比较（历史脏数据不阻断写入）。
            if not isinstance(value, bool) and isinstance(value, (int, float)):
                if "min" in constraints and value < constraints["min"]:
                    raise WriteError(f"字段「{field['name']}」不能小于 {constraints['min']}")
                if "max" in constraints and value > constraints["max"]:
                    raise WriteError(f"字段「{field['name']}」不能大于 {constraints['max']}")
        if field["type"] == "enum" and constraints.get("enum_strict") and not _is_empty(value):
            allowed = {item.get("value") for item in _enum_items(options) if isinstance(item, dict)}
            if value not in allowed:
                raise WriteError(f"字段「{field['name']}」的值不在枚举范围内：{value}")
        if field["type"] == "relation" and constraints.get("relation_must_exist") and not _is_empty(value):
            if relation_field_ids is not None and field_id not in relation_field_ids:
                continue
            target = options.get("table_id")
            for target_id in value:
                exists = conn.execute(
                    "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?",
                    (target, target_id),
                ).fetchone()
                if exists is None:
                    raise WriteError(f"关联目标行不存在：{target}/{target_id}")


def _changes_for_create(
    conn: sqlite3.Connection,
    *,
    actor: str,
    origin: str,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
) -> None:
    for field_id, value in values.items():
        if _is_empty(value):
            continue
        _record_change(
            conn,
            actor=actor,
            origin=origin,
            table_id=table_id,
            row_id=row_id,
            field_id=field_id,
            field_name=fields[field_id]["name"],
            old_value=None,
            new_value=value,
            change_kind="create",
        )


def drop_spec_row(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    body: dict[str, Any],
    *,
    actor: str,
    origin: str,
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
) -> dict[str, Any]:
    """原子放弃独立需求：摘关系 + 置 dropped + 活动版本退第2灯 + 留痕 + 重算。"""
    delivery_flow.reject_frozen_row(conn, table_id, row_id, "放弃")
    project = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    result = spec_lifecycle.drop_spec(
        conn, table_id, row_id, reason=body.get("reason"), at=body.get("at")
    )
    if project is not None and result.get("versions") and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='version_carryovers'"
    ).fetchone() is not None:
        for version_id in result.get("versions") or []:
            conn.execute(
                "UPDATE version_carryovers SET status = 'stale'"
                " WHERE project_id = ? AND target_version = ? AND object_table = ?"
                " AND object_id = ? AND status = 'active'",
                (project["project_id"], version_id, table_id, row_id),
            )
    changes = result.pop("changes", [])
    reason = str(body.get("reason") or "").strip() or None
    for change in changes:
        _record_change(
            conn,
            actor=actor,
            origin=origin,
            table_id=change["table_id"],
            row_id=change["row_id"],
            field_id=change["field_id"],
            field_name=change["field_name"],
            old_value=change["old"],
            new_value=change["new"],
            change_kind="update",
            reason=reason,
        )
    if project is not None and result.get("versions"):
        from . import lifecycle_flow

        result["rolled_back_versions"] = lifecycle_flow.rollback_after_drop(
            conn, project["project_id"], list(result.get("versions") or []),
            actor=actor, origin=origin, key_id=key_id, subject=subject,
            caller_project_id=caller_project_id,
        )
    for table in {table_id, *[change["table_id"] for change in changes]}:
        calculation.recompute_for_write(conn, table, actor=actor, origin=origin)
    return {"result": "success", "id": row_id, **result}


def split_spec_row(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    body: dict[str, Any],
    *,
    actor: str,
    origin: str,
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
) -> dict[str, Any]:
    """原子拆分：新建承接需求 + 原需求留痕 + 活动版本退第2灯，一次事务完成。"""
    delivery_flow.reject_frozen_row(conn, table_id, row_id, "拆分")
    target_values = body.get("target_values")
    if target_values is not None:
        if not isinstance(target_values, dict):
            raise WriteError("target_values 必须是对象")
        fields = _fields_map(conn, table_id)
        _validate_values(conn, table_id, fields, target_values)
        id_field = _field_by_name(fields, "编号")
        if id_field is not None and target_values.get(id_field["id"]) not in (None, body.get("to")):
            raise WriteError("target_values 的编号与承接方 to 不一致")
    result = spec_lifecycle.split_spec(
        conn,
        table_id,
        row_id,
        target=body.get("to"),
        clauses=body.get("clauses"),
        at=body.get("at"),
        target_values=target_values,
    )
    changes = result.pop("changes", [])
    for change in changes:
        _record_change(
            conn,
            actor=actor,
            origin=origin,
            table_id=change["table_id"],
            row_id=change["row_id"],
            field_id=change["field_id"],
            field_name=change["field_name"],
            old_value=change["old"],
            new_value=change["new"],
            change_kind=change["kind"],
        )
    project = conn.execute("SELECT project_id FROM tables WHERE id = ?", (table_id,)).fetchone()
    if project is not None:
        from . import lifecycle_flow

        rolled = lifecycle_flow.rollback_after_split(
            conn, project["project_id"], row_id,
            indep_table_id=table_id,
            version_id=body.get("version_id"),
            actor=actor, origin=origin, key_id=key_id, subject=subject,
            caller_project_id=caller_project_id,
        )
        result["rolled_back_versions"] = rolled.get("rolled_back", [])
        if rolled.get("skipped"):
            result["rollback_skipped"] = rolled["skipped"]
    calculation.recompute_for_write(conn, table_id, actor=actor, origin=origin)
    return {"result": "success", "id": row_id, **result}


def _field_by_name(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    for field in fields.values():
        if field["name"] == name:
            return field
    return None


def _sibling_table(conn: sqlite3.Connection, table_id: str, kind: str) -> sqlite3.Row | None:
    """同一项目里按表 id 后缀找台账，例如缺陷表 <- 用例表。"""
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if row is None:
        return None
    for candidate in conn.execute(
        "SELECT id, name FROM tables WHERE project_id = ?", (row["project_id"],)
    ).fetchall():
        if str(candidate["id"]).rsplit("-", 1)[-1] == kind:
            return candidate
    return None


def _check_case_ownership(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
    link_bug: Any,
) -> str | None:
    """058：用例必须有关联需求或声明所属缺陷，返回声明的缺陷编号。

    填了来源规格又声明了缺陷时，两者都成立：归属取并集，声明照样建立关联。
    """
    if _table_kind(table_id) != "case":
        return None
    declared = link_bug.strip() if isinstance(link_bug, str) else ""
    # 085：用例来源拆为独立需求/依赖需求/bug 三选一；兼容旧项目的来源规格字段读取。
    source_names = ("来源独立需求", "来源依赖需求", "来源bug", "来源规格")
    has_source = any(
        field is not None and bool(values.get(field["id"]))
        for field in (_field_by_name(fields, name) for name in source_names)
    )
    if not declared:
        if has_source:
            return None
        raise WriteError("用例必须关联来源独立需求、来源依赖需求、来源bug之一或声明所属缺陷（link_bug），当前缺少归属")
    bug_table = _sibling_table(conn, table_id, "bug")
    if bug_table is None:
        raise WriteError("声明的所属缺陷无法校验：项目下没有缺陷表")
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
        (bug_table["id"], declared),
    ).fetchone()
    if row is None:
        raise WriteError(f"声明的所属缺陷不存在：{declared}")
    return declared


def _link_case_to_bug(
    conn: sqlite3.Connection,
    table_id: str,
    case_id: str,
    bug_id: str,
    *,
    actor: str,
    origin: str,
) -> None:
    """把新建用例挂到缺陷的「关联用例」上，两侧一次写入完成。"""
    bug_table = _sibling_table(conn, table_id, "bug")
    if bug_table is None:
        return
    fields = _fields_map(conn, bug_table["id"])
    link_field = _field_by_name(fields, "关联用例")
    if link_field is None:
        return
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
        (bug_table["id"], bug_id),
    ).fetchone()
    current = (_loads(row["data"]) or {}).get(link_field["id"]) or [] if row else []
    merged = sorted(set(current) | {case_id})
    if merged != current:
        update_row(
            conn,
            bug_table["id"],
            bug_id,
            {"values": {link_field["id"]: merged}},
            actor=actor,
            origin=origin,
        )


def _detach_bug_from_versions(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    *,
    actor: str,
    origin: str,
) -> None:
    """057：删除缺陷时把它从所有版本行的「本版发现」移出。"""
    ver_table = _sibling_table(conn, table_id, "ver")
    if ver_table is None:
        return
    ver_fields = _fields_map(conn, ver_table["id"])
    found = _field_by_name(ver_fields, "本版发现")
    if found is None or found["type"] != "relation":
        return
    for row in conn.execute(
        "SELECT id, data FROM row_records WHERE table_id = ?", (ver_table["id"],)
    ).fetchall():
        data = _loads(row["data"]) or {}
        current = data.get(found["id"]) or []
        if row_id not in current:
            continue
        update_row(
            conn,
            ver_table["id"],
            row["id"],
            {"values": {found["id"]: [item for item in current if item != row_id]}},
            actor=actor,
            origin=origin,
            internal=True,
        )


def _relation_ids_of(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw if item is not None and str(item).strip()]
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    return []


def _object_kind_for_table(
    conn: sqlite3.Connection, table_id: str
) -> tuple[str | None, str]:
    row = conn.execute(
        "SELECT project_id, name FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if row is None:
        return None, table_id
    kind = _table_kind(table_id)
    if kind not in ("indep", "dep", "bug"):
        kind = {
            "独立规格需求": "indep", "独立需求": "indep",
            "依赖变更需求": "dep", "依赖需求": "dep",
            "缺陷": "bug",
        }.get(str(row["name"]))
    return kind, str(row["project_id"])


def _object_reference_versions(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    old_values: dict[str, Any],
) -> list[str]:
    """153：返回当前或历史版本中引用该对象的版本 id（含变更历史与账本）。"""
    kind, project_id = _object_kind_for_table(conn, table_id)
    if kind not in ("indep", "dep", "bug"):
        return []
    refs: set[str] = set()
    for candidate in conn.execute(
        "SELECT id FROM tables WHERE project_id = ?", (project_id,)
    ).fetchall():
        version_table_id = str(candidate["id"])
        if version_table_id == table_id:
            continue
        vfields = _fields_map(conn, version_table_id)
        if version_stage.stage_nodes(vfields) is None:
            continue
        relation_field_ids = {
            fid for fid, field in vfields.items()
            if field["type"] == "relation"
            and isinstance(_loads(field["options"]), dict)
            and _loads(field["options"]).get("table_id") == table_id
        }
        if not relation_field_ids:
            continue
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?",
            (version_table_id,),
        ).fetchall():
            data = _loads(row["data"]) or {}
            if any(
                row_id in _relation_ids_of(data.get(fid))
                for fid in relation_field_ids
            ):
                refs.add(str(row["id"]))
        try:
            marks = ",".join("?" for _ in relation_field_ids)
            for change in conn.execute(
                f"SELECT row_id, old_value, new_value FROM business_changes"
                f" WHERE table_id = ? AND field_id IN ({marks})",
                (version_table_id, *sorted(relation_field_ids)),
            ).fetchall():
                for raw in (change["old_value"], change["new_value"]):
                    value = _loads(raw)
                    if row_id in _relation_ids_of(value):
                        refs.add(str(change["row_id"]))
        except sqlite3.OperationalError:
            pass
    try:
        for row in conn.execute(
            "SELECT source_version, target_version FROM version_carryovers"
            " WHERE project_id = ? AND object_table = ? AND object_id = ?",
            (project_id, table_id, row_id),
        ).fetchall():
            for version_id in (row["source_version"], row["target_version"]):
                if version_id:
                    refs.add(str(version_id))
    except sqlite3.OperationalError:
        pass
    if kind == "bug":
        for name in ("发现版本号", "解决版本号"):
            field = next(
                (f for f in fields.values() if f["name"] == name), None
            )
            if field is None:
                continue
            refs.update(_relation_ids_of(old_values.get(field["id"])))
    return sorted(refs)


def _reject_object_physical_delete(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    old_values: dict[str, Any],
) -> None:
    kind, _project_id = _object_kind_for_table(conn, table_id)
    if kind not in ("indep", "dep", "bug"):
        return
    refs = _object_reference_versions(
        conn, table_id, row_id, fields, old_values
    )
    if not refs:
        return
    label = {"indep": "独立需求", "dep": "依赖需求", "bug": "已知缺陷"}[kind]
    number = ""
    number_field = next(
        (f for f in fields.values() if f["name"] == "编号"), None
    )
    if number_field is not None:
        display = old_values.get(number_field["id"])
        if display not in (None, "") and str(display) != row_id:
            number = f"（编号 {display}）"
    raise WriteError(
        f"{label} {row_id}{number} 被当前或历史版本 {'、'.join(refs)} 引用，"
        "禁止物理删除；只能走 unlink/drop 等保留历史的生命周期动作",
        status=409,
        code="object_referenced",
    )


def _reject_delete_of_referenced_version(
    conn: sqlite3.Connection, table_id: str, row_id: str
) -> None:
    """057：版本行仍被缺陷的发现版本或解决版本引用时，不允许删除。"""
    bug_table = _sibling_table(conn, table_id, "bug")
    if bug_table is None:
        return
    bug_fields = _fields_map(conn, bug_table["id"])
    for name in ("发现版本号", "解决版本号"):
        field = _field_by_name(bug_fields, name)
        if field is None or field["type"] != "relation":
            continue
        for row in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (bug_table["id"],)
        ).fetchall():
            data = _loads(row["data"]) or {}
            if row_id in (data.get(field["id"]) or []):
                raise WriteError(
                    f"版本 {row_id} 仍被缺陷 {row['id']} 的「{name}」引用，不能删除；"
                    "先把该缺陷的版本关联改到别的版本或清空"
                )


def _sync_found_bugs(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    old_values: dict[str, Any],
    new_values: dict[str, Any],
    *,
    actor: str,
    origin: str,
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
) -> None:
    """057：缺陷的发现版本变化时，把它并入/移出对应版本行的「本版发现」集合。

    版本行的这一列由系统维护，是「本版新增缺陷」的聚合来源；人工只改缺陷的发现版本。
    """
    if _table_kind(table_id) != "bug":
        return
    bug_fields = _fields_map(conn, table_id)
    ref = _field_by_name(bug_fields, "发现版本号")
    if ref is None or ref["type"] != "relation":
        return
    ver_table = _sibling_table(conn, table_id, "ver")
    if ver_table is None:
        return
    ver_fields = _fields_map(conn, ver_table["id"])
    found = _field_by_name(ver_fields, "本版发现")
    if found is None or found["type"] != "relation":
        return

    old_vers = set(old_values.get(ref["id"]) or [])
    new_vers = set(new_values.get(ref["id"]) or [])
    for ver_id in sorted(old_vers | new_vers):
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (ver_table["id"], ver_id),
        ).fetchone()
        if row is None:
            continue
        merged = set((_loads(row["data"]) or {}).get(found["id"]) or [])
        if ver_id in new_vers:
            merged.add(row_id)
        else:
            merged.discard(row_id)
        ordered = sorted(merged)
        if ordered != sorted((_loads(row["data"]) or {}).get(found["id"]) or []):
            update_row(
                conn, ver_table["id"], ver_id,
                {"values": {found["id"]: ordered}}, actor=actor, origin=origin,
                key_id=key_id, subject=subject, caller_project_id=caller_project_id,
                internal=True,
            )


def create_row(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    body: dict[str, Any],
    *,
    actor: str = "-",
    origin: str = "agent",
    autofill_owner_by: str | None = None,
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
    internal: bool = False,
    allow_version_create: bool = False,
) -> str:
    if conn.execute("SELECT 1 FROM tables WHERE id = ?", (table_id,)).fetchone() is None:
        raise WriteError("表格不存在")
    _validate_row_id(row_id)
    _reject_unknown_keys("row.create", body)
    body_id = body.get("id")
    if body_id is not None and body_id != row_id:
        raise WriteError("body.id 与路径 row_id 不一致")
    values = body.get("values") or {}
    if not isinstance(values, dict):
        raise WriteError("values 必须是对象")
    fields = _fields_map(conn, table_id)
    contract_binding.ensure_version_stage_schema(conn, table_id, fields)
    if version_stage.stage_nodes(fields) is not None and not allow_version_create:
        proj = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (table_id,)
        ).fetchone()
        init = (
            conn.execute(
                "SELECT managed_pilot FROM project_inits WHERE project_id = ?",
                (proj["project_id"],),
            ).fetchone()
            if proj is not None
            else None
        )
        # 生产调用均使用 API Key；旧测试夹具的 X-Agent-Id 兼容不在此列。
        if key_id is not None or (init is not None and bool(init["managed_pilot"])):
            raise WriteError("版本只能由 tf-dev-plan 调用受管版本创建命令创建；通用行写不得创建版本")
    if autofill_owner_by:
        # 兼容期只有 key 鉴权的调用者填充负责人；旧 X-Agent-Id 调用保持原样。
        values = _fill_owner(fields, values, autofill_owner_by)
    _validate_values(conn, table_id, fields, values)
    if version_stage.stage_nodes(fields) is not None:
        alive_f = version_alive.alive_field(fields)
        if alive_f is not None and alive_f["id"] in values:
            raise WriteError(
                "字段「alive」由系统维护，不接受直接写入；新版本默认进行中"
            )
    values = {**values, **_missing_defaults(fields, values)}
    if not internal:
        identity.validate_row_write(
            conn, table_id, fields, merged=values, previous={},
            key_id=key_id, subject=subject, creating=True, row_id=row_id,
            submitted=values,
        )
    if not internal:
        contract_binding.reject_generic_release(conn, table_id, fields, values)
        _reject_system_maintained(fields, values)
    declared_bug = _check_case_ownership(
        conn, table_id, fields, values, body.get("link_bug")
    )
    if not internal:
        _reject_found_bug_mounting(conn, fields, values, row_id)
    run_protocol.validate_row_write(
        conn, fields, row_id, merged=values, submitted=values, creating=True
    )
    init_flow.validate_run_write(
        conn, table_id, row_id, fields,
        key_id=key_id, subject=subject, actor=actor,
        caller_project_id=caller_project_id, internal=internal,
    )
    init_flow.validate_version_write(
        conn, table_id, row_id, fields, values, {}, creating=True,
        key_id=key_id, subject=subject, actor=actor,
        caller_project_id=caller_project_id,
    )
    version_stage.validate_row_write(
        conn, fields, row_id, merged=values, previous={},
        strict_range_gates=key_id is not None,
        submitted=values,
    )
    board_rules.validate_row_write(
        conn, table_id, fields, row_id, merged=values, previous={}, submitted=values
    )
    spec_lifecycle.validate_row_write(
        conn, table_id, fields, row_id, merged=values, previous={}, submitted=values
    )
    stage_evidence.validate_row_write(
        conn, table_id, fields, row_id, merged=values, previous={}, submitted=values
    )
    change_flow.validate_row_write(
        conn, table_id, fields, row_id, merged=values, previous={}, submitted=values
    )
    evidence_integrity.validate_row_write(
        conn, table_id, fields, row_id, merged=values, previous={}, submitted=values
    )
    _validate_row_constraints(conn, fields, values)
    if conn.execute(
        "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone():
        if run_protocol.is_run_table(fields):
            # 行 id 已是 <版本号>--<用例号>：同版本同用例重复纳入必然撞到同一行。
            raise WriteError(
                f"该用例已纳入本版本（执行记录已存在）：{row_id}；"
                "请回读该行后继续，不新建第二条记录"
            )
        raise WriteError(f"行 id 已存在：{row_id}")
    conn.execute(
        "INSERT INTO row_records (id, table_id, data) VALUES (?, ?, ?)",
        (row_id, table_id, json.dumps(values, ensure_ascii=False)),
    )
    _changes_for_create(
        conn,
        actor=actor,
        origin=origin,
        table_id=table_id,
        row_id=row_id,
        fields=fields,
        values=values,
    )
    if declared_bug:
        _link_case_to_bug(
            conn, table_id, row_id, declared_bug, actor=actor, origin=origin
        )
    _sync_found_bugs(
        conn, table_id, row_id, {}, values, actor=actor, origin=origin,
        key_id=key_id, subject=subject, caller_project_id=caller_project_id,
    )
    calculation.recompute_for_write(conn, table_id, actor=actor, origin=origin)
    return row_id


def update_row(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    body: dict[str, Any],
    *,
    actor: str = "-",
    origin: str = "agent",
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
    internal: bool = False,
    allow_version_scope_update: bool = False,
    allow_version_manifest_replace: bool = False,
    allow_sealed_test_runs: bool = False,
    recompute: bool = True,
    change_reason: str | None = None,
) -> str:
    if "id" in body:
        raise WriteError("行 id 不可变")
    _reject_unknown_keys("row.update", body)
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        raise WriteError("行不存在")
    values = body.get("values") or {}
    if not isinstance(values, dict):
        raise WriteError("values 必须是对象")
    fields = _fields_map(conn, table_id)
    old_values = _loads(row["data"]) or {}
    if not internal:
        status_field = next(
            (field for field in fields.values() if field["name"] == "发布状态"), None
        )
        old_status = (
            old_values.get(status_field["id"]) if status_field is not None else None
        )
        submits_status = (
            status_field is not None and status_field["id"] in values
        )
        # released 的发布状态变更沿用既有冻结/释放不可变错误（400/403），
        # 其余终态更新统一按历史只读拒绝。
        if not (old_status == "released" and submits_status):
            _reject_terminal_version_write(fields, row_id, old_values, "修改")
    contract_binding.ensure_version_stage_schema(conn, table_id, fields)
    _validate_values(conn, table_id, fields, values)
    manifest_field = next(
        (field for field in fields.values() if field["name"] == "用例清单"), None
    )
    version_nodes = version_stage.stage_nodes(fields)
    if (
        manifest_field is not None
        and version_nodes is not None
        and not internal
        and not allow_version_manifest_replace
    ):
        if manifest_field["id"] not in values and not values:
            raise WriteError(
                "普通清单追加入口缺少「用例清单」字段；必须提供符合语义的清单追加快照",
                status=400,
            )
        if manifest_field["id"] in values:
            submitted_manifest = values.get(manifest_field["id"])
            if not isinstance(submitted_manifest, list) or any(
                not isinstance(item, str) or not item.strip()
                for item in submitted_manifest
            ):
                raise WriteError(
                    "普通清单追加必须提供非空字符串数组；字段值不能为 null/标量/对象，"
                    "成员不能为空白或非法值，也不能借此清空既有清单",
                    status=400,
                )
            if _manifest_closed_historically(
                conn, table_id, row_id, fields, old_values
            ):
                raise WriteError(
                    "开发验收曾通过或版本已封版：用例清单历史冻结，普通追加一律拒绝；"
                    "普通退回④不解除冻结，⑤漏测请改用探索性测试并单独记录、创建新版本，"
                    "或走显式变更流程（独立授权清单调整）；原清单与执行证据保留",
                    status=409,
                    code="manifest_frozen",
                )
    if (
        manifest_field is not None
        and manifest_field["id"] in values
        and not internal
        and not allow_version_manifest_replace
        and version_nodes is not None
    ):
        values = _merge_manifest_append(
            conn, table_id, manifest_field, values, old_values,
            key_id=key_id, subject=subject,
        )
    if version_stage.stage_nodes(fields) is not None and not internal:
        alive_f = version_alive.alive_field(fields)
        if alive_f is not None and alive_f["id"] in values:
            raise WriteError(
                "字段「alive」由系统维护，不接受直接改写；由⑥测试验收终态/版本关闭发布联动维护"
            )
    if not internal:
        _reject_system_maintained(fields, values)
    derived_stage_resets: set[str] = set()
    if version_stage.stage_nodes(fields) is not None and not internal:
        derived_updates, derived_stage_resets = _manifest_rollback_plan(
            conn, table_id, fields, values, old_values,
            key_id=key_id, subject=subject,
            allow_manifest_replace=allow_version_manifest_replace,
        )
        if derived_updates:
            values = {**values, **derived_updates}
    if version_stage.stage_nodes(fields) is not None and not allow_version_scope_update:
        scope_ids = {
            field["id"] for field in fields.values()
            if field["name"] in version_alive.MOUNT_FIELD_NAMES
        }
        # 139-AR：任何非受管领域命令对范围字段的实际变化（新增、删除、清空、替换、重排）
        # 都必须拒绝；不能只检查新增成员而放过删减/变相缩减。
        changed_scope = [
            fid for fid in values
            if fid in scope_ids and values.get(fid) != old_values.get(fid)
        ]
        if changed_scope:
            proj = conn.execute(
                "SELECT project_id FROM tables WHERE id = ?", (table_id,)
            ).fetchone()
            init = (
                conn.execute(
                    "SELECT managed_pilot FROM project_inits WHERE project_id = ?",
                    (proj["project_id"],),
                ).fetchone()
                if proj is not None else None
            )
            if key_id is not None or (init is not None and bool(init["managed_pilot"])):
                raise WriteError(
                    "版本需求/bug范围只能由 tf-dev-plan、顺延、重挂载与生命周期等受管领域命令修改；"
                    "普通行写不得新增、删除、清空、替换或重排版本范围"
                )
    if not internal:
        contract_binding.reject_generic_release(
            conn, table_id, fields, values, old_values, internal=internal
        )
        _reject_immutable_edit(fields, values, old_values)
    # 048：六节点回退联动。注入的字段随本次写入一起落库、记业务变更与审计；
    # 先复制一份，避免改动调用方传进来的请求体。
    values = dict(values)
    stage_nodes = version_stage.stage_nodes(fields)
    if stage_nodes is not None:
        alive_f = version_alive.alive_field(fields)
        if alive_f is not None:
            by_key_now = {key: field for field, key in stage_nodes if key is not None}
            merged_now = {**old_values, **values}
            accept_now = by_key_now.get("test_accept")
            status_now = next(
                (f for f in fields.values() if f["name"] == "发布状态"), None
            )
            terminal_now = (
                accept_now is not None
                and merged_now.get(accept_now["id"]) in ("done", "failed")
            ) or (
                status_now is not None
                and merged_now.get(status_now["id"]) in ("released", "dropped")
            )
            if terminal_now and merged_now.get(alive_f["id"]) is not False:
                values[alive_f["id"]] = False
    version_stage.apply_rollback(fields, values, old_values)
    version_stage.apply_waiver_expiry(fields, values, old_values)
    merged = {**old_values, **values}
    defaults = _missing_defaults(fields, merged)
    if defaults:
        values.update(defaults)
        merged.update(defaults)
    if not internal:
        identity.validate_row_write(
            conn, table_id, fields, merged=merged, previous=old_values,
            key_id=key_id, subject=subject, creating=False, row_id=row_id,
            allow_version_scope_update=allow_version_scope_update,
            derived_stage_resets=frozenset(derived_stage_resets),
            submitted=values,
        )
    declared_bug = (
        _check_case_ownership(conn, table_id, fields, merged, body.get("link_bug"))
        if _table_kind(table_id) == "case"
        else None
    )
    if not internal:
        _reject_found_bug_mounting(conn, fields, values, row_id)
    run_protocol.validate_row_write(
        conn, fields, row_id, merged=merged, submitted=values, creating=False
    )
    init_flow.validate_run_write(
        conn, table_id, row_id, fields,
        key_id=key_id, subject=subject, actor=actor,
        caller_project_id=caller_project_id, internal=internal,
    )
    init_flow.validate_version_write(
        conn, table_id, row_id, fields, merged, old_values, creating=False,
        key_id=key_id, subject=subject, actor=actor,
        caller_project_id=caller_project_id,
    )
    if not internal:
        from . import journey_flow

        journey_flow.validate_version_write(conn, table_id, row_id, fields, merged, old_values)
    version_stage.validate_row_write(
        conn, fields, row_id, merged=merged, previous=old_values,
        strict_range_gates=key_id is not None,
        submitted=values,
    )
    delivery_flow.validate_row_write(
        conn, table_id, row_id, fields, merged, old_values, internal=internal,
        allow_sealed_test_runs=allow_sealed_test_runs,
    )
    board_rules.validate_row_write(
        conn, table_id, fields, row_id,
        merged=merged, previous=old_values, submitted=values,
    )
    spec_lifecycle.validate_row_write(
        conn, table_id, fields, row_id,
        merged=merged, previous=old_values, submitted=values,
    )
    stage_evidence.validate_row_write(
        conn, table_id, fields, row_id,
        merged=merged, previous=old_values, submitted=values,
    )
    change_flow.validate_row_write(
        conn, table_id, fields, row_id,
        merged=merged, previous=old_values, submitted=values,
    )
    evidence_integrity.validate_row_write(
        conn, table_id, fields, row_id,
        merged=merged, previous=old_values, submitted=values,
    )
    # 只对本次提交的关系字段校验“目标行必须存在”；存量悬空引用不阻断无关字段的编辑（V060-04）。
    _validate_row_constraints(conn, fields, merged, relation_field_ids=set(values))

    for field_id, new_value in values.items():
        old_value = old_values.get(field_id)
        if old_value == new_value:
            continue
        _record_change(
            conn,
            actor=actor,
            origin=origin,
            table_id=table_id,
            row_id=row_id,
            field_id=field_id,
            field_name=fields[field_id]["name"],
            old_value=old_value,
            new_value=new_value,
            change_kind="update",
            reason=change_reason,
        )
    conn.execute(
        "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
        (json.dumps(merged, ensure_ascii=False), table_id, row_id),
    )
    _invalidate_target_carryovers_after_scope_removal(
        conn, table_id, row_id, fields, old_values, merged
    )
    if not internal:
        from . import dual_state

        dual_state.update_na_round_after_write(
            conn, table_id, row_id, fields, old_values, merged, submitted=values
        )
    if declared_bug:
        _link_case_to_bug(
            conn, table_id, row_id, declared_bug, actor=actor, origin=origin
        )
    _sync_found_bugs(
        conn, table_id, row_id, old_values, merged, actor=actor, origin=origin,
        key_id=key_id, subject=subject, caller_project_id=caller_project_id,
    )
    if recompute:
        calculation.recompute_for_write(conn, table_id, actor=actor, origin=origin)
    if "overrides" in body:
        calculation.apply_overrides(
            conn,
            table_id,
            row_id,
            body["overrides"],
            fields,
            actor=actor,
            origin=origin,
        )
    return row_id


def _invalidate_target_carryovers_after_scope_removal(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    old_values: dict[str, Any],
    merged: dict[str, Any],
) -> None:
    """141：目标版本解除挂载（unlink/受管范围移除）时永久失效对应旧账本。"""
    if version_stage.stage_nodes(fields) is None:
        return
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='version_carryovers'"
    ).fetchone() is None:
        return
    proj = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if proj is None:
        return
    project_id = proj["project_id"]

    def _ids(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item) for item in value]
        if isinstance(value, str) and value:
            return [value]
        return []

    for field in fields.values():
        if field["name"] not in version_alive.MOUNT_FIELD_NAMES:
            continue
        options = _loads(field["options"]) or {}
        target_table = options.get("table_id") if isinstance(options, dict) else None
        if not target_table:
            continue
        old_ids = _ids(old_values.get(field["id"]))
        new_ids = _ids(merged.get(field["id"]))
        removed = [item for item in old_ids if item not in new_ids]
        for object_id in removed:
            conn.execute(
                "UPDATE version_carryovers SET status = 'stale'"
                " WHERE project_id = ? AND target_version = ? AND object_table = ?"
                " AND object_id = ? AND status = 'active'",
                (project_id, row_id, target_table, object_id),
            )


def apply_row_batch(
    conn: sqlite3.Connection,
    body: dict[str, Any],
    *,
    actor: str = "-",
    origin: str = "agent",
    key_id: str | None = None,
    subject: str | None = None,
    caller_project_id: str | None = None,
    autofill_owner_by: str | None = None,
) -> dict[str, Any]:
    """在一个事务里执行一批行创建/更新；任一项失败整批回滚。

    供登记类技能把“确认后的批提交”一次落库，满足 082 FR-008：有任一项
    不通过不写任何项。原子性由 run_write 的最外层事务保证，各项仍复用
    create_row / update_row 的既有校验、业务变更与计算逻辑。
    """
    if not isinstance(body, dict):
        raise WriteError("批写请求体必须是对象")
    unknown = sorted(set(body) - {"operations", "confirmation"})
    if unknown:
        raise WriteError(f"批写请求体含未知顶层键：{unknown}")
    operations = body.get("operations")
    if not isinstance(operations, list):
        raise WriteError("operations 必须是非空数组")
    has_confirmation = body.get("confirmation") is not None
    if not operations and not has_confirmation:
        raise WriteError("operations 必须是非空数组")
    # FIX-157-001/002：无论是否带确认单，先取得写锁，确保“已成功审计检查 + 基线校验
    # + 写入 + 写代次递增”在同一串行事务内完成；重放/冲突不累计写代次或成功审计。
    if not conn.in_transaction:
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise WriteError(f"批写并发写入繁忙：{exc}", status=409) from exc
    confirmation_state = "none"
    if has_confirmation:
        confirmation_state = confirmation.validate_confirmation(
            conn, body, operations, actor=actor
        )
        if confirmation_state == "replay":
            return {
                "idempotent_replay": True,
                "_skip_success_audit": True,
                "operations": [
                    {
                        "op": op.get("op"),
                        "table_id": op.get("table_id"),
                        "row_id": op.get("row_id"),
                        "state": "success",
                    }
                    for op in operations if isinstance(op, dict)
                ],
            }
        if confirmation_state == "ok" and not operations:
            # 恢复路径无新建/更新时也执行同一事务内的确认/版本基线校验；
            # 校验通过后不写业务行，只保留本次操作审计与一次真实写代次。
            project_id = caller_project_id
            if not project_id:
                binding = ((body.get("confirmation") or {}).get("binding") or {})
                table_ids = [
                    str(item.get("table_id"))
                    for item in (binding.get("targets") or []) + (binding.get("versions") or [])
                    if isinstance(item, dict) and item.get("table_id")
                ]
                found = {
                    str(r["project_id"])
                    for tid in table_ids
                    if (
                        r := conn.execute(
                            "SELECT project_id FROM tables WHERE id = ?", (tid,)
                        ).fetchone()
                    ) is not None
                }
                if len(found) == 1:
                    project_id = next(iter(found))
            if project_id:
                contract_binding.record_write(conn, project_id)
            return {"operations": [], "confirmation_validated": True}
    # R09/P37：批写先统一核对所有目标表项目归属，跨项目/与凭据项目不符整批拒绝零写入。
    target_projects: set[str] = set()
    for position, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            continue
        table_id = operation.get("table_id")
        if not isinstance(table_id, str) or not table_id:
            continue
        row = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (table_id,)
        ).fetchone()
        if row is None:
            raise WriteError(f"第 {position} 个批量操作的目标表不存在：{table_id}")
        target_projects.add(str(row["project_id"]))
    if len(target_projects) > 1:
        raise WriteError(
            "批写操作跨多个项目（" + "、".join(sorted(target_projects)) + "），整批拒绝零写入"
        )
    if target_projects and caller_project_id and caller_project_id not in target_projects:
        raise WriteError(
            f"该凭据属于项目 {caller_project_id}，批写目标项目为 "
            + "、".join(sorted(target_projects)) + "，整批拒绝零写入"
        )
    # 153：批量删除写入前统一校验引用保护，避免正常项先被删除造成半成品。
    for operation in operations:
        if not isinstance(operation, dict) or operation.get("op") != "delete":
            continue
        table_id = operation.get("table_id")
        row_id = operation.get("row_id")
        if not isinstance(table_id, str) or not isinstance(row_id, str):
            continue
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()
        if row is None:
            continue
        fields = _fields_map(conn, table_id)
        _reject_object_physical_delete(
            conn, table_id, row_id, fields, _loads(row["data"]) or {}
        )

    results: list[dict[str, Any]] = []
    for position, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            raise WriteError(f"第 {position} 个批量操作必须是对象")
        unknown = sorted(set(operation) - {"op", "table_id", "row_id", "values"})
        if unknown:
            raise WriteError(f"第 {position} 个批量操作含未知键：{unknown}")
        op = operation.get("op")
        table_id = operation.get("table_id")
        row_id = operation.get("row_id")
        values = operation.get("values")
        if op not in ("create", "update", "delete"):
            raise WriteError(
                f"第 {position} 个批量操作的 op 必须是 create、update 或 delete"
            )
        if not isinstance(table_id, str) or not table_id:
            raise WriteError(f"第 {position} 个批量操作缺少 table_id")
        if not isinstance(row_id, str) or not row_id:
            raise WriteError(f"第 {position} 个批量操作缺少 row_id")
        if op == "delete":
            if values is not None and not isinstance(values, dict):
                raise WriteError(f"第 {position} 个批量删除操作的 values 必须是对象或省略")
            if isinstance(values, dict) and values:
                raise WriteError(f"第 {position} 个批量删除操作不接受非空 values")
        elif not isinstance(values, dict):
            raise WriteError(f"第 {position} 个批量操作的 values 必须是对象")
        if op == "create":
            create_row(
                conn,
                table_id,
                row_id,
                {"values": values},
                actor=actor,
                origin=origin,
                autofill_owner_by=autofill_owner_by,
                key_id=key_id,
                subject=subject,
                caller_project_id=caller_project_id,
            )
        elif op == "update":
            update_row(
                conn,
                table_id,
                row_id,
                {"values": values},
                actor=actor,
                origin=origin,
                key_id=key_id,
                subject=subject,
                caller_project_id=caller_project_id,
            )
        else:
            delete_row(conn, table_id, row_id, actor=actor, origin=origin)
        results.append({
            "op": op,
            "table_id": table_id,
            "row_id": row_id,
            "state": "success",
        })
    if results:
        project_id = next(iter(target_projects)) if len(target_projects) == 1 else caller_project_id
        if project_id:
            contract_binding.record_write(conn, project_id)
    return {"operations": results}


def _version_history_status(
    fields: dict[str, sqlite3.Row], values: dict[str, Any]
) -> tuple[str | None, sqlite3.Row | None]:
    status = next((field for field in fields.values() if field["name"] == "发布状态"), None)
    if status is None:
        return None, None
    value = values.get(status["id"])
    if value not in ("dropped", "released"):
        return None, status
    return value, status


def _version_has_delivery(
    conn: sqlite3.Connection, project_id: str | None, row_id: str
) -> bool:
    if not project_id:
        return False
    try:
        return conn.execute(
            "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
            (project_id, row_id),
        ).fetchone() is not None
    except sqlite3.OperationalError:
        return False


def _manifest_closed_historically(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    data: dict[str, Any],
) -> bool:
    """152：④闭合后永久冻结，普通退回④不解除历史冻结。

    识别依据：当前④=done、版本表测试版本号已记录、已存在交付记录，或历史
    business_changes 中④曾到达 done（含普通路径退回时旧值=done）。
    """
    nodes = version_stage.stage_nodes(fields) or []
    by_key = {key: field for field, key in nodes if key is not None}
    accept = by_key.get("dev_accept")
    if accept is not None and data.get(accept["id"]) == "done":
        return True
    project_row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    project_id = project_row["project_id"] if project_row is not None else None
    if _version_has_delivery(conn, project_id, row_id):
        return True
    if project_id is None or contract_binding.binding(
        conn, project_id
    )["contract"] != contract_binding.IDENTITY_CONTRACT:
        return False
    test_version = next(
        (field for field in fields.values() if field["name"] == "测试版本号"), None
    )
    if test_version is not None and str(data.get(test_version["id"]) or "").strip():
        return True
    if accept is None:
        return False
    try:
        rows = conn.execute(
            "SELECT old_value, new_value FROM business_changes"
            " WHERE table_id = ? AND row_id = ? AND field_id = ?",
            (table_id, row_id, accept["id"]),
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    for change in rows:
        for raw in (change["old_value"], change["new_value"]):
            if _loads(raw) == "done":
                return True
    return False


def _reject_terminal_version_write(
    fields: dict[str, sqlite3.Row],
    row_id: str,
    values: dict[str, Any],
    action: str,
) -> None:
    """126：dropped/released 版本历史只读，更新/删除/批量等入口统一先拒绝。"""
    status, _field = _version_history_status(fields, values)
    if status == "dropped":
        raise WriteError(
            f"版本 {row_id} 已关闭（dropped）：历史只读，不能{action}版本行；"
            "原范围、顺延账本与证据必须保留"
        )
    if status == "released":
        raise WriteError(
            f"版本 {row_id} 已发布（released）：历史只读，发布状态与版本行不能{action}；"
            "发布历史不可回写"
        )


def _manifest_id_set(value: Any) -> set[str]:
    if isinstance(value, str):
        return {value} if value else set()
    if isinstance(value, list):
        return {item for item in value if isinstance(item, str)}
    return set()


def _manifest_rollback_plan(
    conn: sqlite3.Connection,
    table_id: str,
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
    old_values: dict[str, Any],
    *,
    key_id: str | None,
    subject: str | None,
    allow_manifest_replace: bool = False,
) -> tuple[dict[str, Any], set[str]]:
    """130：测试 Agent 在④前实际改变用例清单时，由服务端派生退回开发/开发验收。"""
    project_row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if project_row is None:
        return {}, set()
    project_id = project_row["project_id"]
    if (
        contract_binding.binding(conn, project_id)["contract"]
        != contract_binding.IDENTITY_CONTRACT
    ):
        return {}, set()
    if not key_id:
        return {}, set()
    key_row = conn.execute(
        "SELECT subject_id, project_id FROM api_keys WHERE id = ? AND revoked_at IS NULL",
        (key_id,),
    ).fetchone()
    if key_row is None or key_row["project_id"] != project_id:
        return {}, set()
    agent = identity.get_agent(
        conn, project_id, subject or key_row["subject_id"] or ""
    )
    if agent is None or agent["status"] != "active" or agent["role"] != "test":
        return {}, set()
    nodes = version_stage.stage_nodes(fields)
    if nodes is None:
        return {}, set()
    by_key = {key: field for field, key in nodes if key is not None}
    dev = by_key.get("dev")
    accept = by_key.get("dev_accept")
    test = by_key.get("test")
    test_accept = by_key.get("test_accept")
    manifest_field = next(
        (field for field in fields.values() if field["name"] == "用例清单"), None
    )
    if manifest_field is None or manifest_field["id"] not in values:
        return {}, set()
    if (
        (dev is not None and dev["id"] in values)
        or (accept is not None and accept["id"] in values)
    ):
        raise WriteError(
            "测试 Agent 不能直接提交「开发」「开发验收」灯位；追加用例由服务端自动退灯",
            status=403,
            code="forbidden",
        )
    if _manifest_id_set(values.get(manifest_field["id"])) == _manifest_id_set(
        old_values.get(manifest_field["id"])
    ):
        return {}, set()
    status_field = next(
        (field for field in fields.values() if field["name"] == "发布状态"), None
    )
    if status_field is not None and old_values.get(status_field["id"]) != "planned":
        return {}, set()
    if (
        accept is not None
        and old_values.get(accept["id"]) == "done"
        and not allow_manifest_replace
    ):
        return {}, set()
    updates: dict[str, Any] = {}
    reset_names: set[str] = set()
    reset_fields: list[tuple[str, sqlite3.Row | None]] = [
        ("开发", dev),
        ("开发验收", accept),
    ]
    if allow_manifest_replace:
        # 152：授权清单调整使⑤/⑥及原⑥验收结论失效，必须重新执行并重新验收。
        reset_fields.extend([("测试", test), ("测试验收", test_accept)])
    for name, field in reset_fields:
        if field is None:
            continue
        if old_values.get(field["id"]) != "todo":
            updates[field["id"]] = "todo"
            reset_names.add(name)
    return updates, reset_names


def _merge_manifest_append(
    conn: sqlite3.Connection,
    table_id: str,
    manifest_field: sqlite3.Row,
    values: dict[str, Any],
    old_values: dict[str, Any],
    *,
    key_id: str | None,
    subject: str | None,
) -> dict[str, Any]:
    """146：测试 Agent 普通清单写入只安全追加，旧快照自动合并保留原成员/顺序。"""
    project_row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if project_row is None:
        return values
    project_id = project_row["project_id"]
    if (
        contract_binding.binding(conn, project_id)["contract"]
        != contract_binding.IDENTITY_CONTRACT
    ):
        return values
    if not key_id:
        return values
    key_row = conn.execute(
        "SELECT subject_id, project_id FROM api_keys WHERE id = ? AND revoked_at IS NULL",
        (key_id,),
    ).fetchone()
    if key_row is None or key_row["project_id"] != project_id:
        return values
    agent = identity.get_agent(
        conn, project_id, subject or key_row["subject_id"] or ""
    )
    if agent is None or agent["status"] != "active" or agent["role"] != "test":
        return values
    fid = manifest_field["id"]
    submitted = values.get(fid)
    if not isinstance(submitted, list) or not all(isinstance(x, str) for x in submitted):
        return values
    if any(not item.strip() for item in submitted):
        raise WriteError("用例清单成员必须是非空字符串")
    raw_current = old_values.get(fid)
    if isinstance(raw_current, list):
        current = [str(item) for item in raw_current]
    elif isinstance(raw_current, str) and raw_current:
        current = [raw_current]
    else:
        current = []
    current_set = set(current)
    new_items: list[str] = []
    seen_new: set[str] = set()
    for item in submitted:
        if item in current_set or item in seen_new:
            continue
        seen_new.add(item)
        new_items.append(item)
    if new_items:
        return {**values, fid: [*current, *new_items]}
    submitted_unique: list[str] = []
    seen: set[str] = set()
    for item in submitted:
        if item in seen:
            continue
        seen.add(item)
        submitted_unique.append(item)
    if submitted_unique == current:
        return {**values, fid: list(current)}
    if set(submitted_unique) == current_set:
        raise WriteError(
            "普通追加入口不能重排用例清单；请按现有顺序追加新增用例，授权清单调整请走独立受管命令",
            status=409,
            code="manifest_append_only",
        )
    if set(submitted_unique) < current_set:
        raise WriteError(
            "普通追加入口不能删除/替换现有用例清单成员；授权清单调整请走独立受管命令",
            status=409,
            code="manifest_append_only",
        )
    return {**values, fid: list(current)}


def is_manifest_noop(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    body: dict[str, Any],
    caller,
) -> bool:
    """146：普通追加入口对当前清单无实际新增且顺序一致时按幂等成功处理（不写审计/代次）。"""
    if not isinstance(body, dict) or set(body) - {"values"}:
        return False
    values = body.get("values")
    if not isinstance(values, dict) or len(values) != 1:
        return False
    table_row = conn.execute(
        "SELECT name, project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    if table_row is None or not str(table_row["name"]).endswith("管理"):
        return False
    project_id = table_row["project_id"]
    if (
        contract_binding.binding(conn, project_id)["contract"]
        != contract_binding.IDENTITY_CONTRACT
    ):
        return False
    if getattr(caller, "key_id", None) is None or getattr(caller, "project_id", None) != project_id:
        return False
    key_row = conn.execute(
        "SELECT subject_id, project_id FROM api_keys WHERE id = ? AND revoked_at IS NULL",
        (caller.key_id,),
    ).fetchone()
    if key_row is None or key_row["project_id"] != project_id:
        return False
    agent = identity.get_agent(
        conn, project_id, getattr(caller, "subject_id", None) or key_row["subject_id"] or ""
    )
    if agent is None or agent["status"] != "active" or agent["role"] != "test":
        return False
    fields = _fields_map(conn, table_id)
    if version_stage.stage_nodes(fields) is None:
        return False
    manifest_field = next(
        (field for field in fields.values() if field["name"] == "用例清单"), None
    )
    if manifest_field is None or manifest_field["id"] not in values:
        return False
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        return False
    old_values = _loads(row["data"]) or {}
    if _manifest_closed_historically(conn, table_id, row_id, fields, old_values):
        return False
    status_field = next(
        (field for field in fields.values() if field["name"] == "发布状态"), None
    )
    if status_field is not None and old_values.get(status_field["id"]) != "planned":
        return False
    if conn.execute(
        "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
        (project_id, row_id),
    ).fetchone() is not None:
        return False
    delegation = conn.execute(
        "SELECT test_agent FROM version_delegations WHERE project_id = ? AND version_id = ?"
        " ORDER BY revision DESC LIMIT 1",
        (project_id, row_id),
    ).fetchone()
    if delegation is None or delegation["test_agent"] != agent["id"]:
        return False
    submitted = values.get(manifest_field["id"])
    if not isinstance(submitted, list) or not all(isinstance(x, str) for x in submitted):
        return False
    if any(not item.strip() for item in submitted):
        return False
    raw_current = old_values.get(manifest_field["id"])
    current = (
        [str(item) for item in raw_current] if isinstance(raw_current, list)
        else [raw_current] if isinstance(raw_current, str) and raw_current else []
    )
    submitted_unique: list[str] = []
    seen: set[str] = set()
    for item in submitted:
        if item in seen:
            continue
        seen.add(item)
        submitted_unique.append(item)
    return submitted_unique == current


def _reject_delete_of_released_version(
    fields: dict[str, sqlite3.Row], row_id: str, values: dict[str, Any]
) -> None:
    """删除同样受历史只读约束：已关闭/已发布版本不可物理删除。"""
    _reject_terminal_version_write(fields, row_id, values, "删除")


def delete_row(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    *,
    actor: str = "-",
    origin: str = "agent",
) -> str:
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        raise WriteError("行不存在")
    fields = _fields_map(conn, table_id)
    old_values = _loads(row["data"]) or {}
    _reject_object_physical_delete(conn, table_id, row_id, fields, old_values)
    _reject_delete_of_released_version(fields, row_id, old_values)
    if any(field["name"] == "发布状态" for field in fields.values()):
        proj = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (table_id,)
        ).fetchone()
        if proj is not None and conn.execute(
            "SELECT 1 FROM version_carryovers WHERE project_id = ?"
            " AND (source_version = ? OR target_version = ?) LIMIT 1",
            (proj["project_id"], row_id, row_id),
        ).fetchone() is not None:
            raise WriteError(
                f"版本 {row_id} 仍持有顺延账本记录，历史事实不可删除；"
                "请保留版本行、原范围、顺延记录与证据"
            )
    delivery_flow.validate_delete(conn, table_id, row_id)
    if run_protocol.is_run_table(fields):
        raise WriteError(
            "执行记录是验收证据，不可物理删除；重跑请 PATCH 状态/结果，"
            "移除用例请改版本清单并说明（036：不得通过删除用例绕过失败项）"
        )
    if _table_kind(table_id) == "ver":
        # 057：版本行仍被缺陷的版本关联引用时不允许删除，要求先解绑。
        _reject_delete_of_referenced_version(conn, table_id, row_id)
    for field_id, old_value in old_values.items():
        if _is_empty(old_value) or field_id not in fields:
            continue
        _record_change(
            conn,
            actor=actor,
            origin=origin,
            table_id=table_id,
            row_id=row_id,
            field_id=field_id,
            field_name=fields[field_id]["name"],
            old_value=old_value,
            new_value=None,
            change_kind="delete",
        )
    calculation.delete_values_for_row(conn, table_id, row_id)
    conn.execute("DELETE FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id))
    calculation.recompute_for_write(conn, table_id, actor=actor, origin=origin)
    return row_id
