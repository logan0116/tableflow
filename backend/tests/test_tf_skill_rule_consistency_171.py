"""171-AR：tf 技能与现行规则一致性修复回归。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml
from fastapi.testclient import TestClient

from tableflow import work_flow
from tableflow.app import app
from tableflow.db import connect_write, init_schema
from tableflow.errors import WriteError
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
ADMIN = "admin-171"
PERM = (ROOT / "skills" / "tf-dev-plan" / "SKILL.md")
IMPL = (ROOT / "skills" / "tf-dev-implement" / "SKILL.md")


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _init_identity(client: TestClient, project: str, agents: list[dict]) -> dict:
    resp = client.post(
        f"/api/admin/projects/{project}/identity/init",
        json={"name": f"171 {project}", "agents": agents},
        headers={"X-Admin-Token": ADMIN},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    items = data["keys"]
    result = {item["role"]: item for item in items}
    result["_all"] = items
    names = {a["id"]: a.get("name") for a in data.get("agents", [])}
    result["_by_name"] = {names.get(item.get("agent_id"), item.get("agent_id")): item for item in items}
    return result


def _create_version(client: TestClient, project: str, version: str, dev_key: str):
    return client.post(
        f"/api/agent/projects/{project}/versions",
        json={"version": version},
        headers={"X-API-Key": dev_key, "X-Origin": "agent"},
    )


def _work_next(client: TestClient, project: str, key: str):
    return client.get(
        f"/api/agent/v3/projects/{project}/work/next",
        headers={"X-API-Key": key, "X-Origin": "agent"},
    )


def _db_rows(db: Path, sql: str, params: tuple = ()):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def test_171_rules_mapping_and_skill_docs_consistent() -> None:
    scope_path = ROOT / "docs/rules/current/platform/scope.yaml"
    scope = yaml.safe_load(scope_path.read_text(encoding="utf-8"))
    ids = [rule["id"] for rule in scope]
    assert ids == [f"R-SCOPE-128-{i:03d}" for i in range(1, 9)]
    rule_map = yaml.safe_load((ROOT / "docs/proposals/rules-id-map.yaml").read_text(encoding="utf-8"))
    mapped = {item["id"]: item for item in rule_map["rules"]}
    for rule_id in ids:
        assert rule_id in mapped, rule_id
        assert mapped[rule_id]["target"] == "platform/scope.yaml"
        assert mapped[rule_id]["design_refs"]
    assert mapped["R-PLAN-008"]["design_refs"]
    rules_doc = (ROOT / "docs/RULES.md").read_text(encoding="utf-8")
    for rule_id in ids + ["R-PLAN-008", "R-INIT-001", "R-INIT-004", "R-INIT-005",
                          "R-INIT-006", "R-INIT-008", "R-TEST-001", "R-TEST-003"]:
        assert rule_id in rules_doc, rule_id
    plan_rules = {r["id"]: r for r in yaml.safe_load(
        (ROOT / "docs/rules/current/process/plan.yaml").read_text(encoding="utf-8"))}
    plan8 = plan_rules["R-PLAN-008"]["statement"]
    assert "board@8/protocol@5" in plan8 and "旧契约" in plan8
    assert "dev_entry=None" in plan8 and "W-first-" in plan8
    assert "仅按有效 API Key" in plan8
    init_rules = {r["id"]: r for r in yaml.safe_load(
        (ROOT / "docs/rules/current/process/init.yaml").read_text(encoding="utf-8"))}
    for rid in ("R-INIT-001", "R-INIT-004", "R-INIT-005", "R-INIT-006", "R-INIT-008"):
        assert "身份模型" in init_rules[rid]["statement"] or "identity" in init_rules[rid]["statement"], rid
        assert "旧契约" in init_rules[rid]["statement"] or "legacy" in init_rules[rid]["statement"], rid
    test1 = next(r for r in yaml.safe_load(
        (ROOT / "docs/rules/current/process/test.yaml").read_text(encoding="utf-8"))
        if r["id"] == "R-TEST-001")["statement"]
    assert "唯一 active 测试 Agent" in test1 and "status=effective" in test1
    assert "不读取旧" in test1 and "拒绝换人覆盖" in test1
    readme = (ROOT / "docs/rules/README.md").read_text(encoding="utf-8")
    assert "protocol@5.md" in readme and "protocol@4.md`（新项目）" not in readme

    plan_md = PERM.read_text(encoding="utf-8")
    assert "`测试用例` 至少一项非空" not in plan_md
    assert "或已收录的 `测试用例` 界定" not in plan_md
    assert "仅 `测试用例`/runs 不构成范围" in plan_md
    assert "唯一 active 测试 Agent 默认绑定" in plan_md
    assert "不碰 `dep`/`case`/`run`/`bug`" not in IMPL.read_text(encoding="utf-8")
    assert "不处理依赖需求" not in IMPL.read_text(encoding="utf-8")
    assert "读/写 `版本管理`/`独立规格需求`/`依赖需求`/`缺陷`" in IMPL.read_text(encoding="utf-8")
    plan_py = (ROOT / "skills/tf-dev-plan/scripts/tf_dev_plan.py").read_text(encoding="utf-8")
    assert "已收录用例界定" not in plan_py
    assert "``ver``/``indep``/``dep``/``bug``" in plan_py

    skill_files = list((ROOT / "skills").glob("tf-*/SKILL.md")) + list(
        (ROOT / "skills").glob("tf-*/scripts/*.py"))
    for path in skill_files:
        text = path.read_text(encoding="utf-8")
        assert "tf-init version" not in text, path
        assert "tf-update" not in text, path
    init_md = (ROOT / "skills/tf-init/SKILL.md").read_text(encoding="utf-8")
    assert "旧契约 `onboard`" in init_md and "身份模型 init" in init_md
    work_md = (ROOT / "skills/tf-work/SKILL.md").read_text(encoding="utf-8")
    assert "tf-dev-plan" in work_md and "W-first-<project>-<version>" in work_md
    work_py = (ROOT / "skills/tf-work/scripts/tf_work.py").read_text(encoding="utf-8")
    assert "请先由 tf-dev-plan 创建版本" in work_py
    test_plan_md = (ROOT / "skills/tf-test-plan/SKILL.md").read_text(encoding="utf-8")
    assert "源版清单为空时按 R-STAGE-018 回退" in test_plan_md
    assert "不读取旧 `project_inits` 设备/入口/联测作为阻断" in test_plan_md
    test_check_md = (ROOT / "skills/tf-test-check/SKILL.md").read_text(encoding="utf-8")
    assert "以只读有效范围视图校验缺陷对象测试状态闭环" in test_check_md
    assert "dry-run 与 apply" in test_check_md
    dev_check_md = (ROOT / "skills/tf-dev-check/SKILL.md").read_text(encoding="utf-8")
    assert "不因遗留旧 `managed_pilot` 自动封版" in dev_check_md and "显式 `--seal`" in dev_check_md
    dev_check_script = (ROOT / "skills/tf-dev-check/scripts/tf_dev_check.py").read_text(encoding="utf-8")
    assert "读/写 ``ver``/``indep``/``dep``/``bug``/``case``" in dev_check_script
    assert "身份模型/迁移 board@8 即使遗留 managed_pilot=true 也需显式指定" in dev_check_script


def test_171_identity_version_create_initial_work_next_claim_idempotent_and_rollback(tmp_path, monkeypatch) -> None:
    db = tmp_path / "identity-171.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    project = "p171-id"
    with TestClient(app) as client:
        keys = _init_identity(client, project, [
            {"name": "开发", "role": "dev"}, {"name": "测试", "role": "test"},
        ])
        resp = _create_version(client, project, "v1.0.0", keys["dev"]["api_key"])
        assert resp.status_code == 200, resp.text
        assert resp.json()["dev_agent"] == keys["dev"]["agent_id"]
        assert resp.json()["dev_entry"] is None
        delegation = _db_rows(
            db,
            "SELECT * FROM version_delegations WHERE project_id=? AND version_id=?",
            (project, "v1.0.0"),
        )[0]
        assert delegation["dev_entry"] is None and delegation["test_entry"] is None
        assert delegation["test_agent"] == keys["test"]["agent_id"]
        assert delegation["status"] == "effective" and delegation["source"] == "creator"
        works = _db_rows(db, "SELECT * FROM work_items WHERE project_id=?", (project,))
        assert [w["id"] for w in works] == [f"W-first-{project}-v1.0.0"]
        assert works[0]["source"] == "version_init" and works[0]["required_role"] == "dev"
        first = _work_next(client, project, keys["dev"]["api_key"])
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["next"]["id"] == f"W-first-{project}-v1.0.0"
        assert body["configuration_gaps"] == []
        # 重复 next 不重复创建工作；直接 ensure 幂等
        assert _work_next(client, project, keys["dev"]["api_key"]).json()["next"]["id"] == body["next"]["id"]
        conn = connect_write(db)
        try:
            assert work_flow.ensure_initial_work(conn, project, "v1.0.0") is None
        finally:
            conn.close()
        assert len(_db_rows(db, "SELECT 1 FROM work_items WHERE project_id=?", (project,))) == 1
        # 开发可领取初始工作
        op = "op-claim-171"
        claim = client.post(
            f"/api/agent/v3/projects/{project}/work/{body['next']['id']}/claim",
            json={"operation_id": op, "expected_revision": 1},
            headers={"X-API-Key": keys["dev"]["api_key"], "X-Origin": "agent"},
        )
        assert claim.status_code == 200, claim.text
        assert claim.json()["result"] == "success"
        # 建版失败注入：版本/委派/初始工作整体回滚，不留孤儿
        import tableflow.version_create as version_create
        original = version_create.work_flow.ensure_initial_work

        def boom(*args, **kwargs):
            raise WriteError("模拟初始工作失败")

        monkeypatch.setattr(version_create.work_flow, "ensure_initial_work", boom)
        failed = _create_version(client, project, "v1.0.1", keys["dev"]["api_key"])
        assert failed.status_code >= 400, failed.text
        monkeypatch.setattr(version_create.work_flow, "ensure_initial_work", original)
        assert not _db_rows(db, "SELECT 1 FROM version_delegations WHERE project_id=? AND version_id='v1.0.1'", (project,))
        ver_table = client.get(f"/api/projects/{project}/tables").json()["tables"]
        ver_tid = next(t["id"] for t in ver_table if t["name"] == "版本管理")
        assert client.get(f"/api/tables/{ver_tid}/rows/v1.0.1").status_code == 404
        assert not _db_rows(db, "SELECT 1 FROM work_items WHERE id=?", (f"W-first-{project}-v1.0.1",))
        # 恢复后可建版并生成初始工作
        retry = _create_version(client, project, "v1.0.1", keys["dev"]["api_key"])
        assert retry.status_code == 200, retry.text
        assert _db_rows(db, "SELECT 1 FROM work_items WHERE id=?", (f"W-first-{project}-v1.0.1",))


def test_171_identity_multi_test_agent_no_default_and_explicit_select(tmp_path, monkeypatch) -> None:
    db = tmp_path / "identity-171-multi.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    project = "p171-multi"
    with TestClient(app) as client:
        keys = _init_identity(client, project, [
            {"name": "开发", "role": "dev"},
            {"name": "测试甲", "role": "test"},
            {"name": "测试乙", "role": "test"},
        ])
        resp = _create_version(client, project, "v1.0.0", keys["dev"]["api_key"])
        assert resp.status_code == 200, resp.text
        delegation = _db_rows(
            db, "SELECT * FROM version_delegations WHERE project_id=? AND version_id='v1.0.0'", (project,)
        )[0]
        assert delegation["test_agent"] is None and delegation["test_entry"] is None
        assert delegation["status"] == "dev_ready"
        # 初始开发工作仍可建版生成并读取（开发责任已明确）
        body = _work_next(client, project, keys["dev"]["api_key"]).json()
        assert body["next"]["id"] == f"W-first-{project}-v1.0.0"
        # 前四灯完成后，测试 Agent 显式 --select（受管 test-agent 路由）建立唯一测试责任
        ver_tid = next(t["id"] for t in client.get(f"/api/projects/{project}/tables").json()["tables"]
                       if t["name"] == "版本管理")
        tfields = {f["name"]: f["id"] for f in client.get(f"/api/tables/{ver_tid}/table").json()["fields"]}
        conn = sqlite3.connect(db)
        try:
            data = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id=? AND id='v1.0.0'", (ver_tid,)
            ).fetchone()[0])
            for name in ("版本需求设计", "测试设计", "开发", "开发验收"):
                data[tfields[name]] = "done"
            conn.execute("UPDATE row_records SET data=? WHERE table_id=? AND id='v1.0.0'",
                         (json.dumps(data, ensure_ascii=False), ver_tid))
            conn.commit()
        finally:
            conn.close()
        # 开发 Key 不能建立测试责任；测试甲显式选版成功且重复幂等
        denied_dev = client.post(
            f"/api/agent/projects/{project}/versions/v1.0.0/test-agent",
            json={}, headers={"X-API-Key": keys["dev"]["api_key"], "X-Origin": "agent"},
        )
        assert denied_dev.status_code == 403, denied_dev.text
        test_a = keys["_by_name"]["测试甲"]
        selected = client.post(
            f"/api/agent/projects/{project}/versions/v1.0.0/test-agent",
            json={}, headers={"X-API-Key": test_a["api_key"], "X-Origin": "agent"},
        )
        assert selected.status_code == 200, selected.text
        latest = _db_rows(
            db, "SELECT * FROM version_delegations WHERE project_id=? AND version_id='v1.0.0' ORDER BY revision DESC LIMIT 1", (project,)
        )[0]
        assert latest["test_agent"] == test_a["agent_id"] and latest["test_entry"] is None
        assert latest["status"] == "effective"
        again = client.post(
            f"/api/agent/projects/{project}/versions/v1.0.0/test-agent",
            json={}, headers={"X-API-Key": test_a["api_key"], "X-Origin": "agent"},
        )
        assert again.status_code == 200, again.text
        assert again.json().get("already") is True
        rows = _db_rows(db, "SELECT revision FROM version_delegations WHERE project_id=? AND version_id='v1.0.0'", (project,))
        assert len(rows) == 2


def test_171_legacy_version_create_initial_work_and_managed_gate(tmp_path, monkeypatch) -> None:
    import test_version_create_083 as tc083
    db = tmp_path / "legacy-171.db"
    seed = tc083._seed_data()
    write_seed(db, seed)
    keys = {
        "dev": tc083._issue(db, "agent-dev-171", "agent-dev"),
        "test": tc083._issue(db, "agent-test-171", "agent-test"),
    }
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", tc083.ADMIN_TOKEN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        payload = {
            "agents": [
                {"id": "agent-dev", "name": "开发Agent", "role": "dev", "capabilities": ["dev"], "device_id": "dev-local"},
                {"id": "agent-test", "name": "测试Agent", "role": "test", "capabilities": ["test"], "device_id": "dev-local"},
            ],
            "devices": [{"id": "dev-local", "name": "本机"}],
            "entries": [
                {"id": "e-dev", "device_id": "dev-local", "agent_id": "agent-dev",
                 "receive_mode": "manual", "credential_ref": keys["dev"]["id"], "capabilities": ["dev"]},
                {"id": "e-test", "device_id": "dev-local", "agent_id": "agent-test",
                 "receive_mode": "manual", "credential_ref": keys["test"]["id"], "capabilities": ["test"]},
            ],
            "isolation": [],
            "managed_pilot": True,
        }
        assert client.post(
            f"/api/agent/projects/{tc083.PROJECT}/init/project",
            json=payload, headers={"X-Admin-Token": tc083.ADMIN_TOKEN},
        ).status_code == 200
        assert client.post(
            f"/api/agent/projects/{tc083.PROJECT}/init/connectivity",
            json={"entry_id": "e-dev"}, headers={"X-API-Key": keys["dev"]["key"]},
        ).status_code == 200
        resp = client.post(
            f"/api/agent/projects/{tc083.PROJECT}/versions",
            json={"version": "v1.20.4"}, headers=tc083._headers(keys["dev"]["key"]),
        )
        assert resp.status_code == 200, resp.text
        works = _db_rows(db, "SELECT * FROM work_items WHERE project_id=?", (tc083.PROJECT,))
        assert [w["id"] for w in works] == [f"W-first-{tc083.PROJECT}-v1.20.4"]
        nxt = client.get(
            f"/api/agent/v3/projects/{tc083.PROJECT}/work/next",
            headers={"X-API-Key": keys["dev"]["key"], "X-Origin": "agent"},
        )
        assert nxt.status_code == 200, nxt.text
        assert nxt.json()["next"]["id"] == f"W-first-{tc083.PROJECT}-v1.20.4"
        # 旧契约关闭受管或缺少有效入口/联测仍拒绝建版，不放宽
        conn = sqlite3.connect(db)
        try:
            conn.execute("UPDATE project_inits SET managed_pilot=0 WHERE project_id=?", (tc083.PROJECT,))
            conn.commit()
        finally:
            conn.close()
        denied = client.post(
            f"/api/agent/projects/{tc083.PROJECT}/versions",
            json={"version": "v1.20.5"}, headers=tc083._headers(keys["dev"]["key"]),
        )
        assert denied.status_code == 403, denied.text
        assert "受管试点" in denied.text


def test_171_test_check_object_closure_check_modes_and_exclusions() -> None:
    script_dir = ROOT / "skills/tf-test-check/scripts"
    sys.path.insert(0, str(script_dir))
    try:
        module = _load_module(script_dir / "tf_test_check.py", "tf_test_check_171")
    finally:
        sys.path.pop(0)

    class FakeClient:
        project = "p171"

        def __init__(self, payload):
            self.payload = payload

        def get(self, path):
            assert path == "/api/projects/p171/versions/v1.0.0/progress"
            return self.payload

    def payload(objects, bugs=None, mode="board8"):
        return {"result": "success", "data": {
            "mode": mode, "objects": objects, "bugs": {"objects": bugs or []},
        }}

    # BUG-v1.23.39-01：需求对象不再设测试状态、不参与⑥闭环；仅缺陷进入对象测试闭环
    reqs = [
        {"kind": "indep", "row_id": "REQ-1", "dev_status": "done", "test_status": "failed", "effective_scope": True},
        {"kind": "dep", "row_id": "DEP-1", "dev_status": "done", "test_status": "pending", "effective_scope": True},
    ]
    good = [
        {"kind": "bug", "row_id": "BUG-1", "dev_status": "done", "test_status": "passed", "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-NA", "dev_status": "done", "test_status": "na",
         "na_kind": "valid", "na_missing": [], "na_round_valid": True, "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-H", "dev_status": "done", "test_status": "na",
         "na_kind": "historical", "na_missing": [], "na_round_valid": True, "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-OUT", "dev_status": "pending", "test_status": "pending",
         "effective_scope": False},
    ]
    problems, info = module._object_closure_check(FakeClient(payload(reqs, good)), "v1.0.0")
    assert problems == [] and info["mode"] == "board8" and info["effective_objects_checked"] == 3

    bad = [
        {"kind": "bug", "row_id": "BUG-1", "dev_status": "done", "test_status": "pending", "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-2", "dev_status": "done", "test_status": "na",
         "na_kind": "invalid", "na_missing": ["测试不适用理由"], "na_round_valid": False, "effective_scope": True},
    ]
    problems, info = module._object_closure_check(FakeClient(payload(reqs, bad)), "v1.0.0")
    assert any("BUG-1" in item for item in problems)
    assert any("BUG-2" in item and "na" in item for item in problems)
    assert not any("REQ-1" in item or "DEP-1" in item for item in problems)
    assert len(problems) == 2
    # 旧契约不误套双状态对象闭环
    problems, info = module._object_closure_check(FakeClient(payload([], [], mode="legacy")), "v1.0.0")
    assert problems == [] and info["skipped"] is True
    source = (script_dir / "tf_test_check.py").read_text(encoding="utf-8")
    assert "_object_closure_check" in source and "有效范围缺陷测试状态闭环" in source


def test_171_dev_check_seal_rule_identity_vs_legacy() -> None:
    script_dir = ROOT / "skills/tf-dev-check/scripts"
    sys.path.insert(0, str(script_dir))
    try:
        module = _load_module(script_dir / "tf_dev_check.py", "tf_dev_check_171")
    finally:
        sys.path.pop(0)

    class Client:
        project = "p171"

        def __init__(self, identity=False, view=None):
            self.identity = identity
            self.view = view or {}

        def get(self, path):
            if path.endswith("/identity"):
                return {"identity_model": self.identity}
            if path.endswith("/init"):
                return self.view
            raise AssertionError(path)

    identity_client = Client(identity=True, view={"initialized": True, "managed_pilot": True,
                                                  "versions": {"v1": {"status": "effective", "test_agent": "t"}}})
    assert module._seal_required(identity_client, SimpleNamespace(version="v1", seal=False)) is False
    assert module._seal_required(identity_client, SimpleNamespace(version="v1", seal=True)) is True
    legacy_view = {"initialized": True, "managed_pilot": True,
                   "versions": {"v1": {"status": "effective", "test_agent": "t"}}}
    legacy_client = Client(identity=False, view=legacy_view)
    assert module._seal_required(legacy_client, SimpleNamespace(version="v1", seal=False)) is True
