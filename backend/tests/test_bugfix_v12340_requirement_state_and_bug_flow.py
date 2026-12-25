"""BUG-v1.23.39-01/02 修复回归（v1.23.40）。

- 需求对象（独立需求/依赖需求）不再设测试状态：写入拒绝、历史只读、⑥/发布对象闭环只校验
  缺陷、进度按开发 done 计、测试设计不因需求状态自动全量纳入来源用例；
- 失败用例来源为既有缺陷时 tf-test-check 登记原缺陷测试状态 failed 并复用、不新建缺陷、
  不关闭原缺陷；通过登记 passed；重放幂等；来源悬空拒绝零写入；无来源新失败才生成候选。
"""

from __future__ import annotations

import copy
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed

ROOT = Path(__file__).resolve().parents[2]
TEST_CHECK = ROOT / "skills" / "tf-test-check" / "scripts" / "tf_test_check.py"
TEST_PLAN = ROOT / "skills" / "tf-test-plan" / "scripts" / "tf_test_plan.py"


def _h(key, origin="agent"):
    return {"X-API-Key": key, "X-Origin": origin}


def _tables(seed):
    return {table["id"]: table for table in seed["projects"][0]["tables"]}


def _row(seed, table_id, row_id):
    for row in _tables(seed)[table_id]["rows"]:
        if row["id"] == row_id:
            return row
    raise AssertionError(f"missing seed row {table_id}/{row_id}")


def _seed_base(*, run_result="fail", case_source_bug=None, bug_test="passed",
               indep_test="failed", dep_test="doing", extra_cases=None, extra_runs=None,
               version_id="v1.0.0", found=()):
    seed = _dual_seed(version_done=("开发", "开发验收", "测试"))
    fids = seed.pop("field_ids")
    tables = _tables(seed)
    vf = fids["t-ver"]
    ver = _row(seed, "t-ver", "v1.0.0")
    ver["values"][vf["发布状态"]] = "planned"
    ver["values"][vf["测试验收"]] = "todo"
    ver["values"][vf["本版发现"]] = list(found)
    ver["values"][vf["本版发现数"]] = len(found)
    ver["values"][vf["测试用例"]] = ["v1.0.0--CASE-1"]
    ver["values"][vf["用例清单"]] = ["CASE-1"]
    if extra_runs:
        ver["values"][vf["测试用例"]] = [f"v1.0.0--{c}" for c in ["CASE-1", *extra_runs]]
        ver["values"][vf["用例清单"]] = ["CASE-1", *extra_runs]
    if found:
        # 已发现版本通常已 dropped/⑥failed；保留历史发现关系。
        ver["values"][vf["发布状态"]] = "dropped"
        ver["values"][vf["测试验收"]] = "failed"
    ir = _row(seed, "t-indep", "REQ-1")
    ir["values"][fids["t-indep"]["开发状态"]] = "done"
    ir["values"][fids["t-indep"]["测试状态"]] = indep_test
    dr = _row(seed, "t-dep", "DEP-1")
    dr["values"][fids["t-dep"]["开发状态"]] = "done"
    dr["values"][fids["t-dep"]["测试状态"]] = dep_test
    br = _row(seed, "t-bug", "BUG-1")
    br["values"][fids["t-bug"]["开发状态"]] = "done"
    br["values"][fids["t-bug"]["测试状态"]] = bug_test
    br["values"][fids["t-bug"]["关联用例"]] = ["CASE-1"]
    cf = fids["t-case"]
    case = _row(seed, "t-case", "CASE-1")["values"]
    case[cf["来源bug"]] = list(case_source_bug) if case_source_bug else []
    case[cf["来源独立需求"]] = []
    case[cf["来源依赖需求"]] = []
    rf = fids["t-run"]
    run = _row(seed, "t-run", "v1.0.0--CASE-1")["values"]
    run[rf["执行状态"]] = "done"
    run[rf["执行结果"]] = run_result
    run[rf["证据"]] = "实测证据"
    for case_id in (extra_cases or []):
        case_name = f"验证 BUG-v1.23.39-01：{case_id}"
        tables["t-case"]["rows"].append({
            "id": case_id,
            "values": {**copy.deepcopy(case), cf["用例号"]: case_id,
                       cf["用例名"]: case_name, cf["来源bug"]: [],
                       cf["来源独立需求"]: [], cf["来源依赖需求"]: []},
        })
        if case_id in (extra_runs or []):
            tables["t-run"]["rows"].append({
                "id": f"{version_id}--{case_id}",
                "values": {**copy.deepcopy(run), rf["执行编号"]: f"{version_id}--{case_id}",
                           rf["用例号"]: case_id, rf["用例"]: [case_id]},
            })
    return seed, fids


