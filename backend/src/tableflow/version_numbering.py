"""版本号比较与历史缺陷校验的唯一实现（复评 R11）。

版本号允许 `v主.次.修`、四段数字和 `-/+` 后缀；比较按数字段元组进行，
后缀不改变核心数字顺序。创建、追加、默认发现版、关闭和发布共用本模块规则。
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import dual_state
from .errors import WriteError

VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+){2,})(?:[-+][0-9A-Za-z._-]+)?$")


def version_key(value: Any) -> tuple[int, ...] | None:
    """返回版本号的数字段元组；无法按规则解析返回 None。"""
    text = str(value or "").strip()
    match = VERSION_RE.match(text)
    if match is None:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def _ids(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def historical_bug_problems(
    conn: sqlite3.Connection,
    *,
    version_id: str,
    bug_ids: list[str],
    bug_table_id: str,
    version_table_id: str,
    bug_fields: dict[str, sqlite3.Row] | None = None,
) -> list[str]:
    """R11：创建/追加历史缺陷的统一校验，返回问题列表（不写库）。"""
    problems: list[str] = []
    if not bug_ids:
        return problems
    target = version_key(version_id)
    if target is None:
        return [
            f"目标版本号 {version_id} 无法按版本号规则比较（需 v主.次.修，允许四段数字或后缀），不能判定历史缺陷"
        ]
    if bug_fields is None:
        bug_fields_by_name = {
            row["name"]: row
            for row in conn.execute(
                "SELECT id, name, type, options FROM fields WHERE table_id = ?", (bug_table_id,)
            ).fetchall()
        }
    else:
        bug_fields_by_name = {row["name"]: row for row in bug_fields.values()}
    legacy_status_field = bug_fields_by_name.get("状态")
    dev_status_field = bug_fields_by_name.get("开发状态")
    test_status_field = bug_fields_by_name.get("测试状态")
    found_field = bug_fields_by_name.get("发现版本号")
    for bug_id in bug_ids:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (bug_table_id, bug_id),
        ).fetchone()
        if row is None:
            problems.append(f"缺陷不存在：{bug_id}")
            continue
        try:
            data = json.loads(row["data"])
        except (TypeError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        if dev_status_field is not None or test_status_field is not None:
            if dev_status_field is None or test_status_field is None:
                problems.append(
                    f"缺陷 {bug_id} 双状态字段不完整：缺少「开发状态」或「测试状态」"
                )
            else:
                dev_status = data.get(dev_status_field["id"])
                test_status = data.get(test_status_field["id"])
                if dev_status in (None, ""):
                    dev_status = "pending"
                if test_status in (None, ""):
                    test_status = "pending"
                if dev_status not in dual_state.DEV_STATUS_VALUES:
                    problems.append(
                        f"缺陷 {bug_id} 开发状态为 {dev_status or '空'}，无法判定历史缺陷"
                    )
                elif dev_status in ("rejected", "dropped"):
                    problems.append(
                        f"缺陷 {bug_id} 开发状态为 {dev_status}（不修复/放弃），"
                        "不能挂到修复版本"
                    )
                if test_status not in dual_state.TEST_STATUS_VALUES:
                    problems.append(
                        f"缺陷 {bug_id} 测试状态为 {test_status or '空'}，无法判定历史缺陷"
                    )
                elif test_status == "passed":
                    problems.append(
                        f"缺陷 {bug_id} 测试状态为 passed（测试已关闭），"
                        "不能挂到修复版本"
                    )
                elif test_status == "na":
                    missing = dual_state.na_missing_fields(bug_fields, data)
                    if missing:
                        problems.append(
                            f"缺陷 {bug_id} 测试状态为 na 但缺少本次裁决字段："
                            + "、".join(missing)
                        )
                    else:
                        problems.append(
                            f"缺陷 {bug_id} 测试状态为 na（测试已关闭/不适用），"
                            "不能挂到修复版本"
                        )
        else:
            status = data.get(legacy_status_field["id"]) if legacy_status_field is not None else None
            if status not in ("open", "fixing"):
                problems.append(
                    f"缺陷 {bug_id} 状态为 {status or '空'}；只允许挂状态为 open/fixing 的历史缺陷"
                )
        if found_field is None:
            problems.append(f"缺陷表缺少「发现版本号」字段，无法校验缺陷 {bug_id}")
            continue
        found_versions = _ids(data.get(found_field["id"]))
        if not found_versions:
            problems.append(f"缺陷 {bug_id} 缺少发现版本号，不能挂到修复版本")
            continue
        for found_version in found_versions:
            exists = conn.execute(
                "SELECT 1 FROM row_records WHERE table_id = ? AND id = ?",
                (version_table_id, found_version),
            ).fetchone()
            if exists is None:
                problems.append(f"缺陷 {bug_id} 的发现版本不存在：{found_version}")
                continue
            found_key = version_key(found_version)
            if found_key is None:
                problems.append(f"缺陷 {bug_id} 的发现版本 {found_version} 无法比较")
                continue
            if found_key >= target:
                problems.append(
                    f"缺陷 {bug_id} 的发现版本 {found_version} 不早于目标版本 {version_id}，"
                    "只能挂历史版本缺陷"
                )
    return problems


def validate_historical_bugs(
    conn: sqlite3.Connection,
    *,
    version_id: str,
    bug_ids: list[str],
    bug_table_id: str,
    version_table_id: str,
    bug_fields: dict[str, sqlite3.Row] | None = None,
) -> None:
    problems = historical_bug_problems(
        conn,
        version_id=version_id,
        bug_ids=bug_ids,
        bug_table_id=bug_table_id,
        version_table_id=version_table_id,
        bug_fields=bug_fields,
    )
    if problems:
        raise WriteError("历史缺陷校验失败：" + "；".join(problems))
