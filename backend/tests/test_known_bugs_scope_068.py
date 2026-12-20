"""068：待清缺陷集合的范围与命名。

覆盖：
- 版本表的待清集合显示名是「关联的已知bug」，契约与模板一致；
- 本版发现的缺陷挂进本版待清集合被拒；
- 本版发现的缺陷挂到后续版本（作为既有缺陷清零）放行；
- 既有缺陷照常挂载，已修复比只数这个集合。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"X-Agent-Id": "agent-test"}

VER_STATUS = [
    {"value": "todo", "label": "待办", "tone": "neutral"},
    {"value": "done", "label": "完成", "tone": "success"},
]
BUG_STATUS = [
    {"value": "open", "label": "待修", "tone": "danger"},
    {"value": "closed", "label": "已关闭", "tone": "success"},
]

SAMPLE = {
    "projects": [
        {
            "id": "p068",
            "name": "068 待清集合",
            "tables": [
                {
                    "id": "t-ver",
                    "name": "版本管理",
                    "order": 1,
                    "fields": [
                        {"id": "v-version", "name": "版本号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "v-bugs", "name": "关联的已知bug", "type": "relation", "order": 2, "visible": 1,
                         "options": {"table_id": "t-bug", "display_field": "b-id", "status_field": "b-status"}},
                        {"id": "v-found", "name": "本版发现", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-bug", "display_field": "b-id"}},
                        {"id": "v-found-count", "name": "本版发现数", "type": "computed", "order": 4, "visible": 1,
                         "options": {"kind": "count", "source": "v-found"}},
                        {"id": "v-bug-ratio", "name": "Bug已修复/总数", "type": "computed", "order": 5, "visible": 1,
                         "options": {"kind": "ratio", "source": "v-bugs",
                                     "where": {"field_id": "b-status", "equals": "closed"}}},
                        {"id": "v-bug-clear", "name": "Bug是否清空", "type": "computed", "order": 6, "visible": 1,
                         "options": {"kind": "rollup", "source": "v-bugs", "field_id": "b-status",
                                     "aggregate": "all", "equals": "closed"}},
                    ],
                    "rows": [
                        {"id": "v1.0.0", "values": {"v-version": "v1.0.0",
                                                    "v-bugs": ["BUG-00"],
                                                    "v-found": ["BUG-01"]}},
                        {"id": "v1.1.0", "values": {"v-version": "v1.1.0"}},
                    ],
                },
                {
                    "id": "t-bug",
                    "name": "缺陷",
                    "order": 2,
                    "fields": [
                        {"id": "b-id", "name": "编号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "b-status", "name": "状态", "type": "enum", "order": 2, "visible": 1,
                         "options": {"items": BUG_STATUS}},
                        {"id": "b-found", "name": "发现版本号", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-ver", "display_field": "v-version"}},
                    ],
                    "rows": [
                        {"id": "BUG-00", "values": {"b-id": "BUG-00", "b-status": "closed",
                                                    "b-found": ["v0.9.0"]}},
                        {"id": "BUG-01", "values": {"b-id": "BUG-01", "b-status": "open",
                                                    "b-found": ["v1.0.0"]}},
                    ],
                },
            ],
        }
    ]
}

CONTRACT = ROOT / "docs/rules/contracts/board@7.yaml"


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "known_bugs.db"
    write_seed(db, SAMPLE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def _contract_field(key: str) -> dict:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    for field in contract["tables"]["ver"]["fields"]:
        if field["key"] == key:
            return field
    raise AssertionError(f"契约缺少字段 {key}")


def _template_field(field_id: str) -> str:
    spec = importlib.util.spec_from_file_location(
        "template_board5_068", ROOT / "data/template_board5.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["template_board5_068"] = module
    spec.loader.exec_module(module)
    for table in module.build_tables("tf", "tf"):
        for fid, name, _ftype, _options in table["fields"]:
            if fid == field_id:
                return name
    raise AssertionError(f"模板缺少字段 {field_id}")


# ---------- 命名 ----------


def test_contract_names_the_clearing_set():
    field = _contract_field("ver.bugs")
    assert field["name"] == "关联的已知bug"
    rule_text = (ROOT / "docs/rules/current/objects/version.yaml").read_text(encoding="utf-8")
    assert "R-VER-011" in rule_text and "B5-72" in rule_text


def test_template_matches_contract_name():
    assert _template_field("tf-v-bug") == "关联的已知bug"


# ---------- 范围 ----------


def test_mounting_own_found_bug_is_rejected(client):
    response = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {"v-bugs": ["BUG-00", "BUG-01"]}},
        headers=HEADERS,
    )
    assert response.status_code == 400, response.text
    error = response.json()["error"]
    assert "BUG-01" in error
    assert "本版发现" in error


def test_mounting_existing_bug_is_allowed(client):
    response = client.patch(
        "/api/agent/tables/t-ver/rows/v1.1.0",
        json={"values": {"v-bugs": ["BUG-00", "BUG-01"]}},
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
    row = client.get("/api/tables/t-ver/rows/v1.1.0")
    assert row.json()["row"]["values"]["v-bugs"] == ["BUG-00", "BUG-01"]


def test_clearing_set_stays_two_after_rejection(client):
    client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {"v-bugs": ["BUG-00", "BUG-01"]}},
        headers=HEADERS,
    )
    row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert row["v-bugs"] == ["BUG-00"]
    computed = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"].get("computed") or {}
    ratio = computed.get("v-bug-ratio")
    if ratio is not None:
        assert ratio in ("1/1", [1, 1])