def _env_with_delegation(tmp_path, monkeypatch, seed, *, name="bug1240.db"):
    db = tmp_path / name
    write_seed(db, seed)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    client = TestClient(app)
    client.__enter__()
    resp = client.post(
        f"/api/admin/projects/{PROJECT}/identity/init",
        json={}, headers={"X-Admin-Token": ADMIN},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    keys = {
        agent["role"]: next(item["api_key"] for item in data["keys"] if item["agent_id"] == agent["id"])
        for agent in data["agents"]
    }
    agent_ids = {agent["role"]: agent["id"] for agent in data["agents"]}
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO version_delegations (project_id, version_id, revision,"
            " dev_agent, dev_entry, test_agent, test_entry, project_revision, source, status,"
            " created_at, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (PROJECT, "v1.0.0", 1, agent_ids["dev"], None, agent_ids["test"], None, 0,
             "creator", "effective", "2026-12-25T09:30:00+08:00", "agent"),
        )
        conn.commit()
    finally:
        conn.close()
    return client, db, keys, agent_ids


def _get_row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _ver_values(client):
    return client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]


# ---------------------------------------------------------------------------
# BUG-v1.23.39-01 后端语义
# ---------------------------------------------------------------------------


def test_1240_requirement_test_status_writes_rejected_and_history_preserved(tmp_path, monkeypatch):
    seed, fids = _seed_base(indep_test="failed", dep_test="doing")
    client, _db, keys, _ids = _env_with_delegation(tmp_path, monkeypatch, seed)
    try:
        before_indep = _get_row(client, "t-indep", "REQ-1")
        before_dep = _get_row(client, "t-dep", "DEP-1")
        for key in (keys["test"], keys["dev"]):
            for table_id, row_id, field in (
                ("t-indep", "REQ-1", "测试状态"),
                ("t-indep", "REQ-1", "测试不适用理由"),
                ("t-dep", "DEP-1", "测试状态"),
                ("t-dep", "DEP-1", "测试裁决人"),
            ):
                resp = client.patch(
                    f"/api/agent/tables/{table_id}/rows/{row_id}",
                    json={"values": {fids[table_id][field]: "passed" if "理由" not in field and "裁决" not in field else "x"}},
                    headers=_h(key),
                )
                assert resp.status_code == 400, (key, table_id, field, resp.text)
        assert _get_row(client, "t-indep", "REQ-1") == before_indep
        assert _get_row(client, "t-dep", "DEP-1") == before_dep
        # 开发状态写入仍由开发 Agent 正常工作；历史测试状态保持只读值。
        resp = client.patch(
            "/api/agent/tables/t-dep/rows/DEP-1",
            json={"values": {fids["t-dep"]["开发状态"]: "done"}},
            headers=_h(keys["dev"]),
        )
        assert resp.status_code == 200, resp.text
        assert _get_row(client, "t-dep", "DEP-1")[fids["t-dep"]["测试状态"]] == "doing"
    finally:
        client.__exit__(None, None, None)


def test_1240_sixth_gate_ignores_requirement_test_state_but_gates_bugs(tmp_path, monkeypatch):
    seed, fids = _seed_base(indep_test="failed", dep_test="pending", bug_test="passed", run_result="pass")
    client, _db, keys, _ids = _env_with_delegation(tmp_path, monkeypatch, seed, name="gate-pass.db")
    try:
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {fids["t-ver"]["测试验收"]: "done"}},
            headers=_h(keys["test"]),
        )
        assert resp.status_code == 200, resp.text
        assert _ver_values(client)[fids["t-ver"]["测试验收"]] == "done"
        # 反向确认：缺陷测试状态未闭环仍拒绝⑥；同时确认需求历史取值无关。
        p = client.get(f"/api/projects/{PROJECT}/versions/v1.0.0/progress").json()["data"]
        assert p["mode"] == "board8"
        for item in p["objects"]:
            assert item["test_status"] is None and item["test_status_original"] is None
    finally:
        client.__exit__(None, None, None)

    seed, fids = _seed_base(indep_test="passed", dep_test="doing", bug_test="failed", run_result="pass")
    client, _db, keys, _ids = _env_with_delegation(tmp_path, monkeypatch, seed, name="gate-fail.db")
    try:
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {fids["t-ver"]["测试验收"]: "done"}},
            headers=_h(keys["test"]),
        )
        assert resp.status_code == 400, resp.text
        assert "BUG-1" in resp.text
        assert _ver_values(client)[fids["t-ver"]["测试验收"]] == "todo"
    finally:
        client.__exit__(None, None, None)


