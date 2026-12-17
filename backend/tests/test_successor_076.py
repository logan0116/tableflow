"""076 后继承接与零传话复验（v1.11.0 / DEP-18-BR）回归测试。

覆盖六个验收场景：无后继时自动建修复草案并绑定唯一派修、环境阻塞不建后继、
下一编号已封版时选首个可编辑后继并保留已封交付、继承原范围/清单/反例且不重复占首次需求、
后继交付继承原反例并由空白 B 独立复验后发布关闭、已发布版本追补风险与回滚回执。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone

from tableflow import write_service
from tableflow.db import connect_write
from test_delivery_073 import (  # noqa: F401
    CASE,
    PROJECT,
    RELEASE,
    VERSION,
    WORK,
    _H,
    _count,
    _delivery_row,
    _payload,
    _seal,
    _value,
    env,
)

TZ = timezone(timedelta(hours=8))
SUCCESSOR = "v1.9.1"


def _digest(env) -> str:
    return "sha256:" + hashlib.sha256(env.artifact.read_bytes()).hexdigest()


def _attempt(env, delivery_id, revision, **patch):
    body = {
        "operation_id": "att-1", "expected_revision": revision,
        "kind": "mandatory", "case_id": CASE, "entry": "browser-ui",
        "steps": ["打开版本页", "按用户路径操作"], "expected": "成品摘要与清单一致",
        "actual": "用户看到正确结果", "outcome": "pass",
        "evidence": {"screenshot": "attempt-1.png", "digest": _digest(env)},
        "environment": {
            "site": "b-site", "deployment_generation": "gen-1",
            "launch_state": "first_install", "artifact_digest": _digest(env),
            "reset_before": True, "cleaned_after": True,
        },
    }
    body.update(patch)
    return env.client.post(
        f"{RELEASE}/{delivery_id}/attempts", headers=_H(env.keys["b"]["key"]),
        json=body,
    )


def _fail_attempt(env, delivery_id, revision, *, operation_id="att-fail", **patch):
    return _attempt(
        env, delivery_id, revision, operation_id=operation_id, outcome="fail",
        expected="用户提交后只看到一条缺陷", actual="用户看到按钮不可用且重复缺陷",
        evidence={"screenshot": "fail.png", "count": 2}, **patch,
    )


def _version_table(env) -> dict[str, dict]:
    data = env.client.get("/api/tables/tf-ver/table").json()
    return {field["name"]: field for field in data["fields"]}


def _create_version(env, version_id, *, known_bugs=None, runs=None):
    fields = _version_table(env)
    values = {}
    for name, value in (
        ("版本号", version_id), ("发布状态", "planned"),
        ("版本需求设计", "todo"), ("测试设计", "todo"), ("开发", "todo"),
        ("开发验收", "todo"), ("测试", "todo"), ("测试验收", "todo"),
        ("负责人", "agent-a-dev"), ("变更说明", f"后继修复 {version_id}"),
        ("独立需求管理", []), ("依赖需求管理", []),
        ("关联的已知bug", known_bugs or []), ("测试用例", runs or []),
    ):
        if name in fields:
            values[fields[name]["id"]] = value
    # 通用行写已禁止创建版本；该旧后继测试直接使用受管版本创建领域服务准备版本行。
    conn = connect_write(env.db)
    try:
        write_service.create_row(
            conn, "tf-ver", version_id, {"values": values},
            actor="agent-a", origin="agent", key_id=env.keys["a"]["id"],
            subject="agent-a", caller_project_id=PROJECT,
            allow_version_create=True,
        )
        conn.commit()
    finally:
        conn.close()
    return None


def _insert_delegation(env, version_id):
    now = datetime.now(TZ).isoformat(timespec="seconds")
    conn = sqlite3.connect(env.db)
    try:
        conn.execute(
            "INSERT INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, dev_entry, test_agent,"
            "  test_entry, project_revision, source, status, created_at, created_by)"
            " VALUES (?, ?, 1, 'agent-a', 'e-a', 'agent-b', 'e-b', 1,"
            "  'project_default', 'effective', ?, 'agent-a')",
            (PROJECT, version_id, now),
        )
        conn.commit()
    finally:
        conn.close()


def _create_run(env, version_id):
    data = env.client.get("/api/tables/tf-run/table").json()
    fields = {field["name"]: field for field in data["fields"]}
    run_id = f"{version_id}--{CASE}"
    values = {}
    for name, value in (
        ("执行编号", run_id), ("用例号", CASE), ("用例", [CASE]),
        ("执行状态", "todo"), ("执行结果", None), ("执行人", "agent-b"),
    ):
        if name in fields:
            values[fields[name]["id"]] = value
    resp = env.client.post(
        f"/api/agent/tables/tf-run/rows/{run_id}",
        headers=_H(env.keys["a"]["key"]), json={"values": values},
    )
    assert resp.status_code == 200, resp.text


def _seal_version(env, version_id, operation_id):
    fields = _version_table(env)
    values = {
        f"{fields['开发验收']['id']}": "todo",
        f"{fields['测试']['id']}": "todo",
        f"{fields['测试验收']['id']}": "todo",
    }
    body = _payload(env, version_id=version_id, operation_id=operation_id)
    resp = env.client.post(RELEASE, headers=_H(env.keys["a"]["key"]), json=body)
    return resp


def _seal_ok(env) -> str:
    resp = _seal(env)
    assert resp.status_code == 200, resp.text
    return resp.json()["delivery_id"]


def _context_attempt(env, delivery_id, revision, *, operation_id="att-pass", **patch):
    return _attempt(env, delivery_id, revision, operation_id=operation_id, **patch)


def _advance_test_accept(env, version_id, delivery_id, revision, *, operation_id, verifies=None):
    body = {"operation_id": operation_id, "expected_revision": revision}
    if verifies:
        body["verifies_attempt_id"] = verifies
    resp = env.client.post(
        f"{RELEASE}/{delivery_id}/attempts", headers=_H(env.keys["b"]["key"]),
        json={**body, "kind": "mandatory", "case_id": CASE, "entry": "browser-ui",
              "steps": ["打开版本页", "按用户路径操作"], "expected": "成品摘要与清单一致",
              "actual": "用户看到正确结果", "outcome": "pass",
              "evidence": {"screenshot": "successor.png"},
              "environment": {"site": "b-site", "deployment_generation": "gen-2",
                              "launch_state": "first_install",
                              "artifact_digest": _digest(env),
                              "reset_before": True, "cleaned_after": True}},
    )
    assert resp.status_code == 200, resp.text
    rev = resp.json()["revision"]
    for field in ("测试", "测试验收"):
        fields = _version_table(env)
        patch = env.client.patch(
            f"/api/agent/tables/tf-ver/rows/{version_id}",
            headers=_H(env.keys["b"]["key"]),
            json={"values": {fields[field]["id"]: "done"}},
        )
        assert patch.status_code == 200, patch.text
    return rev


# ---------- US1 ----------

def test_us1_as1_failure_without_successor_binds_fix_work_to_draft(env):
    source_id = _seal_ok(env)
    failed = _fail_attempt(env, source_id, 1)
    assert failed.status_code == 200, failed.text
    data = failed.json()
    successor = data["successor"]
    assert successor["successor_version_id"] == SUCCESSOR
    assert successor["created_successor"] is True
    assert successor["status"] == "bound"
    # 自动建立六灯全 todo 的修复草案，原版保持否决。
    ver = _value(env.db, "tf-ver", SUCCESSOR)
    assert ver["tf-v-status"] == "planned"
    for name in ("tf-v-stage-plan", "tf-v-stage-test-design", "tf-v-stage-dev",
                 "tf-v-stage-dev-accept", "tf-v-stage-test", "tf-v-stage-test-accept"):
        assert ver[name] == "todo"
    assert data["defect_id"] in (ver.get("tf-v-bug") or [])
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_vetoes") == 1
    # 原唯一派修任务保留并指向修复草案；A 从空白会话的 next 可看到。
    nxt = env.client.get(WORK + "/next", headers=_H(env.keys["a"]["key"]))
    assert nxt.status_code == 200, nxt.text
    item = nxt.json()["next"]
    assert item["id"] == data["fix_work_id"]
    mats = [m for m in item["materials"] if m.get("kind") == "successor"]
    assert mats and mats[0]["successor_version_id"] == SUCCESSOR
    assert mats[0]["successor_created"] is True
    assert mats[0]["inheritance"]["requirements"][0]["id"] == "073-AR"
    # 其他实测仍可继续追加（不会因原版否决而停止记录其他反例）。
    other = _attempt(
        env, source_id, data["revision"], operation_id="att-other-independent",
        kind="independent", case_id="IND-076-1", outcome="pass",
        actual="独立反例已实测并留证",
    )
    assert other.status_code == 200, other.text


def test_us1_as2_environment_block_does_not_create_successor_version(env):
    source_id = _seal_ok(env)
    H_b = _H(env.keys["b"]["key"])
    block = env.client.post(
        f"{RELEASE}/{source_id}/blocks", headers=H_b,
        json={"operation_id": "blk-1", "expected_revision": 1,
              "case_id": CASE, "reason": "现场服务不可用",
              "recovery_owner": "现场管理员", "environment": {"site": "b-site"}},
    )
    assert block.status_code == 200, block.text
    assert _count(env.db, "SELECT COUNT(*) FROM successor_links") == 0
    assert not env.client.get(f"/api/tables/tf-ver/rows/{SUCCESSOR}").status_code == 200
    resolved = env.client.post(
        f"{RELEASE}/{source_id}/blocks/{block.json()['block_id']}/resolve",
        headers=H_b,
        json={"operation_id": "blk-resolve", "expected_revision": block.json()["revision"],
              "resolution": {"restored": True, "same_package": True}},
    )
    assert resolved.status_code == 200, resolved.text
    pass_attempt = _context_attempt(env, source_id, resolved.json()["revision"])
    assert pass_attempt.status_code == 200, pass_attempt.text
    assert _count(env.db, "SELECT COUNT(*) FROM successor_links") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-ver' AND id=?", (SUCCESSOR,)) == 0


def test_us1_as3_sealed_next_number_picks_first_editable_and_preserves_sealed(env):
    source_id = _seal_ok(env)
    _create_version(env, SUCCESSOR)
    sealed_delivery = "DL-sealed-successor"
    conn = sqlite3.connect(env.db)
    try:
        conn.execute(
            "INSERT INTO deliveries (id, project_id, version_id, status, manifest,"
            " manifest_digest, artifact_ref, artifact_digest, artifact_size, work_id,"
            " revision, created_at, created_by) VALUES (?, ?, ?, 'sealed', ?, ?, ?, ?,"
            " 1, ?, 1, ?, 'system')",
            (sealed_delivery, PROJECT, SUCCESSOR, "{}", "sha256:sealed-next",
             f"sealed/{VERSION}/pkg.tar", _digest(env), "W-sealed-next",
             datetime.now(TZ).isoformat(timespec="seconds")),
        )
        conn.commit()
    finally:
        conn.close()
    _create_version(env, "v1.9.2")
    before = _delivery_row(env.db, sealed_delivery)
    failed = _fail_attempt(env, source_id, 1)
    assert failed.status_code == 200, failed.text
    link = failed.json()["successor"]
    assert link["successor_version_id"] == "v1.9.2"
    assert link["created_successor"] is False
    assert any(item["version_id"] == SUCCESSOR for item in link["inheritance"]["affected_sealed_versions"])
    after = _delivery_row(env.db, sealed_delivery)
    assert after["manifest"] == before["manifest"]
    assert after["manifest_digest"] == before["manifest_digest"]
    assert after["status"] == before["status"]


# ---------- US2 ----------

def test_us2_as1_inherits_scope_checklist_and_counterexample_without_duplicate_scope(env):
    source_id = _seal_ok(env)
    independent = _attempt(
        env, source_id, 1, operation_id="att-independent",
        kind="independent", case_id="IND-076-1", outcome="pass",
        actual="独立反例实测留证",
    )
    assert independent.status_code == 200, independent.text
    failed = _fail_attempt(env, source_id, independent.json()["revision"])
    assert failed.status_code == 200, failed.text
    link = failed.json()["successor"]
    inheritance = link["inheritance"]
    req_ids = {(item["kind"], item["id"]) for item in inheritance["requirements"]}
    assert ("spec", "073-AR") in req_ids
    assert CASE in (inheritance["acceptance_minimum"] or [])
    assert CASE in inheritance["original_checklist"]
    counter_ids = {item["attempt_id"] for item in inheritance["original_counterexamples"]}
    assert independent.json()["attempt_id"] in counter_ids
    assert failed.json()["attempt_id"] in counter_ids
    assert "073-US1-AS1" in inheritance["applicable_regression"]
    # 原清单与规格快照保持；新版本不重复占首次需求，只通过来源链接承接。
    source_ver = _value(env.db, "tf-ver", VERSION)
    assert source_ver["tf-v-indep"] == ["073-AR"]
    successor_ver = _value(env.db, "tf-ver", SUCCESSOR)
    assert successor_ver.get("tf-v-indep") in (None, [])
    assert CASE in inheritance["original_checklist"]


def test_us2_as2_successor_delivery_inherits_verifies_then_release_closes(env):
    source_id = _seal_ok(env)
    failed = _fail_attempt(env, source_id, 1)
    assert failed.status_code == 200, failed.text
    defect_id = failed.json()["defect_id"]
    original_attempt = failed.json()["attempt_id"]
    # A 为后继版本重新执行初始化、修复缺陷并推进前三灯（不要求先关闭缺陷）。
    _insert_delegation(env, SUCCESSOR)
    _create_run(env, SUCCESSOR)
    fields = _version_table(env)
    set_scope = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{SUCCESSOR}",
        headers=_H(env.keys["a"]["key"]),
        json={"values": {
            fields["测试用例"]["id"]: [f"{SUCCESSOR}--{CASE}"],
            fields["关联的已知bug"]["id"]: [defect_id],
        }},
    )
    assert set_scope.status_code == 200, set_scope.text
    bug_patch = env.client.patch(
        f"/api/agent/tables/tf-bug/rows/{defect_id}",
        headers=_H(env.keys["a"]["key"]), json={"values": {"tf-b-status": "verifying"}},
    )
    assert bug_patch.status_code == 200, bug_patch.text
    fields = _version_table(env)
    for name in ("版本需求设计", "测试设计", "开发"):
        resp = env.client.patch(
            f"/api/agent/tables/tf-ver/rows/{SUCCESSOR}",
            headers=_H(env.keys["a"]["key"]),
            json={"values": {fields[name]["id"]: "done"}},
        )
        assert resp.status_code == 200, resp.text
    sealed = _seal(env, version_id=SUCCESSOR, operation_id="seal-successor")
    assert sealed.status_code == 200, sealed.text
    new_id = sealed.json()["delivery_id"]
    manifest = env.client.get(f"{RELEASE}/{new_id}", headers=_H(env.keys["b"]["key"])).json()["manifest"]
    assert manifest["successor_inheritance"][0]["defect_id"] == defect_id
    assert manifest["successor_inheritance"][0]["inheritance"]["original_counterexamples"]
    # 空白 B 从新交付的唯一待办取得继承信息（新包、原反例与适用回归）。
    work = env.client.get(
        WORK + f"/{sealed.json()['work_id']}", headers=_H(env.keys["b"]["key"])
    )
    assert work.status_code == 200, work.text
    item = work.json()
    mats = item["materials"]
    inherited = [m for m in mats if m.get("kind") == "delivery"][0]["inherited_successor"]
    assert inherited[0]["defect_id"] == defect_id
    assert inherited[0]["inheritance"]["original_counterexamples"]
    # 后继重新初始化后的委派有效；B 用自己的尝试复验原反例。
    revision = sealed.json()["revision"]
    verified = _attempt(
        env, new_id, revision, operation_id="att-successor-verify",
        verifies_attempt_id=original_attempt,
        environment={"site": "b-site", "deployment_generation": "gen-2",
                     "launch_state": "upgrade", "artifact_digest": _digest(env),
                     "reset_before": True, "cleaned_after": True},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["verified_successor_links"], verified.text
    assert verified.json()["verified_successor_links"][0]["status"] == "verified"
    # 第六灯通过后发布；原缺陷在真正发布后关闭，原版否决和原交付不变。
    source_before = _delivery_row(env.db, source_id)
    source_manifest = source_before["manifest"]
    rev = _advance_test_accept(
        env, SUCCESSOR, new_id, verified.json()["revision"],
        operation_id="att-successor-regression", verifies=original_attempt,
    )
    release = env.client.post(
        f"{RELEASE}/{new_id}/release", headers=_H(env.keys["a"]["key"]),
        json={"operation_id": "rel-successor", "expected_revision": rev,
              "artifact_digest": _digest(env)},
    )
    assert release.status_code == 200, release.text
    assert release.json()["successor_links_released"]
    assert _delivery_row(env.db, new_id)["status"] == "released"
    assert _delivery_row(env.db, source_id)["status"] == "sealed"
    assert _delivery_row(env.db, source_id)["manifest"] == source_manifest
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_vetoes WHERE delivery_id=?", (source_id,)) == 1
    bug = _value(env.db, "tf-bug", defect_id)
    assert bug["tf-b-status"] == "closed"
    assert bug["tf-b-fixed-ver"] == [SUCCESSOR]
    links = env.client.get(
        f"{RELEASE}/{source_id}/successors", headers=_H(env.keys["b"]["key"])
    ).json()["links"]
    assert links[0]["status"] == "released"


def test_us2_as3_released_failure_appends_risk_and_rollback_receipts(env):
    source_id = _seal_ok(env)
    # 先通过 075 实测并发布原版（本场景是无后继链接的历史发布，随后才报告故障）。
    rev = _advance_test_accept(
        env, VERSION, source_id, 1, operation_id="att-source-accept"
    )
    release = env.client.post(
        f"{RELEASE}/{source_id}/release", headers=_H(env.keys["a"]["key"]),
        json={"operation_id": "rel-source", "expected_revision": rev,
              "artifact_digest": _digest(env)},
    )
    assert release.status_code == 200, release.text
    before = _delivery_row(env.db, source_id)
    # 发布后用户报告故障：保留发布事实，只追加风险、后继责任与回执。
    failed = _fail_attempt(env, source_id, release.json()["revision"])
    assert failed.status_code == 200, failed.text
    data = failed.json()
    assert data["post_release"] is True
    after = _delivery_row(env.db, source_id)
    assert after["status"] == "released"
    assert after["manifest"] == before["manifest"]
    assert after["artifact_digest"] == before["artifact_digest"]
    assert data["successor"]["successor_version_id"] == SUCCESSOR
    # 追加实际部署、风险与回滚的独立回执；原发布事件仍在。
    for index, kind in enumerate(("deployed", "risk", "rolled_back")):
        resp = env.client.post(
            f"{RELEASE}/{source_id}/deployments", headers=_H(env.keys["a"]["key"]),
            json={"operation_id": f"dep-{kind}", "expected_revision": after["revision"] + index,
                  "kind": kind, "target": "prod-155",
                  "evidence": {"receipt": f"{kind}.log", "version": VERSION},
                  "body": {"risk": "用户升级后按钮不可用", "rollback": kind == "rolled_back",
                           "successor_version_id": SUCCESSOR}},
        )
        assert resp.status_code == 200, resp.text
    deployments = env.client.get(
        f"{RELEASE}/{source_id}/deployments", headers=_H(env.keys["a"]["key"])
    )
    assert deployments.status_code == 200, deployments.text
    kinds = [item["kind"] for item in deployments.json()["receipts"]]
    assert kinds == ["deployed", "risk", "rolled_back"]
    view = env.client.get(f"{RELEASE}/{source_id}", headers=_H(env.keys["b"]["key"])).json()
    assert "released" in [event["kind"] for event in view["events"]]
    assert _count(env.db, "SELECT COUNT(*) FROM deployment_receipts") == 3
