"""059：验收证据的真实性。

覆盖证据唯一性、界面类证据类型、以及开发验收对任务证据的核对。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_CHECK = REPO_ROOT / "skills" / "tf-dev-check" / "scripts"
if str(DEV_CHECK) not in sys.path:
    sys.path.insert(0, str(DEV_CHECK))

import tf_dev_check  # noqa: E402

HEADERS = {"X-Agent-Id": "agent-test"}

SAMPLE = {
    "projects": [
        {
            "id": "p059",
            "name": "059 证据",
            "tables": [
                {
                    "id": "t-run",
                    "name": "用例执行情况",
                    "order": 1,
                    "fields": [
                        {"id": "r-id", "name": "执行编号", "type": "text", "options": None, "order": 1, "visible": 1},
                        {"id": "r-state", "name": "执行状态", "type": "enum", "order": 2, "visible": 1,
                         "options": [{"value": "todo", "label": "未执行", "tone": "neutral"},
                                     {"value": "done", "label": "已执行", "tone": "success"}]},
                        {"id": "r-result", "name": "执行结果", "type": "enum", "order": 3, "visible": 1,
                         "options": [{"value": "pass", "label": "通过", "tone": "success"},
                                     {"value": "fail", "label": "失败", "tone": "danger"}]},
                        {"id": "r-evidence", "name": "证据", "type": "text", "options": None, "order": 4, "visible": 1},
                        {"id": "r-mode", "name": "验证方式", "type": "enum", "order": 5, "visible": 1,
                         "options": [{"value": "code", "label": "代码测试", "tone": "info"},
                                     {"value": "interface", "label": "界面验证", "tone": "warning"}]},
                    ],
                    "rows": [
                        {"id": "v1--C1", "values": {"r-id": "v1--C1", "r-state": "todo"}},
                        {"id": "v1--C2", "values": {"r-id": "v1--C2", "r-state": "todo"}},
                    ],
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
        yield client


def _patch(client, row_id: str, values: dict):
    return client.patch(f"/api/agent/tables/t-run/rows/{row_id}", json={"values": values}, headers=HEADERS)


def test_same_evidence_shared_rejected(env):
    """059-US1-AS1：同一证据被第二条执行记录复用，拒绝。"""
    client = env
    assert _patch(client, "v1--C1", {"r-state": "done", "r-result": "pass",
                                     "r-evidence": "shots/one.png"}).status_code == 200
    resp = _patch(client, "v1--C2", {"r-state": "done", "r-result": "pass",
                                     "r-evidence": "shots/one.png"})
    assert resp.status_code == 400
    assert "占用" in resp.json()["error"]


def test_own_evidence_allowed(env):
    """059-US1-AS2：各自证据不同则都能写入。"""
    client = env
    assert _patch(client, "v1--C1", {"r-state": "done", "r-result": "pass",
                                     "r-evidence": "shots/one.png"}).status_code == 200
    assert _patch(client, "v1--C2", {"r-state": "done", "r-result": "pass",
                                     "r-evidence": "shots/two.png"}).status_code == 200


def test_interface_case_rejects_code_evidence(env):
    """059-US2-AS1：界面类用例用代码测试文件作证据，拒绝。"""
    client = env
    resp = _patch(client, "v1--C1", {"r-state": "done", "r-result": "pass",
                                     "r-mode": "interface",
                                     "r-evidence": "backend/tests/test_x.py"})
    assert resp.status_code == 400
    assert "界面验证" in resp.json()["error"]


def test_interface_case_accepts_page_evidence(env):
    """059-US2-AS2：界面类用例用页面验证证据，通过。"""
    client = env
    assert _patch(client, "v1--C1", {"r-state": "done", "r-result": "pass",
                                     "r-mode": "interface",
                                     "r-evidence": "页面快照：版本表新增bug列"}).status_code == 200


def test_code_case_accepts_code_evidence(env):
    """059-US2-AS3：非界面类用例用代码证据，通过。"""
    client = env
    assert _patch(client, "v1--C1", {"r-state": "done", "r-result": "pass",
                                     "r-mode": "code",
                                     "r-evidence": "backend/tests/test_x.py"}).status_code == 200


class StubIndep:
    def value(self, row_id, name, default=None):
        return {"规格目录": "specs/059-x"}.get(name, default)


class StubReport:
    def __init__(self):
        self.checks = []

    def check(self, name, ok, detail=""):
        self.checks.append((name, ok, detail))


def _write_spec(root: Path, tasks: str) -> Path:
    base = root / "specs" / "059-x"
    base.mkdir(parents=True, exist_ok=True)
    lines = ["# Spec", "", "## User Scenarios & Testing", ""]
    for story in (1, 2):
        lines.append(f"### User Story {story} - 块{story} (Priority: P1)")
        lines.append("")
    lines += ["## Requirements", "", "### Functional Requirements", ""]
    for index in range(1, 7):
        lines.append(f"- **FR-{index:03d}**: 要求{index}")
    lines += ["", "## Edge Cases", ""]
    for index in range(1, 4):
        lines.append(f"- 边界{index}")
    text = "\n".join(lines)
    scenarios = "\n".join(
        f"{i}. **Given** 前提{i} **When** 操作{i} **Then** 结果{i}" for i in range(1, 6)
    )
    text = text.replace("## Requirements", scenarios + "\n\n## Requirements", 1)
    (base / "spec.md").write_text(text, encoding="utf-8")
    (base / "plan.md").write_text("# 计划\n\n- 覆盖场景：059-US1-AS1\n\n## 验证\n- 结论：x\n", encoding="utf-8")
    (base / "tasks.md").write_text(tasks, encoding="utf-8")
    return base


def test_checked_tasks_without_evidence_block(tmp_path: Path):
    """059-US3-AS1：勾选任务缺证据时开发验收不通过。"""
    _write_spec(tmp_path, "- [x] T001 做了一件事｜证据：\n- [x] T002 又做了｜证据：x\n")
    report = StubReport()
    problems = tf_dev_check.artifact_problems(tmp_path, StubIndep(), "059-AR", report)
    assert any("没写证据" in item for item in problems)


def test_checked_tasks_with_evidence_pass(tmp_path: Path):
    """059-US3-AS2：每条勾选任务都有证据，通过。"""
    _write_spec(tmp_path, "- [x] T001 做了一件事｜证据：tests/a.py\n- [x] T002 又做了｜证据：tests/b.py\n")
    report = StubReport()
    assert tf_dev_check.artifact_problems(tmp_path, StubIndep(), "059-AR", report) == []


def test_unchecked_tasks_still_block(tmp_path: Path):
    """059-US3-AS3：未勾选任务仍按原规则失败。"""
    _write_spec(tmp_path, "- [x] T001 做了｜证据：x\n- [ ] T002 没做｜证据：\n")
    report = StubReport()
    problems = tf_dev_check.artifact_problems(tmp_path, StubIndep(), "059-AR", report)
    assert any("未勾选" in item for item in problems)