def test_1240_progress_requirement_completion_uses_dev_status_not_test_history(tmp_path, monkeypatch):
    seed, fids = _seed_base(indep_test="failed", dep_test="failed", bug_test="passed")
    client, db, _keys, _ids = _env_with_delegation(tmp_path, monkeypatch, seed, name="progress.db")
    try:
        p1 = client.get(f"/api/projects/{PROJECT}/versions/v1.0.0/progress").json()["data"]
        assert p1["dev_completion_rate"] == "2/2"
        assert p1["test_pass_rate"] == "2/2"
        assert p1["original_plan_completion_rate"] == "2/2"
        assert p1["effective_scope_completion_rate"] == "2/2"
        assert p1["bugs"]["passed_count"] == 1 and p1["bugs"]["ratio"] == "1/1"
        assert actual_progress_view(p1) == {
            "dev": "2/2", "test": "2/2", "original": "2/2", "effective": "2/2",
            "bugs": (1, 1, "1/1"), "req_test_statuses": [None, None],
        }
        # 直接改写历史需求测试状态值（模拟历史数据/passed），进度结果不得变化。
        conn = sqlite3.connect(db)
        try:
            for table_id, row_id in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
                row = conn.execute(
                    "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
                    (table_id, row_id),
                ).fetchone()
                data = json.loads(row[0])
                data[fids[table_id]["测试状态"]] = "passed"
                conn.execute(
                    "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                    (json.dumps(data, ensure_ascii=False), table_id, row_id),
                )
            conn.commit()
        finally:
            conn.close()
        p2 = client.get(f"/api/projects/{PROJECT}/versions/v1.0.0/progress").json()["data"]
        assert actual_progress_view(p2) == actual_progress_view(p1)
    finally:
        client.__exit__(None, None, None)


def actual_progress_view(p: dict) -> dict:
    return {
        "dev": p["dev_completion_rate"],
        "test": p["test_pass_rate"],
        "original": p["original_plan_completion_rate"],
        "effective": p["effective_scope_completion_rate"],
        "bugs": (p["bugs"]["passed_count"], p["bugs"]["total"], p["bugs"]["ratio"]),
        "req_test_statuses": [item["test_status"] for item in p["objects"]],
    }


def test_1240_board8_template_requirement_computed_fields_use_dev_done():
    from tableflow.templates.template_board8 import build_tables

    tables = {t["id"]: t for t in build_tables("p", "p")}
    fields = {name: options for _fid, name, _type, options in tables["p-ver"]["fields"]}
    for name in ("独立需求已完成/总数", "依赖需求已完成/总数"):
        opts = fields[name]
        assert opts["progress"]["mode"] == "original_plan"
        assert opts["progress"]["dev_field_id"].endswith("-dev-status")
        assert opts["progress"]["dev_done_values"] == ["done"]
        assert "test_field_id" not in opts["progress"]
    for name in ("独立需求是否完成", "依赖需求是否完成"):
        opts = fields[name]
        assert opts["progress"]["dev_field_id"].endswith("-dev-status")
        assert opts["progress"]["dev_done_values"] == ["done"]
    # 已知缺陷指标仍按缺陷测试状态 passed
    bug_ratio = fields["Bug已修复/总数"]
    assert bug_ratio["where"]["field_id"].endswith("-b-test-status")
    assert bug_ratio["where"]["equals"] == "passed"


