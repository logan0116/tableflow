"""057/058：缺陷表字段与关联改造、用例归属的创建期校验。

覆盖：
- 缺陷的发现版本写入后，版本行的「本版发现」同步更新；
- 发现版本指向不存在的版本时失败；
- 无归属用例创建被拒；
- 带 link_bug 创建用例时，两侧一次写入完成。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

HEADERS = {"X-Agent-Id": "agent-test"}

SAMPLE = {
    "projects": [
        {
            "id": "p057",
            "name": "057 缺陷字段",
            "tables": [
                {
                    "id": "t-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [
                        {"id": "v-version", "name": "版本号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "v-found", "name": "本版发现", "type": "relation", "order": 2, "visible": 1,
                         "options": {"table_id": "t-bug", "display_field": "b-id"}},
                    ],
                    "rows": [
                        {"id": "v1.0.0", "values": {"v-version": "v1.0.0", "v-found": []}},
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
                        {"id": "b-cases", "name": "关联用例", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-case", "display_field": "c-id"}},
                    ],
                    "rows": [
                        {"id": "BUG-01", "values": {"b-id": "BUG-01", "b-found": ["v1.0.0"], "b-cases": []}},
                    ],
                },
                {
                    "id": "t-case",
                    "name": "测试用例",
                    "order": 3,
                    "fields": [
                        {"id": "c-id", "name": "用例号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "c-spec", "name": "来源独立需求", "type": "relation", "order": 2, "visible": 1,
                         "options": {"table_id": "t-indep", "display_field": "i-id"}},
                    ],
                    "rows": [],
                },
                {
                    "id": "t-indep",
                    "name": "独立规格需求",
                    "order": 4,
                    "fields": [
                        {"id": "i-id", "name": "编号", "type": "text", "options": None, "order": 1, "visible": 1},
                    ],
                    "rows": [{"id": "001-AR", "values": {"i-id": "001-AR"}}],
                },
            ],
        }
    ]
}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    write_seed(db, SAMPLE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        yield client, db


def _row(client, table: str, row_id: str) -> dict:
    return client.get(f"/api/tables/{table}/rows/{row_id}").json()["row"]["values"]


def test_found_version_syncs_into_version(env):
    """057：缺陷的发现版本写入后，对应版本行的本版发现包含它。"""
    client, _ = env
    resp = client.post(
        "/api/agent/tables/t-bug/rows/BUG-02",
        json={"values": {"b-id": "BUG-02", "b-found": ["v1.1.0"]}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    assert _row(client, "t-ver", "v1.1.0")["v-found"] == ["BUG-02"]


def test_found_version_is_immutable(env):
    """067：发现版本只在创建时设定，改它等于改写历史，直接拒绝。"""
    client, _ = env
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-01",
        json={"values": {"b-found": ["v1.1.0"]}}, headers=HEADERS,
    )
    assert resp.status_code == 400
    assert "只在创建时设定" in resp.json()["error"]
    assert _row(client, "t-ver", "v1.0.0")["v-found"] == ["BUG-01"]
    assert _row(client, "t-ver", "v1.1.0")["v-found"] == []


def test_found_version_must_exist(env):
    """057：发现版本指向不存在的版本时写入失败。"""
    client, _ = env
    resp = client.post(
        "/api/agent/tables/t-bug/rows/BUG-03",
        json={"values": {"b-id": "BUG-03", "b-found": ["v9.9.9"]}},
        headers=HEADERS,
    )
    assert resp.status_code == 400


def test_case_without_ownership_rejected(env):
    """058：既不关联需求也不声明缺陷的用例创建被拒。"""
    client, _ = env
    resp = client.post(
        "/api/agent/tables/t-case/rows/C-01",
        json={"values": {"c-id": "C-01"}}, headers=HEADERS,
    )
    assert resp.status_code == 400
    assert "缺少归属" in resp.json()["error"]


def test_case_with_link_bug_links_both_sides(env):
    """058：声明所属缺陷时，用例与缺陷两侧一次写入完成。"""
    client, _ = env
    resp = client.post(
        "/api/agent/tables/t-case/rows/C-02",
        json={"values": {"c-id": "C-02"}, "link_bug": "BUG-01"}, headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    assert _row(client, "t-bug", "BUG-01")["b-cases"] == ["C-02"]


def test_case_with_indep_still_allowed(env):
    """058：既有关联需求的创建路径不受影响。"""
    client, _ = env
    resp = client.post(
        "/api/agent/tables/t-case/rows/C-03",
        json={"values": {"c-id": "C-03", "c-spec": ["001-AR"]}}, headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text


def test_same_found_version_is_allowed(env):
    """067：提交与现值相同的发现版本放行，避免幂等重写被误伤。"""
    client, _ = env
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-01",
        json={"values": {"b-found": ["v1.0.0"]}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text


def test_bug_can_be_recreated_after_delete(env):
    """067：删除后可重建，创建路径不受不可变规则限制。"""
    client, _ = env
    assert client.delete("/api/agent/tables/t-bug/rows/BUG-01", headers=HEADERS).status_code == 200
    resp = client.post(
        "/api/agent/tables/t-bug/rows/BUG-01",
        json={"values": {"b-id": "BUG-01", "b-found": ["v1.1.0"]}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    assert _row(client, "t-ver", "v1.1.0")["v-found"] == ["BUG-01"]
    assert _row(client, "t-ver", "v1.0.0")["v-found"] == []
