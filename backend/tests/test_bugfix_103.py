"""103：BUG-v1.20.22-01 回归——④有设计无run封版后，测试Agent可生成run并完成⑤/⑥。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


from tableflow import auth, contract_binding
from tableflow.db import connect_write
from test_delivery_073 import (  # noqa: F401
    CASE,
    PROJECT,
    RELEASE,
    RUN,
    VERSION,
    _H,
    _seal,
    _value,
    env,
)

_ = env  # pytest fixture 通过模块导入；显式引用避免 F811


def _issue(db: Path, label: str, subject: str) -> tuple[str, str]:
    conn = connect_write(db)
    try:
        rec, raw = auth.issue_key(
            conn, label, subject_id=subject, project_id=PROJECT,
            scope=["init", "work", "delivery"],
        )
        conn.commit()
        return rec["id"], raw
    finally:
        conn.close()


def _prepare_managed_test_actor(env, a_key_id: str, b_key_id: str) -> None:
    """补齐073夹具测试Agent角色/入口凭据引用，并记录一次连通性校验。"""
    import sqlite3

    conn = sqlite3.connect(env.db)
    conn.row_factory = sqlite3.Row
    try:
        state = conn.execute(
            "SELECT agents, entries FROM project_inits WHERE project_id = ?", (PROJECT,)
        ).fetchone()
        agents = json.loads(state["agents"])
        for agent in agents:
            agent["device_id"] = "dev-local"
            if agent["id"] == "agent-a":
                agent["role"] = "dev"
            elif agent["id"] == "agent-b":
                agent["role"] = "test"
        entries = json.loads(state["entries"])
        for entry in entries:
            if entry["id"] == "e-a":
                entry["credential_ref"] = a_key_id
            elif entry["id"] == "e-b":
                entry["credential_ref"] = b_key_id
        conn.execute(
            "UPDATE project_inits SET agents = ?, entries = ? WHERE project_id = ?",
            (json.dumps(agents, ensure_ascii=False), json.dumps(entries, ensure_ascii=False), PROJECT),
        )
        conn.commit()
    finally:
        conn.close()
    conn = connect_write(env.db)
    try:
        state = __import__("tableflow.init_flow", fromlist=["_load_state"])._load_state(conn, PROJECT)
    finally:
        conn.close()
    resp = env.client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        headers=_H(env.keys["b"]["key"]), json={"entry_id": "e-b"},
    )
    assert resp.status_code == 200, resp.text


def _bind_board6(db: Path) -> None:
    conn = connect_write(db)
    try:
        contract_binding.bind_new_project(conn, PROJECT)
        conn.commit()
    finally:
        conn.close()


def _attempt_pass(env, delivery_id: str, revision: int) -> None:
    digest = "sha256:" + hashlib.sha256(env.artifact.read_bytes()).hexdigest()
    resp = env.client.post(
        f"{RELEASE}/{delivery_id}/attempts",
        headers=_H(env.keys["b"]["key"]),
        json={
            "operation_id": "att-sealed-run", "expected_revision": revision,
            "kind": "mandatory", "case_id": CASE, "entry": "browser-ui",
            "steps": ["打开版本页", "按用户路径操作"], "expected": "成品摘要与清单一致",
            "actual": "用户看到正确结果", "outcome": "pass",
            "evidence": {"screenshot": "att.png", "digest": digest},
            "environment": {
                "site": "b-site", "deployment_generation": "gen-1",
                "launch_state": "first_install", "artifact_digest": digest,
                "reset_before": True, "cleaned_after": True,
            },
        },
    )
    assert resp.status_code == 200, resp.text


def test_sealed_design_no_run_can_materialize_runs_and_finish_test_lights(env):
    # 同时覆盖 board@6 绑定（bug 现场为 board@6）
    _bind_board6(env.db)
    env.keys["a"]["id"], env.keys["a"]["key"] = _issue(env.db, "agent-a-dev", "agent-a")
    env.keys["b"]["id"], env.keys["b"]["key"] = _issue(env.db, "agent-b-test", "agent-b")
    _prepare_managed_test_actor(env, env.keys["a"]["id"], env.keys["b"]["id"])
    # ④done、设计清单2? 用1条CASE、无run
    patch = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["a"]["key"]),
        json={"values": {"tf-v-case-list": [CASE], "tf-v-runs": []}},
    )
    assert patch.status_code == 200, patch.text
    sealed = _seal(env, config_contract={"contract": "board@6", "protocol": "protocol@3"})
    assert sealed.status_code == 200, sealed.text
    delivery_id = sealed.json()["delivery_id"]
    # 封版后通用写仍拒绝修改 测试用例
    generic = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["a"]["key"]),
        json={"values": {"tf-v-runs": [RUN]}},
    )
    assert generic.status_code == 409, generic.text
    # 授权测试命令：封版后生成run并关联版本
    runs = env.client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-runs",
        headers=_H(env.keys["b"]["key"]), json={},
    )
    assert runs.status_code == 200, runs.text
    assert runs.json()["runs"] == [RUN]
    assert _value(env.db, "tf-ver", VERSION)["tf-v-runs"] == [RUN]
    # 测试Agent执行run并推进⑤
    exec_run = env.client.patch(
        f"/api/agent/tables/tf-run/rows/{RUN}",
        headers=_H(env.keys["b"]["key"]),
        json={"values": {
            "tf-r-state": "done", "tf-r-result": "pass",
            "tf-r-evidence": "sealed execution evidence",
        }},
    )
    assert exec_run.status_code == 200, exec_run.text
    test_done = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]),
        json={"values": {"tf-v-stage-test": "done"}},
    )
    assert test_done.status_code == 200, test_done.text
    # ⑥需有效用户实测：封版后记录必测尝试，再推进⑥
    view = env.client.get(
        f"{RELEASE}/by-version/{VERSION}", headers=_H(env.keys["b"]["key"])
    ).json()
    _attempt_pass(env, delivery_id, view["revision"])
    accept = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]),
        json={"values": {"tf-v-stage-test-accept": "done"}},
    )
    assert accept.status_code == 200, accept.text
    assert _value(env.db, "tf-ver", VERSION)["tf-v-node-5" if False else "tf-v-stage-test-accept"] == "done"