def test_1240_test_plan_no_longer_auto_includes_all_requirement_source_cases(tmp_path):
    """C04：真实 tf-test-plan CLI——仅挂需求及已知缺陷时，不自动纳入需求全部来源用例，
    仅纳入已知缺陷关联用例，②可推进且不生成 run。"""
    from test_skill_e2e_083 import REPO_ROOT, VERSION, run_skill, running_board, skill_board

    spec_id = "042-AR"
    def _case(case_id: str, *, source: str | None = spec_id, bug: str | None = None):
        values = {"c-id": case_id, "c-name": case_id}
        if source:
            values["c-spec"] = [source]
        if bug:
            values["c-bug"] = [bug]
        return {"id": case_id, "values": values}
    # 3 条 042-AR 来源用例 + 1 条旧缺陷 BUG-1 关联用例；缺陷 BUG-1 关联后者
    source_cases = [_case(f"042-AR-C{i:02d}") for i in range(1, 4)]
    bug_case = _case("BUG-CASE-1", source=None)
    data = skill_board(
        indep_accept="accepted",
        cases=[*source_cases, bug_case],
        bugs=[{
            "id": "BUG-1", "values": {
                "b-id": "BUG-1", "b-title": "已知缺陷", "b-status": "open",
                "b-cases": ["BUG-CASE-1"], "b-severity": "major", "b-source": "test",
            },
        }],
        version_bugs=["BUG-1"],
        version_case_list=[],
    )
    row0 = data["projects"][0]["tables"][0]["rows"][0]["values"]
    row0["v-node-0"] = "done"
    with running_board(data, tmp_path) as (base, db):
        before_cases = sqlite3.connect(db).execute(
            "SELECT COUNT(*) FROM row_records WHERE table_id='t-case'"
        ).fetchone()[0]
        code, report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw[-3000:]
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            ver = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()[0])
        finally:
            conn.close()
        # 仅缺陷 BUG-1 的关联用例 BUG-CASE-1 进入清单；REQ-1/042-AR 的 3 条来源用例不自动全量纳入
        assert ver["v-case-list"] == ["BUG-CASE-1"]
        assert ver["v-node-1"] == "done"
        assert not ver.get("v-runs")
        conn = sqlite3.connect(db)
        try:
            after_cases = conn.execute(
                "SELECT COUNT(*) FROM row_records WHERE table_id='t-case'"
            ).fetchone()[0]
        finally:
            conn.close()
        assert after_cases == before_cases
        assert report and report.get("result") == "success"


# ---------------------------------------------------------------------------
# BUG-v1.23.39-02：tf-test-check 来源缺陷分流（真实 uvicorn + 技能 CLI）
# ---------------------------------------------------------------------------


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _start_uvicorn(db: Path) -> tuple[subprocess.Popen, str]:
    port = _free_port()
    env = {
        **os.environ,
        "TABLEFLOW_DB": str(db),
        "TABLEFLOW_ADMIN_TOKEN": ADMIN,
        "PYTHONPATH": str(ROOT / "backend" / "src"),
        "PYTHONUNBUFFERED": "1",
    }
    env.pop("TABLEFLOW_AUTH_MODE", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tableflow.app:app", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "error"],
        cwd=str(ROOT / "backend"), env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(200):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=1)
            return proc, base
        except Exception:
            time.sleep(0.1)
    proc.terminate()
    raise AssertionError("uvicorn 未就绪")


def _run_check(base: str, key: str, args: list[str]):
    env = {
        **os.environ, "TF_BASE": base, "TF_PROJECT": PROJECT,
        "TF_AGENT": "agent-test", "TF_ORIGIN": "agent", "TF_API_KEY": key,
        "TF_ENV": "test",
    }
    proc = subprocess.run(
        [sys.executable, str(TEST_CHECK), "--version", "v1.0.0", *args],
        capture_output=True, text=True, env=env, timeout=60, cwd=str(ROOT),
    )
    raw = (proc.stdout or "") + (proc.stderr or "")
    report = None
    start = (proc.stdout or "").find("{")
    if start >= 0:
        try:
            report = json.loads(proc.stdout[start:])
        except ValueError:
            report = None
    return proc.returncode, report, raw


def _bug_row(db: Path) -> dict:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE id = 'BUG-1'"
        ).fetchone()
        return json.loads(row[0])
    finally:
        conn.close()


def _audit_count(db: Path) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0]
    finally:
        conn.close()


def _version_row(db: Path) -> dict:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE id = 'v1.0.0'"
        ).fetchone()
        return json.loads(row[0])
    finally:
        conn.close()


