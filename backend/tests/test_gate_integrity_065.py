"""065：导入重建、更新期归属、闸门输入不可覆盖、悬空告警。"""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

HEADERS = {"X-Agent-Id": "agent-test"}

TODO_DONE = [
    {"value": "todo", "label": "待执行", "tone": "neutral"},
    {"value": "done", "label": "已执行", "tone": "success"},
]

SAMPLE = {
    "projects": [
        {
            "id": "p065",
            "name": "065 导入与归属",
            "tables": [
                {
                    "id": "t-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [
                        {"id": "v-version", "name": "版本号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "v-found", "name": "本版发现", "type": "relation", "order": 2, "visible": 1,
                         "options": {"table_id": "t-bug", "display_field": "b-id"}},
                        {"id": "v-found-count", "name": "本版发现数", "type": "computed", "order": 3, "visible": 1,
                         "options": {"kind": "count", "source": "v-found", "allow_override": True}},
                        {"id": "v-gate", "name": "发布条件", "type": "computed", "order": 4, "visible": 1,
                         "options": {"kind": "and", "gate": True,
                                     "conditions": [{"field_id": "v-found-count", "equals": 0}]}},
                        {"id": "v-case", "name": "测试用例", "type": "relation", "order": 5, "visible": 1,
                         "options": {"table_id": "t-case", "display_field": "c-name"}},
                        {"id": "v-case-count", "name": "用例数", "type": "computed", "order": 6, "visible": 1,
                         "options": {"kind": "count", "source": "v-case"}},
                    ],
                    "rows": [
                        {"id": "v1.0.0", "values": {"v-version": "v1.0.0", "v-found": [], "v-case": ["C1"]}},
                    ],
                },
                {
                    "id": "t-bug",
                    "name": "缺陷",
                    "order": 2,
                    "fields": [
                        {"id": "b-id", "name": "编号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "b-found", "name": "发现版本号", "type": "relation", "order": 2, "visible": 1,
                         "options": {"table_id": "t-ver", "display_field": "v-version",
                                     "constraints": {"relation_must_exist": True}}},
                        {"id": "b-cases", "name": "关联用例", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-case", "display_field": "c-name"}},
                    ],
                    "rows": [
                        {"id": "BUG-01", "values": {"b-id": "BUG-01", "b-found": ["v1.0.0"]}},
                    ],
                },
                {
                    "id": "t-indep",
                    "name": "独立规格需求",
                    "order": 3,
                    "fields": [
                        {"id": "i-id", "name": "编号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "i-clause", "name": "条款", "type": "text", "options": None, "order": 2, "visible": 1},
                    ],
                    "rows": [
                        {"id": "001-AR", "values": {"i-id": "001-AR", "i-clause": "看板"}},
                    ],
                },
                {
                    "id": "t-case",
                    "name": "测试用例",
                    "order": 4,
                    "fields": [
                        {"id": "c-id", "name": "用例号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "c-name", "name": "用例名", "type": "text", "options": None, "order": 2, "visible": 1},
                        {"id": "c-spec", "name": "来源独立需求", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-indep", "display_field": "i-clause"}},
                    ],
                    "rows": [
                        {"id": "C1", "values": {"c-id": "C1", "c-name": "看板打开", "c-spec": ["001-AR"]}},
                        {"id": "C2", "values": {"c-id": "C2", "c-name": "看板筛选"}},
                    ],
                },
            ],
        }
    ]
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "gate065.db"
    write_seed(db, SAMPLE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def test_seed_rebuilds_found_collection(client):
    """D6：播种时 v-found 写的是空，按缺陷的发现版本重建后应包含 BUG-01。"""
    row = client.get("/api/tables/t-ver/rows/v1.0.0")
    assert row.status_code == 200
    assert row.json()["row"]["values"]["v-found"] == ["BUG-01"]


def test_case_update_requires_ownership(client):
    """D7：把来源规格清空且不声明缺陷，更新被拒。"""
    response = client.patch(
        "/api/agent/tables/t-case/rows/C1",
        json={"values": {"c-spec": []}},
        headers=HEADERS,
    )
    assert response.status_code == 400
    assert "归属" in response.json()["error"]


def test_link_bug_with_spec_links_both(client):
    """D8：同时给来源规格与 link_bug 时，两侧关联都建立。"""
    response = client.post(
        "/api/agent/tables/t-case/rows/C3",
        json={
            "values": {"c-id": "C3", "c-name": "看板导出", "c-spec": ["001-AR"]},
            "link_bug": "BUG-01",
        },
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
    bug = client.get("/api/tables/t-bug/rows/BUG-01")
    assert "C3" in bug.json()["row"]["values"]["b-cases"]


def test_gate_input_override_is_rejected(client):
    """D11：发布条件依赖的字段即使允许覆盖也不许改。"""
    response = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"overrides": {"v-found-count": {"value": 0, "reason": "想直接放行"}}},
        headers=HEADERS,
    )
    assert response.status_code == 400
    assert "发布条件的输入" in response.json()["error"]


def test_dangling_reference_logs_warning(client, caplog):
    """D5：悬空引用不计入计数，但必须留下告警。"""
    with caplog.at_level(logging.WARNING):
        response = client.delete("/api/agent/tables/t-case/rows/C1", headers=HEADERS)
        assert response.status_code == 200, response.text
    messages = [record.getMessage() for record in caplog.records]
    assert any("悬空" in message for message in messages), messages


def test_unrelated_case_update_is_allowed(client):
    """D7：有归属的用例，改无关字段不受影响。"""
    response = client.patch(
        "/api/agent/tables/t-case/rows/C1",
        json={"values": {"c-name": "看板打开（改）"}},
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
