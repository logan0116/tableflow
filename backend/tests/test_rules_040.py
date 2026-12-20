"""旧规则目录清空后，保留查询接口和生成文档的兼容性。"""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for path in (REPO_ROOT / "backend" / "src", REPO_ROOT / "backend" / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from tableflow import rules  # noqa: E402
from tableflow.app import app  # noqa: E402
import render_rules  # noqa: E402


def test_registry_is_empty() -> None:
    assert rules.RULES == ()
    assert rules.BY_ID == {}
    assert rules.get("C1") is None
    assert rules.get("P38") is None
    assert rules.as_dicts() == []


def test_rule_doc_is_in_sync() -> None:
    target = REPO_ROOT / "specs" / "019-test-contract" / "rules.md"
    text = target.read_text(encoding="utf-8")
    assert text == render_rules.render()
    assert "共 0 条" in text
    assert "### " not in text


def test_empty_api_with_and_without_prefix(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TABLEFLOW_DB", str(tmp_path / "board.db"))
    with TestClient(app) as client:
        for params in ({}, {"prefix": ""}, {"prefix": "C"}, {"prefix": "P38"}):
            response = client.get("/api/rules", params=params)
            assert response.status_code == 200
            assert response.json() == {"rules": [], "total": 0}
