"""121-AR：技能脚本在 board@8 双状态项目上的自适应与端到端回归。"""

from __future__ import annotations

import json
import os

import httpx
import sqlite3
import subprocess
import sys
from test_dual_state_117_118 import _dual_seed
from test_skill_e2e_083 import REPO_ROOT, running_board

ADMIN = "admin-skill-121"
POST = "p083e2e"


def _run_skill(base: str, key: str, skill: str, args: list[str]):
    script = REPO_ROOT / "skills" / skill / "scripts" / f"{skill.replace('-', '_')}.py"
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": POST,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-121",
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(REPO_ROOT),
    )
    raw = (proc.stdout or "") + (proc.stderr or "")
    report = None
    start = (proc.stdout or "").find("{")
    if start >= 0:
        try:
            report = json.loads(proc.stdout[start:])
        except json.JSONDecodeError:
            report = None
    return proc.returncode, report, raw


def _identity(base: str):
    import urllib.request

    req = urllib.request.Request(
        f"{base}/api/admin/projects/{POST}/identity/init",
        data=b"{}", method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Admin-Token", ADMIN)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    keys = {}
    for item in data["keys"]:
        keys.setdefault(item["role"], item["api_key"])
    return keys


def _seed_121():
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    project = seed["projects"][0]
    by_id = {t["id"]: t for t in project["tables"]}
    # 独立需求改用 121-AR 与真实规格目录
    indep_row = by_id["t-indep"]["rows"][0]
    indep_row["id"] = "121-AR"
    indep_values = indep_row["values"]
    indep_values[fids["t-indep"]["编号"]] = "121-AR"
    indep_values[fids["t-indep"]["规格目录"]] = "specs/121-skill-dual-state-adaptation"
    indep_values[fids["t-indep"]["条款"]] = "技能双状态适配更新"
    indep_values[fids["t-indep"]["开发状态"]] = "pending"
    indep_values[fids["t-indep"]["测试状态"]] = "pending"
    for name in (
        "speckit-constitution状态", "speckit-specify状态", "speckit-plan状态",
        "speckit-task状态", "speckit-implement状态", "speckit-clarify状态",
        "speckit-analyze状态", "speckit-checklist状态",
    ):
        if name in fids["t-indep"]:
            indep_values[fids["t-indep"][name]] = (
                "done" if name in ("speckit-constitution状态", "speckit-specify状态")
                else "na" if name in ("speckit-clarify状态", "speckit-analyze状态", "speckit-checklist状态")
                else "todo"
            )
    ver_values = by_id["t-ver"]["rows"][0]["values"]
    ver_values[fids["t-ver"]["独立需求管理"]] = ["121-AR"]
    ver_values[fids["t-ver"]["依赖需求管理"]] = []
    ver_values[fids["t-ver"]["关联的已知bug"]] = []
    ver_values[fids["t-ver"]["测试设计"]] = "done"
    ver_values[fids["t-ver"]["版本需求设计"]] = "done"
    case_values = by_id["t-case"]["rows"][0]["values"]
    case_values[fids["t-case"]["来源独立需求"]] = ["121-AR"]
    return seed, fids


def test_121_register_dual_state_requirement_and_bug(tmp_path, monkeypatch):
    seed = _dual_seed()
    seed.pop("field_ids")
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with running_board(seed, tmp_path) as (base, db):
        keys = _identity(base)
        dev_key = keys["dev"]
        item = {
            "kind": "new_spec", "id": "122-AR",
            "dir": "specs/122-sample", "clause": "新增需求条款",
        }
        code, report, raw = _run_skill(
            base, dev_key, "tf-register",
            ["--json", json.dumps(item, ensure_ascii=False)],
        )
        assert code == 0, raw
        cid = report["confirmation_id"]
        code2, report2, raw2 = _run_skill(
            base, dev_key, "tf-register",
            ["--json", json.dumps(item, ensure_ascii=False), "--apply", "--confirm", cid],
        )
        assert code2 == 0, raw2
        conn = sqlite3.connect(db)
        try:
            raw_indep = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-indep' AND id='122-AR'"
            ).fetchone()
            fields = {
                row[1]: row[0]
                for row in conn.execute("SELECT id, name FROM fields WHERE table_id='t-indep'")
            }
            values = json.loads(raw_indep[0])
            assert values[fields["开发状态"]] == "pending"
            assert values[fields["测试状态"]] == "pending"
            assert "验收状态" not in fields
            bug_item = {
                "type": "bug", "id": "BUG-v1.0.0-99",
                "title": "双状态缺陷", "severity": "major", "source": "test",
                "found_version": "v1.0.0", "evidence": "复现证据",
            }
            code3, report3, raw3 = _run_skill(
                base, keys["test"], "tf-register",
                ["--json", json.dumps(bug_item, ensure_ascii=False)],
            )
            assert code3 == 0, raw3
            cid3 = report3["confirmation_id"]
            code4, _r4, raw4 = _run_skill(
                base, keys["test"], "tf-register",
                ["--json", json.dumps(bug_item, ensure_ascii=False),
                 "--apply", "--confirm", cid3],
            )
            assert code4 == 0, raw4
            bug_fields = {
                row[1]: row[0]
                for row in conn.execute("SELECT id, name FROM fields WHERE table_id='t-bug'")
            }
            raw_bug = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-bug' AND id='BUG-v1.0.0-99'"
            ).fetchone()
            bug_values = json.loads(raw_bug[0])
            assert bug_values[bug_fields["开发状态"]] == "pending"
            assert bug_values[bug_fields["测试状态"]] == "pending"
        finally:
            conn.close()


