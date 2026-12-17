"""084：tf-dev-plan 向已有版本追加需求/历史bug（v1.20.5 场景4）。"""

from __future__ import annotations

import json

import pytest
from test_skill_e2e_083 import PROJECT
from test_skill_tf_dev_plan_083 import (
    ADMIN_TOKEN,
    _board_data,
    _request,
    _rows,
    _run,
    _setup,
    _version,
    running_board,
)


def _fields(base: str, table_id: str) -> dict[str, str]:
    code, table = _request(base, "GET", f"/api/tables/{table_id}/table")
    assert code == 200, table
    return {f["name"]: f["id"] for f in table["fields"]}


def _create_requirement(base: str, key: str, req_id: str, spec_dir: str = "specs/083-version-creation/") -> None:
    fields = _fields(base, "tf-indep")
    code, resp = _request(base, "POST", f"/api/agent/tables/tf-indep/rows/{req_id}", {
        "values": {
            fields["编号"]: req_id,
            fields["条款"]: "场景4测试需求",
            fields["规格目录"]: spec_dir,
            fields["speckit-implement状态"]: "todo",
            fields["验收状态"]: "pending",
        },
    }, key)
    assert code == 200, resp


def _create_bug(base: str, key: str, bug_id: str, found: str, status: str = "open") -> None:
    fields = _fields(base, "tf-bug")
    code, resp = _request(base, "POST", f"/api/agent/tables/tf-bug/rows/{bug_id}", {
        "values": {
            fields["编号"]: bug_id,
            fields["标题"]: "历史缺陷",
            fields["状态"]: status,
            fields["严重度"]: "major",
            fields["来源"]: "manual",
            fields["发现版本号"]: [found],
            fields["证据"]: "复现证据",
        },
    }, key)
    assert code == 200, resp


def test_dev_plan_appends_historical_bug_and_repushes_light1(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        key = _setup(base, db)
        # 准备历史版本与目标版本；目标版本先带需求完成第一灯
        for vid in ("v1.20.4", "v1.20.5"):
            code, report, raw = _run(base, key["key"], "--version", vid)
            assert code == 0, raw
        _create_requirement(base, key["key"], "084-REQ")
        code, report, raw = _run(
            base, key["key"], "--version", "v1.20.5", "--requirement", "084-REQ", "--apply"
        )
        assert code == 0, raw
        _create_bug(base, key["key"], "BUG-084-1", "v1.20.4")
        code, report, raw = _run(
            base, key["key"], "--version", "v1.20.5", "--bug", "BUG-084-1", "--apply"
        )
        assert code == 0, raw
        assert report["scope_append"]["changed"] is True
        assert report["scope_append"]["added"] == {"requirements": [], "bugs": ["BUG-084-1"]}
        row = _version(base, "v1.20.5")
        assert row["关联的已知bug"] == ["BUG-084-1"]
        assert row["版本需求设计"] == "done"
        assert all(row[name] == "todo" for name in ("测试设计", "开发", "开发验收", "测试", "测试验收"))
        # 幂等重试：不重复退灯
        code, report, raw = _run(
            base, key["key"], "--version", "v1.20.5", "--bug", "BUG-084-1", "--apply"
        )
        assert code == 0, raw
        assert report["scope_append"]["changed"] is False
        assert _version(base, "v1.20.5")["版本需求设计"] == "done"
        assert _version(base, "v1.20.5")["关联的已知bug"] == ["BUG-084-1"]


def test_dev_plan_appends_new_requirement_with_register_confirmation(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        key = _setup(base, db)
        code, report, raw = _run(base, key["key"], "--version", "v1.20.6")
        assert code == 0, raw
        item = {
            "type": "requirement",
            "clause": "场景4新增需求",
            "id": "084-NEW",
            "dir": "specs/084-version-scope-append/",
        }
        args = ["--version", "v1.20.6", "--new-requirement", json.dumps(item, ensure_ascii=False)]
        code, report, raw = _run(base, key["key"], *args)
        assert code == 0, raw
        reg = report.get("registration") or {}
        assert reg.get("confirmation_id")
        # 只预览：不登记、不追加、不退灯
        assert _version(base, "v1.20.6")["独立需求管理"] == []
        assert "084-NEW" not in _rows(base, "tf-indep")
        code, report, raw = _run(
            base, key["key"], *args, "--apply", "--confirm", reg["confirmation_id"]
        )
        assert code == 0, raw
        assert report["scope_append"]["changed"] is True
        row = _version(base, "v1.20.6")
        assert row["独立需求管理"] == ["084-NEW"]
        assert row["版本需求设计"] == "done"
        assert "084-NEW" in _rows(base, "tf-indep")


def test_append_keeps_scope_and_reset_when_light1_fails(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        key = _setup(base, db)
        # 目标版本先带合格需求完成第一灯
        code, report, raw = _run(base, key["key"], "--version", "v1.20.7")
        assert code == 0, raw
        _create_requirement(base, key["key"], "GOOD-REQ", "specs/083-version-creation/")
        code, report, raw = _run(
            base, key["key"], "--version", "v1.20.7", "--requirement", "GOOD-REQ", "--apply"
        )
        assert code == 0, raw
        # 追加一个规格目录不存在的需求：后端追加成功并退灯，第一灯校验失败
        _create_requirement(base, key["key"], "BAD-REQ", "specs/does-not-exist/")
        code, report, raw = _run(
            base, key["key"], "--version", "v1.20.7", "--requirement", "BAD-REQ", "--apply"
        )
        assert code != 0, raw
        assert report["scope_append"]["changed"] is True
        row = _version(base, "v1.20.7")
        assert sorted(row["独立需求管理"]) == ["BAD-REQ", "GOOD-REQ"]
        assert row["版本需求设计"] == "todo"
        assert all(row[name] == "todo" for name in ("测试设计", "开发", "开发验收", "测试", "测试验收"))
        # 再重试同一追加：全部已挂接，不重复退灯
        code, report, raw = _run(
            base, key["key"], "--version", "v1.20.7", "--requirement", "BAD-REQ", "--apply"
        )
        assert code != 0, raw
        assert report["scope_append"]["changed"] is False
        assert _version(base, "v1.20.7")["版本需求设计"] == "todo"


@pytest.fixture(autouse=True)
def _admin_env(monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN_TOKEN)
