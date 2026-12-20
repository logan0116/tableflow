"""110-AR：TableFlow 简化改造总纲设计交付物校验。"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN = REPO_ROOT / "docs" / "product" / "next" / "2026-12-20-role-state-redesign-design.md"


def _text() -> str:
    assert DESIGN.is_file(), f"总纲设计文档不存在：{DESIGN}"
    return DESIGN.read_text(encoding="utf-8")


def test_design_covers_three_redesign_topics_and_boundaries():
    """R-DESIGN-001/002/003/004/005/006：三块目标模型、权限矩阵、六灯责任与流程边界齐备。"""
    text = _text()
    for heading in (
        "## 1. 目标与原则",
        "## 2. 目标对象模型",
        "## 3. 角色与动作权限边界",
        "### 3.2 动作权限矩阵",
        "## 4. 四步启动与凭据交付",
        "## 5. 六灯责任与测试设计归属",
        "### 5.1 六灯责任表",
        "### 5.4 清单生命周期",
        "### 5.5 技能与命令变化",
    ):
        assert heading in text, f"缺少章节：{heading}"
    # 目标对象与角色边界
    assert "开发 Agent" in text and "测试 Agent" in text
    assert "API Key" in text and "不再要求 device_id/entry_id" in text
    assert "开发不能取测试 Key" in text
    # 六灯责任
    assert "①版本需求设计、③开发、④开发验收归开发 Agent" in text
    assert "②测试设计、⑤测试、⑥测试验收归测试 Agent" in text
    # 清单与命令
    assert "不强制新增 `test-plan.md`" in text
    assert "移除跨角色 `--to 2/--to 4`" in text
    assert "清单由测试 Agent 维护、开发只读；④通过后闭合冻结" in text


def test_design_defines_dual_state_acceptance_and_cross_version_model():
    """R-DESIGN-007/008/009/010：双状态、双验收、bug 解决/关闭分离、跨版本与契约迁移。"""
    text = _text()
    for token in (
        "开发状态",
        "测试状态",
        "pending",
        "doing",
        "passed",
        "failed",
        "rejected",
        "dropped",
        "na",
        "bug 由开发解决、测试关闭",
        "只有测试 `passed` 才能置为“已关闭”",
        "跨版本",
        "显式顺延",
        "board@8",
        "protocol@5",
        "board@5/protocol@2",
        "board@6/protocol@3",
        "board@7/protocol@4",
        "旧项目只读兼容",
    ):
        assert token in text, f"设计缺少关键口径：{token}"
    for n in range(111, 121):
        assert f"`{n}-AR`" in text, f"拆分清单缺少 {n}-AR"


def test_decisions_d1_to_d12_are_confirmed_without_pending_markers():
    """R-DESIGN-003/007/009/010：决策清单完整确认，无待定/占位残留。"""
    text = _text()
    assert "已定稿" in text
    assert "已确认决策清单（D1–D12 按推荐）" in text
    for n in range(1, 13):
        assert f"| D{n} |" in text, f"决策清单缺少 D{n}"
    for forbidden in (
        "草案", "建议", "初版", "待确认", "待定", "TBD", "TODO",
        "如确认", "或 doing", "A/B",
    ):
        assert forbidden not in text, f"定稿文档仍含待定/草案标记：{forbidden}"


def test_design_references_product_requirements_and_split_dependencies():
    text = _text()
    assert "2026-12-20-redesign-requirements.md" in text
    assert "### 3.2 动作权限矩阵" in text
    assert "## 10. 后续需求拆分（111–120）" in text
    assert "`111-AR`" in text and "`120-AR`" in text
    assert "全链路技能/规则/文档/测试/追溯映射适配收口" in text
