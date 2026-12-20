"""076/098：用户旅程失败不再自动建继任版本/派修/否决（A7方案A）回归。"""

from __future__ import annotations

import hashlib

from test_delivery_073 import (  # noqa: F401
    CASE,
    PROJECT,
    RELEASE,
    VERSION,
    _H,
    _count,
    _delivery_row,
    _seal,
    _value,
    env,
)

_ = env  # pytest fixture 通过模块导入；显式引用避免 F811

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


def _seal_ok(env) -> str:
    resp = _seal(env)
    assert resp.status_code == 200, resp.text
    return resp.json()["delivery_id"]


def test_failure_returns_candidate_without_successor_or_fix_work(env):
    """098 A7-A：失败不自动建继任版本、不建派修/缺陷、不写永久否决。"""
    source_id = _seal_ok(env)
    before = _delivery_row(env.db, source_id)
    failed = _attempt(
        env, source_id, 1, operation_id="att-fail", outcome="fail",
        expected="用户提交后只看到一条缺陷", actual="用户看到按钮不可用且重复缺陷",
        evidence={"screenshot": "fail.png", "count": 2},
    )
    assert failed.status_code == 200, failed.text
    data = failed.json()
    assert data["outcome"] == "fail" and data["vetoed"] is False
    assert data["defect_id"] is None and data["fix_work_id"] is None and data["successor"] is None
    assert data["requires_confirmation"] is True
    cand = data["defect_candidate"]
    assert cand["type"] == "bug" and cand["found_version"] == VERSION
    assert cand["case_id"] == CASE and cand["requires_confirmation"] is True
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-ver' AND id=?", (SUCCESSOR,)) == 0
    assert _count(env.db, "SELECT COUNT(*) FROM successor_links") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-bug'") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='defect_fix'") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_vetoes") == 0
    after = _delivery_row(env.db, source_id)
    assert after["manifest_digest"] == before["manifest_digest"]
    assert after["artifact_digest"] == before["artifact_digest"]
    journey = env.client.get(
        f"{RELEASE}/{source_id}/journey", headers=_H(env.keys["b"]["key"])
    ).json()
    assert journey["veto"] is None
    assert journey["case_status"][CASE]["failed"] is True


def test_environment_block_does_not_create_successor_or_defect(env):
    """098 兼容：环境阻塞仍不记缺陷、不建继任版本。"""
    source_id = _seal_ok(env)
    H_b = _H(env.keys["b"]["key"])
    block = env.client.post(
        f"{RELEASE}/{source_id}/blocks", headers=H_b,
        json={"operation_id": "blk-1", "expected_revision": 1,
              "case_id": CASE, "reason": "现场本机服务无法启动，仅有模拟数据",
              "recovery_owner": "现场管理员", "environment": {"site": "b-site"}},
    )
    assert block.status_code == 200, block.text
    assert block.json()["defect_recorded"] is False
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-bug'") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='defect_fix'") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM successor_links") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_vetoes") == 0


def test_successor_read_endpoints_remain_readable(env):
    """098 兼容：既有只读后继/继承接口仍可读取（即使没有后继记录）。"""
    source_id = _seal_ok(env)
    H_b = _H(env.keys["b"]["key"])
    successors = env.client.get(f"{RELEASE}/{source_id}/successors", headers=H_b)
    assert successors.status_code == 200, successors.text
    assert successors.json()["links"] == []
    inheritance = env.client.get(f"{RELEASE}/{source_id}/inheritance", headers=H_b)
    assert inheritance.status_code == 200, inheritance.text