def test_121_lifecycle_skills_unlink_and_drop_on_board8(tmp_path, monkeypatch):
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with running_board(seed, tmp_path) as (base, db):
        keys = _identity(base)
        dev_key = keys["dev"]
        code, report, raw = _run_skill(
            base, dev_key, "tf-lifecycle",
            ["--version", "v1.0.0", "--action", "unlink", "--spec", "REQ-1",
             "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code == 0, raw
        assert report and report["result"] == "success"
        conn = sqlite3.connect(db)
        try:
            row = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
            ).fetchone()[0])
            assert row[fids["t-ver"]["独立需求管理"]] == []
            assert row[fids["t-ver"]["测试设计"]] == "todo"
            assert row[fids["t-ver"]["用例清单"]] == ["CASE-1"]
        finally:
            conn.close()
        code2, report2, raw2 = _run_skill(
            base, dev_key, "tf-lifecycle",
            ["--version", "v1.0.0", "--action", "drop", "--spec", "REQ-1",
             "--reason", "取消范围", "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code2 == 0, raw2
        conn = sqlite3.connect(db)
        try:
            row = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-indep' AND id='REQ-1'"
            ).fetchone()[0])
            assert row[fids["t-indep"]["开发状态"]] == "dropped"
        finally:
            conn.close()


def test_121_dev_implement_and_check_dual_state_e2e(tmp_path, monkeypatch):
    seed, fids = _seed_121()
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with running_board(seed, tmp_path) as (base, db):
        keys = _identity(base)
        dev_key = keys["dev"]
        code, report, raw = _run_skill(
            base, dev_key, "tf-dev-implement",
            ["--version", "v1.0.0", "--repo-root", str(REPO_ROOT),
             "--test-cmd", "true", "--test-timeout", "60", "--apply"],
        )
        assert code == 0, raw[-4000:]
        conn = sqlite3.connect(db)
        try:
            indep = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-indep' AND id='121-AR'"
            ).fetchone()[0])
            assert indep[fids["t-indep"]["开发状态"]] == "done"
            assert indep[fids["t-indep"]["测试状态"]] == "pending"
            ver = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
            ).fetchone()[0])
            assert ver[fids["t-ver"]["开发"]] == "done"
        finally:
            conn.close()
        code2, report2, raw2 = _run_skill(
            base, dev_key, "tf-dev-check",
            ["--version", "v1.0.0", "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code2 == 0, raw2[-4000:]
        conn = sqlite3.connect(db)
        try:
            indep = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-indep' AND id='121-AR'"
            ).fetchone()[0])
            assert indep[fids["t-indep"]["测试状态"]] == "pending"
            ver = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
            ).fetchone()[0])
            assert ver[fids["t-ver"]["开发验收"]] == "done"
        finally:
            conn.close()


