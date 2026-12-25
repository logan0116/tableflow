"""DEP-26-BR：版本/对象进度口径统一（开发完成率、测试通过率、原计划完成率、有效交付范围完成率）。

所有指标只从既有业务行、字段定义、computed_values 与 version_carryovers 读取并在
后端计算，不在前端另算第二套口径，也不新增业务字段/表/缓存。口径：

- 开发完成率 = 原计划需求成员中开发状态 done 数 / 原计划总数；
- 测试通过率 = 原计划需求成员中测试状态 passed 数 / 原计划总数；
- 原计划完成率 = 原计划完整成员真实测试 passed 数 / 原计划总数（保留完整分母，
  不因顺延/重挂缩减，不使用开发 done 兜底；来源版本使用首次结论快照）；
- 有效交付范围完成率 = 当前有效交付范围（源版本排除有效显式顺延/重挂对象）中的
  真实测试 passed 数 / 当前有效范围成员数，与原计划指标分列；
- 有效 na 单列，不冒充 passed，不计入测试通过/原计划完成；无效/历史映射 na 分别标注；
- 测试未开始时测试通过率/原计划完成率显示“未开始/0”（ratio 仍安全显示 0/N），
  不回看开发状态；开发完成率仍按开发状态单独计算；
- 已知缺陷既有指标继续按测试状态 passed 判定，不被需求口径误套；
- 旧契约 board@5/6/7 保持旧字段/旧语义只读兼容，不误套 board@8 双状态。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import carry_history, dual_state

REQUIREMENT_KINDS = (("indep", "独立需求管理", "独立规格需求"), ("dep", "依赖需求管理", "依赖变更需求"))
LEGACY_DONE_VALUES = {
    "indep": ("accepted",),
    "dep": ("passed",),
    "bug": ("closed",),
}
LEGACY_FIELD_NAMES = {"indep": "验收状态", "dep": "回归状态", "bug": "状态"}


def _loads(raw: Any) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


def _fields_by_name(conn: sqlite3.Connection, table_id: str) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        'SELECT id, table_id, name, type, options, "order", visible FROM fields WHERE table_id = ?',
        (table_id,),
    ).fetchall()
    return {row["name"]: row for row in rows}


def _table_by_name(conn: sqlite3.Connection, project_id: str, name: str) -> sqlite3.Row | None:
    return conn.execute(
        'SELECT id, name FROM tables WHERE project_id = ? AND name = ?', (project_id, name)
    ).fetchone()


def _row_data(conn: sqlite3.Connection, table_id: str, row_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        return None
    data = _loads(row["data"])
    return data if isinstance(data, dict) else {}


def _relation_target(field: sqlite3.Row | None) -> str | None:
    if field is None:
        return None
    options = _loads(field["options"])
    if isinstance(options, dict) and isinstance(options.get("table_id"), str):
        return options["table_id"]
    return None


def _first_carry_snapshot(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    table_id: str,
    row_id: str,
) -> dict[str, Any] | None:
    try:
        row = conn.execute(
            "SELECT id, source_dev_status, source_test_status, status, target_version"
            " FROM version_carryovers WHERE project_id = ? AND source_version = ?"
            " AND object_table = ? AND object_id = ? ORDER BY id ASC LIMIT 1",
            (project_id, version_id, table_id, row_id),
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    if row is None:
        return None
    return {
        "id": row["id"],
        "source_dev_status": row["source_dev_status"],
        "source_test_status": row["source_test_status"],
        "status": row["status"],
        "target_version": row["target_version"],
    }


def _active_carry_ids(
    conn: sqlite3.Connection, project_id: str, version_id: str, table_id: str
) -> set[str]:
    try:
        rows = conn.execute(
            "SELECT object_id FROM version_carryovers WHERE project_id = ?"
            " AND source_version = ? AND object_table = ? AND status = 'active'",
            (project_id, version_id, table_id),
        ).fetchall()
    except sqlite3.OperationalError:
        return set()
    return {str(row["object_id"]) for row in rows}


def _empty_metrics() -> dict[str, Any]:
    return {
        "total": 0,
        "planned_total": 0,
        "dev_done_count": 0,
        "test_passed_count": 0,
        "original_plan_completed_count": 0,
        "failed_count": 0,
        "pending_count": 0,
        "doing_count": 0,
        "na_count": 0,
        "valid_na_count": 0,
        "invalid_na_count": 0,
        "historical_na_count": 0,
        "effective_scope_total": 0,
        "effective_scope_passed_count": 0,
        "test_started": False,
        "test_status": "empty",
        "test_status_label": "0/0",
        "dev_completion_rate": "0/0",
        "test_pass_rate": "0/0",
        "test_pass_ratio": "0/0",
        "original_plan_completion_rate": "0/0",
        "original_plan_completion_ratio": "0/0",
        "effective_scope_completion_rate": "0/0",
        "effective_scope_completion_ratio": "0/0",
    }


def _percent(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator * 100.0 / denominator, 2)


def _build_scope_metrics(objects: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(objects)
    dev_done = sum(1 for item in objects if item["dev_status_original"] == "done")
    dev_based = bool(objects) and all(
        item.get("completion_basis") == "dev" for item in objects
    )
    if dev_based:
        # BUG-v1.23.39-01：需求对象不再有测试状态，完成按其开发状态 done 判定；
        # 测试结论只落在用例/缺陷（缺陷对象仍按测试状态 passed/有效 na 判定）。
        passed = dev_done
        failed = 0
        pending = 0
        doing = 0
        na_items = []
    else:
        passed = sum(1 for item in objects if item["test_status_original"] == "passed")
        failed = sum(1 for item in objects if item["test_status_original"] == "failed")
        pending = sum(1 for item in objects if item["test_status_original"] in (None, "", "pending"))
        doing = sum(1 for item in objects if item["test_status_original"] == "doing")
        na_items = [item for item in objects if item["test_status_original"] == "na"]
    valid_na = [item for item in na_items if item["na_kind"] == "valid"]
    invalid_na = [item for item in na_items if item["na_kind"] == "invalid"]
    historical_na = [item for item in na_items if item["na_kind"] == "historical"]

    # 测试未开始：没有任何测试开始/测试结论、版本测试阶段也未开始。
    test_stage = objects[0].get("_version_test_stage") if objects else None
    test_accept = objects[0].get("_version_test_accept") if objects else None
    runs_started = bool(objects[0].get("_version_runs")) if objects else False
    test_started = bool(
        dev_based and total > 0
    ) or bool(
        not dev_based
        and (
            test_stage not in (None, "", "todo")
            or test_accept not in (None, "", "todo")
            or runs_started
            or any(
                item["test_status_original"] in ("passed", "failed", "na", "doing")
                for item in objects
            )
        )
    )
    if total == 0:
        test_status = "empty"
    elif test_started:
        test_status = "started"
    else:
        test_status = "not_started"

    effective_objects = [item for item in objects if item["effective_scope"]]
    effective_total = len(effective_objects)
    if dev_based:
        effective_passed = sum(
            1 for item in effective_objects if item["dev_status"] == "done"
        )
    else:
        effective_passed = sum(
            1 for item in effective_objects if item["test_status"] == "passed"
        )

    dev_ratio = f"{dev_done}/{total}" if total else "0/0"
    test_ratio = f"{passed}/{total}" if total else "0/0"
    effective_ratio = (
        f"{effective_passed}/{effective_total}" if effective_total else "0/0"
    )
    test_pass_display = (
        "0/0" if total == 0 else (test_ratio if test_started else "未开始/0")
    )
    effective_display = effective_ratio
    return {
        "total": total,
        "planned_total": total,
        "dev_done_count": dev_done,
        "test_passed_count": passed,
        "original_plan_completed_count": passed,
        "failed_count": failed,
        "pending_count": pending,
        "doing_count": doing,
        "na_count": len(na_items),
        "valid_na_count": len(valid_na),
        "invalid_na_count": len(invalid_na),
        "historical_na_count": len(historical_na),
        "effective_scope_total": effective_total,
        "effective_scope_passed_count": effective_passed,
        "test_started": test_started,
        "test_status": test_status,
        "test_status_label": "未开始" if test_status == "not_started" else (
            "未开始" if test_status == "empty" else "已开始"
        ),
        "dev_completion_rate": dev_ratio,
        "test_pass_rate": test_pass_display,
        "test_pass_ratio": test_ratio,
        "original_plan_completion_rate": test_pass_display,
        "original_plan_completion_ratio": test_ratio,
        "effective_scope_completion_rate": effective_display,
        "effective_scope_completion_ratio": effective_ratio,
        "dev_completion": {
            "done": dev_done,
            "total": total,
            "ratio": dev_ratio,
            "percent": _percent(dev_done, total),
        },
        "test_pass": {
            "passed": passed,
            "total": total,
            "ratio": test_ratio,
            "display": test_pass_display,
            "percent": _percent(passed, total),
            "started": test_started,
            "status": test_status,
            "label": "未开始" if test_status == "not_started" else (
                "空计划" if test_status == "empty" else "已开始"
            ),
        },
        "original_plan_completion": {
            "passed": passed,
            "total": total,
            "ratio": test_ratio,
            "display": test_pass_display,
            "percent": _percent(passed, total),
            "started": test_started,
            "status": test_status,
            "label": "未开始" if test_status == "not_started" else (
                "空计划" if test_status == "empty" else "已开始"
            ),
        },
        "effective_scope_completion": {
            "passed": effective_passed,
            "total": effective_total,
            "ratio": effective_ratio,
            "display": effective_display,
            "percent": _percent(effective_passed, effective_total),
        },
        "valid_na": {
            "count": len(valid_na),
            "items": [
                {
                    "row_id": item["row_id"],
                    "table_id": item["table_id"],
                    "kind": item["kind"],
                    "reason": item["na_reason"],
                    "adjudicator": item["na_adjudicator"],
                    "evidence": item["na_evidence"],
                }
                for item in valid_na
            ],
        },
        "invalid_na": {
            "count": len(invalid_na),
            "items": [
                {
                    "row_id": item["row_id"],
                    "table_id": item["table_id"],
                    "kind": item["kind"],
                    "missing": item.get("na_missing") or [],
                    "round_valid": item.get("na_round_valid"),
                }
                for item in invalid_na
            ],
        },
        "historical_na": {
            "count": len(historical_na),
            "items": [
                {
                    "row_id": item["row_id"],
                    "table_id": item["table_id"],
                    "kind": item["kind"],
                    "reason": item["na_reason"],
                    "adjudicator": item["na_adjudicator"],
                    "evidence": item["na_evidence"],
                }
                for item in historical_na
            ],
        },
    }


def _alias_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """补充常见别名键，保持同一事实源。"""
    out = dict(metrics)
    out["rates"] = {
        "dev_completion": metrics["dev_completion_rate"],
        "test_pass": metrics["test_pass_rate"],
        "original_plan_completion": metrics["original_plan_completion_rate"],
        "effective_scope_completion": metrics["effective_scope_completion_rate"],
    }
    out["counts"] = {
        "original_total": metrics["total"],
        "dev_done": metrics["dev_done_count"],
        "test_passed": metrics["test_passed_count"],
        "failed": metrics["failed_count"],
        "pending": metrics["pending_count"],
        "doing": metrics["doing_count"],
        "valid_na": metrics["valid_na_count"],
        "invalid_na": metrics["invalid_na_count"],
        "historical_na": metrics["historical_na_count"],
        "effective_scope_total": metrics["effective_scope_total"],
        "effective_scope_passed": metrics["effective_scope_passed_count"],
    }
    return out


def _objects_for_relation(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    table_id: str | None,
    relation_ids: list[str],
    kind: str,
    *,
    version_test_stage: Any,
    version_test_accept: Any,
    version_runs: Any,
    legacy: bool,
) -> list[dict[str, Any]]:
    if not table_id:
        return []
    fields = _fields_by_name(conn, table_id)
    if not fields:
        return []
    fields_by_id = {field["id"]: field for field in fields.values()}
    dual_pairs = dual_state.dual_field_ids(fields_by_id)
    active_ids = _active_carry_ids(conn, project_id, version_id, table_id)
    all_business = carry_history.business_snapshots_for(
        conn, project_id, version_id, role="source"
    )
    business_by_object: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for snap in all_business:
        business_by_object.setdefault(
            (str(snap.get("object_table") or ""), str(snap.get("object_id") or "")), []
        ).append(snap)
    rows = []
    dev_based_completion = dual_pairs is not None and kind != "bug"
    for row_id in relation_ids:
        data = _row_data(conn, table_id, str(row_id))
        if data is None:
            continue
        if dual_pairs is not None:
            dev_fid, test_fid = dual_pairs
            dev = data.get(dev_fid)
            # BUG-v1.23.39-01：需求对象不再有测试状态语义；历史值保留在行数据/审计中，
            # 进度模型不再读取也不参与任何门禁或完成率计算。
            test = data.get(test_fid) if kind == "bug" else None
            def _val(name: str) -> str:
                field = fields.get(name)
                return str(data.get(field["id"]) or "") if field is not None else ""

            na_reason = _val("测试不适用理由") if kind == "bug" else ""
            na_adjudicator = _val("测试裁决人") if kind == "bug" else ""
            na_evidence = _val("测试证据") if kind == "bug" else ""
            missing = dual_state.na_missing_fields(fields_by_id, data) if test == "na" else []
            round_valid = (
                bool(dual_state.na_round_is_valid(conn, table_id, str(row_id), fields_by_id, data))
                if test == "na"
                else None
            )
            historical = test == "na" and (
                "迁移" in na_adjudicator
                or "迁移说明" in na_reason
                or "旧验收状态=" in na_evidence
                or "旧回归状态=" in na_evidence
                or "历史记录" in na_adjudicator
                or "历史未记录" in na_reason
            )
            if test == "na":
                if missing or not round_valid:
                    na_kind = "invalid"
                elif historical:
                    na_kind = "historical"
                else:
                    na_kind = "valid"
            else:
                na_kind = ""
        else:
            old_field = fields.get(LEGACY_FIELD_NAMES.get(kind, ""))
            old_value = data.get(old_field["id"]) if old_field is not None else None
            # 旧契约保持旧字段语义读取；仅在报告内标注旧完成值，不伪造测试通过。
            dev = "done" if old_value in LEGACY_DONE_VALUES.get(kind, ()) else old_value
            test = None
            na_reason = na_adjudicator = na_evidence = ""
            missing = []
            round_valid = None
            historical = False
            na_kind = ""
        snapshot = carry_history.object_first_snapshot_for(
            conn, project_id, version_id, table_id, str(row_id),
            fallback_dev=dev, fallback_test=test, object_kind=kind,
            dev_based=dev_based_completion,
        )
        carry_rows = carry_history.rows_for_object(
            conn, project_id, version_id, table_id, str(row_id)
        )
        if snapshot is not None:
            dev_orig = snapshot["source_dev_status"]
            test_orig = snapshot["source_test_status"] if not dev_based_completion else None
        else:
            dev_orig = dev
            test_orig = test if not dev_based_completion else None
        business_snaps = business_by_object.get((table_id, str(row_id)), [])
        item = {
            "id": str(row_id),
            "row_id": str(row_id),
            "table_id": table_id,
            "kind": kind,
            "legacy": legacy,
            "dev_status": dev,
            "test_status": test,
            "dev_status_original": dev_orig,
            "test_status_original": test_orig,
            "completion_basis": "dev" if dev_based_completion else "test",
            "original_plan": True,
            "effective_scope": str(row_id) not in active_ids,
            "carry_snapshot": carry_history.legacy_carry_snapshot(snapshot, carry_rows),
            "first_conclusion_snapshot": snapshot,
            "first_conclusion_snapshot_id": (
                snapshot["snapshot_id"] if snapshot is not None else None
            ),
            "business_confirmation_snapshots": business_snaps,
            "na_kind": na_kind,
            "na_valid": na_kind in ("valid", "historical"),
            "na_reason": na_reason,
            "na_adjudicator": na_adjudicator,
            "na_evidence": na_evidence,
            "na_missing": missing,
            "na_round_valid": round_valid,
            "historical_na": historical,
            "_version_test_stage": version_test_stage,
            "_version_test_accept": version_test_accept,
            "_version_runs": version_runs,
        }
        rows.append(item)
    return rows


def _clean_objects(objects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {key: value for key, value in item.items() if not key.startswith("_")}
        for item in objects
    ]


def _version_snapshot_view(
    conn: sqlite3.Connection,
    project_id: str,
    version_id: str,
    requirements: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """160-AR：来源版本首次结论快照（原计划完整成员 + 首次逐项结论 + 历史完成率）。"""
    snapshots = [
        item.get("first_conclusion_snapshot")
        for item in requirements
        if item.get("first_conclusion_snapshot") is not None
    ]
    if not snapshots and not requirements:
        return None
    if not snapshots:
        return None
    members = [
        {
            "id": item["row_id"],
            "row_id": item["row_id"],
            "table_id": item["table_id"],
            "kind": item["kind"],
            "legacy": item.get("legacy", False),
            "dev_status": item["dev_status_original"],
            "test_status": item["test_status_original"],
            "dev_status_original": item["dev_status_original"],
            "test_status_original": item["test_status_original"],
            "first_conclusion_snapshot_id": item.get("first_conclusion_snapshot_id"),
        }
        for item in requirements
    ]
    total = len(members)
    def _snapshot_passed(member: dict[str, Any]) -> bool:
        if member["kind"] != "bug" and not member.get("legacy", False):
            return member["dev_status_original"] == "done"
        return member["test_status_original"] == "passed"

    def _snapshot_failed(member: dict[str, Any]) -> bool:
        if member["kind"] != "bug" and not member.get("legacy", False):
            return False
        return member["test_status_original"] == "failed"

    passed = sum(1 for member in members if _snapshot_passed(member))
    failed = sum(1 for member in members if _snapshot_failed(member))
    first_id = carry_history.version_first_snapshot_id(version_id, members)
    ratio = f"{passed}/{total}" if total else "0/0"
    return {
        "snapshot_id": first_id,
        "snapshot_type": "first_conclusion",
        "immutable": True,
        "version_id": version_id,
        "source_version": version_id,
        "scope": "original_plan",
        "original_plan_total": total,
        "original_plan_passed": passed,
        "original_plan_failed": failed,
        "original_plan_completion_rate": ratio,
        "original_plan_completion_ratio": ratio,
        "ratio": ratio,
        "display": ratio,
        "members": members,
        "member_ids": [member["row_id"] for member in members],
    }


def version_progress(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> dict[str, Any] | None:
    project = conn.execute("SELECT id, name FROM projects WHERE id = ?", (project_id,)).fetchone()
    if project is None:
        return None
    version_table = _table_by_name(conn, project_id, "版本管理")
    if version_table is None:
        return None
    version_data = _row_data(conn, version_table["id"], version_id)
    if version_data is None:
        return None
    vfields = _fields_by_name(conn, version_table["id"])
    from . import contract_binding

    contract = contract_binding.binding(conn, project_id)
    is_board8 = contract["board"] == "board@8" and contract["protocol"] == "protocol@5"
    test_field = vfields.get("测试")
    test_accept_field = vfields.get("测试验收")
    runs_field = vfields.get("测试用例")
    version_test_stage = version_data.get(test_field["id"]) if test_field is not None else None
    version_test_accept = version_data.get(test_accept_field["id"]) if test_accept_field is not None else None
    raw_runs = version_data.get(runs_field["id"]) if runs_field is not None else []
    version_runs: Any = raw_runs
    if isinstance(raw_runs, list) and raw_runs:
        run_table = _table_by_name(conn, project_id, "用例执行情况")
        run_fields = _fields_by_name(conn, run_table["id"]) if run_table is not None else {}
        state_row = run_fields.get("执行状态")
        result_row = run_fields.get("执行结果")
        state_fid = state_row["id"] if state_row is not None else None
        result_fid = result_row["id"] if result_row is not None else None
        runs_started = False
        for run_id in raw_runs:
            data = _row_data(conn, run_table["id"], str(run_id)) if run_table is not None else None
            if not isinstance(data, dict):
                continue
            state = data.get(state_fid) if state_fid else None
            result = data.get(result_fid) if result_fid else None
            if state not in (None, "", "todo") or result not in (None, ""):
                runs_started = True
                break
        version_runs = runs_started

    def field_id(name: str) -> str | None:
        field = vfields.get(name)
        return field["id"] if field is not None else None

    types: dict[str, dict[str, Any]] = {}
    all_requirements: list[dict[str, Any]] = []
    relation_info: dict[str, list[dict[str, Any]]] = {}
    for key, relation_name, table_name in REQUIREMENT_KINDS:
        relation_field = vfields.get(relation_name)
        ids = version_data.get(relation_field["id"]) if relation_field is not None else []
        ids = [str(item) for item in ids] if isinstance(ids, list) else []
        target_table = _relation_target(relation_field)
        objs = _objects_for_relation(
            conn, project_id, version_id, target_table, ids, key,
            version_test_stage=version_test_stage,
            version_test_accept=version_test_accept,
            version_runs=version_runs,
            legacy=not is_board8,
        )
        relation_info[key] = objs
        metrics = _build_scope_metrics(objs)
        types[key] = _alias_metrics(metrics)
        all_requirements.extend(objs)

    bug_field = vfields.get("关联的已知bug")
    bug_ids = version_data.get(bug_field["id"]) if bug_field is not None else []
    bug_ids = [str(item) for item in bug_ids] if isinstance(bug_ids, list) else []
    bug_table = _relation_target(bug_field)
    bug_objs = _objects_for_relation(
        conn, project_id, version_id, bug_table, bug_ids, "bug",
        version_test_stage=version_test_stage,
        version_test_accept=version_test_accept,
        version_runs=version_runs,
        legacy=not is_board8,
    )
    bug_total = len(bug_objs)
    bug_passed = sum(1 for item in bug_objs if item["test_status"] == "passed")
    bug_metrics = _build_scope_metrics(bug_objs)
    bug_fixed = {
        "total": bug_total,
        "passed_count": bug_passed,
        "ratio": f"{bug_passed}/{bug_total}" if bug_total else "0/0",
        "percent": _percent(bug_passed, bug_total),
        "test_passed_count": bug_passed,
        "valid_na_count": bug_metrics["valid_na_count"],
        "invalid_na_count": bug_metrics["invalid_na_count"],
        "historical_na_count": bug_metrics["historical_na_count"],
        "valid_na": bug_metrics["valid_na"],
        "invalid_na": bug_metrics["invalid_na"],
        "historical_na": bug_metrics["historical_na"],
        "note": "已知缺陷既有口径仍按测试状态 passed 判定；有效 na 不冒充 passed",
    }
    combined = _alias_metrics(_build_scope_metrics(all_requirements))
    # 版本行既有计算字段落库值（供核对单一事实源；不参与第二套口径）。
    computed = {}
    for fid, field in vfields.items():
        if field["type"] != "computed" or field["name"] not in (
            "独立需求已完成/总数", "独立需求是否完成",
            "依赖需求已完成/总数", "依赖需求是否完成",
            "Bug已修复/总数", "Bug是否清空",
        ):
            continue
        row = conn.execute(
            "SELECT value, override_value FROM computed_values"
            " WHERE table_id = ? AND row_id = ? AND field_id = ?",
            (version_table["id"], version_id, fid),
        ).fetchone()
        if row is not None:
            raw = row["override_value"] if row["override_value"] is not None else row["value"]
            computed[field["name"]] = _loads(raw)

    data: dict[str, Any] = {
        "project_id": project_id,
        "project_name": project["name"],
        "version_id": version_id,
        "contract": contract["contract"],
        "mode": "board8" if is_board8 else "legacy",
        "legacy_behavior": not is_board8,
        "definitions": {
            "dev_completion_rate": "需求对象开发状态 done 数 / 原计划总数；缺陷开发状态独立展示",
            "test_pass_rate": "需求对象不再设测试状态，需求完成按开发状态 done 判定；测试结论只落在用例/缺陷（缺陷测试状态见 bugs 口径）",
            "original_plan_completion_rate": "原计划完整成员完成数 / 原计划总数（需求按开发 done；缺陷按测试 passed；不缩减分母、来源版本使用首次结论快照）",
            "effective_scope_completion_rate": "当前有效交付范围内完成数 / 当前有效范围成员数（需求按开发 done；缺陷按测试 passed）",
            "valid_na": "有效 na 仅适用于缺陷对象，单列不冒充 passed，不计入测试通过/原计划完成；无效/历史映射 na 单独标注",
            "known_bugs": "已知缺陷既有指标按测试状态 passed 判定，不被需求口径误套",
            "first_conclusion_snapshot": "来源版本首次结论快照记录原计划完整成员、逐项首次结论与历史完成率，不可被目标后续操作/重新确认覆盖",
            "business_confirmation_snapshot": "后续业务确认快照记录重挂/重新确认的目标关系、有效交付范围、确认时间/操作与账本引用，不覆盖首次结论快照",
            "snapshot_separation": "原计划进度只读首次结论快照；当前有效交付范围按有效账本/最新确认单独计算；目标版本进度独立计算",
            "requirement_test_status": "需求对象（独立需求/依赖需求）不再设测试状态；历史值只读保留，不参与⑥门禁/完成率/进度判定",
        },
        "objects": _clean_objects(all_requirements),
        "indep": types["indep"],
        "dep": types["dep"],
        "requirements": combined,
        "bugs": {**bug_fixed, "objects": _clean_objects(bug_objs)},
        "computed_fields": computed,
    }
    for key in (
        "total", "planned_total", "dev_done_count", "test_passed_count",
        "original_plan_completed_count", "failed_count", "pending_count", "doing_count",
        "na_count", "valid_na_count", "invalid_na_count", "historical_na_count",
        "effective_scope_total", "effective_scope_passed_count",
        "test_started", "test_status", "test_status_label",
        "dev_completion_rate", "test_pass_rate", "test_pass_ratio",
        "original_plan_completion_rate", "original_plan_completion_ratio",
        "effective_scope_completion_rate", "effective_scope_completion_ratio",
        "rates", "counts", "dev_completion", "test_pass", "original_plan_completion",
        "effective_scope_completion", "valid_na", "invalid_na", "historical_na",
    ):
        data[key] = combined[key]
    # 160-AR：首次结论快照与后续业务确认快照独立并存；原计划指标只读首次快照，
    # 当前有效交付范围按有效账本/确认单独计算，两者语义互不替代。
    first_snapshot = _version_snapshot_view(conn, project_id, version_id, all_requirements)
    bugs_first_snapshot = _version_snapshot_view(conn, project_id, version_id, bug_objs)
    source_confirmations = carry_history.business_snapshots_for(
        conn, project_id, version_id, role="source"
    )
    target_confirmations = carry_history.business_snapshots_for(
        conn, project_id, version_id, role="target"
    )
    effective_members = [item["row_id"] for item in all_requirements if item.get("effective_scope")]
    excluded_members = [item["row_id"] for item in all_requirements if not item.get("effective_scope")]
    data["snapshots"] = {
        "first_conclusion": first_snapshot,
        "business_confirmations": source_confirmations,
        "incoming_confirmations": target_confirmations,
        "bugs_first_conclusion": bugs_first_snapshot,
        "first_conclusion_by_object": {
            item["row_id"]: item.get("first_conclusion_snapshot")
            for item in all_requirements
            if item.get("first_conclusion_snapshot") is not None
        },
        "business_confirmations_by_object": {
            item["row_id"]: item.get("business_confirmation_snapshots", [])
            for item in all_requirements
        },
    }
    data["first_conclusion_snapshot"] = first_snapshot
    data["bugs_first_conclusion_snapshot"] = bugs_first_snapshot
    data["business_confirmation_snapshots"] = source_confirmations
    data["target_confirmation_snapshots"] = target_confirmations
    data["original_plan_members"] = [item["row_id"] for item in all_requirements]
    data["original_plan_member_details"] = [
        {
            "id": item["row_id"],
            "row_id": item["row_id"],
            "table_id": item["table_id"],
            "kind": item["kind"],
            "dev_status": item["dev_status_original"],
            "test_status": item["test_status_original"],
            "dev_status_original": item["dev_status_original"],
            "test_status_original": item["test_status_original"],
            "effective_scope": item.get("effective_scope", True),
            "first_conclusion_snapshot_id": item.get("first_conclusion_snapshot_id"),
        }
        for item in all_requirements
    ]
    data["effective_scope_members"] = effective_members
    data["effective_scope_excluded_members"] = excluded_members
    data["effective_scope_ledger_ids"] = carry_history.active_ledger_ids(
        conn, project_id, version_id
    )
    if not is_board8:
        data["note"] = (
            "旧契约 board@5/6/7 保持旧字段/旧语义只读兼容；progress 仅展示可核对的旧契约计数，"
            "不误套 board@8 双状态口径或伪造 passed"
        )
    return data


def project_progress(
    conn: sqlite3.Connection, project_id: str, version_id: str | None = None
) -> dict[str, Any] | None:
    project = conn.execute("SELECT id, name FROM projects WHERE id = ?", (project_id,)).fetchone()
    if project is None:
        return None
    if version_id:
        one = version_progress(conn, project_id, version_id)
        if one is None:
            return None
        return one
    version_table = _table_by_name(conn, project_id, "版本管理")
    if version_table is None:
        return {"project_id": project_id, "project_name": project["name"], "versions": {}}
    rows = conn.execute(
        "SELECT id FROM row_records WHERE table_id = ? ORDER BY id", (version_table["id"],)
    ).fetchall()
    versions = {}
    for row in rows:
        item = version_progress(conn, project_id, str(row["id"]))
        if item is not None:
            versions[str(row["id"])] = item
    return {"project_id": project_id, "project_name": project["name"], "versions": versions}
