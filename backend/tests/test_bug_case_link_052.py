"""052：缺陷与验证用例关联的纳入链路。

覆盖 `_include_bug_cases` 的三个关键分支：本版无缺陷、缺陷表无字段、缺陷缺用例。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_PLAN = REPO_ROOT / "skills" / "tf-test-plan" / "scripts"
if str(TEST_PLAN) not in sys.path:
    sys.path.insert(0, str(TEST_PLAN))

import tf_test_plan  # noqa: E402


class StubReport:
    def __init__(self) -> None:
        self.checks: list[tuple] = []
        self.writes: list[tuple] = []
        self.notes: list[tuple] = []

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append((name, ok, detail))

    def write(self, *args, **kwargs) -> None:
        self.writes.append(args)

    def note(self, key: str, value) -> None:
        self.notes.append((key, value))

    def count(self, **kwargs) -> None:
        pass


class StubBugTable:
    def __init__(self, has_field: bool, values: dict[str, list[str]]):
        self.has_field = has_field
        self.values = values

    def require(self, fields) -> None:
        pass

    def fid(self, name: str, required: bool = True):
        if name in ("验证用例", "关联用例"):
            return "tf-b-cases" if self.has_field else None
        return "stub:" + name

    def value(self, row_id: str, name: str, default=None):
        if name in ("验证用例", "关联用例"):
            return self.values.get(row_id, [])
        return default


class StubVer:
    def __init__(self, bugs: list[str]):
        self.bugs = bugs

    def relation(self, row_id: str, name: str):
        if name == "关联的已知bug":
            return self.bugs
        if name == "测试用例":
            return []
        return []

    def fid(self, name: str, required: bool = True):
        return "stub:" + name


class StubClient:
    def __init__(self, bug_table):
        self.bug_table = bug_table

    def table(self, name: str):
        if name == "bug":
            return self.bug_table
        raise AssertionError(f"未预期的表：{name}")


class Args:
    def __init__(self, version: str = "v1.1.2", dry_run: bool = False):
        self.version = version
        self.dry_run = dry_run


def test_no_bug_is_fine() -> None:
    """版本没挂缺陷时，缺陷用例纳入不做事。"""
    report = StubReport()
    tf_test_plan._include_bug_cases(Args(), report, StubClient(StubBugTable(True, {})), StubVer([]))
    assert report.writes == []
    assert any(name == "缺陷验证用例" and ok for name, ok, _ in report.checks)


def test_field_missing_fails() -> None:
    """063：缺陷表没有任何用例关联字段时失败，不再静默跳过（静默等于缺陷没人验）。"""
    report = StubReport()
    with pytest.raises(tf_test_plan.SkillFailure) as exc:
        tf_test_plan._include_bug_cases(
            Args(), report, StubClient(StubBugTable(False, {})), StubVer(["BUG-01"])
        )
    assert "关联用例" in str(exc.value)


def test_bug_without_case_fails() -> None:
    """052-US2-AS2：缺陷没有关联用例时，测试设计失败并指名该缺陷。"""
    report = StubReport()
    with pytest.raises(tf_test_plan.SkillFailure) as exc:
        tf_test_plan._include_bug_cases(
            Args(), report, StubClient(StubBugTable(True, {"BUG-01": []})), StubVer(["BUG-01"])
        )
    assert "BUG-01" in str(exc.value)
    assert "关联用例" in str(exc.value)
