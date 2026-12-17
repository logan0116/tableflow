"""098：A7方案A文档口径与候选回归（旅程失败不自动登记/否决/继任）。"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_a7_docs_describe_candidate_confirm_not_auto_side_effects() -> None:
    spec075 = (REPO_ROOT / "specs" / "075-user-journey" / "spec.md").read_text(encoding="utf-8")
    assert "不自动登记缺陷" in spec075
    assert "缺陷候选" in spec075
    assert "永久否决" not in spec075.replace("不写永久否决", "")
    spec076 = (REPO_ROOT / "specs" / "076-successor" / "spec.md").read_text(encoding="utf-8")
    assert "不再自动创建继任版本" in spec076
    skill = (REPO_ROOT / "skills" / "tf-test-implement" / "SKILL.md").read_text(encoding="utf-8")
    assert "defect_candidate" in skill
    assert "不自动写缺陷" in skill
    rules = (REPO_ROOT / "docs" / "RULES.md").read_text(encoding="utf-8")
    assert "P33" in rules and "defect_candidate" in rules