@pytest.fixture()
def cli_env(tmp_path, monkeypatch):
    started = []

    def make(*, run_result="fail", case_source_bug=("BUG-1",), bug_test="passed",
             extra_cases=(), extra_runs=()):
        seed, fids = _seed_base(
            run_result=run_result, case_source_bug=list(case_source_bug),
            bug_test=bug_test, extra_cases=list(extra_cases), extra_runs=list(extra_runs),
        )
        client, db, keys, _ids = _env_with_delegation(
            tmp_path, monkeypatch, seed, name=f"cli-{len(started)}.db"
        )
        client.__exit__(None, None, None)
        proc, base = _start_uvicorn(db)
        started.append(proc)
        return db, base, keys, fids

    yield make
    for proc in started:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover
            proc.kill()


def test_1240_source_bug_failure_registers_original_failed_without_new_bug(cli_env):
    db, base, keys, fids = cli_env(run_result="fail", case_source_bug=("BUG-1",), bug_test="passed")
    bug_before = _bug_row(db)
    assert bug_before[fids["t-bug"]["测试状态"]] == "passed"
    # dry-run：只读零写入
    before_audit = _audit_count(db)
    code, report, raw = _run_check(base, keys["test"], ["--dry-run"])
    assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
    assert report.get("source_bug_failures") == ["BUG-1"]
    assert report.get("bug_candidates") is None and report.get("confirmation_id") is None
    assert report.get("bug_confirmation_id") is None
    assert _audit_count(db) == before_audit
    assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "passed"
    assert _version_row(db)[fids["t-ver"]["测试验收"]] == "todo"
    # apply：登记原缺陷 failed、不新建缺陷、不关闭、不进入本版发现/不触发 dropped
    code, report, raw = _run_check(base, keys["test"], ["--apply"])
    assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
    assert report.get("source_bug_failures") == ["BUG-1"]
    assert report.get("bug_candidates") is None
    assert report.get("bug_confirmation_id") is None
    bug_after = _bug_row(db)
    assert bug_after[fids["t-bug"]["测试状态"]] == "failed"
    assert bug_after[fids["t-bug"]["开发状态"]] == "done"
    assert bug_after.get(fids["t-bug"]["解决版本号"]) is None
    ver = _version_row(db)
    assert ver[fids["t-ver"]["测试验收"]] == "failed"
    assert ver[fids["t-ver"]["发布状态"]] == "planned"
    assert list(ver.get(fids["t-ver"]["本版发现"]) or []) == []
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id = 't-bug'").fetchone()[0] == 1
    finally:
        conn.close()
    # 重放幂等：再次 apply 零新增写入/审计，维持 failed
    audit_after_first = _audit_count(db)
    code, report, raw = _run_check(base, keys["test"], ["--apply"])
    assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
    assert _audit_count(db) == audit_after_first
    assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"
    assert _version_row(db)[fids["t-ver"]["测试验收"]] == "failed"


def test_1240_source_bug_pass_registers_passed_and_allows_six_done(cli_env):
    db, base, keys, fids = cli_env(run_result="pass", case_source_bug=("BUG-1",), bug_test="failed")
    code, report, raw = _run_check(base, keys["test"], ["--dry-run"])
    assert code == 0 and report and report.get("result") == "success", raw[-2000:]
    assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"
    assert _version_row(db)[fids["t-ver"]["测试验收"]] == "todo"
    code, report, raw = _run_check(base, keys["test"], ["--apply"])
    assert code == 0 and report and report.get("result") == "success", raw[-2000:]
    assert report.get("source_bug_passes") == ["BUG-1"]
    assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "passed"
    assert _version_row(db)[fids["t-ver"]["测试验收"]] == "done"
    assert _bug_row(db)[fids["t-bug"]["开发状态"]] == "done"


def test_1240_dangling_source_bug_rejected_zero_write(cli_env):
    db, base, keys, fids = cli_env(run_result="fail", case_source_bug=("BUG-MISSING",), bug_test="passed")
    audit_before = _audit_count(db)
    code, report, raw = _run_check(base, keys["test"], ["--apply"])
    assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
    errors = " ".join(report.get("errors") or [])
    assert "CASE-1" in errors and "BUG-MISSING" in errors, errors
    assert "来源缺陷数据异常/悬空" in errors
    assert report.get("bug_candidates") is None
    assert _audit_count(db) == audit_before
    assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "passed"
    assert _version_row(db)[fids["t-ver"]["测试验收"]] == "todo"


