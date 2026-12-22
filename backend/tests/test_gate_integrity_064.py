"""064：写入期一致性保护。

覆盖：
- 版本行的「本版发现」不接受人工直接写入；
- 被版本引用的缺陷禁止物理删除，关系保留不留悬空引用；
- 版本仍被缺陷引用时不允许删除；
- 被语义引用的字段不能改名；
- 执行结果为 pass 时必须有证据；
- 发现版本只允许单值。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

HEADERS = {"X-Agent-Id": "agent-test"}

TODO_DONE = [
    {"value": "todo", "label": "待执行", "tone": "neutral"},
    {"value": "done", "label": "已执行", "tone": "success"},
]
RUN_RESULT = [
    {"value": "pass", "label": "通过", "tone": "success"},
    {"value": "fail", "label": "失败", "tone": "danger"},
]
RUN_MODE = [
    {"value": "code", "label": "代码测试", "tone": "info"},
    {"value": "interface", "label": "界面验证", "tone": "warning"},
]

SAMPLE = {
    "projects": [
        {
            "id": "p064",
            "name": "064 写入保护",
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
                         "options": {"kind": "count", "source": "v-found"}},
                    ],
                    "rows": [
                        {"id": "v1.0.0", "values": {"v-version": "v1.0.0", "v-found": ["BUG-01"]}},
                        {"id": "v1.1.0", "values": {"v-version": "v1.1.0", "v-found": []}},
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
                        {"id": "b-fixed", "name": "解决版本号", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-ver", "display_field": "v-version",
                                     "constraints": {"relation_must_exist": True}}},
                    ],
                    "rows": [
                        {"id": "BUG-01", "values": {"b-id": "BUG-01", "b-found": ["v1.0.0"]}},
                    ],
                },
                {
                    "id": "t-run",
                    "name": "用例执行情况",
                    "order": 3,
                    "kind": "detail",
                    "fields": [
                        {"id": "r-id", "name": "执行编号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "r-state", "name": "执行状态", "type": "enum", "order": 2, "visible": 1,
                         "options": {"items": TODO_DONE}},
                        {"id": "r-result", "name": "执行结果", "type": "enum", "order": 3, "visible": 1,
                         "options": {"items": RUN_RESULT}},
                        {"id": "r-evidence", "name": "证据", "type": "text", "options": None, "order": 4, "visible": 1},
                        {"id": "r-mode", "name": "验证方式", "type": "enum", "order": 5, "visible": 1,
                         "options": {"items": RUN_MODE}},
                    ],
                    "rows": [
                        {"id": "v1.0.0--C1", "values": {"r-id": "v1.0.0--C1", "r-state": "todo"}},
                    ],
                },
            ],
        }
    ]
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "gate.db"
    write_seed(db, SAMPLE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def test_patch_version_found_is_rejected(client):
    response = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {"v-found": []}},
        headers=HEADERS,
    )
    assert response.status_code == 400
    assert "系统维护" in response.json()["error"]


def test_delete_bug_referenced_by_version_is_rejected(client):
    """153：本版发现/发现版本历史引用的缺陷禁止物理删除，不静默脱钩。"""
    response = client.delete("/api/agent/tables/t-bug/rows/BUG-01", headers=HEADERS)
    assert response.status_code in (400, 409), response.text
    assert "BUG-01" in response.json()["error"]
    bug = client.get("/api/tables/t-bug/rows/BUG-01")
    assert bug.status_code == 200
    row = client.get("/api/tables/t-ver/rows/v1.0.0")
    assert row.status_code == 200
    assert row.json()["row"]["values"].get("v-found") == ["BUG-01"]


def test_delete_referenced_version_is_rejected(client):
    response = client.delete("/api/agent/tables/t-ver/rows/v1.0.0", headers=HEADERS)
    assert response.status_code == 400
    assert "BUG-01" in response.json()["error"]


def test_rename_semantic_field_is_rejected(client):
    response = client.patch(
        "/api/agent/fields/b-found",
        json={"name": "发现版本"},
        headers=HEADERS,
    )
    assert response.status_code == 400
    assert "不能改名" in response.json()["error"]


def test_pass_without_evidence_is_rejected(client):
    response = client.patch(
        "/api/agent/tables/t-run/rows/v1.0.0--C1",
        json={"values": {"r-state": "done", "r-result": "pass"}},
        headers=HEADERS,
    )
    assert response.status_code == 400
    assert "证据" in response.json()["error"]


def test_pass_with_evidence_is_accepted(client):
    response = client.patch(
        "/api/agent/tables/t-run/rows/v1.0.0--C1",
        json={
            "values": {
                "r-state": "done",
                "r-result": "pass",
                "r-evidence": "pytest tests/test_gate_integrity_064.py",
            }
        },
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text


def test_single_value_relation_is_enforced(client):
    response = client.post(
        "/api/agent/tables/t-bug/rows/BUG-02",
        json={"values": {"b-id": "BUG-02", "b-found": ["v1.0.0", "v1.1.0"]}},
        headers=HEADERS,
    )
    assert response.status_code == 400
    assert "只允许一个值" in response.json()["error"]


def test_delete_semantic_field_is_rejected(client):
    response = client.delete("/api/agent/fields/v-found", headers=HEADERS)
    assert response.status_code == 400
    assert "不能删除" in response.json()["error"]
