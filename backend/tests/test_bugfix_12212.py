"""v1.22.12：技能文档状态值一致与规则/契约默认口径修复。"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_skill_docs_use_dual_state_values_without_old_conflicts():
    dev_check = (REPO_ROOT / "skills/tf-dev-check/SKILL.md").read_text(encoding="utf-8")
    lifecycle = (REPO_ROOT / "skills/tf-lifecycle/SKILL.md").read_text(encoding="utf-8")
    for stale in (
        "开发状态全部 `passed`",
        "缺陷状态全部 `closed`",
        "缺陷测试状态全部 `passed`",
        "规格开发状态不是 accepted",
        "写成`accepted`/`passed`/`closed`",
    ):
        assert stale not in dev_check, stale
    assert "开发状态全部 `done`" in dev_check
    assert "缺陷开发状态全部 `done`" in dev_check
    assert "规格开发状态不是 done" in dev_check
    assert "验收`accepted`" not in lifecycle and "bug `closed`" not in lifecycle
    assert "开发状态/测试状态" in lifecycle
    # 所有技能文档都带 120 收口口径且不再保留旧枚举词
    for path in sorted((REPO_ROOT / "skills").glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        assert "120-AR 收口口径" in text, path
        for old in ("验收状态", "回归状态"):
            assert old not in text, (path, old)


def test_rules_and_contracts_new_default_board8():
    rules = (REPO_ROOT / "docs/rules/current/platform/contract-binding.yaml").read_text(
        encoding="utf-8"
    )
    assert "新身份模型项目 ⇒ board@8/protocol@5" in rules
    assert "新项目 ⇒ board@7/protocol@4" not in rules
    rules_doc = (REPO_ROOT / "docs/RULES.md").read_text(encoding="utf-8")
    assert "新身份模型项目 ⇒ board@8/protocol@5" in rules_doc
    assert "新项目 ⇒ board@7/protocol@4" not in rules_doc
    for name in ("board@7.yaml", "board@8.yaml"):
        data = yaml.safe_load(
            (REPO_ROOT / "docs/rules/contracts" / name).read_text(encoding="utf-8")
        )
        binding = data["contract_binding"]
        compat = data["compatibility"]
        assert binding["default_new_projects"] == "board@8/protocol@5", name
        assert compat["new_projects"] == "board@8/protocol@5", name
        assert "board@8/protocol@5" in binding["values"], name
