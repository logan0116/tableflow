"""049：开发验收改为 speckit 流程完备审查。

覆盖 `stage_problems`（八阶段状态）与 `artifact_problems`（产物/勾选/结构）两个纯函数，
以及「不跑单测」这一边界（源码不引入 subprocess）。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_CHECK = REPO_ROOT / "skills" / "tf-dev-check" / "scripts"
if str(DEV_CHECK) not in sys.path:
    sys.path.insert(0, str(DEV_CHECK))

import tf_dev_check  # noqa: E402


class StubIndep:
    """只提供 value(row_id, name) 的最小替身。"""

    def __init__(self, values: dict[str, str]):
        self.values = values

    def value(self, row_id: str, name: str, default=None):
        return self.values.get(name, default)


class StubReport:
    def __init__(self) -> None:
        self.checks: list[dict] = []

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append({"name": name, "ok": ok, "detail": detail})


def _all_done() -> dict[str, str]:
    return {field: "done" for field in tf_dev_check.STAGE_FIELDS.values()} | {"规格目录": "specs/049-x"}


def _write_spec(root: Path, *, us: int = 2, scen: int = 5, fr: int = 6, edge: int = 3) -> Path:
    base = root / "specs" / "049-x"
    base.mkdir(parents=True, exist_ok=True)
    lines = ["# Spec", "", "## User Scenarios & Testing", ""]
    for story in range(1, us + 1):
        lines.append(f"### User Story {story} - 场景块 {story} (Priority: P1)")
        lines.append("")
    lines.append("## Requirements")
    lines.append("")
    lines.append("### Functional Requirements")
    lines.append("")
    for index in range(1, fr + 1):
        lines.append(f"- **FR-{index:03d}**: 要求 {index}")
    lines.append("")
    lines.append("## Edge Cases")
    lines.append("")
    for index in range(1, edge + 1):
        lines.append(f"- 边界 {index}")
    lines.append("")
    (base / "spec.md").write_text("\n".join(lines), encoding="utf-8")
    (base / "plan.md").write_text("# 计划\n\n内容\n", encoding="utf-8")
    (base / "tasks.md").write_text("- [x] T001 完成｜证据：tests/a.py\n", encoding="utf-8")
    # 场景行单独补齐到指定条数，格式与 SCENARIO_RE 一致
    scenario_lines = []
    for index in range(1, scen + 1):
        scenario_lines.append(f"{index}. **Given** 前提{index} **When** 操作{index} **Then** 结果{index}")
    text = (base / "spec.md").read_text(encoding="utf-8")
    (base / "spec.md").write_text(
        text.replace("## Requirements", "\n".join(scenario_lines) + "\n\n## Requirements", 1),
        encoding="utf-8",
    )
    return base


def test_stages_all_done_pass() -> None:
    report = StubReport()
    problems = tf_dev_check.stage_problems(StubIndep(_all_done()), "049-AR", report)
    assert problems == []


def test_stage_todo_blocks() -> None:
    values = _all_done() | {"speckit-plan状态": "todo"}
    report = StubReport()
    problems = tf_dev_check.stage_problems(StubIndep(values), "049-AR", report)
    assert len(problems) == 1
    assert "plan" in problems[0]


def test_stage_na_allowed_but_not_implement() -> None:
    values = _all_done() | {"speckit-constitution状态": "na"}
    report = StubReport()
    assert tf_dev_check.stage_problems(StubIndep(values), "049-AR", report) == []

    values = _all_done() | {"speckit-implement状态": "na"}
    report = StubReport()
    problems = tf_dev_check.stage_problems(StubIndep(values), "049-AR", report)
    assert len(problems) == 1
    assert "implement" in problems[0]


def test_missing_plan_file_blocks(tmp_path: Path) -> None:
    base = _write_spec(tmp_path)
    (base / "plan.md").unlink()
    report = StubReport()
    problems = tf_dev_check.artifact_problems(tmp_path, StubIndep(_all_done()), "049-AR", report)
    assert any("plan.md" in item for item in problems)


def test_unchecked_tasks_block(tmp_path: Path) -> None:
    base = _write_spec(tmp_path)
    (base / "tasks.md").write_text("- [x] T001 完成｜证据：tests/a.py\n- [ ] T002 未完成｜证据：\n", encoding="utf-8")
    report = StubReport()
    problems = tf_dev_check.artifact_problems(tmp_path, StubIndep(_all_done()), "049-AR", report)
    assert any("未勾选" in item for item in problems)


def test_structure_below_floor_blocks(tmp_path: Path) -> None:
    base = _write_spec(tmp_path, us=1, scen=4, fr=3, edge=1)
    report = StubReport()
    problems = tf_dev_check.artifact_problems(tmp_path, StubIndep(_all_done()), "049-AR", report)
    assert any("结构未达下限" in item for item in problems)


def test_complete_artifacts_pass(tmp_path: Path) -> None:
    _write_spec(tmp_path)
    report = StubReport()
    problems = tf_dev_check.artifact_problems(tmp_path, StubIndep(_all_done()), "049-AR", report)
    assert problems == []


def test_dev_check_does_not_run_tests() -> None:
    """049-US3：开发验收不执行任何测试命令。"""
    source = (DEV_CHECK / "tf_dev_check.py").read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "pytest" not in source