def test_1240_mixed_failures_dedupe_and_only_unsourced_candidate(cli_env):
    db, base, keys, fids = cli_env(
        run_result="fail", case_source_bug=("BUG-1",), bug_test="passed",
        extra_cases=("CASE-2", "CASE-3"), extra_runs=("CASE-2", "CASE-3"),
    )
    # CASE-2 失败且无来源缺陷；CASE-3 通过（无来源）。
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE id = 'v1.0.0--CASE-3'"
        ).fetchone()
        data = json.loads(row[0])
        data[fids["t-run"]["执行结果"]] = "pass"
        conn.execute(
            "UPDATE row_records SET data = ? WHERE id = 'v1.0.0--CASE-3'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    code, report, raw = _run_check(base, keys["test"], ["--apply"])
    assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
    assert report.get("source_bug_failures") == ["BUG-1"]
    assert len(report.get("bug_candidates") or []) == 1
    assert report["bug_candidates"][0]["case"] == "CASE-2"
    assert report.get("bug_confirmation_id")
    assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"
    conn = sqlite3.connect(db)
    try:
        # 仍未自动登记新缺陷
        assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id = 't-bug'").fetchone()[0] == 1
    finally:
        conn.close()
    audit_after = _audit_count(db)
    code, report, raw = _run_check(base, keys["test"], ["--apply"])
    assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
    assert _audit_count(db) == audit_after
    assert len(report.get("bug_candidates") or []) == 1


def test_1240_docs_rules_contracts_skills_consistent():
    """C08：规则/契约/技能/说明文档同步到需求测试状态停用与来源缺陷分流口径。"""
    board8 = (ROOT / "docs/rules/contracts/board@8.yaml").read_text(encoding="utf-8")
    assert "不再设测试状态" in board8
    assert "ratio(ver.specs, spec.dev_status == done)" in board8
    assert "rollup(ver.changes, change.dev_status == done, all)" in board8
    assert "ratio(ver.specs, original_plan(spec.test_status == passed))" not in board8
    assert "spect.test_status" not in board8
    assert "spec.test_status == passed" not in board8

    protocol5 = (ROOT / "docs/rules/contracts/protocol@5.md").read_text(encoding="utf-8")
    assert "不再设测试状态" in protocol5 and "BUG-v1.23.39-02" in protocol5
    assert "三表的 `开发状态`" not in protocol5

    rules_doc = (ROOT / "docs/RULES.md").read_text(encoding="utf-8")
    assert "BUG-v1.23.39-01" in rules_doc and "BUG-v1.23.39-02" in rules_doc
    dual_rule = (ROOT / "docs/rules/current/platform/dual-state.yaml").read_text(encoding="utf-8")
    assert "有效 na 仅适用于缺陷对象" in dual_rule
    assert "只按开发状态 done 判定" in dual_rule or "需求对象（独立需求/依赖需求）不再设测试状态" in dual_rule

    plan_skill = (ROOT / "skills/tf-test-plan/SKILL.md").read_text(encoding="utf-8")
    assert "不再设测试状态" in plan_skill
    assert "不因需求状态自动全量纳入来源用例" in plan_skill
    assert "不再要求每份独立规格" in plan_skill or "不自动全量纳入需求来源用例" in plan_skill
    dev_check_skill = (ROOT / "skills/tf-dev-check/SKILL.md").read_text(encoding="utf-8")
    assert "不再要求每份规格" in dev_check_skill
    assert "需求对象不设测试状态" in dev_check_skill
    test_check_skill = (ROOT / "skills/tf-test-check/SKILL.md").read_text(encoding="utf-8")
    assert "BUG-v1.23.39-02" in test_check_skill
    assert "缺陷对象测试状态" in test_check_skill
    assert "不新建/不关闭原缺陷" in test_check_skill
    assert "来源缺陷悬空" in test_check_skill
    register_skill = (ROOT / "skills/tf-register/SKILL.md").read_text(encoding="utf-8")
    assert "只登记" in register_skill and "tf-test-check" in register_skill
    assert "不代写、不自动推进对象测试状态" in register_skill
    for skill in ("tf-dev-plan", "tf-lifecycle", "tf-test-implement", "tf-release"):
        text = (ROOT / f"skills/{skill}/SKILL.md").read_text(encoding="utf-8")
        assert "需求对象" in text and ("不再设测试状态" in text or "测试状态已停用" in text or "历史测试状态" in text), skill
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "每个独立规格至少一条来源用例" not in agents
    assert "BUG-v1.23.39-01/02" in agents
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "需求对象不再设" in readme and "tf-test-check" in readme
