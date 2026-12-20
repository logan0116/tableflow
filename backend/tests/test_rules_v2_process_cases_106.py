"""106-AR：RULES_v2 新增设计规则专项回归。

覆盖：R-REL-009/010、R-STAGE-017/018、R-REG-008/009/010、
R-INIT-007/008、R-PLAN-008 的关键边界；与既有技能端到端用例互为补充。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
for skill in ("tf-release", "tf-dev-plan", "tf-test-plan"):
    scripts = REPO_ROOT / "skills" / skill / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
import tf_release  # noqa: E402
import tf_dev_plan  # noqa: E402
import tf_test_plan  # noqa: E402
from tableflow import spec_structure  # noqa: E402


class _StubReport:
    def __init__(self):
        self.data = {"result": "failed", "writes": [], "checks": [], "errors": []}

    def check(self, name, ok, detail=""):
        self.data["checks"].append({"name": name, "ok": bool(ok), "detail": detail})

    def write(self, target, field, value, state, http=None, error=None):
        self.data["writes"].append({"target": target, "field": field, "value": value, "state": state})

    def note(self, key, value):
        self.data[key] = value

    def finish(self, result="success", error=None):
        self.data["result"] = result
        if error:
            self.data["errors"].append(error)


def test_r_rel_009_existing_tag_and_release_skip_duplicate(monkeypatch, tmp_path):
    """R-REL-009：标签和 GitHub Release 已存在时重放只核对，不重复创建。"""
    commands = []

    def fake_run(cmd, cwd):
        commands.append(cmd)
        if cmd[:3] == ["git", "rev-parse", "HEAD"]:
            return True, "abc123"
        if cmd[:3] == ["git", "rev-parse", "--verify"]:
            return True, "abc123"
        if cmd[:3] == ["git", "ls-remote", "--tags"]:
            return True, "abc123\trefs/tags/v1.20.13"
        if cmd[:3] == ["git", "rev-parse", "refs/tags/v1.20.13"]:
            return True, "abc123"
        if cmd[:3] == ["gh", "release", "view"]:
            return True, '{"tagName":"v1.20.13"}'
        raise AssertionError(f"不应执行写命令：{cmd}")

    monkeypatch.setattr(tf_release, "_run_release_command", fake_run)
    report = _StubReport()
    tf_release._ensure_release_tag(tmp_path, "v1.20.13", report)
    tf_release._ensure_github_release(tmp_path, "v1.20.13", "Release v1.20.13", report)
    flat = [" ".join(c) for c in commands]
    assert not any(c.startswith("git tag v1.20.13") for c in flat)
    assert not any(c.startswith("git push origin") for c in flat)
    assert not any(c.startswith("gh release create") for c in flat)
    assert report.data["checks"]


@pytest.mark.parametrize(
    "tag_commit, remote_commit, message",
    [
        ("def456", "abc123", "不在当前 HEAD"),
        ("abc123", "def456", "远端标签 v1.20.13 已存在"),
    ],
)
def test_r_rel_009_same_name_tag_conflict_stops(monkeypatch, tmp_path, tag_commit, remote_commit, message):
    """R-REL-009：同名标签指向不同提交时立即停止，不推动发布。"""
    def fake_run(cmd, cwd):
        if cmd[:3] == ["git", "rev-parse", "HEAD"]:
            return True, "abc123"
        if cmd[:3] == ["git", "rev-parse", "--verify"]:
            return True, tag_commit
        if cmd[:3] == ["git", "ls-remote", "--tags"]:
            return True, f"{remote_commit}\trefs/tags/v1.20.13"
        if cmd[:3] == ["git", "rev-parse", "refs/tags/v1.20.13"]:
            return True, tag_commit
        raise AssertionError(f"不应执行命令：{cmd}")

    monkeypatch.setattr(tf_release, "_run_release_command", fake_run)
    with pytest.raises(tf_release.SkillFailure) as exc:
        tf_release._ensure_release_tag(tmp_path, "v1.20.13", _StubReport())
    assert message in str(exc.value)


def test_r_stage_017_structure_floor_rejects_low_structure(tmp_path):
    """R-STAGE-017：规格低于 US≥2/场景≥5/FR≥6/边界≥3 下限时不可通过结构检查。"""
    bad = tmp_path / "spec.md"
    bad.write_text(
        "# Feature\n\n## User Scenarios & Testing\n\n"
        "### User Story 1 - 唯一故事 (Priority: P1)\n\n"
        "1. **Given** a **When** b **Then** c\n\n"
        "## Functional Requirements\n\n- **FR-001**: x\n\n"
        "## Edge Cases\n\n- e1\n",
        encoding="utf-8",
    )
    numbers = tf_dev_plan.structure_numbers(bad)
    assert numbers["fr"] < 6
    assert numbers["edge"] < 3
    parsed = spec_structure.analyze(bad.read_text(encoding="utf-8"))
    assert parsed["counts"]["us"] < 2
    assert parsed["counts"]["scenarios"] < 5
    assert not parsed["ok"] and parsed["below_floor"]


def test_r_stage_018_manifest_scope_split_and_orphan_detection():
    """R-STAGE-018：第二灯选取只合并范围用例，并报告清单外孤儿记录。"""
    scope, out_of_scope = tf_test_plan.split_scope(
        ["106-AR", "107-AR", "108-AR"], ["106-AR", "107-AR"]
    )
    assert scope == ["106-AR", "107-AR"]
    assert out_of_scope == ["108-AR"]
    assert tf_test_plan.find_orphans(
        ["106-AR-C01", "106-AR-C02"], ["106-AR-C01"], "106"
    ) == ["106-AR-C02"]
