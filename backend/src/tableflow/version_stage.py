"""版本表六节点（`ver.stage.*`）写侧校验：串行推进与节点闸门一致性（025）。

board@4 把版本进度拆成六个四态 enum 节点（契约 `status_definitions.version_stage`）：

    ver.stage.plan → ver.stage.test_design → ver.stage.dev
        → ver.stage.dev_accept → ver.stage.test → ver.stage.test_accept

人工可以填这六个字段，但"填"必须受两条约束（契约 `rules.version_stage_serial` /
`rules.version_stage_gate_consistency`），否则发布条件能被一路手改成全绿：

1. **串行推进**：节点到达 `done` 时，它左边的节点必须全部 `done`；任一前序节点是
   `failed` 时，该节点不得向前推进（`doing`/`done` 都不行，返工改回 `doing` 才能再走）。
   反向移动（例如把后序节点改回 `todo`）不拦，也**不会自动回退下游节点**。
2. **节点闸门一致性**：三个关键节点到达 `done` 时，还要有数据支撑：
   - `开发`（dev，v1.0.2 起）：本版缺陷（`ver.bugs`）不得停留在 `open`，
     本版变更单（`ver.changes`）不得停留在 `todo` 或 `failed`；
   - `开发验收`（dev_accept，v1.0.1 起收紧）：本版规格（`ver.specs`）全部
     `spec.acceptance == accepted`，且本版缺陷（`ver.bugs`）全部 `bug.status == closed`，
     且本版变更单（`ver.changes`）全部 `change.regress == passed`；
   - `测试`（test）：本版用例（`ver.runs`）全部 `run.state == done`；
   - `测试验收`（test_accept）：本版缺陷（`ver.bugs`）全部 `bug.status == closed`，
     且本版变更单（`ver.changes`）全部 `change.regress == passed`。

**为什么直接读源数据、不读 `case_done`/`bug_clear`/`change_done`/`spec_done` 计算值**：
`update_row` 里的校验发生在重算之前，同一请求既追加 `runs` 又置 `stage.test=done` 时
计算值还是旧的。这里按与 010 相同的空集/悬空口径自行判定（空集为真、目标行缺失按
未就绪），与计算字段等价且不受重算时机影响。

识别方式（不依赖表 id、字段 id 或表级 `kind`，与 020 的 `run_protocol` 同一纪律）：
表内**恰好六个**枚举值域为 `{todo,doing,done,failed}` 的 enum 字段即六节点。
顺序优先按节点语义键（字段 id 里的 `stage-*` 段，退一步按契约名称）解析后取契约顺序；
解析不全时退回字段 `order`（019 门禁保证六节点按契约顺序落库），此时仅跳过无法定位的
闸门项而不是猜。节点闸门依赖的 relation 按**目标表值域**识别（run / bug / dep / indep），
认不出时该项校验不启用（由 019 门禁保证字段存在），不阻断其它校验。

所有校验都在任何落库语句之前完成，失败由 `WriteError` 转 400，整请求零写入
（`write_service.run_write` 回滚并记失败审计）。信封不变（protocol@2）。
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import run_protocol
from .errors import WriteError

STAGE_VALUES = frozenset({"todo", "doing", "done", "failed"})
STAGE_KEYS = ("plan", "test_design", "dev", "dev_accept", "test", "test_accept")
STAGE_LABELS = {
    "plan": "版本需求设计",
    "test_design": "测试设计",
    "dev": "开发",
    "dev_accept": "开发验收",
    "test": "测试",
    "test_accept": "测试验收",
}
NAME_TO_KEY = {label: key for key, label in STAGE_LABELS.items()}

# 目标表（版本表关联进来的"证据来源"）识别：按目标表的判据枚举值域。
BUG_STATUS_VALUES = frozenset({"open", "fixing", "verifying", "closed"})
# 068：版本表的待清缺陷集合。新项目叫「关联的已知bug」，未改名旧项目仍叫
# 「Bug管理」，两代名字都认。系统维护的「本版发现」也指向缺陷表，但不是节点
# 闸门的判据来源，必须排除，否则同表两条 relation 会让 bug 角色多候选而不启用。
CLEARING_BUG_FIELD_NAMES = frozenset({"关联的已知bug", "Bug管理"})
RUN_RESULT_VALUES = frozenset({"pass", "fail", "blocked", "skip"})
WAIVER_VALUES = frozenset({"none", "waived"})
WAIVER_BY_NAME = "放行批准人"
WAIVER_REASON_NAME = "放行理由"
REGRESS_VALUES = frozenset({"todo", "doing", "passed", "failed"})
ACCEPTANCE_VALUES = frozenset({"pending", "accepted", "rejected", "dropped"})
# board@5 前是三元域；迁移未完成的项目仍按三元识别，两种都认
ACCEPTANCE_DOMAINS = frozenset({
    ACCEPTANCE_VALUES,
    frozenset({"pending", "accepted", "rejected"}),
})

# 节点钥匙 → (来源角色, 判据字段取值, 人读说明)。
NODE_REQUIREMENTS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "dev": (
        ("bug", frozenset({"closed"}), "本版缺陷必须全部 closed（③收口写入）"),
        ("dep", frozenset({"passed"}), "本版变更单必须全部 passed（③收口写入）"),
    ),
    "dev_accept": (
        ("indep", "accepted", "本版规格必须全部 accepted"),
        ("bug", "closed", "本版缺陷必须全部 closed"),
        ("dep", "passed", "本版变更单必须全部 passed（回归通过）"),
    ),
    "test": (("run", "done", "本版用例必须全部执行"),),
    # 052：缺陷的验证由用例承载，测试验收回到「用例全部执行」这一条主判据；
    # 缺陷与变更单状态只作旁证展示，不在此处阻断。
    "test_accept": (
        ("run", "done", "本版用例必须全部执行"),
    ),
}

def effective_computed_value(
    conn: sqlite3.Connection, table_id: str, row_id: str, field_id: str
) -> Any:
    """096 A1：读取 calculated 字段的有效值（override 优先，JSON 解码，同读侧口径）。"""
    try:
        row = conn.execute(
            "SELECT value, override_value FROM computed_values"
            " WHERE table_id = ? AND row_id = ? AND field_id = ?",
            (table_id, row_id, field_id),
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    if row is None:
        return None
    raw = row["override_value"] if row["override_value"] is not None else row["value"]
    if raw is None:
        return None
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    return raw


def _found_relation_ids(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw if item is not None and str(item).strip()]
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    return []


def _normalize_found_count(raw: Any) -> tuple[int | None, bool]:
    if raw is None or isinstance(raw, bool):
        return None, False
    if isinstance(raw, int):
        return raw, True
    if isinstance(raw, float):
        if raw == int(raw):
            return int(raw), True
        return None, False
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None, False
        try:
            return int(text), True
        except ValueError:
            return None, False
    return None, False


def _found_bug_count_raw(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    count_field: sqlite3.Row,
    data: dict[str, Any],
    ids: list[str],
) -> tuple[Any, bool]:
    """读取本版发现数原始值；返回 (值, 是否为旧契约合成推导值)。

    优先 computed_values 有效值（override 优先）；测试/旧数据播种未重算时回退
    行数据的同名字段；旧契约仍无值时按关系长度推导（保持旧契约兼容）。
    """
    try:
        row = conn.execute(
            "SELECT value, override_value FROM computed_values"
            " WHERE table_id = ? AND row_id = ? AND field_id = ?",
            (table_id, row_id, count_field["id"]),
        ).fetchone()
    except sqlite3.OperationalError:
        row = None
    if row is not None:
        raw = row["override_value"] if row["override_value"] is not None else row["value"]
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                pass
        return raw, False
    if isinstance(data, dict) and count_field["id"] in data:
        return data.get(count_field["id"]), False
    from . import contract_binding

    try:
        proj = conn.execute(
            "SELECT project_id FROM tables WHERE id = ?", (table_id,)
        ).fetchone()
        new_contract = (
            proj is not None
            and contract_binding.binding(conn, proj["project_id"])["contract"]
            == contract_binding.IDENTITY_CONTRACT
        )
    except Exception:  # noqa: BLE001
        new_contract = False
    if not new_contract:
        return len(ids), True
    return None, False


def _found_anomaly_text(
    version_id: str, ids: list[str], raw_count: Any, detail: str = ""
) -> str:
    ids_text = "[" + "、".join(ids) + "]" if ids else "[]"
    if raw_count is None or (isinstance(raw_count, str) and not raw_count.strip()):
        count_text = "空"
    else:
        count_text = str(raw_count)
    prefix = f"版本 {version_id} 本版发现数据异常"
    if detail:
        prefix += f"（{detail}）"
    return f"{prefix}：本版发现={ids_text}，本版发现数={count_text}"


def classify_found_bugs(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    data: dict[str, Any],
) -> dict[str, Any]:
    """155：按字段契约与关系/计数事实分类本版发现。

    legacy：旧契约缺少「本版发现」字段；none：新契约字段存在但无有效发现；
    findings：关系非空且与计数一致；anomaly：关系/计数不一致或计数不可信。
    """
    by_name = {field["name"]: field for field in fields.values()}
    found_field = by_name.get("本版发现")
    if found_field is None:
        return {"kind": "legacy", "ids": [], "count_raw": None, "problem": None}
    raw_found = data.get(found_field["id"]) if isinstance(data, dict) else None
    if raw_found is not None and not isinstance(raw_found, (list, str)):
        return {
            "kind": "anomaly",
            "ids": [],
            "count_raw": None,
            "problem": _found_anomaly_text(
                row_id, [], raw_found,
                f"本版发现字段值类型异常：{type(raw_found).__name__}",
            ),
        }
    ids = _found_relation_ids(raw_found)
    count_field = by_name.get("本版发现数")
    if count_field is None:
        return {
            "kind": "anomaly",
            "ids": ids,
            "count_raw": None,
            "problem": _found_anomaly_text(
                row_id, ids, None, "版本表缺少「本版发现数」字段"
            ),
        }
    raw_count, synthetic = _found_bug_count_raw(
        conn, table_id, row_id, count_field, data, ids
    )
    if not ids:
        if raw_count is None or (isinstance(raw_count, str) and not raw_count.strip()):
            return {
                "kind": "none", "ids": [], "count_raw": raw_count,
                "problem": None, "synthetic": synthetic,
            }
        count, ok = _normalize_found_count(raw_count)
        if ok and count == 0:
            return {
                "kind": "none", "ids": [], "count_raw": raw_count,
                "problem": None, "synthetic": synthetic,
            }
        return {
            "kind": "anomaly",
            "ids": [],
            "count_raw": raw_count,
            "problem": _found_anomaly_text(
                row_id, [], raw_count, "本版发现关系为空但计数非 0 或不是有效整数"
            ),
            "synthetic": synthetic,
        }
    count, ok = _normalize_found_count(raw_count)
    if not ok or count != len(ids):
        return {
            "kind": "anomaly",
            "ids": ids,
            "count_raw": raw_count,
            "problem": _found_anomaly_text(
                row_id, ids, raw_count, "本版发现关系与计数不一致或计数不是有效整数"
            ),
            "synthetic": synthetic,
        }
    return {
        "kind": "findings",
        "ids": ids,
        "count_raw": raw_count,
        "problem": None,
        "synthetic": synthetic,
    }


def dangling_reference_problems(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    data: dict[str, Any],
) -> list[str]:
    """153：检查版本范围/本版发现指向不存在的对象，返回类型与编号。"""
    by_name = {field["name"]: field for field in fields.values()}
    problems: list[str] = []
    for name in (
        "独立需求管理", "依赖需求管理", "关联的已知bug", "Bug管理", "本版发现",
    ):
        field = by_name.get(name)
        if field is None or field["type"] != "relation" or not isinstance(data, dict):
            continue
        options = _loads(field["options"])
        target = options.get("table_id") if isinstance(options, dict) else None
        if not isinstance(target, str) or not target:
            continue
        raw = data.get(field["id"])
        ids = _found_relation_ids(raw)
        if name == "独立需求管理":
            label = "独立需求"
        elif name == "依赖需求管理":
            label = "依赖需求"
        else:
            label = "已知缺陷"
        for object_id in ids:
            exists = conn.execute(
                "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?",
                (target, object_id),
            ).fetchone()
            if exists is None:
                problems.append(
                    f"{label} {object_id} 不存在（悬空引用字段「{field['name']}」）"
                )
    return problems


def found_bug_problem(  # P31：发布/封版发布按有效计算值+本版发现关系判定
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    data: dict[str, Any],
) -> str | None:
    """096 A1：发布/封版发布前的「本版发现数为 0」阻塞判定。

    同时检查「本版发现」关系与「本版发现数」计算字段有效值（override 优先），
    不依赖 row_records.data（计算字段不落 row_records）。
    """
    state = classify_found_bugs(conn, table_id, row_id, fields, data)
    kind = state["kind"]
    if kind == "findings":
        return "本版存在发现缺陷：" + "、".join(state["ids"])
    if kind == "anomaly":
        return state["problem"]
    if kind == "none":
        return None
    # legacy：旧契约缺少本版发现字段；保留 096 的发现数 fail-closed 口径。
    by_name = {field["name"]: field for field in fields.values()}
    count_field = by_name.get("本版发现数")
    if count_field is None:
        return "版本表缺少「本版发现数」字段，无法确定发布条件；请先迁移补齐并重算"
    value = effective_computed_value(conn, table_id, row_id, count_field["id"])
    if value is None:
        return "「本版发现数」无有效计算结果，无法确定发布条件；请先重算"
    if isinstance(value, bool):
        return f"「本版发现数」不是有效整数：{value!r}"
    try:
        count = int(value)
        if str(value).strip() != str(count) and not isinstance(value, int):
            raise ValueError
    except (TypeError, ValueError):
        return f"「本版发现数」不是有效整数：{value!r}"
    if count < 0:
        return f"「本版发现数」不能为负数：{count}"
    if count != 0:
        return f"本版发现数不为 0（{count}）"
    return None


def _fields_table_project(
    conn: sqlite3.Connection, fields: dict[str, sqlite3.Row]
) -> tuple[str | None, str | None]:
    first = next(iter(fields.values()), None)
    if first is None:
        return None, None
    if "table_id" in first.keys():
        table_id = first["table_id"]
    else:
        row = conn.execute(
            "SELECT table_id FROM fields WHERE id = ?", (first["id"],)
        ).fetchone()
        table_id = row["table_id"] if row is not None else None
    if table_id is None:
        return None, None
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    return table_id, (row["project_id"] if row is not None else None)


def _linked_verifying_bugs(
    conn: sqlite3.Connection, fields: dict[str, sqlite3.Row], version_id: str
) -> set[str]:
    _table_id, project_id = _fields_table_project(conn, fields)
    if project_id is None:
        return set()
    from . import contract_binding

    try:
        if contract_binding.is_new_board(
            contract_binding.binding(conn, project_id)["board"]
        ):
            return set()
    except Exception:  # noqa: BLE001
        pass
    try:
        rows = conn.execute(
            "SELECT defect_id FROM successor_links"
            " WHERE project_id = ? AND successor_version_id = ?"
            " AND defect_id IS NOT NULL",
            (project_id, version_id),
        ).fetchall()
    except sqlite3.OperationalError:
        return set()
    return {row["defect_id"] for row in rows if row["defect_id"]}


_FORWARD_VALUES = frozenset({"doing", "done"})


def _loads(raw: Any) -> Any:
    if raw is None or not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _enum_values(field: sqlite3.Row) -> frozenset[str]:
    options = _loads(field["options"])
    items = options.get("items") if isinstance(options, dict) else options
    if not isinstance(items, list):
        return frozenset()
    return frozenset(
        item.get("value")
        for item in items
        if isinstance(item, dict) and isinstance(item.get("value"), str)
    )


def _table_fields(conn: sqlite3.Connection, table_id: str) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        "SELECT id, name, type, options, \"order\" FROM fields WHERE table_id = ?",
        (table_id,),
    ).fetchall()
    return {row["id"]: row for row in rows}


def _unique(items: list) -> Any | None:
    return items[0] if len(items) == 1 else None


def _node_key(field: sqlite3.Row) -> str | None:
    """节点语义键：先认字段 id 里的 `stage-*` 段（迁移脚本写法），再认契约名称。"""
    match = re.search(r"stage[-_]?(.+)$", str(field["id"]).lower())
    if match:
        tail = match.group(1).strip("-_").replace("-", "_")
        if tail in STAGE_KEYS:
            return tail
    return NAME_TO_KEY.get(field["name"])


def stage_nodes(
    fields: dict[str, sqlite3.Row],
) -> list[tuple[sqlite3.Row, str | None]] | None:
    """识别六节点；不是版本表的六节点结构（不是恰好六个四态 enum）返回 None。

    返回按推进顺序排好的 [(字段, 语义键或 None)]。语义键全部解析成功时按契约顺序排，
    否则退回字段 `order`（不猜节点身份，闸门项按已解析的键启用）。
    """
    nodes = [
        field
        for field in fields.values()
        if field["type"] == "enum" and _enum_values(field) == STAGE_VALUES
    ]
    if len(nodes) != 6:
        return None
    nodes.sort(key=lambda field: (int(field["order"]), str(field["id"])))
    keys = [_node_key(field) for field in nodes]
    if all(key is not None for key in keys) and len(set(keys)) == 6:
        ordered = sorted(zip(keys, nodes), key=lambda pair: STAGE_KEYS.index(pair[0]))  # type: ignore[arg-type]
        return [(field, key) for key, field in ordered]  # type: ignore[misc]
    return [(field, key) for field, key in zip(nodes, keys)]



def stage_schema_problem(
    table_id: str, fields: dict[str, sqlite3.Row]
) -> str | None:
    """board@6 版本表的六节点结构检查；不是版本表返回 None，结构不合法返回原因。

    版本表身份先用表 id 的 -ver 约定、发布状态字段或至少两个节点候选判断，
    避免节点数量变化后把版本身份一起丢掉。节点身份只看契约字段名/字段 id 的
    stage-* 段；extra 同值域枚举、缺失、重名、类型或值域不符一律拒绝。
    """
    candidates: list[tuple[sqlite3.Row, str]] = []
    stage_like: list[sqlite3.Row] = []
    for field in fields.values():
        key = _node_key(field)
        if key is not None:
            candidates.append((field, key))
        if field["type"] == "enum" and _enum_values(field) == STAGE_VALUES:
            stage_like.append(field)
    has_release = any(field["name"] == "发布状态" for field in fields.values())
    suffix = str(table_id).rsplit("-", 1)[-1] == "ver"
    if not (suffix or has_release or len(candidates) >= 2 or len(stage_like) >= 2):
        return None

    problems: list[str] = []
    by_key: dict[str, list[sqlite3.Row]] = {}
    for field, key in candidates:
        by_key.setdefault(key, []).append(field)
    expected_ids: set[str] = set()
    for key in STAGE_KEYS:
        matches = by_key.get(key, [])
        if not matches:
            problems.append(f"缺少节点「{STAGE_LABELS[key]}」")
        elif len(matches) > 1:
            problems.append(f"节点「{STAGE_LABELS[key]}」重复 {len(matches)} 个")
        else:
            field = matches[0]
            expected_ids.add(str(field["id"]))
            if field["type"] != "enum" or _enum_values(field) != STAGE_VALUES:
                problems.append(f"节点「{STAGE_LABELS[key]}」类型或取值域不符")
    extra = [f for f in stage_like if str(f["id"]) not in expected_ids]
    if extra:
        problems.append(
            "存在未归属六节点的同值域枚举字段：" + "、".join(str(f["name"]) for f in extra)
        )
    if problems:
        return "；".join(problems)
    return None


def _completion_field(fields: dict[str, sqlite3.Row], role: str) -> sqlite3.Row | None:
    """目标表的判据字段：run → state，bug → status，dep → regress，indep → acceptance。"""
    if role == "run":
        pair = run_protocol.state_result_fields(fields)
        return pair[0] if pair is not None else None
    domains = {
        "bug": frozenset({BUG_STATUS_VALUES}),
        "dep": frozenset({REGRESS_VALUES}),
        "indep": ACCEPTANCE_DOMAINS,
    }[role]
    return _unique(
        [
            field
            for field in fields.values()
            if field["type"] == "enum" and _enum_values(field) in domains
        ]
    )


def _target_role(fields: dict[str, sqlite3.Row]) -> str | None:
    if run_protocol.is_run_table(fields):
        return "run"
    domains = {
        _enum_values(field)
        for field in fields.values()
        if field["type"] == "enum"
    }
    for role, domain_set in (
        ("bug", frozenset({BUG_STATUS_VALUES})),
        ("dep", frozenset({REGRESS_VALUES})),
        ("indep", ACCEPTANCE_DOMAINS),
    ):
        if domain_set & domains:
            return role
    return None


def _relation_sources(
    conn: sqlite3.Connection, fields: dict[str, sqlite3.Row]
) -> dict[str, tuple[sqlite3.Row, str, sqlite3.Row]]:
    """版本表里指向"证据来源"的 relation：角色 → (relation 字段, 目标表 id, 判据字段)。

    同一角色有多个 relation 时不猜（该角色不启用）。
    """
    candidates: dict[str, list[tuple[sqlite3.Row, str, sqlite3.Row]]] = {}
    for field in fields.values():
        if field["type"] != "relation":
            continue
        options = _loads(field["options"])
        target_id = options.get("table_id") if isinstance(options, dict) else None
        if not isinstance(target_id, str):
            continue
        target_fields = _table_fields(conn, target_id)
        role = _target_role(target_fields)
        if role is None:
            continue
        if role == "bug" and field["name"] not in CLEARING_BUG_FIELD_NAMES:
            continue
        completion = _completion_field(target_fields, role)
        if completion is None:
            continue
        candidates.setdefault(role, []).append((field, target_id, completion))
    return {
        role: entries[0]
        for role, entries in candidates.items()
        if len(entries) == 1
    }


def _fetch_values(
    conn: sqlite3.Connection, table_id: str, ids: list[str]
) -> dict[str, dict[str, Any]]:
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT id, data FROM row_records WHERE table_id = ? AND id IN ({placeholders})",
        (table_id, *ids),
    ).fetchall()
    return {row["id"]: _loads(row["data"]) or {} for row in rows}


def _completion_ids(
    conn: sqlite3.Connection,
    table_id: str,
    relation_field: sqlite3.Row,
    merged: dict[str, Any],
    version_id: str,
) -> list[str]:
    """节点闸门的判定对象：提交的 relation ∪ 本版实际持有的执行行（090-01/02）。

    执行状态与执行结果必须针对同一组记录：只判提交清单时，把一条 todo 记录从
    `ver.runs` 摘掉就能免检。
    """
    values = merged.get(relation_field["id"])
    ids = [str(item) for item in values] if isinstance(values, list) else []
    fields = _table_fields(conn, table_id)
    if fields and run_protocol.is_run_table(fields):
        ids = sorted(set(ids) | set(_owned_run_ids(conn, table_id, version_id)))
    return ids


def _unsatisfied(
    conn: sqlite3.Connection,
    table_id: str,
    ids: list[str],
    completion_field: sqlite3.Row,
    expected: "str | frozenset[str]",
) -> list[str]:
    if not ids:
        return []  # 空集为真（board@4 empty_set）
    rows = _fetch_values(conn, table_id, ids)
    problems: list[str] = []
    for row_id in ids:
        data = rows.get(str(row_id))
        if data is None:
            problems.append(f"{row_id}=<行不存在>")
            continue
        actual = data.get(completion_field["id"])
        # 集合判据（047）：值域之外才算不满足，例如缺陷不得停留在 {open}
        if isinstance(expected, frozenset):
            if actual not in expected:
                problems.append(f"{row_id}={actual}")
        elif actual != expected:
            problems.append(f"{row_id}={actual}")
    return problems


def _run_quality_fields(
    fields: dict[str, sqlite3.Row],
) -> tuple[sqlite3.Row | None, sqlite3.Row | None, sqlite3.Row | None, sqlite3.Row | None]:
    """执行记录的质量判据：执行结果、放行标记、批准人、理由。认不出返回 None（不猜）。"""
    if run_protocol.state_result_fields(fields) is None:
        return None, None, None, None
    result = _unique(
        [
            field
            for field in fields.values()
            if field["type"] == "enum" and _enum_values(field) == RUN_RESULT_VALUES
        ]
    )
    waived = _unique(
        [
            field
            for field in fields.values()
            if field["type"] == "enum" and _enum_values(field) == WAIVER_VALUES
        ]
    )
    by_name = {
        field["name"]: field for field in fields.values() if field["type"] == "text"
    }
    return result, waived, by_name.get(WAIVER_BY_NAME), by_name.get(WAIVER_REASON_NAME)


def _owned_run_ids(
    conn: sqlite3.Connection, run_table_id: str, version_id: str
) -> list[str]:
    """本版本在执行记录表里实际存在的行：id 以 ``<版本号>--`` 开头。

    020 规定执行记录行 id 是 ``<版本号>--<用例号>``，版本号取版本行 id 本身，
    所以前缀就是归属关系，不依赖 ``ver.runs`` 这条可被改写的关联。
    """
    prefix = f"{version_id}--"
    rows = conn.execute(
        "SELECT id FROM row_records WHERE table_id = ?", (run_table_id,)
    ).fetchall()
    return sorted(str(row["id"]) for row in rows if str(row["id"]).startswith(prefix))


def _run_result_problems(
    conn: sqlite3.Connection,
    target_id: str,
    relation_field: sqlite3.Row,
    values: dict[str, Any],
    version_id: str,
    *,
    exempt_runs: set[str] | None = None,
    scope_ids: set[str] | None = None,
) -> list[str]:
    """036：执行结果必须 pass，或带有效放行标记（批准人与理由都不为空）。

    判定对象是「本版本实际持有的执行行」，与本次提交的清单取并集：
    把失败行从 ``ver.runs`` 里摘掉、或把清单清空，都不能减少被判定的行。
    """
    if scope_ids is not None:
        ids = sorted(scope_ids)
    else:
        submitted = values.get(relation_field["id"])
        ids = [str(item) for item in submitted] if isinstance(submitted, list) else []
        ids = sorted(set(ids) | set(_owned_run_ids(conn, target_id, version_id)))
    if exempt_runs:
        ids = [row_id for row_id in ids if row_id not in exempt_runs]
    if not ids:
        return []  # 空集为真：新版本尚无执行记录时不拦（与 computed 的 and 同口径）
    fields = _table_fields(conn, target_id)
    result, waived, by_field, reason_field = _run_quality_fields(fields)
    if result is None:
        return []  # 认不出质量字段：不猜
    rows = _fetch_values(conn, target_id, [str(item) for item in ids])
    problems: list[str] = []
    for row_id in ids:
        data = rows.get(str(row_id))
        if data is None:
            continue  # 行不存在由 _unsatisfied 报
        outcome = data.get(result["id"])
        if outcome == "pass":
            continue
        if (
            waived is not None
            and by_field is not None
            and reason_field is not None
            and data.get(waived["id"]) == "waived"
            and (data.get(by_field["id"]) or "").strip()
            and (data.get(reason_field["id"]) or "").strip()
        ):
            continue
        problems.append(f"{row_id}={outcome if outcome not in (None, '') else '空'}")
    return problems


def _exempt_objects(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    row_id: str,
) -> dict[str, set[str]]:
    _tid, project_id = _fields_table_project(conn, fields)
    result: dict[str, set[str]] = {"indep": set(), "dep": set(), "bug": set()}
    if project_id is None:
        return result
    from . import dual_state

    for item in dual_state.version_objects(conn, fields, merged):
        if dual_state.carry_exempt(conn, project_id, row_id, item):
            result.setdefault(item["kind"], set()).add(item["row_id"])
    return result


def _exempt_run_ids(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    run_table_id: str,
    run_ids: list[str],
    exempt: dict[str, set[str]],
) -> set[str]:
    if not any(exempt.values()) or not run_ids:
        return set()
    case_table = _case_table_id(conn, fields)
    if case_table is None:
        return set()
    run_fields = _table_fields(conn, run_table_id) or {}
    case_fields = _table_fields(conn, case_table) or {}
    run_by_name = {field["name"]: field for field in run_fields.values()}
    case_by_name = {field["name"]: field for field in case_fields.values()}
    case_rel = run_by_name.get("用例")
    case_no = run_by_name.get("用例号")
    source_map = (
        ("indep", case_by_name.get("来源独立需求") or case_by_name.get("来源规格")),
        ("dep", case_by_name.get("来源依赖需求")),
        ("bug", case_by_name.get("来源bug")),
    )
    run_rows = _fetch_values(conn, run_table_id, run_ids)
    exempt_runs: set[str] = set()
    for run_id in run_ids:
        run_data = run_rows.get(run_id) or {}
        case_id = None
        if case_rel is not None:
            refs = _ids_list(run_data.get(case_rel["id"]))
            case_id = refs[0] if refs else None
        if not case_id and case_no is not None:
            raw = run_data.get(case_no["id"])
            case_id = raw if isinstance(raw, str) and raw else None
        if not case_id:
            continue
        case_data = (
            _fetch_values(conn, case_table, [case_id]).get(case_id) or {}
        )
        references: list[tuple[str, str]] = []
        for role, field in source_map:
            if field is None:
                continue
            for ref in _ids_list(case_data.get(field["id"])):
                references.append((role, ref))
        if references and all(ref in exempt.get(role, set()) for role, ref in references):
            exempt_runs.add(run_id)
    return exempt_runs


def apply_rollback(
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    """048 回退状态机：就地改写本次提交值，让「开发验收失败 → 回到开发」成为一次写入。

    两条联动，都只在调用方没有显式提交目标字段时生效，不覆盖人的选择：

    1. 提交「开发验收=failed」，写前「开发」为 done → 注入「开发=doing」，
       版本不会停在「开发 done + 验收 failed」的矛盾态。
    2. 提交「开发=done」，写前「开发验收」为 failed → 注入「开发验收=todo」，
       改完代码再验收时灯位已经是可重新推进的状态。

    改写值随后走正常写入路径：落库、记 `business_changes`、进审计。
    """
    nodes = stage_nodes(fields)
    if nodes is None:
        return
    by_key = {key: field for field, key in nodes if key is not None}
    dev = by_key.get("dev")
    accept = by_key.get("dev_accept")
    if dev is None or accept is None:
        return
    dev_id, accept_id = dev["id"], accept["id"]
    # 已 done 的验收不能被改回 failed（由 _check_accept_frozen 拒绝），这里只管未通过的那次
    if (
        values.get(accept_id) == "failed"
        and dev_id not in values
        and previous.get(dev_id) == "done"
        and previous.get(accept_id) != "done"
    ):
        values[dev_id] = "doing"
    if (
        values.get(dev_id) == "done"
        and accept_id not in values
        and previous.get(accept_id) == "failed"
    ):
        values[accept_id] = "todo"


def apply_waiver_expiry(
    fields: dict[str, sqlite3.Row],
    values: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    """执行结果变化时旧放行失效（036 / board@5 run_waiver）。

    放行是针对当时执行结果的批准；重跑结果一变，旧批准不再适用：
    - 本次未显式提交的放行字段自动清空（放行标记=none、批准人/理由为空）；
    - 本次显式提交的新放行保留，由请求方对结果重新负责；
    - 结果不变（重放同一结果、只改备注/证据）时不动放行。
    只对执行记录表生效；注入值随本次写入落库、记业务变更与审计。
    """
    if not run_protocol.is_run_table(fields):
        return
    result, waived, by_field, reason_field = _run_quality_fields(fields)
    if result is None or result["id"] not in values:
        return
    if values.get(result["id"]) == previous.get(result["id"]):
        return
    for field, cleared in ((waived, "none"), (by_field, ""), (reason_field, "")):
        if field is None or field["id"] in values:
            continue
        if previous.get(field["id"]) in (None, "", cleared):
            continue
        values[field["id"]] = cleared


def _check_accept_frozen(
    nodes: list[tuple[sqlite3.Row, str | None]],
    merged: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    """048：开发验收的结论不可撤销——已是 done 的「开发验收」不得改回 failed。

    回退只发生在验收「尚未通过」的那一次；已通过的版本要返工，应把「开发」置
    failed 或按发布流程处理，而不是把验收结论抹掉。
    """
    by_key = {key: field for field, key in nodes if key is not None}
    accept = by_key.get("dev_accept")
    if accept is None:
        return
    accept_id = accept["id"]
    if previous.get(accept_id) == "done" and merged.get(accept_id) == "failed":
        raise WriteError(
            "「开发验收」已通过，不得改回 failed：验收结论一经记录不可撤销；"
            "需要返工时请把「开发」置 failed 由人判断影响面"
        )


def _check_serial(
    nodes: list[tuple[sqlite3.Row, str | None]],
    merged: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    for index, (field, key) in enumerate(nodes):
        new_value = merged.get(field["id"])
        if new_value == previous.get(field["id"]):
            continue
        if new_value not in _FORWARD_VALUES:
            continue  # 反向移动（含改回 todo）不拦
        failed = [
            previous_field
            for previous_field, _previous_key in nodes[:index]
            if merged.get(previous_field["id"]) == "failed"
        ]
        if failed:
            names = "、".join(f"「{item['name']}」" for item in failed)
            raise WriteError(
                "版本进度必须串行推进：前序节点"
                f"{names}为 failed，「{field['name']}」不得推进；"
                "请先把失败节点返工改回 doing，再逐节点推进"
            )
        if new_value != "done" and key not in ("test", "test_accept"):
            continue
        unfinished = [
            (previous_field, merged.get(previous_field["id"]))
            for previous_field, _previous_key in nodes[:index]
            if merged.get(previous_field["id"]) != "done"
        ]
        if unfinished:
            detail = "、".join(
                f"「{item['name']}」={value if value not in (None, '') else '未填'}"
                for item, value in unfinished
            )
            raise WriteError(
                f"版本进度必须串行推进：「{field['name']}」置 done 前，"
                f"前序节点必须全部 done；未完成：{detail}"
            )


def _ids_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, str)]
    return []


def _case_table_id(conn: sqlite3.Connection, fields: dict[str, sqlite3.Row]) -> str | None:
    _tid, project_id = _fields_table_project(conn, fields)
    if project_id is None:
        return None
    for table in conn.execute(
        "SELECT id FROM tables WHERE project_id = ? ORDER BY \"order\" ASC, id ASC",
        (project_id,),
    ).fetchall():
        tfields = _table_fields(conn, table["id"]) or {}
        names = {field["name"] for field in tfields.values()}
        if {"用例号", "用例名"} <= names:
            return str(table["id"])
    return None


def _manifest_run_mapping(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    row_id: str,
    run_source: tuple[sqlite3.Row, str, sqlite3.Row],
) -> tuple[list[str] | None, dict[str, list[str]], list[str]]:
    """比对当前设计清单与执行记录。

    152：当前清单每个成员必须有唯一匹配的执行记录；历史遗留的多余执行记录
    保留可查但不参与当前清单覆盖，也不得补足缺项。
    """
    by_name = {field["name"]: field for field in fields.values()}
    manifest_field = by_name.get("用例清单")
    if manifest_field is None:
        return None, {}, []
    expected = _ids_list(merged.get(manifest_field["id"]))
    if not expected:
        return expected, {}, []
    problems: list[str] = []
    if len(expected) != len(set(expected)):
        dup = sorted({cid for cid in expected if expected.count(cid) > 1})
        problems.append("用例清单含重复用例：" + "、".join(dup))
    relation_field, run_table_id, _completion = run_source
    prefix = f"{row_id}--"
    submitted = _ids_list(merged.get(relation_field["id"]))
    for rid in submitted:
        if not rid.startswith(prefix):
            problems.append(f"执行记录 {rid} 不属于本版本（版本前缀不符，应为 {prefix}...）")
    owned = _owned_run_ids(conn, run_table_id, row_id)
    all_ids = sorted(set(submitted) | set(owned))
    values = _fetch_values(conn, run_table_id, all_ids)
    run_fields = _table_fields(conn, run_table_id) or {}
    by_run_name = {field["name"]: field for field in run_fields.values()}
    case_no_field = by_run_name.get("用例号")
    case_rel_field = by_run_name.get("用例")
    mapped: dict[str, list[str]] = {}
    for rid in all_ids:
        data = values.get(rid)
        if data is None:
            problems.append(f"执行记录 {rid} 不存在")
            continue
        case_no = ""
        rel_case = ""
        if case_no_field is not None:
            raw = data.get(case_no_field["id"])
            if isinstance(raw, str) and raw.strip():
                case_no = raw.strip()
        if case_rel_field is not None and case_rel_field["type"] == "relation":
            rel_ids = _ids_list(data.get(case_rel_field["id"]))
            if rel_ids:
                rel_case = rel_ids[0]
        suffix = ""
        if rid.startswith(prefix):
            suffix = rid[len(prefix):]
        candidates = [item for item in (rel_case, case_no, suffix) if item]
        if not candidates:
            problems.append(f"执行记录 {rid} 缺少用例号/用例关联")
            continue
        if len(set(candidates)) > 1:
            if any(item in expected for item in candidates):
                problems.append(
                    f"执行记录 {rid} 用例号/用例关联/编号不一致：{'、'.join(candidates)}"
                )
            continue
        case_id = candidates[0]
        if case_id not in expected:
            # 历史清单/调整前遗留的执行记录保留，不得补足当前清单缺项。
            continue
        if (
            case_no_field is not None
            and case_rel_field is not None
            and case_rel_field["type"] == "relation"
            and (not case_no or not rel_case)
        ):
            problems.append(f"执行记录 {rid} 缺少用例号/用例关联")
            continue
        mapped.setdefault(case_id, []).append(rid)
    for case_id, run_ids in mapped.items():
        if len(run_ids) > 1:
            problems.append(f"用例 {case_id} 存在重复执行记录：{'、'.join(run_ids)}")
    missing = [case_id for case_id in expected if case_id not in mapped]
    if missing:
        problems.append(f"用例清单未覆盖（缺执行记录）：{'、'.join(missing)}")
    return expected, mapped, problems


def _design_coverage_problems(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    row_id: str,
    run_source: tuple[sqlite3.Row, str, sqlite3.Row],
) -> list[str]:
    """R03：⑤⑥按闭合设计清单核对本版本执行覆盖（清单非空时）。"""
    expected, mapped, problems = _manifest_run_mapping(
        conn, fields, merged, row_id, run_source
    )
    if expected:
        run_table_id = run_source[1]
        run_fields = _table_fields(conn, run_table_id) or {}
        state_fields = run_protocol.state_result_fields(run_fields)
        if state_fields is not None:
            state_field, _result_field = state_fields
            rows = _fetch_values(
                conn, run_table_id,
                [rid for case_id in expected for rid in mapped.get(case_id, [])],
            )
            for case_id in expected:
                rids = mapped.get(case_id) or []
                if len(rids) != 1:
                    continue
                row = rows.get(rids[0]) or {}
                state = row.get(state_field["id"])
                if state != "done":
                    problems.append(
                        f"用例 {case_id} 未执行完成（执行记录 {rids[0]} 执行状态={state or '空'}）"
                    )
    return problems


def _manifest_scoped_run_ids(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    row_id: str,
    run_source: tuple[sqlite3.Row, str, sqlite3.Row],
) -> list[str] | None:
    expected, mapped, _problems = _manifest_run_mapping(
        conn, fields, merged, row_id, run_source
    )
    if expected is None or not expected:
        return None
    ids: list[str] = []
    for case_id in expected:
        ids.extend(mapped.get(case_id, []))
    return sorted(dict.fromkeys(ids))


def manifest_release_coverage_problems(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    data: dict[str, Any],
    version_id: str,
) -> list[str]:
    """152：发布预检/正式发布按当前设计清单逐成员核对有效执行覆盖。

    只要求当前清单每个成员有对应且一致的 run、执行状态 done、结果 pass 或
    有效放行；历史多余 run 保留但不参与，不因数量相同或历史记录补缺放行。
    """
    sources = _relation_sources(conn, fields)
    run_source = sources.get("run")
    if run_source is None:
        return []
    expected, mapped, problems = _manifest_run_mapping(
        conn, fields, data, version_id, run_source
    )
    if not expected:
        return problems
    run_table_id = run_source[1]
    run_fields = _table_fields(conn, run_table_id) or {}
    state_fields = run_protocol.state_result_fields(run_fields)
    if state_fields is None:
        return problems
    state_field, result_field = state_fields
    _result, waived, by_field, reason_field = _run_quality_fields(run_fields)
    rows = _fetch_values(
        conn, run_table_id,
        [rid for case_id in expected for rid in mapped.get(case_id, [])],
    )
    for case_id in expected:
        rids = mapped.get(case_id) or []
        if len(rids) != 1:
            continue  # 缺记录/重复已由 mapping 报告
        rid = rids[0]
        row = rows.get(rid) or {}
        state = row.get(state_field["id"])
        if state != "done":
            problems.append(
                f"当前清单成员 {case_id} 缺少有效执行覆盖（执行状态={state or '空'}）"
            )
            continue
        outcome = row.get(result_field["id"]) if result_field is not None else None
        if outcome == "pass":
            continue
        waived_ok = (
            waived is not None
            and by_field is not None
            and reason_field is not None
            and row.get(waived["id"]) == "waived"
            and str(row.get(by_field["id"]) or "").strip()
            and str(row.get(reason_field["id"]) or "").strip()
        )
        if not waived_ok:
            problems.append(
                f"当前清单成员 {case_id} 缺少有效执行覆盖"
                f"（执行结果={outcome if outcome not in (None, '') else '空'}且无有效放行）"
            )
    return problems


def _dev_accept_manifest_problems(
    conn: sqlite3.Connection, fields: dict[str, sqlite3.Row], merged: dict[str, Any]
) -> list[str]:
    """R06：④前核对用例清单（有范围非空、无重复、用例存在）。"""
    by_name = {field["name"]: field for field in fields.values()}
    manifest_field = by_name.get("用例清单")
    if manifest_field is None or manifest_field["id"] not in merged:
        return []
    raw_manifest = merged.get(manifest_field["id"])
    if raw_manifest is None:
        return []
    ids = _ids_list(raw_manifest)
    problems: list[str] = []
    if len(ids) != len(set(ids)):
        dup = sorted({cid for cid in ids if ids.count(cid) > 1})
        problems.append("用例清单含重复用例：" + "、".join(dup))
    if not ids and _has_spec_or_known_bug(merged, fields):
        run_field = by_name.get("测试用例")
        run_ids = _ids_list(merged.get(run_field["id"])) if run_field is not None else []
        if not run_ids:
            problems.append("本版有独立需求或已知bug时，用例清单不能为空")
    if ids:
        case_table = _case_table_id(conn, fields)
        if case_table is not None:
            existing = {
                str(row["id"])
                for row in conn.execute(
                    "SELECT id FROM row_records WHERE table_id = ?", (case_table,)
                ).fetchall()
            }
            missing = [cid for cid in ids if cid not in existing]
            if missing:
                problems.append("用例清单引用不存在的用例：" + "、".join(missing))
    return problems


def _has_spec_or_known_bug(merged: dict[str, Any], fields: dict[str, sqlite3.Row]) -> bool:
    """P32：⑤⑥空清单仅允许无独立规格且无已知缺陷的版本（change 回归版例外）。"""
    by_name = {field["name"]: field for field in fields.values()}
    for name in ("独立需求管理", "关联的已知bug", "Bug管理"):
        field = by_name.get(name)
        if field is None:
            continue
        raw = merged.get(field["id"])
        if isinstance(raw, list) and raw:
            return True
        if isinstance(raw, str) and raw:
            return True
    return False


def _range_ids(fields: dict[str, sqlite3.Row], merged: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    by_name = {field["name"]: field for field in fields.values()}

    def pick(*names: str) -> list[str]:
        for name in names:
            field = by_name.get(name)
            if field is not None:
                return _ids_list(merged.get(field["id"]))
        return []

    return (
        pick("独立需求管理"),
        pick("依赖需求管理"),
        pick("关联的已知bug", "Bug管理"),
    )


def _plan_gate_problems(  # P38：①②当前范围/覆盖门禁
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    sources: dict[str, tuple[sqlite3.Row, str, sqlite3.Row]],
) -> list[str]:
    """R14：① done 前校验当前三类范围与缺陷复现证据（旧契约缺证据字段跳过）。"""
    by_name = {field["name"]: field for field in fields.values()}
    if not any(name in by_name for name in ("独立需求管理", "依赖需求管理", "关联的已知bug", "Bug管理")):
        return []
    specs, deps, bugs = _range_ids(fields, merged)
    if not (specs or deps or bugs):
        return ["当前版本未关联任何独立需求、依赖需求或已知缺陷，版本范围未确定"]
    problems: list[str] = []
    for role, ids, label in (("indep", specs, "独立需求"), ("dep", deps, "依赖需求"), ("bug", bugs, "缺陷")):
        if not ids:
            continue
        source = sources.get(role)
        if source is None:
            continue
        target_id = source[1]
        existing = {
            str(row["id"])
            for row in conn.execute("SELECT id FROM row_records WHERE table_id = ?", (target_id,)).fetchall()
        }
        missing = [row_id for row_id in ids if row_id not in existing]
        if missing:
            problems.append(f"{label}不存在：" + "、".join(missing))
        if role == "bug":
            bug_fields = _table_fields(conn, target_id) or {}
            evidence_field = next(
                (field for field in bug_fields.values() if field["name"] == "证据"), None
            )
            if evidence_field is not None:
                values = _fetch_values(conn, target_id, [row_id for row_id in ids if row_id in existing])
                missing_evidence = [
                    row_id for row_id in ids
                    if row_id in existing
                    and not str((values.get(row_id) or {}).get(evidence_field["id"]) or "").strip()
                ]
                if missing_evidence:
                    problems.append("本版缺陷缺少复现证据：" + "、".join(missing_evidence))
    return problems


def _test_design_gate_problems(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    sources: dict[str, tuple[sqlite3.Row, str, sqlite3.Row]],
) -> list[str]:
    """R14：② done 前重查当前范围，并核对独立需求/已知缺陷在用例清单的覆盖。"""
    by_name = {field["name"]: field for field in fields.values()}
    if not any(name in by_name for name in ("独立需求管理", "依赖需求管理", "关联的已知bug", "Bug管理")):
        return []
    specs, deps, bugs = _range_ids(fields, merged)
    if not (specs or deps or bugs):
        return [
            "当前版本已无交付范围（独立需求/依赖需求/已知缺陷为空），测试设计不能置 done；"
            "请补范围或关闭版本"
        ]
    manifest_field = by_name.get("用例清单")
    if manifest_field is None:
        return []  # 旧项目无设计清单字段：按旧约读取
    manifest = _ids_list(merged.get(manifest_field["id"]))
    case_table = _case_table_id(conn, fields)
    if case_table is None:
        return []
    problems: list[str] = []
    case_fields = _table_fields(conn, case_table) or {}
    case_by_name = {field["name"]: field for field in case_fields.values()}
    existing_cases = {
        str(row["id"])
        for row in conn.execute("SELECT id FROM row_records WHERE table_id = ?", (case_table,)).fetchall()
    }
    missing_cases = [case_id for case_id in manifest if case_id not in existing_cases]
    if missing_cases:
        problems.append("用例清单引用不存在的用例：" + "、".join(missing_cases))
    if specs:
        source_fields = [
            case_by_name[name] for name in ("来源独立需求", "来源规格") if name in case_by_name
        ]
        if source_fields:
            case_values = _fetch_values(
                conn, case_table, [case_id for case_id in manifest if case_id in existing_cases]
            )
            for spec_id in specs:
                covered = False
                for case_id in manifest:
                    data = case_values.get(case_id) or {}
                    if any(spec_id in _ids_list(data.get(field["id"])) for field in source_fields):
                        covered = True
                        break
                if not covered:
                    problems.append(f"独立需求 {spec_id} 没有来源用例纳入用例清单")
    if bugs:
        bug_source = sources.get("bug")
        if bug_source is not None:
            bug_table_id = bug_source[1]
            bug_fields = _table_fields(conn, bug_table_id) or {}
            link_field = next(
                (field for field in bug_fields.values() if field["name"] in ("关联用例", "验证用例")),
                None,
            )
            if link_field is not None:
                bug_values = _fetch_values(conn, bug_table_id, bugs)
                for bug_id in bugs:
                    data = bug_values.get(bug_id)
                    if data is None:
                        continue
                    linked = _ids_list(data.get(link_field["id"]))
                    if not linked:
                        problems.append(f"已知缺陷 {bug_id} 未关联验证用例")
                    else:
                        missing_links = [case_id for case_id in linked if case_id not in manifest]
                        if missing_links:
                            problems.append(
                                f"已知缺陷 {bug_id} 的关联用例未纳入用例清单："
                                + "、".join(missing_links)
                            )
    return problems


def _check_gate(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    nodes: list[tuple[sqlite3.Row, str | None]],
    merged: dict[str, Any],
    previous: dict[str, Any],
    sources: dict[str, tuple[sqlite3.Row, str, sqlite3.Row]],
    row_id: str,
    *,
    strict_range_gates: bool = True,
) -> None:
    exempt = _exempt_objects(conn, fields, merged, row_id)
    scoped_run_ids: dict[str, list[str]] = {}
    for field, key in nodes:
        if key is None:
            continue
        if merged.get(field["id"]) != "done" or previous.get(field["id"]) == "done":
            continue  # 只在"到达 done"的那一刻校验；重放 done 不改条件
        if key == "plan" and strict_range_gates:
            plan_problems = _plan_gate_problems(conn, fields, merged, sources)
            if plan_problems:
                raise WriteError(
                    f"「{field['name']}」置 done 前，" + "；".join(plan_problems)
                )
            continue
        if key == "test_design" and strict_range_gates:
            design_problems = _test_design_gate_problems(conn, fields, merged, sources)
            if design_problems:
                raise WriteError(
                    f"「{field['name']}」置 done 前，" + "；".join(design_problems)
                )
            continue
        if key not in NODE_REQUIREMENTS:
            continue
        if key == "dev_accept":
            manifest_problems = _dev_accept_manifest_problems(conn, fields, merged)
            if manifest_problems:
                raise WriteError(
                    f"「{field['name']}」置 done 前，用例清单校验失败：" + "；".join(manifest_problems)
                )
        if key in ("test", "test_accept"):
            run_source = sources.get("run")
            if run_source is not None:
                coverage = _design_coverage_problems(conn, fields, merged, row_id, run_source)
                if coverage:
                    raise WriteError(
                        f"「{field['name']}」置 done 前，用例清单覆盖校验失败：" + "；".join(coverage)
                    )
                scoped = _manifest_scoped_run_ids(
                    conn, fields, merged, row_id, run_source
                )
                if scoped is not None:
                    scoped_run_ids[key] = scoped
                else:
                    run_ids = _completion_ids(
                        conn, run_source[1], run_source[0], merged, row_id
                    )
                    if not run_ids and _has_spec_or_known_bug(merged, fields):
                        raise WriteError(
                            f"「{field['name']}」置 done 前，本版有独立需求或已知bug时必须有用例执行记录；"
                            "空清单仅允许无独立规格且无已知缺陷的版本"
                        )
        for role, expected, description in NODE_REQUIREMENTS[key]:
            source = sources.get(role)
            if source is None:
                continue  # 依赖来源认不出：不猜，由 019 门禁保证字段存在
            relation_field, target_id, completion = source
            if role == "run" and key in scoped_run_ids:
                ids = list(scoped_run_ids[key])
            else:
                ids = _completion_ids(conn, target_id, relation_field, merged, row_id)
            if role in exempt:
                ids = [item for item in ids if item not in exempt[role]]
            if role == "bug" and expected == "closed":
                linked = _linked_verifying_bugs(conn, fields, row_id)
                if linked:
                    values_map = _fetch_values(conn, target_id, ids)
                    ids = [
                        item for item in ids
                        if not (
                            item in linked
                            and str((values_map.get(str(item)) or {}).get(completion["id"])) == "verifying"
                        )
                    ]
            problems = _unsatisfied(conn, target_id, ids, completion, expected)
            if problems:
                detail = "、".join(problems)
                raise WriteError(
                    f"「{field['name']}」置 done 前，{description}：{detail}"
                    f"（字段「{relation_field['name']}」）"
                )
        if key != "test_accept":
            continue
        source = sources.get("run")
        if source is None:
            continue
        if key in scoped_run_ids:
            run_ids = list(scoped_run_ids[key])
        else:
            run_ids = _completion_ids(conn, source[1], source[0], merged, row_id)
        exempt_runs = _exempt_run_ids(
            conn, fields, source[1], run_ids, exempt
        )
        quality = _run_result_problems(
            conn, source[1], source[0], merged, row_id,
            exempt_runs=exempt_runs,
            scope_ids=set(run_ids) if key in scoped_run_ids else None,
        )
        if quality:
            raise WriteError(
                "「测试验收」置 done 前，本版执行结果必须全部 pass，"
                "或带有效放行标记（放行批准人与放行理由都不为空）：" + "、".join(quality)
            )


FROZEN_SCOPE_FIELDS = (
    "独立需求管理",
    "依赖需求管理",
    "测试用例",
    "用例清单",
    "关联的已知bug",
    "Bug管理",
    "测试版本号",
)


def _check_released_frozen(
    fields: dict[str, sqlite3.Row],
    row_id: str,
    merged: dict[str, Any],
    previous: dict[str, Any],
    nodes: list[tuple[sqlite3.Row, str | None]],
) -> None:
    """已发布版本冻结：交付范围与六节点一律不可改（发布历史不可回写）。"""
    by_name = {field["name"]: field for field in fields.values()}
    status_field = by_name.get("发布状态")
    if status_field is None or previous.get(status_field["id"]) != "released":
        return
    changed: list[str] = []
    if status_field is not None and merged.get(status_field["id"]) != previous.get(status_field["id"]):
        # 发布状态本身也在冻结范围内：released→planned 之后再改历史，是绕过冻结的入口。
        changed.append("发布状态")
    for name in FROZEN_SCOPE_FIELDS:
        field = by_name.get(name)
        if field is not None and merged.get(field["id"]) != previous.get(field["id"]):
            changed.append(name)
    for field, _key in nodes:
        if merged.get(field["id"]) != previous.get(field["id"]):
            changed.append(field["name"])
    if changed:
        raise WriteError(
            f"L7：版本 {row_id} 已发布，交付范围与六节点不可修改：{'、'.join(changed)}；"
            "发布历史不可回写，后续变更请开新版本"
        )


def _check_dropped_close(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    merged: dict[str, Any],
    previous: dict[str, Any],
) -> None:
    """092：版本置关闭（发布状态=dropped）必须留关闭理由/关闭时间，已封版不可关闭。"""
    by_name = {field["name"]: field for field in fields.values()}
    status = by_name.get("发布状态")
    if status is None or merged.get(status["id"]) != "dropped":
        return
    if previous.get(status["id"]) == "dropped":
        return
    reason = by_name.get("关闭理由")
    at = by_name.get("关闭时间")
    if reason is not None and not str(merged.get(reason["id"]) or "").strip():
        raise WriteError("版本关闭（发布状态=dropped）必须填写「关闭理由」")
    if at is not None and not str(merged.get(at["id"]) or "").strip():
        raise WriteError("版本关闭（发布状态=dropped）必须填写「关闭时间」")
    _table_id, project_id = _fields_table_project(conn, fields)
    if project_id is not None and conn.execute(
        "SELECT 1 FROM deliveries WHERE project_id = ? AND version_id = ?",
        (project_id, row_id),
    ).fetchone() is not None:
        raise WriteError(f"版本 {row_id} 已封版，不能关闭为 dropped")


def validate_row_write(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    row_id: str,
    *,
    merged: dict[str, Any],
    previous: dict[str, Any],
    strict_range_gates: bool = True,
    submitted: dict[str, Any] | None = None,
) -> None:
    """版本表六节点的写侧校验；违反串行或闸门一致性一律 `WriteError`（400，零写入）。

    `merged` 是合并后的整行（新建时即提交值），`previous` 是写前的整行（新建时为空）。
    只校验"值发生变化"的节点：重放同一个值不改条件，避免修无关字段时被历史数据卡住；
    但同时把节点从 done 改成 done 不会重新验闸门，这是契约允许的（见规格边界）。
    """
    nodes = stage_nodes(fields)
    if nodes is None:
        return
    if submitted:
        stage_ids = {field["id"] for field, _key in nodes}
        touched_stage = any(
            fid in submitted and merged.get(fid) in ("doing", "done", "failed")
            for fid in stage_ids
        )
        if touched_stage:
            table_id, _project_id = _fields_table_project(conn, fields)
            if table_id is not None:
                dangling = dangling_reference_problems(
                    conn, table_id, row_id, fields, merged
                )
                if dangling:
                    raise WriteError(
                        "版本范围/本版发现存在悬空引用，阶段推进被拒绝："
                        + "；".join(dangling),
                        status=409,
                        code="dangling_reference",
                    )
    _check_released_frozen(fields, row_id, merged, previous, nodes)
    _check_dropped_close(conn, fields, row_id, merged, previous)
    _check_accept_frozen(nodes, merged, previous)
    _check_serial(nodes, merged, previous)
    _check_found_bug_disposal(
        conn, fields, nodes, merged, previous, submitted or {}, row_id
    )
    _check_gate(
        conn, fields, nodes, merged, previous, _relation_sources(conn, fields), row_id,
        strict_range_gates=strict_range_gates,
    )


def _check_found_bug_disposal(
    conn: sqlite3.Connection,
    fields: dict[str, sqlite3.Row],
    nodes: list[tuple[sqlite3.Row, str | None]],
    merged: dict[str, Any],
    previous: dict[str, Any],
    submitted: dict[str, Any],
    row_id: str,
) -> None:
    """DEP-25-BR：本版发现非空 ⇒ ⑥不得为 done，普通关闭不得绕过处置。"""
    table_id, _project_id = _fields_table_project(conn, fields)
    if table_id is None:
        return
    state = classify_found_bugs(conn, table_id, row_id, fields, merged)
    kind = state["kind"]
    if kind in ("legacy", "none"):
        return
    by_name = {field["name"]: field for field in fields.values()}
    by_key = {key: field for field, key in nodes if key is not None}
    accept = by_key.get("test_accept")
    status_field = by_name.get("发布状态")
    merged_accept = merged.get(accept["id"]) if accept is not None else None
    prev_accept = previous.get(accept["id"]) if accept is not None else None
    touched_status = (
        status_field is not None and status_field["id"] in submitted
    )
    touched_accept = accept is not None and accept["id"] in submitted
    if kind == "anomaly":
        if touched_status or touched_accept:
            raise WriteError(
                state["problem"],
                status=409,
                code="found_bug_data_anomaly",
            )
        return
    found_ids = state["ids"]
    if (
        accept is not None
        and merged_accept == "done"
        and (
            prev_accept != "done"
            or touched_accept
            or not previous
        )
    ):
        raise WriteError(
            "本版发现非空（" + "、".join(found_ids) + "）：测试验收不得置为 done；版本应转为测试验收 failed、"
            "发布状态 dropped 并写入关闭理由/关闭时间",
            status=409,
            code="found_bug_blocks_test_accept",
        )
    if (
        status_field is not None
        and touched_status
        and merged.get(status_field["id"]) == "dropped"
        and previous.get(status_field["id"]) != "dropped"
    ):
        raise WriteError(
            "本版发现非空（" + "、".join(found_ids) + "）：普通关闭不能绕过专门缺陷处置"
            "（不得因⑥为 failed 放宽）；版本应经 bug-found/drop-for-bug 处置为测试验收 failed、"
            "发布状态 dropped 并写入关闭理由/关闭时间",
            status=409,
            code="found_bug_requires_disposition",
        )
