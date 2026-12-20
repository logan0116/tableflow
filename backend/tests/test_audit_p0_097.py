"""097：审计P0第二批（B8缺发现数字段拒绝、A6/B9文档口径）回归。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skills" / "tf-release" / "scripts"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

import tf_release  # noqa: E402
from test_release_close_092 import _StubClient, _StubReport, _StubTable, _args  # noqa: E402


def _missing_found_table():
    ver = _StubTable(rows={"v1.20.19": {"发布状态": "planned"}})
    ver.fields.pop("本版发现数", None)
    for vals in ver.rows.values():
        vals.pop("本版发现数", None)
    return ver


def test_tf_release_rejects_missing_found_count_field(monkeypatch) -> None:
    """097 B8：缺本版发现数字段直接拒绝，不退化只看六节点。"""
    ver = _missing_found_table()
    client = _StubClient(ver)
    report = _StubReport()
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    with pytest.raises(tf_release.SkillFailure) as exc:
        tf_release.main(_args(version="v1.20.19", apply=True, dry_run=True), report)
    assert "本版发现数" in str(exc.value)
    assert ver.rows["v1.20.19"]["发布状态"] == "planned"


def test_release_process_and_agents_docs_match_p0_decisions() -> None:
    """097 B9-C：发布规程/AGENTS/测试验收SKILL按本轮口径更新。"""
    release_doc = (REPO_ROOT / "docs" / "release-process.md").read_text(encoding="utf-8")
    assert "退化为只看六节点" not in release_doc
    assert "本地镜像" not in release_doc
    assert "GitHub Release" in release_doc
    assert "发布领域命令" in release_doc or "发布命令" in release_doc
    agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "board@6" in agents
    assert "docs/rules" in agents
    assert "RULES.md" in agents
    assert "board@7" in agents
    skill = (REPO_ROOT / "skills" / "tf-test-check" / "SKILL.md").read_text(encoding="utf-8")
    assert "已封版" in skill and "未封版" in skill
