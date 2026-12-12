"""069 T003：项目级统计接口（系统工程角色统计条的数据来源）。

对应 `specs/069-systems-kpi-strip/spec.md`：

- 版本：released 取语义序最大者，planned 全量按语义序升序；
- 独立需求：accepted 计已处理，pending/rejected 计未处理，dropped 两侧都不计；
- 依赖需求：passed 计已处理，todo/doing/failed 计未处理；
- 缺陷：状态非 closed 即未解决；
- 用例：用例表行数；
- 缺表/缺字段按空集计，项目不存在返回 404。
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


def version(row_id: str, status: str) -> dict:
    return {"id": row_id, "values": {"gv-version": row_id, "gv-status": status}}


BASE = {
    "projects": [
        {
            "id": "p069",
            "name": "069 统计",
            "tables": [
                {
                    "id": "g-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [
                        text_field("gv-version", "版本号", 1),
                        enum_field("gv-status", "发布状态", RELEASE, 2),
                    ],
                    "rows": [
                        version("v0.9.0", "released"),
                        version("v0.10.0", "released"),
                        version("v1.1.0", "planned"),
                        version("v1.2.0", "planned"),
                        version("v1.3.0", "dropped"),
                    ],
                },
                {
                    "id": "g-indep",
                    "name": "独立规格需求",
                    "order": 2,
                    "fields": [
                        text_field("gi-id", "编号", 1),
                        enum_field("gi-accept", "验收状态", ACCEPT, 2),
                    ],
                    "rows": [
                        {"id": "001-AR", "values": {"gi-id": "001-AR", "gi-accept": "accepted"}},
                        {"id": "002-AR", "values": {"gi-id": "002-AR", "gi-accept": "accepted"}},
                        {"id": "003-AR", "values": {"gi-id": "003-AR", "gi-accept": "pending"}},
                        {"id": "004-AR", "values": {"gi-id": "004-AR", "gi-accept": "rejected"}},
                        {"id": "005-AR", "values": {"gi-id": "005-AR", "gi-accept": "dropped"}},
                    ],
                },
                {
                    "id": "g-dep",
                    "name": "依赖变更需求",
                    "order": 3,
                    "fields": [
                        text_field("gd-id", "编号", 1),
                        enum_field("gd-regress", "回归状态", REGRESS, 2),
                    ],
                    "rows": [
                        {"id": "DEP-1", "values": {"gd-id": "DEP-1", "gd-regress": "passed"}},
                        {"id": "DEP-2", "values": {"gd-id": "DEP-2", "gd-regress": "passed"}},
                        {"id": "DEP-3", "values": {"gd-id": "DEP-3", "gd-regress": "todo"}},
                        {"id": "DEP-4", "values": {"gd-id": "DEP-4", "gd-regress": "doing"}},
                        {"id": "DEP-5", "values": {"gd-id": "DEP-5", "gd-regress": "failed"}},
                    ],
                },
                {
                    "id": "g-case",
                    "name": "测试用例",
                    "order": 4,
                    "fields": [text_field("gc-id", "用例号", 1)],
                    "rows": [
                        {"id": "001-US1-AS1", "values": {"gc-id": "001-US1-AS1"}},
                        {"id": "001-US1-AS2", "values": {"gc-id": "001-US1-AS2"}},
                        {"id": "002-US1-AS1", "values": {"gc-id": "002-US1-AS1"}},
                    ],
                },
                {
                    "id": "g-bug",
                    "name": "缺陷",
                    "order": 5,
                    "fields": [
                        text_field("gb-id", "编号", 1),
                        enum_field("gb-status", "状态", BUG, 2),
                    ],
                    "rows": [
                        {"id": "BUG-1", "values": {"gb-id": "BUG-1", "gb-status": "open"}},
                        {"id": "BUG-2", "values": {"gb-id": "BUG-2", "gb-status": "fixing"}},
                        {"id": "BUG-3", "values": {"gb-id": "BUG-3", "gb-status": "verifying"}},
                        {"id": "BUG-4", "values": {"gb-id": "BUG-4", "gb-status": "closed"}},
                        {"id": "BUG-5", "values": {"gb-id": "BUG-5", "gb-status": "closed"}},
                    ],
                },
            ],
        },
        {
            "id": "p069-empty",
            "name": "069 非看板项目",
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
            "id": "p069-weak",
            "name": "069 缺字段",
            "tables": [
                {
                    "id": "w-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [text_field("wv-version", "版本号", 1)],
                    "rows": [{"id": "v1.0.0", "values": {"wv-version": "v1.0.0"}}],
                },
                {
                    "id": "w-indep",
                    "name": "独立规格需求",
                    "order": 2,
                    "fields": [text_field("wi-id", "编号", 1)],
                    "rows": [{"id": "001-AR", "values": {"wi-id": "001-AR"}}],
                },
            ],
        },
        {
            "id": "p069-odd",
            "name": "069 非语义版本号",
            "tables": [
                {
                    "id": "o-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [
                        text_field("ov-version", "版本号", 1),
                        enum_field("ov-status", "发布状态", RELEASE, 2),
                    ],
                    "rows": [
                        {"id": "hotfix-a", "values": {"ov-version": "hotfix-a", "ov-status": "released"}},
                        {"id": "v1.0.0", "values": {"ov-version": "v1.0.0", "ov-status": "released"}},
                        {"id": "hotfix-b", "values": {"ov-version": "hotfix-b", "ov-status": "planned"}},
                    ],
                }
            ],
        },
    ]
}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "overview_069.db"
    write_seed(db, BASE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        yield client


def overview(env, project: str = "p069"):
    return env.get(f"/api/projects/{project}/overview")


def test_unknown_project_returns_404(env) -> None:
    assert overview(env, "nope").status_code == 404


def test_latest_released_uses_semantic_order(env) -> None:
    body = overview(env).json()
    # v0.10.0 > v0.9.0（字典序会误判），dropped 的 v1.3.0 不算可用版本
    assert body["latest_released_version"] == "v0.10.0"


def test_in_progress_version_keeps_only_latest_planned(env) -> None:
    # 069 修订：多个 planned 时只展示语义序最大的一个
    body = overview(env).json()
    assert body["in_progress_version"] == "v1.2.0"


def test_spec_counts_by_acceptance_and_skip_dropped(env) -> None:
    body = overview(env).json()
    assert body["specs_processed"] == 2
    assert body["specs_pending"] == 2


def test_change_counts_by_regress_and_failed_is_pending(env) -> None:
    body = overview(env).json()
    assert body["changes_processed"] == 2
    assert body["changes_pending"] == 3


def test_case_total_counts_all_cases(env) -> None:
    assert overview(env).json()["cases_total"] == 3


def test_bugs_unresolved_excludes_closed(env) -> None:
    assert overview(env).json()["bugs_unresolved"] == 3


def test_project_without_board_tables_degrades_to_empty(env) -> None:
    body = overview(env, "p069-empty").json()
    assert body["latest_released_version"] is None
    assert body["in_progress_version"] is None
    assert body["specs_processed"] == 0
    assert body["specs_pending"] == 0
    assert body["changes_processed"] == 0
    assert body["changes_pending"] == 0
    assert body["cases_total"] == 0
    assert body["bugs_unresolved"] == 0


def test_missing_status_fields_degrade_to_zero(env) -> None:
    body = overview(env, "p069-weak").json()
    assert body["latest_released_version"] is None
    assert body["specs_processed"] == 0
    assert body["specs_pending"] == 0


def test_unparsable_version_ids_sort_after_parsable_ones(env) -> None:
    body = overview(env, "p069-odd").json()
    assert body["latest_released_version"] == "v1.0.0"
    assert body["in_progress_version"] == "hotfix-b"


def bucket(env, name: str, project: str = "p069"):
    return env.get(f"/api/projects/{project}/overview/bucket/{name}")


def test_specs_processed_bucket_lists_accepted_rows(env) -> None:
    body = bucket(env, "specs_processed").json()
    assert [row["id"] for row in body["rows"]] == ["001-AR", "002-AR"]
    assert {row["label"] for row in body["rows"]} == {"已验收"}
    assert body["table_id"] == "g-indep"


def test_specs_pending_bucket_covers_pending_and_rejected(env) -> None:
    body = bucket(env, "specs_pending").json()
    assert [row["id"] for row in body["rows"]] == ["003-AR", "004-AR"]
    assert [row["status"] for row in body["rows"]] == ["pending", "rejected"]
    assert [row["label"] for row in body["rows"]] == ["未验收", "未通过"]


def test_dropped_spec_is_in_no_bucket(env) -> None:
    ids = set()
    for name in ("specs_processed", "specs_pending"):
        ids |= {row["id"] for row in bucket(env, name).json()["rows"]}
    assert "005-AR" not in ids


def test_changes_pending_bucket_covers_todo_doing_failed(env) -> None:
    body = bucket(env, "changes_pending").json()
    assert [row["id"] for row in body["rows"]] == ["DEP-3", "DEP-4", "DEP-5"]
    assert [row["status"] for row in body["rows"]] == ["todo", "doing", "failed"]


def test_bucket_size_matches_overview_count(env) -> None:
    counts = overview(env).json()
    pairs = {
        "specs_processed": counts["specs_processed"],
        "specs_pending": counts["specs_pending"],
        "changes_processed": counts["changes_processed"],
        "changes_pending": counts["changes_pending"],
    }
    for name, expected in pairs.items():
        assert len(bucket(env, name).json()["rows"]) == expected


def test_unknown_bucket_returns_404(env) -> None:
    assert bucket(env, "nope").status_code == 404


def test_bucket_unknown_project_returns_404(env) -> None:
    assert bucket(env, "specs_pending", "nope").status_code == 404


def test_bucket_on_project_without_tables_is_empty(env) -> None:
    body = bucket(env, "specs_pending", "p069-empty").json()
    assert body["rows"] == []
    assert body["table_id"] is None
