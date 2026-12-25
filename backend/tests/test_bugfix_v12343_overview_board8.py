"""BUG-v1.23.43-01：项目概览统计适配 board@8 双状态并保留旧契约。

- board@8：独立/依赖需求按「开发状态」统计（done 已处理；pending/doing/rejected 未处理；
  dropped 不计）；缺陷未解决按「测试状态」（passed/na 不计；pending/doing/failed 计入）；
- 同一表同时存在双状态字段与旧字段时只认双状态，旧字段值不参与统计；
- 旧契约 board@5/6/7：仍按「验收状态」/「回归状态」/「状态」及旧枚举；
- 四个需求计数弹窗与计数同源（字段、枚举标签、自然序、条数一致）；缺表/缺字段降级为 0。

对应规则：R-SCHEMA-009（项目概览统计按 board@8 双状态与旧契约判据字段自适应）。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

RELEASE = [
    {"value": "planned", "label": "计划中", "tone": "info"},
    {"value": "released", "label": "已发布", "tone": "success"},
    {"value": "dropped", "label": "已放弃", "tone": "neutral"},
]
DEV = [
    {"value": "pending", "label": "未开始", "tone": "neutral"},
    {"value": "doing", "label": "进行中", "tone": "info"},
    {"value": "done", "label": "已完成", "tone": "success"},
    {"value": "rejected", "label": "已驳回", "tone": "danger"},
    {"value": "dropped", "label": "已放弃", "tone": "neutral"},
]
TEST = [
    {"value": "pending", "label": "待验证", "tone": "neutral"},
    {"value": "doing", "label": "验证中", "tone": "info"},
    {"value": "passed", "label": "通过", "tone": "success"},
    {"value": "failed", "label": "不通过", "tone": "danger"},
    {"value": "na", "label": "不适用", "tone": "neutral"},
]
ACCEPT = [
    {"value": "pending", "label": "未验收", "tone": "neutral"},
    {"value": "accepted", "label": "已验收", "tone": "success"},
    {"value": "rejected", "label": "未通过", "tone": "danger"},
    {"value": "dropped", "label": "已放弃", "tone": "neutral"},
]
REGRESS = [
    {"value": "todo", "label": "未合入", "tone": "neutral"},
    {"value": "doing", "label": "已合入待验", "tone": "info"},
    {"value": "passed", "label": "通过", "tone": "success"},
    {"value": "failed", "label": "不通过", "tone": "danger"},
]
BUG = [
    {"value": "open", "label": "待修", "tone": "danger"},
    {"value": "fixing", "label": "修复中", "tone": "warning"},
    {"value": "verifying", "label": "已修待验", "tone": "info"},
    {"value": "closed", "label": "已关闭", "tone": "success"},
]


def enum_field(fid: str, name: str, items: list[dict], order: int) -> dict:
    return {"id": fid, "name": name, "type": "enum", "options": items,
            "order": order, "visible": 1}


def text_field(fid: str, name: str, order: int) -> dict:
    return {"id": fid, "name": name, "type": "text", "options": None,
            "order": order, "visible": 1}


def _rows(prefix: str, pairs: list[tuple[str, str, str]]) -> list[dict]:
    """pairs: (row_id, field_id, status)。"""
    return [{"id": rid, "values": {f"{prefix}-id": rid, fid: status}} for rid, fid, status in pairs]


def _board8_tables(prefix: str) -> list[dict]:
    return [
        {
            "id": f"{prefix}-ver",
            "name": "版本管理",
            "order": 1,
            "fields": [
                text_field(f"{prefix}w-version", "版本号", 1),
                enum_field(f"{prefix}w-status", "发布状态", RELEASE, 2),
            ],
            "rows": [
                {"id": "v1.0.0", "values": {f"{prefix}w-version": "v1.0.0", f"{prefix}w-status": "released"}},
                {"id": "v1.2.0", "values": {f"{prefix}w-version": "v1.2.0", f"{prefix}w-status": "released"}},
                {"id": "v1.1.0", "values": {f"{prefix}w-version": "v1.1.0", f"{prefix}w-status": "planned"}},
                {"id": "v1.3.0", "values": {f"{prefix}w-version": "v1.3.0", f"{prefix}w-status": "planned"}},
                {"id": "v1.9.0", "values": {f"{prefix}w-version": "v1.9.0", f"{prefix}w-status": "dropped"}},
            ],
        },
        {
            "id": f"{prefix}-indep",
            "name": "独立规格需求",
            "order": 2,
            "fields": [
                text_field(f"{prefix}i-id", "编号", 1),
                enum_field(f"{prefix}i-dev", "开发状态", DEV, 2),
            ],
            "rows": _rows(prefix + "i", [
                ("001-AR", f"{prefix}i-dev", "done"),
                ("002-AR", f"{prefix}i-dev", "done"),
                ("003-AR", f"{prefix}i-dev", "pending"),
                ("004-AR", f"{prefix}i-dev", "doing"),
                ("005-AR", f"{prefix}i-dev", "rejected"),
                ("006-AR", f"{prefix}i-dev", "dropped"),
            ]),
        },
        {
            "id": f"{prefix}-dep",
            "name": "依赖变更需求",
            "order": 3,
            "fields": [
                text_field(f"{prefix}d-id", "编号", 1),
                enum_field(f"{prefix}d-dev", "开发状态", DEV, 2),
            ],
            "rows": _rows(prefix + "d", [
                ("DEP-1", f"{prefix}d-dev", "done"),
                ("DEP-2", f"{prefix}d-dev", "done"),
                ("DEP-3", f"{prefix}d-dev", "pending"),
                ("DEP-4", f"{prefix}d-dev", "doing"),
                ("DEP-5", f"{prefix}d-dev", "rejected"),
                ("DEP-6", f"{prefix}d-dev", "dropped"),
            ]),
        },
        {
            "id": f"{prefix}-case",
            "name": "测试用例",
            "order": 4,
            "fields": [text_field(f"{prefix}c-id", "用例号", 1)],
            "rows": [{"id": f"CASE-{n}", "values": {f"{prefix}c-id": f"CASE-{n}"}} for n in range(1, 6)],
        },
        {
            "id": f"{prefix}-bug",
            "name": "缺陷",
            "order": 5,
            "fields": [
                text_field(f"{prefix}b-id", "编号", 1),
                enum_field(f"{prefix}b-dev", "开发状态", DEV, 3),
                enum_field(f"{prefix}b-test", "测试状态", TEST, 2),
            ],
            "rows": _rows(prefix + "b", [
                ("BUG-1", f"{prefix}b-test", "pending"),
                ("BUG-2", f"{prefix}b-test", "doing"),
                ("BUG-3", f"{prefix}b-test", "failed"),
                ("BUG-4", f"{prefix}b-test", "passed"),
                ("BUG-5", f"{prefix}b-test", "passed"),
                ("BUG-6", f"{prefix}b-test", "na"),
            ]),
        },
    ]


def _old_tables(prefix: str) -> list[dict]:
    return [
        {
            "id": f"{prefix}-ver",
            "name": "版本管理",
            "order": 1,
            "fields": [
                text_field(f"{prefix}v-version", "版本号", 1),
                enum_field(f"{prefix}v-status", "发布状态", RELEASE, 2),
            ],
            "rows": [
                {"id": "v0.9.0", "values": {f"{prefix}v-version": "v0.9.0", f"{prefix}v-status": "released"}},
                {"id": "v1.0.0", "values": {f"{prefix}v-version": "v1.0.0", f"{prefix}v-status": "planned"}},
            ],
        },
        {
            "id": f"{prefix}-indep",
            "name": "独立规格需求",
            "order": 2,
            "fields": [
                text_field(f"{prefix}i-id", "编号", 1),
                enum_field(f"{prefix}i-accept", "验收状态", ACCEPT, 2),
            ],
            "rows": _rows(prefix + "i", [
                ("001-AR", f"{prefix}i-accept", "accepted"),
                ("002-AR", f"{prefix}i-accept", "accepted"),
                ("003-AR", f"{prefix}i-accept", "pending"),
                ("004-AR", f"{prefix}i-accept", "rejected"),
                ("005-AR", f"{prefix}i-accept", "dropped"),
            ]),
        },
        {
            "id": f"{prefix}-dep",
            "name": "依赖变更需求",
            "order": 3,
            "fields": [
                text_field(f"{prefix}d-id", "编号", 1),
                enum_field(f"{prefix}d-regress", "回归状态", REGRESS, 2),
            ],
            "rows": _rows(prefix + "d", [
                ("DEP-1", f"{prefix}d-regress", "passed"),
                ("DEP-2", f"{prefix}d-regress", "passed"),
                ("DEP-3", f"{prefix}d-regress", "todo"),
                ("DEP-4", f"{prefix}d-regress", "doing"),
                ("DEP-5", f"{prefix}d-regress", "failed"),
            ]),
        },
        {
            "id": f"{prefix}-case",
            "name": "测试用例",
            "order": 4,
            "fields": [text_field(f"{prefix}c-id", "用例号", 1)],
            "rows": [{"id": f"OLD-CASE-{n}", "values": {f"{prefix}c-id": f"OLD-CASE-{n}"}} for n in range(1, 5)],
        },
        {
            "id": f"{prefix}-bug",
            "name": "缺陷",
            "order": 5,
            "fields": [
                text_field(f"{prefix}b-id", "编号", 1),
                enum_field(f"{prefix}b-status", "状态", BUG, 2),
            ],
            "rows": _rows(prefix + "b", [
                ("BUG-1", f"{prefix}b-status", "open"),
                ("BUG-2", f"{prefix}b-status", "fixing"),
                ("BUG-3", f"{prefix}b-status", "verifying"),
                ("BUG-4", f"{prefix}b-status", "closed"),
                ("BUG-5", f"{prefix}b-status", "closed"),
            ]),
        },
    ]


def _conflict_tables(prefix: str) -> list[dict]:
    tables = _board8_tables(prefix)
    for table in tables:
        if table["name"] == "独立规格需求":
            table["fields"].insert(
                2, enum_field(f"{prefix}i-old", "验收状态", ACCEPT, 3)
            )
            for index, row in enumerate(table["rows"]):
                # 旧字段值刻意与双状态相反：done 行挂 pending，pending 行挂 accepted。
                row["values"][f"{prefix}i-old"] = (
                    "accepted" if row["values"][f"{prefix}i-dev"] != "done" else "pending"
                )
        if table["name"] == "依赖变更需求":
            table["fields"].insert(
                2, enum_field(f"{prefix}d-old", "回归状态", REGRESS, 3)
            )
            for row in table["rows"]:
                row["values"][f"{prefix}d-old"] = (
                    "passed" if row["values"][f"{prefix}d-dev"] != "done" else "failed"
                )
        if table["name"] == "缺陷":
            table["fields"].append(enum_field(f"{prefix}b-old", "状态", BUG, 4))
            for row in table["rows"]:
                row["values"][f"{prefix}b-old"] = (
                    "closed" if row["values"][f"{prefix}b-test"] in ("pending", "doing", "failed") else "open"
                )
    return tables


BASE = {
    "projects": [
        {"id": "p-b8", "name": "board8 概览", "tables": _board8_tables("b8")},
        {"id": "p-old", "name": "旧契约概览", "tables": _old_tables("old")},
        {"id": "p-conflict", "name": "冲突字段概览", "tables": _conflict_tables("cf")},
        {
            "id": "p-weak",
            "name": "缺判据字段",
            "tables": [
                {
                    "id": "weak-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [text_field("weak-v-version", "版本号", 1)],
                    "rows": [{"id": "v1.0.0", "values": {"weak-v-version": "v1.0.0"}}],
                },
                {
                    "id": "weak-indep",
                    "name": "独立规格需求",
                    "order": 2,
                    "fields": [text_field("weak-i-id", "编号", 1)],
                    "rows": [{"id": "001-AR", "values": {"weak-i-id": "001-AR"}}],
                },
            ],
        },
        {
            "id": "p-empty",
            "name": "非看板项目",
            "tables": [
                {
                    "id": "plain",
                    "name": "普通表",
                    "order": 1,
                    "fields": [text_field("plain-id", "编号", 1)],
                    "rows": [{"id": "r1", "values": {"plain-id": "r1"}}],
                }
            ],
        },
        {
            "id": "p-versions",
            "name": "版本排序边界",
            "tables": [
                {
                    "id": "v-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [
                        text_field("v-version", "版本号", 1),
                        enum_field("v-status", "发布状态", RELEASE, 2),
                    ],
                    "rows": [
                        {"id": "hotfix-a", "values": {"v-version": "hotfix-a", "v-status": "released"}},
                        {"id": "v0.9.0", "values": {"v-version": "v0.9.0", "v-status": "released"}},
                        {"id": "v0.10.0", "values": {"v-version": "v0.10.0", "v-status": "released"}},
                        {"id": "hotfix-b", "values": {"v-version": "hotfix-b", "v-status": "planned"}},
                    ],
                }
            ],
        },
        {
            "id": "p-bug-boundary",
            "name": "缺陷与全 done 边界",
            "tables": [
                {
                    "id": "bb-indep",
                    "name": "独立规格需求",
                    "order": 1,
                    "fields": [
                        text_field("bb-i-id", "编号", 1),
                        enum_field("bb-i-dev", "开发状态", DEV, 2),
                    ],
                    "rows": _rows("bb-i", [
                        ("001-AR", "bb-i-dev", "done"),
                        ("002-AR", "bb-i-dev", "done"),
                    ]),
                },
                {
                    "id": "bb-dep",
                    "name": "依赖变更需求",
                    "order": 2,
                    "fields": [
                        text_field("bb-d-id", "编号", 1),
                        enum_field("bb-d-dev", "开发状态", DEV, 2),
                    ],
                    "rows": [],
                },
                {
                    "id": "bb-bug",
                    "name": "缺陷",
                    "order": 3,
                    "fields": [
                        text_field("bb-b-id", "编号", 1),
                        enum_field("bb-b-dev", "开发状态", DEV, 3),
                        enum_field("bb-b-test", "测试状态", TEST, 2),
                    ],
                    "rows": [
                        {"id": "BUG-1", "values": {"bb-b-id": "BUG-1", "bb-b-dev": "done", "bb-b-test": "passed"}},
                        {"id": "BUG-2", "values": {"bb-b-id": "BUG-2", "bb-b-dev": "done", "bb-b-test": "na"}},
                        {"id": "BUG-3", "values": {"bb-b-id": "BUG-3", "bb-b-dev": "pending", "bb-b-test": "pending"}},
                        {"id": "BUG-4", "values": {"bb-b-id": "BUG-4", "bb-b-dev": "doing", "bb-b-test": "doing"}},
                        {"id": "BUG-5", "values": {"bb-b-id": "BUG-5", "bb-b-dev": "done", "bb-b-test": "failed"}},
                        {"id": "BUG-6", "values": {"bb-b-id": "BUG-6", "bb-b-dev": "done", "bb-b-test": "pending"}},
                    ],
                },
            ],
        },
    ]
}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "overview_12343.db"
    write_seed(db, BASE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        yield client


def test_board8_overview_counts_repeatable_and_readonly(env) -> None:
    first = env.get("/api/projects/p-b8/overview")
    second = env.get("/api/projects/p-b8/overview")
    assert first.status_code == 200 and second.status_code == 200
    assert first.json() == second.json()
    assert first.json() == {
        "project": "p-b8",
        "latest_released_version": "v1.2.0",
        "in_progress_version": "v1.3.0",
        "specs_processed": 2,
        "specs_pending": 3,
        "changes_processed": 2,
        "changes_pending": 3,
        "cases_total": 5,
        "bugs_unresolved": 3,
    }


def _bucket(env, project: str, name: str):
    return env.get(f"/api/projects/{project}/overview/bucket/{name}")


def test_board8_buckets_match_overview_counts_and_labels(env) -> None:
    counts = env.get("/api/projects/p-b8/overview").json()
    expected = {
        "specs_processed": ("开发状态", ["001-AR", "002-AR"], "已完成", "success"),
        "specs_pending": (
            "开发状态", ["003-AR", "004-AR", "005-AR"],
            {"未开始", "进行中", "已驳回"}, None,
        ),
        "changes_processed": ("开发状态", ["DEP-1", "DEP-2"], "已完成", "success"),
        "changes_pending": (
            "开发状态", ["DEP-3", "DEP-4", "DEP-5"],
            {"未开始", "进行中", "已驳回"}, None,
        ),
    }
    for name, (field_name, ids, labels, tone) in expected.items():
        response = _bucket(env, "p-b8", name)
        assert response.status_code == 200
        body = response.json()
        assert body["status_field"] == field_name
        assert [row["id"] for row in body["rows"]] == ids
        assert len(body["rows"]) == counts[name]
        assert {row["label"] for row in body["rows"]} == (
            {labels} if isinstance(labels, str) else labels
        )
        if tone is not None:
            assert {row["tone"] for row in body["rows"]} == {tone}
    for name in ("specs_processed", "specs_pending", "changes_processed", "changes_pending"):
        assert "006-AR" not in [row["id"] for row in _bucket(env, "p-b8", name).json()["rows"]]
        assert "DEP-6" not in [row["id"] for row in _bucket(env, "p-b8", name).json()["rows"]]
    assert _bucket(env, "p-b8", "nope").status_code == 404
    assert _bucket(env, "nope", "specs_processed").status_code == 404


def test_board8_conflicts_prefer_dual_state_fields(env) -> None:
    body = env.get("/api/projects/p-conflict/overview").json()
    assert body["specs_processed"] == 2
    assert body["specs_pending"] == 3
    assert body["changes_processed"] == 2
    assert body["changes_pending"] == 3
    assert body["bugs_unresolved"] == 3
    assert _bucket(env, "p-conflict", "specs_processed").json()["status_field"] == "开发状态"
    assert [row["id"] for row in _bucket(env, "p-conflict", "specs_processed").json()["rows"]] == [
        "001-AR", "002-AR"
    ]
    assert _bucket(env, "p-conflict", "changes_pending").json()["status_field"] == "开发状态"


def test_old_contract_overview_and_buckets_unchanged(env) -> None:
    body = env.get("/api/projects/p-old/overview").json()
    assert body == {
        "project": "p-old",
        "latest_released_version": "v0.9.0",
        "in_progress_version": "v1.0.0",
        "specs_processed": 2,
        "specs_pending": 2,
        "changes_processed": 2,
        "changes_pending": 3,
        "cases_total": 4,
        "bugs_unresolved": 3,
    }
    specs = _bucket(env, "p-old", "specs_processed").json()
    assert specs["status_field"] == "验收状态"
    assert [row["id"] for row in specs["rows"]] == ["001-AR", "002-AR"]
    assert {row["label"] for row in specs["rows"]} == {"已验收"}
    pending = _bucket(env, "p-old", "specs_pending").json()
    assert [row["id"] for row in pending["rows"]] == ["003-AR", "004-AR"]
    assert [row["status"] for row in pending["rows"]] == ["pending", "rejected"]
    changes = _bucket(env, "p-old", "changes_pending").json()
    assert changes["status_field"] == "回归状态"
    assert [row["status"] for row in changes["rows"]] == ["todo", "doing", "failed"]


def test_missing_fields_and_versions_edge_degrade_to_zero_or_null(env) -> None:
    weak = env.get("/api/projects/p-weak/overview").json()
    assert weak["latest_released_version"] is None
    assert weak["in_progress_version"] is None
    assert weak["specs_processed"] == 0
    assert weak["specs_pending"] == 0
    empty = env.get("/api/projects/p-empty/overview").json()
    assert empty["cases_total"] == 0
    assert empty["bugs_unresolved"] == 0
    assert _bucket(env, "p-empty", "specs_pending").json()["rows"] == []
    versions = env.get("/api/projects/p-versions/overview").json()
    assert versions["latest_released_version"] == "v0.10.0"
    assert versions["in_progress_version"] == "hotfix-b"
    assert env.get("/api/projects/nope/overview").status_code == 404


def test_bug_boundary_and_all_done_requirements(env) -> None:
    body = env.get("/api/projects/p-bug-boundary/overview").json()
    assert body["specs_processed"] == 2
    assert body["specs_pending"] == 0
    assert body["changes_processed"] == 0
    assert body["changes_pending"] == 0
    # passed/na 闭环不计；pending/doing/failed 以及开发 done 但测试 pending 均计入未解决。
    assert body["bugs_unresolved"] == 4