def test_121_dev_plan_mixed_bug_version_adaptive(tmp_path, monkeypatch):
    seed, fids = _seed_121()
    by_id = {t["id"]: t for t in seed["projects"][0]["tables"]}
    ver_values = by_id["t-ver"]["rows"][0]["values"]
    ver_values[fids["t-ver"]["关联的已知bug"]] = ["BUG-1"]
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with running_board(seed, tmp_path) as (base, _db):
        keys = _identity(base)
        code, report, raw = _run_skill(
            base, keys["dev"], "tf-dev-plan",
            ["--version", "v1.0.0", "--repo-root", str(REPO_ROOT), "--dry-run"],
        )
        assert code == 0, raw[-3000:]
        assert report and report["result"] == "success", raw[-2000:]
        # 缺陷证据分支应被实际检查，不得因缺少旧「状态」字段失败
        assert any(c.get("name") == "本版缺陷有复现证据" for c in report.get("checks", []))


def test_121_cleanup_preserves_active_carryover_mounts(tmp_path, monkeypatch):
    seed = _dual_seed(version_done=("开发", "开发验收", "测试", "测试验收"))
    fids = seed.pop("field_ids")
    by_id = {t["id"]: t for t in seed["projects"][0]["tables"]}
    ver_values = by_id["t-ver"]["rows"][0]["values"]
    ver_values[fids["t-ver"]["依赖需求管理"]] = []
    ver_values[fids["t-ver"]["关联的已知bug"]] = []
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with running_board(seed, tmp_path) as (base, _db):
        keys = _identity(base)
        dev_key = keys["dev"]
        with httpx.Client(base_url=base, trust_env=False) as c:
            rr = c.post(
                f"/api/agent/projects/{POST}/versions",
                headers={"X-API-Key": dev_key, "X-Origin": "agent"},
                json={"version": "v1.1.0"},
            )
            assert rr.status_code == 200, rr.text
            # BUG-v1.23.39-01：需求对象不再设测试状态；开发 done 即允许作为未闭环对象显式顺延
            # BUG-v1.23.39-01：需求开发 done 即闭环不可再顺延；用未完成（pending）需求验证 cleanup 保留活动顺延
            rr = c.patch(
                "/api/agent/tables/t-indep/rows/REQ-1",
                headers={"X-API-Key": dev_key, "X-Origin": "agent"},
                json={"values": {fids["t-indep"]["开发状态"]: "pending"}},
            )
            assert rr.status_code == 200, rr.text
            rr = c.patch(
                "/api/agent/tables/t-indep/rows/REQ-1",
                headers={"X-API-Key": keys["test"], "X-Origin": "agent"},
                json={"values": {fids["t-indep"]["测试状态"]: "failed"}},
            )
            assert rr.status_code == 400, rr.text
            rr = c.post(
                f"/api/agent/projects/{POST}/versions/v1.0.0/carry-over",
                headers={"X-API-Key": dev_key, "X-Origin": "agent"},
                json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "下一版继续"},
            )
            assert rr.status_code == 200, rr.text
            pf = c.post(
                f"/api/agent/projects/{POST}/versions/v1.0.0/release/preflight",
                headers={"X-API-Key": dev_key, "X-Origin": "agent"}, json={},
            )
            assert pf.status_code == 200, pf.text
        code, report, raw = _run_skill(
            base, dev_key, "tf-lifecycle",
            ["--version", "v1.0.0", "--action", "cleanup",
             "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code == 0, raw
        assert report and report["result"] == "success"
        with httpx.Client(base_url=base, trust_env=False) as c:
            source = c.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
            target = c.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
            assert "REQ-1" in source[fids["t-ver"]["独立需求管理"]]
            assert "REQ-1" in target[fids["t-ver"]["独立需求管理"]]
            carry = c.get(
                f"/api/projects/{POST}/versions/v1.0.0/carry-overs"
            ).json()["data"]["carry_overs"]
            assert any(x["status"] == "active" and x["object_id"] == "REQ-1" for x in carry)
            pf = c.post(
                f"/api/agent/projects/{POST}/versions/v1.0.0/release/preflight",
                headers={"X-API-Key": dev_key, "X-Origin": "agent"}, json={},
            )
            assert pf.status_code == 200, pf.text
