"""090：tf-test-implement --select 与受管run准备的技能级单测。"""

from __future__ import annotations

import sys
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL = REPO_ROOT / "skills" / "tf-test-implement" / "scripts"
if str(SKILL) not in sys.path:
    sys.path.insert(0, str(SKILL))
import tf_test_implement as skill  # noqa: E402

VERSION = "v1.20.11"


class _StubReport:
    def __init__(self) -> None:
        self.checks: list[tuple] = []
        self.notes: list[tuple] = []
        self.writes: list[tuple] = []
        self.result = None

    def check(self, name, ok, detail=""):
        self.checks.append((name, ok, detail))

    def note(self, name, value):
        self.notes.append((name, value))

    def write(self, *args):
        self.writes.append(args)

    def finish(self, result="success", error=None):
        self.result = result


class _StubVer:
    def __init__(self, *, nodes_done=4, runs=None, manifest=None):
        names = ("版本号", "发布状态", "版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收",
                 "用例清单", "测试用例")
        self.fields = {name: name for name in names}
        self.values = {
            "版本号": VERSION, "发布状态": "planned",
            "版本需求设计": "done" if nodes_done >= 1 else "todo",
            "测试设计": "done" if nodes_done >= 2 else "todo",
            "开发": "done" if nodes_done >= 3 else "todo",
            "开发验收": "done" if nodes_done >= 4 else "todo",
            "测试": "todo", "测试验收": "todo",
        }
        self.runs = runs or []
        self.manifest = manifest or []
        self.values["测试用例"] = self.runs
        self.values["用例清单"] = self.manifest

    def require(self, names):
        for name in names:
            if name not in self.fields:
                raise AssertionError(f"missing field {name}")

    def row_exists(self, row_id):
        return row_id == VERSION

    def value(self, row_id, name, default=None):
        return self.values.get(name, default)

    def fid(self, name, required=True):
        return self.fields.get(name)

    def relation(self, row_id, name):
        if name == "测试用例":
            return list(self.runs)
        if name == "用例清单":
            return list(self.manifest)
        return []


class _StubClient:
    project = "proj"

    def __init__(self, ver, *, view=None, payload=None):
        self.ver = ver
        self.view = view
        self.payload = payload or {}
        self.calls: list[tuple] = []
        self.refresh = False

    def table(self, name, refresh=False):
        if name == "ver" and refresh:
            self.ver.runs = list(self.payload.get("runs") or self.ver.runs)
            self.ver.values["测试用例"] = self.ver.runs
            self.refresh = True
        return self.ver

    def get(self, path):
        if self.view is None:
            raise skill.SkillFailure("no init view")
        return self.view

    def _request(self, method, path, body):
        self.calls.append((method, path, body))
        return {"state": "success", "http": 200, "payload": {"result": "success", **self.payload}}


def _args(**over):
    base = dict(
        version=VERSION, select=False, case=[], all_pending=False, result=None,
        evidence=None, executor=None, note=None, at=None, dry_run=False, apply=True,
        agent="agent-test", no_stage=False,
    )
    base.update(over)
    return types.SimpleNamespace(**base)


def test_select_mode_calls_domain_command() -> None:
    report = _StubReport()
    client = _StubClient(_StubVer(), payload={"test_agent": "agent-test", "test_entry": "e-test", "revision": 2})
    skill._select_version(client, _args(select=True), report)
    assert client.calls == [("POST", "/api/agent/projects/proj/versions/v1.20.11/test-agent", {})]
    assert report.result == "success"
    assert any(ok for _name, ok, _detail in report.checks)


def test_select_mode_dry_run_writes_nothing() -> None:
    report = _StubReport()
    client = _StubClient(_StubVer())
    skill._select_version(client, _args(select=True, dry_run=True), report)
    assert client.calls == []
    assert report.result == "success"


def test_select_mode_rejects_pre_rollout_and_conflicting_args() -> None:
    report = _StubReport()
    client = _StubClient(_StubVer(nodes_done=3))
    try:
        skill._select_version(client, _args(select=True), report)
        assert False, "expected failure"
    except skill.SkillFailure as exc:
        assert "前四灯" in str(exc)
    client = _StubClient(_StubVer())
    try:
        skill._select_version(client, _args(select=True, case=["C"]), report)
        assert False, "expected failure"
    except skill.SkillFailure as exc:
        assert "--select" in str(exc)


def test_prepare_managed_runs_calls_test_runs_and_uses_refreshed_version() -> None:
    report = _StubReport()
    ver = _StubVer(runs=[], manifest=["CASE-1"])
    view = {"initialized": True, "managed_pilot": True,
            "versions": {VERSION: {"test_agent": "agent-test", "status": "effective"}}}
    payload = {"manifest": ["CASE-1"], "runs": [f"{VERSION}--CASE-1"],
               "created_runs": [f"{VERSION}--CASE-1"], "extra_runs": []}
    client = _StubClient(ver, view=view, payload=payload)
    result = skill._prepare_managed_test_runs(client, _args(), report, ver)
    assert client.calls == [("POST", "/api/agent/projects/proj/versions/v1.20.11/test-runs", {})]
    assert client.refresh is True
    assert result.runs == [f"{VERSION}--CASE-1"]


def test_prepare_managed_requires_selected_test_agent() -> None:
    report = _StubReport()
    ver = _StubVer(runs=[], manifest=["CASE-1"])
    view = {"initialized": True, "managed_pilot": True,
            "versions": {VERSION: {"test_agent": None, "status": "dev_ready"}}}
    client = _StubClient(ver, view=view)
    try:
        skill._prepare_managed_test_runs(client, _args(), report, ver)
        assert False, "expected failure"
    except skill.SkillFailure as exc:
        assert "--select" in str(exc)
    assert client.calls == []


class _MigratedIdentityClient:
    project = "proj"

    def get(self, path):
        if path.endswith("/identity"):
            return {"identity_model": True, "contract": "board@8/protocol@5"}
        return {
            "initialized": True,
            "managed_pilot": True,
            "versions": {
                VERSION: {"test_agent": "agent-test", "status": "incomplete"},
            },
        }


def test_managed_version_view_prefers_identity_for_migrated_project() -> None:
    view = skill._managed_version_view(_MigratedIdentityClient(), _StubReport())
    assert view is not None
    assert view.get("identity_model") is True
