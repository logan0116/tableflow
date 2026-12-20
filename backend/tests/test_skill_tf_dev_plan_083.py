"""083：tf-dev-plan 创建版本端到端（v1.20.4 场景3）。

覆盖规则：R-STAGE-017（106-AR 专项证据）。"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import pytest
ADMIN_TOKEN = "admin-init-test-token"
from test_skill_e2e_083 import PROJECT, REPO_ROOT, run_skill, running_board

from tableflow import auth
from tableflow.db import connect_write
from tableflow.seed import write_seed

STAGES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


def _load_template():
    spec = importlib.util.spec_from_file_location(
        "template_board5_plan083", REPO_ROOT / "data" / "template_board5.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _board_data() -> dict:
    template = _load_template()
    tables = []
    for table in template.build_tables("tf", "tf"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options, "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append({
            "id": table["id"], "name": table["name"], "order": table["order"],
            "kind": table.get("kind", "board"), "fields": fields, "rows": [],
        })
    return {"projects": [{"id": PROJECT, "name": "083 技能", "tables": tables}]}


def _request(base: str, method: str, path: str, body: dict | None = None, key: str | None = None, admin: bool = False):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("X-API-Key", key)
    if admin:
        req.add_header("X-Admin-Token", os.environ.get("TABLEFLOW_ADMIN_TOKEN", ""))
    req.add_header("X-Agent-Id", "agent-dev")
    req.add_header("X-Origin", "agent")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"error": raw[:300]}
        return exc.code, payload


def _issue(db: Path, label: str, subject: str) -> dict:
    conn = connect_write(db)
    try:
        rec, raw = auth.issue_key(conn, label, subject_id=subject, project_id=PROJECT, scope=["init"])
        return {"id": rec["id"], "key": raw}
    finally:
        conn.close()


def _setup(base: str, db: Path) -> dict:
    key = _issue(db, "agent-dev-083", "agent-dev")
    payload = {
        "agents": [
            {"id": "agent-dev", "name": "开发Agent", "role": "dev", "capabilities": ["dev"], "device_id": "dev-local"},
            {"id": "agent-test", "name": "测试Agent", "role": "test", "capabilities": ["test"], "device_id": "dev-local"},
        ],
        "devices": [{"id": "dev-local", "name": "本机"}],
        "entries": [
            {"id": "e-dev", "device_id": "dev-local", "agent_id": "agent-dev",
             "receive_mode": "manual", "credential_ref": key["id"], "capabilities": ["dev"]},
        ],
        "isolation": [],
        "managed_pilot": True,
    }
    code, resp = _request(base, "POST", f"/api/agent/projects/{PROJECT}/init/project", payload, admin=True)
    assert code == 200, resp
    code, resp = _request(base, "POST", f"/api/agent/projects/{PROJECT}/init/connectivity", {"entry_id": "e-dev"}, key["key"])
    assert code == 200, resp
    return key


def _version(base: str, version: str) -> dict | None:
    code, table = _request(base, "GET", "/api/tables/tf-ver/table")
    assert code == 200, table
    fields = {f["name"]: f["id"] for f in table["fields"]}
    row = next((r for r in table["rows"] if r["id"] == version), None)
    if row is None:
        return None
    return {name: row["values"].get(fid) for name, fid in fields.items()}


def _rows(base: str, table_id: str) -> dict:
    code, table = _request(base, "GET", f"/api/tables/{table_id}/table")
    assert code == 200, table
    return {row["id"]: row["values"] for row in table["rows"]}


def _run(base: str, key: str, *args: str):
    import os

    os.environ["TF_API_KEY"] = key
    try:
        return run_skill("tf-dev-plan", list(args), base=base)
    finally:
        os.environ.pop("TF_API_KEY", None)


def test_dev_plan_creates_empty_version_and_prompts_for_missing_version(tmp_path, monkeypatch) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        key = _setup(base, db)
        code, report, raw = _run(base, key["key"], "--version", "v1.20.4")
        assert code == 0, raw
        assert report and report["result"] == "success"
        row = _version(base, "v1.20.4")
        assert row is not None and row["发布状态"] == "planned"
        assert all(row[name] == "todo" for name in STAGES)
        assert row["独立需求管理"] == [] and row["关联的已知bug"] == []
        code, report, raw = _run(base, key["key"])
        assert code != 0, raw
        assert "请先向用户确认版本号" in raw
        assert _version(base, "v1.20.5") is None


def test_dev_plan_new_requirement_uses_register_and_advances_light1(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        key = _setup(base, db)
        item = {
            "type": "requirement",
            "clause": "新需求：v1.20.4 版本创建",
            "id": "083-REQ",
            "dir": "specs/083-version-creation/",
        }
        args = ["--version", "v1.20.4", "--new-requirement", json.dumps(item, ensure_ascii=False)]
        code, report, raw = _run(base, key["key"], *args)
        assert code == 0, raw
        assert report and report["result"] == "success"
        reg = report.get("registration") or {}
        assert reg.get("confirmation_id")
        assert _version(base, "v1.20.4") is None  # 新需求先经 register 确认，版本此时未建
        assert _rows(base, "tf-indep") == {}
        code, report, raw = _run(
            base, key["key"], *args, "--apply", "--confirm", reg["confirmation_id"]
        )
        assert code == 0, raw
        assert report and report["result"] == "success"
        row = _version(base, "v1.20.4")
        assert row is not None
        assert row["独立需求管理"] == ["083-REQ"]
        assert row["版本需求设计"] == "done"
        assert "083-REQ" in _rows(base, "tf-indep")


def test_dev_plan_existing_version_unknown_bug_rejected(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        key = _setup(base, db)
        code, report, raw = _run(base, key["key"], "--version", "v1.20.4")
        assert code == 0, raw
        code, report, raw = _run(base, key["key"], "--version", "v1.20.4", "--bug", "BUG-1")
        assert code != 0, raw
        assert "追加范围失败" in raw and "缺陷不存在" in raw


@pytest.fixture(autouse=True)
def _admin_env(monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN_TOKEN)
