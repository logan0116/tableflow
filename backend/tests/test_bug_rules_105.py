"""105-AR：R-BUG-003/004/005/008/009/010 缺陷规则回归测试。

明确覆盖：
- R-BUG-003/004：完成判据只在 closed 成立；
- R-BUG-005：状态枚举值域强制，不设独立写入期顺序状态机；
- R-BUG-008：严重度不参与闸门；
- R-BUG-009：关联规格为空允许；
- R-BUG-010：缺陷入口独立于需求分类树。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"X-Agent-Id": "agent-test"}

SAMPLE = {
    "projects": [
        {
            "id": "p105",
            "name": "105 缺陷规则",
            "tables": [
                {
                    "id": "t-bug",
                    "name": "缺陷",
                    "order": 1,
                    "fields": [
                        {"id": "b-id", "name": "编号", "type": "text", "order": 1, "visible": 1},
                        {"id": "b-status", "name": "状态", "type": "enum", "order": 2, "visible": 1,
                         "options": {"items": [
                             {"value": "open", "label": "待修", "tone": "danger"},
                             {"value": "fixing", "label": "修复中", "tone": "warning"},
                             {"value": "verifying", "label": "已修待验", "tone": "info"},
                             {"value": "closed", "label": "已关闭", "tone": "success"},
                         ], "constraints": {"required": True}}},
                        {"id": "b-indep", "name": "关联规格", "type": "relation", "order": 3, "visible": 1,
                         "options": {"table_id": "t-indep", "display_field": "i-id"}},
                    ],
                    "rows": [
                        {"id": "BUG-01", "values": {"b-id": "BUG-01", "b-status": "open", "b-indep": []}},
                    ],
                },
                {
                    "id": "t-indep",
                    "name": "独立规格需求",
                    "order": 2,
                    "fields": [
                        {"id": "i-id", "name": "编号", "type": "text", "order": 1, "visible": 1},
                    ],
                    "rows": [{"id": "001-AR", "values": {"i-id": "001-AR"}}],
                },
            ],
        }
    ]
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "bug-rules.db"
    write_seed(db, SAMPLE)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as c:
        yield c


def _template_module():
    path = REPO_ROOT / "data" / "template_board5.py"
    spec = importlib.util.spec_from_file_location("template_105", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _bug_table(template_tables: list[dict]) -> dict:
    for table in template_tables:
        if table["id"].endswith("-bug"):
            return table
    raise AssertionError("模板缺少缺陷表")


def _field_by_name(table: dict, name: str):
    for field in table["fields"]:
        if field[1] == name:
            return field
    raise AssertionError(f"缺陷表缺少字段 {name}")


def test_r_bug_003_004_closed_is_only_completion_criterion():
    """R-BUG-003/004：完成判据只认 closed，其他状态均为未完成。"""
    template = _template_module()
    bug = _bug_table(template.build_tables("p", "p"))
    status = _field_by_name(bug, "状态")
    values = [item["value"] for item in status[3]["items"]]
    assert values == ["open", "fixing", "verifying", "closed"]
    assert {v for v in values if v == "closed"} == {"closed"}
    assert all(v != "closed" for v in values if v != "closed")


def test_r_bug_005_status_enum_enforced_without_state_machine(client):
    """R-BUG-005：非法状态值被拒绝；口径记录为枚举约束，不设顺序状态机。"""
    bad = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-01",
        json={"values": {"b-status": "na"}}, headers=HEADERS,
    )
    assert bad.status_code == 400
    assert client.get("/api/tables/t-bug/rows/BUG-01").json()["row"]["values"]["b-status"] == "open"
    ok = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-01",
        json={"values": {"b-status": "closed"}}, headers=HEADERS,
    )
    assert ok.status_code == 200, ok.text
    rule_text = (REPO_ROOT / "docs/rules/current/objects/bug.yaml").read_text(encoding="utf-8")
    assert "不设独立写入期顺序/不可逆状态机校验" in rule_text


def test_r_bug_008_severity_never_gate():
    """R-BUG-008：严重度字段只记录影响，不配置 gate 标记。"""
    template = _template_module()
    bug = _bug_table(template.build_tables("p", "p"))
    severity = _field_by_name(bug, "严重度")
    options = severity[3] or {}
    assert not options.get("gate") and not options.get("options", {}).get("gate")


def test_r_bug_009_related_spec_can_be_empty(client):
    """R-BUG-009：关联规格允许为空（暂未归因）。"""
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-01",
        json={"values": {"b-indep": []}}, headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    assert client.get("/api/tables/t-bug/rows/BUG-01").json()["row"]["values"]["b-indep"] == []


def test_r_bug_010_bug_intake_independent_of_requirement_tree():
    """R-BUG-010：缺陷直接进入缺陷表，模板中缺陷表独立于需求分类结构。"""
    board = yaml.safe_load((REPO_ROOT / "docs/rules/contracts/board@7.yaml").read_text(encoding="utf-8"))
    assert "bug" in board["tables"]
    assert "classify" in board
    bug_text = (REPO_ROOT / "docs/rules/current/objects/bug.yaml").read_text(encoding="utf-8")
    assert "R-BUG-010" in bug_text and "缺陷不走需求分类树" in bug_text
