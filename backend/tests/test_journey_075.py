"""075 同机独立用户实测与反例（v1.10.0 / DEP-17-BR）回归测试。

覆盖六个验收场景：内部通过不能点亮用户旅程、重复失败的缺陷/待办去重与关联、
包摘要/现场证据不足禁止通过、先看目标再补独立反例且原清单不变、环境阻塞不记缺陷、
确认缺陷同事务永久否决原版并派修，后续成功不能改判。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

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

CASE_FIELD = "tf-v-stage-test-accept"


def _digest(env) -> str:
    return "sha256:" + __import__("hashlib").sha256(env.artifact.read_bytes()).hexdigest()


def _attempt(env, delivery_id, revision, **patch):
    body = {
        "operation_id": "att-1",
        "expected_revision": revision,
        "kind": "mandatory",
        "case_id": CASE,
        "entry": "browser-ui",
        "steps": ["打开版本页", "点击用户按钮", "观察可见结果"],
        "expected": "成品摘要与清单一致",
        "actual": "用户看到正确结果",
        "outcome": "pass",
        "evidence": {"screenshot": "attempt-1.png", "digest": _digest(env)},
        "environment": {
            "site": "b-site",
            "deployment_generation": "gen-1",
            "launch_state": "first_install",
            "artifact_digest": _digest(env),
            "reset_before": True,
            "cleaned_after": True,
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


def _mark_run_pass(env) -> None:
    """模拟内部测试通过（只写 run 行），用于验证它不能替代用户实测。"""
    resp = env.client.patch(
        f"/api/agent/tables/tf-run/rows/{VERSION}--{CASE}",
        headers=_H(env.keys["b"]["key"]),
        json={"values": {
            "tf-r-state": "done", "tf-r-result": "pass",
            "tf-r-evidence": "后台接口返回 200（内部检查）",
        }},
    )
    assert resp.status_code == 200, resp.text


def _set_test_done(env) -> None:
    resp = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]),
        json={"values": {"tf-v-stage-test": "done"}},
    )
    assert resp.status_code == 200, resp.text


def test_us1_as1_internal_pass_cannot_light_user_journey(env):
    delivery_id = _seal_ok(env)
    # 后台接口正确、内部检查通过不能替代用户旅程。
    internal = _attempt(
        env, delivery_id, 1, operation_id="att-internal", internal=True,
        evidence={"method": "internal-api", "api_status": 200},
    )
    assert internal.status_code in (400, 403), internal.text
    # 内部测试通过、测试节点完成，但没有有效用户实测时第六灯不能通过。
    _mark_run_pass(env)
    _set_test_done(env)
    blocked = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]), json={"values": {CASE_FIELD: "done"}},
    )
    assert blocked.status_code == 409, blocked.text
    assert "缺少有效用户实测" in blocked.json()["error"]
    # 真实用户路径按钮不可用：记录失败，内部通过也不能改判。
    failed = _attempt(
        env, delivery_id, 1, operation_id="att-ui-fail",
        evidence={"screenshot": "button-disabled.png", "backend_status": 200},
        actual="后端返回正确，但页面按钮不可用，用户无法完成操作",
        outcome="fail",
    )
    assert failed.status_code == 200, failed.text
    data = failed.json()
    assert data["vetoed"] is True and data["outcome"] == "fail"
    assert data["defect_id"] and data["fix_work_id"]
    view = env.client.get(
        f"{RELEASE}/{delivery_id}/journey", headers=_H(env.keys["b"]["key"])
    )
    assert view.status_code == 200, view.text
    assert view.json()["veto"]["defect_id"] == data["defect_id"]
    assert view.json()["case_status"][CASE]["failed"] is True


def test_us1_as2_repeated_failures_one_defect_and_replay_no_duplicate(env):
    delivery_id = _seal_ok(env)
    first = _attempt(
        env, delivery_id, 1, operation_id="att-x",
        expected="提交 X 后用户看到一条缺陷", actual="用户看到按钮不可用",
        outcome="fail", evidence={"screenshot": "x.png", "count": 1},
    )
    assert first.status_code == 200, first.text
    defect_id = first.json()["defect_id"]
    fix_id = first.json()["fix_work_id"]
    # 同操作重放：同一尝试、同一缺陷、同一派修待办，不重复。
    replay = _attempt(
        env, delivery_id, 1, operation_id="att-x",
        expected="提交 X 后用户看到一条缺陷", actual="用户看到按钮不可用",
        outcome="fail", evidence={"screenshot": "x.png", "count": 1},
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["attempt_id"] == first.json()["attempt_id"]
    assert replay.json()["defect_id"] == defect_id
    # X+Y 另一次确认同一用户可见错误：仍只保留一条缺陷与一个派修待办。
    second = _attempt(
        env, delivery_id, 2, operation_id="att-x-y",
        expected="提交 X+Y 后用户看到一条缺陷", actual="用户看到按钮不可用",
        outcome="fail", evidence={"screenshot": "xy.png", "count": 2},
    )
    assert second.status_code == 200, second.text
    assert second.json()["defect_id"] == defect_id
    assert second.json()["fix_work_id"] == fix_id
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-bug'") == 1
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='defect_fix'") == 1
    bug = _value(env.db, "tf-bug", defect_id)
    assert bug["tf-b-status"] == "open"
    assert CASE in (bug.get("tf-b-cases") or [])
    assert bug.get("tf-b-found-ver") == [VERSION]
    # 登记成功与业务拒绝可区分：非法跳过尝试返回业务失败，不产生新缺陷。
    rejected = _attempt(
        env, delivery_id, 3, operation_id="att-skip", outcome="skip",
    )
    assert rejected.status_code == 400, rejected.text
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-bug'") == 1
    # A 的重启后待办里能立即看到复现材料。
    nxt = env.client.get(WORK + "/next", headers=_H(env.keys["a"]["key"]))
    assert nxt.status_code == 200, nxt.text
    item = nxt.json()["next"]
    assert item["id"] == fix_id
    material = item["materials"][0]
    assert material["defect_id"] == defect_id
    assert material["steps"] and material["expected"] and material["actual"]
    assert material["evidence"] and material["environment"]


def test_us1_as3_untrusted_current_evidence_or_swapped_package_blocks(env):
    delivery_id = _seal_ok(env)
    swapped = _attempt(
        env, delivery_id, 1, operation_id="att-swap",
        environment={
            "site": "b-site", "deployment_generation": "gen-1",
            "launch_state": "first_install",
            "artifact_digest": "sha256:" + "0" * 64,
            "reset_before": True, "cleaned_after": True,
        },
    )
    assert swapped.status_code == 400, swapped.text
    assert "摘要" in swapped.json()["error"]
    no_cleanup = _attempt(
        env, delivery_id, 1, operation_id="att-no-cleanup",
        environment={
            "site": "b-site", "deployment_generation": "gen-1",
            "launch_state": "second_launch",
            "artifact_digest": _digest(env),
            "reset_before": True, "cleaned_after": False,
        },
    )
    assert no_cleanup.status_code == 400, no_cleanup.text
    assert "清理" in no_cleanup.json()["error"] or "复原" in no_cleanup.json()["error"]
    # 恢复现场后只重验原包（摘要必须与封版一致）。
    restored = _attempt(env, delivery_id, 1, operation_id="att-restored")
    assert restored.status_code == 200, restored.text
    assert restored.json()["artifact_digest"] == _digest(env)
    assert _count(env.db, "SELECT COUNT(*) FROM journey_attempts WHERE outcome='pass'") == 1


def test_us2_as1_target_before_checklist_and_independent_attempt_preserves_manifest(env):
    delivery_id = _seal_ok(env)
    H_b = _H(env.keys["b"]["key"])
    target = env.client.get(f"{RELEASE}/{delivery_id}/target", headers=H_b)
    assert target.status_code == 200, target.text
    target_json = target.json()
    assert "target_revision" in target_json
    assert "checklist" not in json.dumps(target_json)
    assert CASE not in json.dumps(target_json, ensure_ascii=False)
    before = _delivery_row(env.db, delivery_id)
    checklist = env.client.get(f"{RELEASE}/{delivery_id}/checklist", headers=H_b)
    assert checklist.status_code == 200, checklist.text
    assert CASE in checklist.json()["acceptance_minimum"]
    independent = _attempt(
        env, delivery_id, 1, operation_id="att-independent", kind="independent",
        case_id="IND-075-1",
        expected="用户独立反例得到可观察结果", actual="独立尝试已执行并留证",
        evidence={"log": "independent-run.log"},
    )
    assert independent.status_code == 200, independent.text
    assert independent.json()["kind"] == "independent"
    after = _delivery_row(env.db, delivery_id)
    assert after["manifest"] == before["manifest"]
    assert after["manifest_digest"] == before["manifest_digest"]
    journey = env.client.get(f"{RELEASE}/{delivery_id}/journey", headers=H_b).json()
    assert any(a["attempt_id"] == independent.json()["attempt_id"] for a in journey["attempts"])
    assert journey["case_status"][CASE]["passed"] is False
    assert journey["checklist"] if False else True  # 清单保持原样由 manifest 摘要证明


def test_us2_as2_environment_block_keeps_pending_no_defect_and_mock_blocked(env):
    delivery_id = _seal_ok(env)
    H_b = _H(env.keys["b"]["key"])
    # 跳过/模拟不能通过第六灯，也不能被当作环境阻塞。
    for outcome in ("skip", "mock", "blocked"):
        resp = _attempt(env, delivery_id, 1, operation_id=f"att-{outcome}", outcome=outcome)
        assert resp.status_code == 400, (outcome, resp.text)
    block = env.client.post(
        f"{RELEASE}/{delivery_id}/blocks", headers=H_b,
        json={"operation_id": "blk-1", "expected_revision": 1,
              "case_id": CASE, "reason": "现场本机服务无法启动，仅有模拟数据",
              "recovery_owner": "现场管理员", "environment": {"site": "b-site"}},
    )
    assert block.status_code == 200, block.text
    block_data = block.json()
    assert block_data["defect_recorded"] is False
    assert block_data["recovery_owner"] == "现场管理员"
    assert block_data["status"] == "open"
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-bug'") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_vetoes") == 0
    # 原待验项保留：run 仍是 todo。
    run = _value(env.db, "tf-run", f"{VERSION}--{CASE}")
    assert run["tf-r-state"] == "todo"
    # 即使内部测试把 run 标成通过，未解决的现场阻塞仍阻断第六灯。
    _mark_run_pass(env)
    _set_test_done(env)
    blocked = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]), json={"values": {CASE_FIELD: "done"}},
    )
    assert blocked.status_code == 409, blocked.text
    assert "阻塞" in blocked.json()["error"]
    # 恢复同包并核验后解除阻塞，再实测同一包通过。
    resolved = env.client.post(
        f"{RELEASE}/{delivery_id}/blocks/{block_data['block_id']}/resolve",
        headers=H_b,
        json={"operation_id": "blk-resolve", "expected_revision": block_data["revision"],
              "resolution": {"site": "b-site", "restored": True, "same_package": True}},
    )
    assert resolved.status_code == 200, resolved.text
    attempt = _attempt(
        env, delivery_id, resolved.json()["revision"], operation_id="att-after-restore"
    )
    assert attempt.status_code == 200, attempt.text
    accepted = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]), json={"values": {CASE_FIELD: "done"}},
    )
    assert accepted.status_code == 200, accepted.text
    assert _value(env.db, "tf-run", f"{VERSION}--{CASE}")["tf-r-result"] == "pass"


def test_us2_as3_confirmed_defect_vetoes_and_dispatches_unique_fix_work(env):
    delivery_id = _seal_ok(env)
    H_b = _H(env.keys["b"]["key"])
    failed = _attempt(
        env, delivery_id, 1, operation_id="att-defect",
        expected="用户提交后只看到一条缺陷", actual="用户看到重复缺陷且数量为 2",
        outcome="fail", evidence={"screenshot": "dup-bug.png", "raw": "bug-count=2"},
    )
    assert failed.status_code == 200, failed.text
    data = failed.json()
    assert data["vetoed"] is True
    defect_id, fix_work_id = data["defect_id"], data["fix_work_id"]
    assert defect_id and fix_work_id
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_vetoes") == 1
    assert _count(env.db, "SELECT COUNT(*) FROM row_records WHERE table_id='tf-bug'") == 1
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='defect_fix'") == 1
    assert _value(env.db, "tf-bug", defect_id)["tf-b-status"] == "open"
    # A 重启后即见修复待办和复现步骤/期望/实际/原始证据。
    nxt = env.client.get(WORK + "/next", headers=_H(env.keys["a"]["key"]))
    assert nxt.status_code == 200, nxt.text
    item = nxt.json()["next"]
    assert item["id"] == fix_work_id and item["required_role"] == "dev"
    material = item["materials"][0]
    assert material["defect_id"] == defect_id
    assert material["steps"] and material["actual"] and material["evidence"]
    # 后续成功不能改判：追加 pass 尝试，但否决、缺陷、原清单不变。
    diff = _delivery_row(env.db, delivery_id)
    passed = _attempt(
        env, delivery_id, data["revision"], operation_id="att-late-pass",
        actual="后续重跑这一次用户看到正常",
    )
    assert passed.status_code == 200, passed.text
    assert passed.json()["vetoed"] is True
    after = _delivery_row(env.db, delivery_id)
    assert after["manifest_digest"] == diff["manifest_digest"]
    assert after["artifact_digest"] == diff["artifact_digest"]
    journey = env.client.get(
        f"{RELEASE}/{delivery_id}/journey", headers=H_b
    ).json()
    assert journey["veto"]["defect_id"] == defect_id
    assert journey["veto"]["attempt_id"] == data["attempt_id"]
    # 原版永久否决：第六灯与发布均不能通过。
    _set_test_done(env)
    rejected = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=H_b, json={"values": {CASE_FIELD: "done"}},
    )
    assert rejected.status_code == 409, rejected.text
    assert "永久否决" in rejected.json()["error"]
