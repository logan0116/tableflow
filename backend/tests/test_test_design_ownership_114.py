"""114-AR：②灯归测试 Agent 的测试设计责任设计交付物校验。"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC = REPO_ROOT / "docs" / "product" / "next" / "2026-12-20-test-design-ownership-design.md"
DESIGN = REPO_ROOT / "docs" / "product" / "next" / "2026-12-20-role-state-redesign-design.md"


def _text() -> str:
    assert DOC.is_file(), f"测试设计责任文档不存在：{DOC}"
    return DOC.read_text(encoding="utf-8")


def test_design_covers_six_lights_and_version_test_responsibility():
    text = _text()
    for heading in (
        "## 2. 六灯责任表",
        "## 3. 版本测试责任",
        "## 4. ②的输入与输出",
        "## 5. 用例清单与生命周期",
        "## 6. 技能与命令口径",
        "## 7. 服务端校验点与数据字段",
        "## 9. 现行规则影响清单",
        "## 10. 115/116 拆分与验收要点",
    ):
        assert heading in text, f"缺少章节：{heading}"
    assert "①版本需求设计、③开发、④开发验收归开发 Agent" in text
    assert "②测试设计、⑤测试、⑥测试验收归测试 Agent" in text
    assert "默认绑定" in text and "多测试 Agent 显式选版" in text
    assert "②⑤⑥必须由同一有效测试 Agent 完成" in text
    assert "更换测试 Agent 必须将 `测试设计` 退回 `todo`" in text


def test_design_defines_inputs_outputs_manifest_lifecycle_and_commands():
    text = _text()
    for token in (
        "不强制新增 `test-plan.md`",
        "用例库与版本清单是唯一必需设计真源",
        "测试 Agent 可创建/更新用例",
        "开发 Agent 对用例库和版本清单只读",
        "④通过时闭合 `版本.用例清单` 并冻结",
        "⑤发现漏测",
        "移除跨角色 `--to 2/--to 4`",
        "`tf-test-plan`",
        "`tf-test-implement`",
        "`--to 2` 仅表示测试域⑤⑥连续编排",
        "未建立有效测试责任时拒绝推进②",
    ):
        assert token in text, f"设计缺少关键口径：{token}"


def test_design_matches_110_decisions_and_115_116_split():
    text = _text()
    design = DESIGN.read_text(encoding="utf-8")
    for marker in ("D5", "D6", "D7", "D8"):
        assert f"| {marker} |" in text or marker in text
    assert "D5–D8" in design or "D5-D8" in design or "D5–D8" in text
    assert "`115-AR`" in text and "`116-AR`" in text
    assert "R-PLAN-004" in text and "R-STAGE-018" in text and "R-TEST-001" in text
    assert "R-LIFE-001" in text and "R-VER-005" in text


def test_design_is_finalized_without_pending_markers():
    text = _text()
    assert "已定稿" in text
    for forbidden in ("草案", "建议", "待定", "待确认", "TBD", "TODO", "如确认"):
        assert forbidden not in text, f"定稿文档仍含未决标记：{forbidden}"
