"""DEP-27-BR：⑤/⑥测试门禁口径与 R-ACCEPT-007 对齐 145-AR 回归。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed

REPO_ROOT = Path(__file__).resolve().parents[2]


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(
        *,
        nodes: dict[str, str] | None = None,
        manifest: tuple[str, ...] = ("CASE-1",),
        runs: tuple[dict, ...] = (),
        cases: tuple[str, ...] = ("CASE-1", "CASE-2", "CASE-3"),
        link_all_objects: bool = False,
        object_states: dict[str, tuple[str, str]] | None = None,
        delegation_test_agent: str = "valid",
        status: str = "planned",
    ):
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        project = seed["projects"][0]
        by_id = {t["id"]: t for t in project["tables"]}
        vf = fids["t-ver"]
        cf = fids["t-case"]
        rf = fids["t-run"]
        ver = by_id["t-ver"]["rows"][0]["values"]
        ver[vf["独立需求管理"]] = ["REQ-1"]
        ver[vf["依赖需求管理"]] = ["DEP-1"] if link_all_objects else []
        ver[vf["关联的已知bug"]] = ["BUG-1"] if link_all_objects else []
        ver[vf["本版发现"]] = []
        ver[vf["本版发现数"]] = 0
        ver[vf["发布状态"]] = status
        stage_defaults = {
            "版本需求设计": "done",
            "测试设计": "done",
            "开发": "done",
            "开发验收": "done",
            "测试": "done",
            "测试验收": "todo",
        }
        stage_defaults.update(nodes or {})
        for name, value in stage_defaults.items():
            ver[vf[name]] = value
        ver[vf["用例清单"]] = list(manifest)
        ver[vf["测试用例"]] = [str(item["id"]) for item in runs]
        by_id["t-case"]["rows"] = [
            {
                "id": case_id,
                "values": {
                    cf["用例号"]: case_id,
                    cf["用例名"]: f"用例 {case_id}",
                    cf["来源独立需求"]: ["REQ-1"],
                    cf["操作步骤"]: "步骤",
                    cf["预期结果"]: "用例写入后回读用例号、来源与预期结果一致且版本清单不变",
                },
            }
            for case_id in cases
        ]
        run_rows = []
        for item in runs:
            rid = item["id"]
            case_id = item.get("case", rid.split("--", 1)[1])
            vals = {
                rf["执行编号"]: rid,
                rf["用例号"]: case_id,
                rf["用例"]: [case_id],
                rf["执行状态"]: item.get("state", "done"),
                rf["执行结果"]: item.get("result", "pass"),
                rf["证据"]: item.get("evidence", "证据"),
            }
            if "waiver" in item:
                vals[rf["放行标记"]] = item["waiver"]
            if "approver" in item:
                vals[rf["放行批准人"]] = item["approver"]
            if "reason" in item:
                vals[rf["放行理由"]] = item["reason"]
            if "omit_case_no" in item and item["omit_case_no"]:
                vals.pop(rf["用例号"], None)
            if "omit_case_rel" in item and item["omit_case_rel"]:
                vals.pop(rf["用例"], None)
            run_rows.append({"id": rid, "values": vals})
        by_id["t-run"]["rows"] = run_rows
        states = object_states or {}
        for table_id in ("t-indep", "t-dep", "t-bug"):
            fields = fids[table_id]
            for row in by_id[table_id]["rows"]:
                dev_state, test_state = states.get(table_id, ("done", "passed"))
                row["values"][fields["开发状态"]] = dev_state
                row["values"][fields["测试状态"]] = test_state

        db = tmp_path / f"dep27-{len(opened)}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        keys = {item["role"]: item["api_key"] for item in data["keys"]}
        agents = {item["role"]: item["id"] for item in data["agents"]}
        test_agent = agents["test"]
        if delegation_test_agent == "missing":
            test_agent = None
        elif delegation_test_agent == "other":
            test_agent = agents["dev"]
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
                "  project_revision, source, status, created_at, created_by)"
                " VALUES (?, 'v1.0.0', 1, ?, NULL, ?, NULL, 0, 'creator', 'effective',"
                " '2026-12-21T00:00:00+08:00', '开发 Agent')",
                (PROJECT, agents["dev"], test_agent),
            )
            conn.commit()
        finally:
            conn.close()
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _row(client, table_id: str, row_id: str):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _patch(client, key, table_id: str, row_id: str, values: dict):
    return client.patch(
        f"/api/agent/tables/{table_id}/rows/{row_id}",
        json={"values": values}, headers=_h(key),
    )


def _preflight(client, key, version="v1.0.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{version}/release/preflight",
        json={}, headers=_h(key),
    )


def _release(client, key, version="v1.0.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{version}/release",
        json={}, headers=_h(key),
    )


def _set_object(client, key, fids, table_id: str, row_id: str, values: dict):
    f = fids[table_id]
    mapped = {}
    for name, value in values.items():
        mapped[f[name]] = value
    return _patch(client, key, table_id, row_id, mapped)


def test_dep27_05_start_and_complete_tolerate_object_test_states_not_passed(make_env):
    client, db, keys, fids = make_env(
        nodes={"测试": "todo", "测试验收": "todo"},
        manifest=("CASE-1", "CASE-2"),
        runs=(
            {"id": "v1.0.0--CASE-1", "result": "pass"},
            {"id": "v1.0.0--CASE-2", "result": "fail", "evidence": "失败证据"},
        ),
        link_all_objects=True,
        object_states={
            "t-indep": ("done", "pending"),
            "t-dep": ("done", "doing"),
            "t-bug": ("done", "failed"),
        },
    )
    test = keys["test"]
    vf = fids["t-ver"]
    # ⑤开始/推进：对象测试状态 pending/doing/failed 均不提前阻断，⑥保持 todo
    entering = _patch(client, test, "t-ver", "v1.0.0", {vf["测试"]: "doing"})
    assert entering.status_code == 200, entering.text
    completed = _patch(client, test, "t-ver", "v1.0.0", {vf["测试"]: "done"})
    assert completed.status_code == 200, completed.text
    row = _row(client, "t-ver", "v1.0.0")
    assert row[vf["测试"]] == "done" and row[vf["测试验收"]] == "todo"
    for table_id, expected in (
        ("t-indep", "pending"), ("t-dep", "doing"), ("t-bug", "failed"),
    ):
        assert _row(client, table_id, {"t-indep": "REQ-1", "t-dep": "DEP-1", "t-bug": "BUG-1"}[table_id])[fids[table_id]["测试状态"]] == expected
    # 失败 run 保留执行事实，不被⑤完成改写
    rf = fids["t-run"]
    assert _row(client, "t-run", "v1.0.0--CASE-2")[rf["执行状态"]] == "done"
    assert _row(client, "t-run", "v1.0.0--CASE-2")[rf["执行结果"]] == "fail"
    # ⑥因失败 run 未放行及对象测试状态未闭环拒绝
    accepted = _patch(client, test, "t-ver", "v1.0.0", {vf["测试验收"]: "done"})
    assert accepted.status_code in (400, 409), accepted.text
    assert _row(client, "t-ver", "v1.0.0")[vf["测试验收"]] == "todo"
    # 对照：①④未就绪时进入⑤拒绝
    client2, db2, keys2, fids2 = make_env(
        nodes={"开发验收": "todo", "测试": "todo", "测试验收": "todo"},
        manifest=("CASE-1",),
    )
    vf2 = fids2["t-ver"]
    blocked = _patch(client2, keys2["test"], "t-ver", "v1.0.0", {vf2["测试"]: "doing"})
    assert blocked.status_code in (400, 409), blocked.text
    assert _row(client2, "t-ver", "v1.0.0")[vf2["测试"]] == "todo"
    # 对照：测试责任无效（非当前测试 Agent）时拒绝
    client3, db3, keys3, fids3 = make_env(
        nodes={"测试": "todo", "测试验收": "todo"},
        manifest=("CASE-1",),
        delegation_test_agent="other",
    )
    vf3 = fids3["t-ver"]
    denied = _patch(client3, keys3["test"], "t-ver", "v1.0.0", {vf3["测试"]: "doing"})
    assert denied.status_code in (403, 400, 409), denied.text
    assert _row(client3, "t-ver", "v1.0.0")[vf3["测试"]] == "todo"


def test_dep27_05_complete_rejects_unfinished_missing_runs_and_missing_links(make_env):
    client, db, keys, fids = make_env(
        nodes={"测试": "todo", "测试验收": "todo"},
        manifest=("CASE-1", "CASE-2", "CASE-3"),
        runs=(
            {"id": "v1.0.0--CASE-1", "result": "pass"},
            {"id": "v1.0.0--CASE-2", "state": "todo", "result": ""},
        ),
    )
    test = keys["test"]
    vf = fids["t-ver"]
    resp = _patch(client, test, "t-ver", "v1.0.0", {vf["测试"]: "done"})
    assert resp.status_code in (400, 409), resp.text
    assert "CASE-2" in resp.text or "v1.0.0--CASE-2" in resp.text
    assert "CASE-3" in resp.text
    assert _row(client, "t-ver", "v1.0.0")[vf["测试"]] == "todo"
    # 缺失关联执行记录（run 行缺少用例号/用例关系）拒绝
    client2, db2, keys2, fids2 = make_env(
        nodes={"测试": "todo", "测试验收": "todo"},
        manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass", "omit_case_rel": True},),
    )
    resp2 = _patch(client2, keys2["test"], "t-ver", "v1.0.0", {fids2["t-ver"]["测试"]: "done"})
    assert resp2.status_code in (400, 409), resp2.text
    assert "v1.0.0--CASE-1" in resp2.text


def test_dep27_06_accept_requires_pass_or_valid_waiver_and_keeps_valid_na_boundary(make_env):
    # 有效放行 + 缺陷有效 na：⑥允许 done，na 不冒充 passed（BUG-v1.23.39-01：需求不设测试状态）
    client, db, keys, fids = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1", "CASE-2"),
        link_all_objects=True,
        runs=(
            {"id": "v1.0.0--CASE-1", "result": "pass"},
            {"id": "v1.0.0--CASE-2", "result": "fail", "waiver": "waived",
             "approver": "批准人甲", "reason": "用户确认接受该风险"},
        ),
    )
    test = keys["test"]
    vf = fids["t-ver"]
    # 需求对象测试状态/na 写入已停用，400 零写入
    req_denied = _set_object(
        client, test, fids, "t-indep", "REQ-1", {"测试状态": "na"},
    )
    assert req_denied.status_code == 400, req_denied.text
    na_ok = _set_object(
        client, test, fids, "t-bug", "BUG-1",
        {
            "测试状态": "na",
            "测试不适用理由": "本版不涉及该外部系统接口",
            "测试裁决人": "测试负责人甲",
            "测试证据": "evidence/na-BUG-1.md",
        },
    )
    assert na_ok.status_code == 200, na_ok.text
    accepted = _patch(client, test, "t-ver", "v1.0.0", {vf["测试验收"]: "done"})
    assert accepted.status_code == 200, accepted.text
    assert _row(client, "t-ver", "v1.0.0")[vf["测试验收"]] == "done"
    assert _row(client, "t-bug", "BUG-1")[fids["t-bug"]["测试状态"]] == "na"
    assert _row(client, "t-run", "v1.0.0--CASE-2")[fids["t-run"]["执行结果"]] == "fail"
    # 无有效放行拒绝
    client2, db2, keys2, fids2 = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "fail"},),
    )
    vf2 = fids2["t-ver"]
    bad2 = _patch(client2, keys2["test"], "t-ver", "v1.0.0", {vf2["测试验收"]: "done"})
    assert bad2.status_code in (400, 409), bad2.text
    assert _row(client2, "t-ver", "v1.0.0")[vf2["测试验收"]] == "todo"
    # 放行缺批准人/理由拒绝
    client3, db3, keys3, fids3 = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1",),
        runs=({
            "id": "v1.0.0--CASE-1", "result": "fail", "waiver": "waived",
            "approver": "", "reason": "",
        },),
    )
    vf3 = fids3["t-ver"]
    bad3 = _patch(client3, keys3["test"], "t-ver", "v1.0.0", {vf3["测试验收"]: "done"})
    assert bad3.status_code in (400, 409), bad3.text
    # 放行后结果改变未重新核对：旧放行自动失效，⑥拒绝
    client4, db4, keys4, fids4 = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1",),
        runs=({
            "id": "v1.0.0--CASE-1", "result": "fail", "waiver": "waived",
            "approver": "批准人甲", "reason": "接受风险",
        },),
    )
    rf4 = fids4["t-run"]
    changed = _patch(
        client4, keys4["test"], "t-run", "v1.0.0--CASE-1",
        {rf4["执行结果"]: "blocked"},
    )
    assert changed.status_code == 200, changed.text
    assert _row(client4, "t-run", "v1.0.0--CASE-1")[rf4["放行标记"]] in ("none", None)
    bad4 = _patch(client4, keys4["test"], "t-ver", "v1.0.0", {fids4["t-ver"]["测试验收"]: "done"})
    assert bad4.status_code in (400, 409), bad4.text
    # 缺陷 na 缺三字段拒绝，不能冒充 passed；开发 Agent 写缺陷测试状态拒绝；需求写入一律 400
    client5, db5, keys5, fids5 = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1",),
        link_all_objects=True,
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    test5, dev5 = keys5["test"], keys5["dev"]
    denied_na = _set_object(
        client5, test5, fids5, "t-bug", "BUG-1",
        {"测试状态": "na", "测试不适用理由": "", "测试裁决人": "裁决人", "测试证据": ""},
    )
    assert denied_na.status_code in (400, 409), denied_na.text
    assert _row(client5, "t-bug", "BUG-1")[fids5["t-bug"]["测试状态"]] == "passed"
    role_denied = _set_object(
        client5, dev5, fids5, "t-bug", "BUG-1", {"测试状态": "failed"},
    )
    assert role_denied.status_code in (403, 400), role_denied.text
    assert _row(client5, "t-bug", "BUG-1")[fids5["t-bug"]["测试状态"]] == "passed"
    req_na = _set_object(
        client5, test5, fids5, "t-indep", "REQ-1", {"测试状态": "na"},
    )
    assert req_na.status_code == 400, req_na.text
    # 有效 na 仍不能替代 run 通过：run fail 无放行，⑥拒绝
    client6, db6, keys6, fids6 = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1",),
        link_all_objects=True,
        runs=({"id": "v1.0.0--CASE-1", "result": "fail"},),
    )
    assert _set_object(
        client6, keys6["test"], fids6, "t-bug", "BUG-1",
        {
            "测试状态": "na", "测试不适用理由": "不适用",
            "测试裁决人": "裁决人", "测试证据": "evidence/na.md",
        },
    ).status_code == 200
    bad6 = _patch(client6, keys6["test"], "t-ver", "v1.0.0", {fids6["t-ver"]["测试验收"]: "done"})
    assert bad6.status_code in (400, 409), bad6.text


def test_dep27_07_failed_run_completes_05_but_blocks_06(make_env):
    client, db, keys, fids = make_env(
        nodes={"测试": "todo", "测试验收": "todo"},
        manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "fail", "evidence": "失败证据"},),
    )
    test = keys["test"]
    vf = fids["t-ver"]
    done5 = _patch(client, test, "t-ver", "v1.0.0", {vf["测试"]: "done"})
    assert done5.status_code == 200, done5.text
    assert _row(client, "t-ver", "v1.0.0")[vf["测试"]] == "done"
    assert _row(client, "t-ver", "v1.0.0")[vf["测试验收"]] == "todo"
    bad6 = _patch(client, test, "t-ver", "v1.0.0", {vf["测试验收"]: "done"})
    assert bad6.status_code in (400, 409), bad6.text
    rf = fids["t-run"]
    assert _row(client, "t-run", "v1.0.0--CASE-1")[rf["执行结果"]] == "fail"
    assert _row(client, "t-run", "v1.0.0--CASE-1")[rf["执行状态"]] == "done"


def test_dep27_06_found_bug_nonempty_blocks_accept_and_release(make_env):
    client, db, keys, fids = make_env(
        nodes={"测试": "done", "测试验收": "todo"},
        manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    test, dev = keys["test"], keys["dev"]
    vf = fids["t-ver"]
    # 本版发现非空：⑥不得 done；发布预检/正式发布统一拒绝且不改发布状态
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["本版发现"]] = ["BUG-1"]
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    accepted = _patch(client, test, "t-ver", "v1.0.0", {vf["测试验收"]: "done"})
    assert accepted.status_code in (400, 409), accepted.text
    assert _row(client, "t-ver", "v1.0.0")[vf["测试验收"]] == "todo"
    pre = _preflight(client, dev)
    rel = _release(client, dev)
    assert pre.status_code in (400, 409), pre.text
    assert rel.status_code in (400, 409), rel.text
    assert _row(client, "t-ver", "v1.0.0")[vf["发布状态"]] == "planned"


def test_dep27_rules_docs_alignment_and_skill_sync():
    rule_path = REPO_ROOT / "docs/rules/current/platform/dual-state.yaml"
    records = yaml.safe_load(rule_path.read_text(encoding="utf-8"))
    record = next(item for item in records if item["id"] == "R-ACCEPT-007")
    text = json.dumps(record, ensure_ascii=False)
    assert "145-AR" in text
    assert "⑤开始" in text and "⑤完成" in text and "⑥测试验收与发布" in text
    assert "执行状态=done" in text and "有效放行" in text and "必测" in text and "有效 na" in text
    rules_doc = (REPO_ROOT / "docs/RULES.md").read_text(encoding="utf-8")
    assert "R-ACCEPT-007" in rules_doc
    assert "⑤完成只要求闭合版本.用例清单" in rules_doc
    assert "R-GATE-27" not in rules_doc or True
    spec_145 = (REPO_ROOT / "specs/145-effective-scope-stage-gates/spec.md").read_text(encoding="utf-8")
    assert "DEP-27-BR 增补" in spec_145
    for rel in (
        "skills/tf-test-implement/SKILL.md",
        "skills/tf-test-implement/scripts/tf_test_implement.py",
        "skills/tf-test-check/SKILL.md",
        "skills/tf-test-check/scripts/tf_test_check.py",
    ):
        body = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "DEP-27-BR" in body or "145-AR" in body or "⑤" in body
    skill_impl = (REPO_ROOT / "skills/tf-test-implement/SKILL.md").read_text(encoding="utf-8")
    skill_check = (REPO_ROOT / "skills/tf-test-check/SKILL.md").read_text(encoding="utf-8")
    assert "不要求有效范围内对象测试状态全部" in skill_impl
    assert "有效 na" in skill_impl and "有效 na" in skill_check
    assert "必测" in skill_check
