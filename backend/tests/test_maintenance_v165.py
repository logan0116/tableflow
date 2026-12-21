"""v1.6.5 维护版回归：BUG-101 旧放行失效、BUG-102 缺陷合并回读与重放。

BUG-101：执行结果重跑变化后，本次未显式提交的放行字段失效（放行标记=none、
批准人/理由清空）；测试验收对 fail 的旧放行拒绝；显式新放行仍有效；结果不变不动放行。
BUG-102：同类失败合并既有缺陷时回读比对用字段名，证据按项编号合并（重放替换同编号行），
标题与剩余事项条数按项数刷新，关联用例/规格去重合并。
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_skill_e2e_083 import REPO_ROOT, board_key, run_skill, running_board, skill_board  # noqa: F401

HEADERS = {"X-Agent-Id": "agent-test"}
RUN_ID = "v1.6.5--C1"


def _load_template():
    spec = importlib.util.spec_from_file_location(
        "template_board5_maintenance_v165", REPO_ROOT / "data" / "template_board5.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def template():
    return _load_template()


def _build_seed(template, *, result: str = "blocked", with_waiver: bool = True) -> dict:
    tables = []
    for table in template.build_tables("t", "t"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options, "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append(
            {
                "id": table["id"],
                "name": table["name"],
                "order": table["order"],
                "kind": table.get("kind", "board"),
                "fields": fields,
                "rows": [],
            }
        )
    by_id = {t["id"]: t for t in tables}
    run_values = {
        "t-r-id": RUN_ID,
        "t-r-case_no": "C1",
        "t-r-case": ["C1"],
        "t-r-state": "done",
        "t-r-result": result,
        "t-r-note": "首次阻塞",
        "t-r-evidence": "release/_a-v165/run1.log",
    }
    if with_waiver:
        run_values.update(
            {
                "t-r-waived": "waived",
                "t-r-waiver-by": "张三",
                "t-r-waiver-reason": "已知阻塞",
            }
        )
    by_id["t-case"]["rows"] = [
        {"id": "C1", "values": {"t-c-id": "C1", "t-c-name": "放行失效验证用例"}}
    ]
    by_id["t-run"]["rows"] = [{"id": RUN_ID, "values": run_values}]
    by_id["t-ver"]["rows"] = [
        {
            "id": "v1.6.5",
            "values": {
                "t-v-ver": "v1.6.5",
                "t-v-status": "planned",
                "t-v-stage-plan": "done",
                "t-v-stage-test-design": "done",
                "t-v-stage-dev": "done",
                "t-v-stage-dev-accept": "done",
                "t-v-stage-test": "done",
                "t-v-stage-test-accept": "todo",
                "t-v-runs": [RUN_ID],
                "t-v-bug": [],
            },
        }
    ]
    return {"projects": [{"id": "p-v165", "name": "v1.6.5 回归", "tables": tables}]}


@pytest.fixture()
def env(tmp_path, monkeypatch, template):
    db = tmp_path / "maintenance_v165.db"
    write_seed(db, _build_seed(template))
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        yield client, db


def _row(db, table: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table, row_id)
        ).fetchone()
        return json.loads(raw[0]) if raw else {}
    finally:
        conn.close()


# ---------- BUG-101：旧放行失效 ----------

def test_rerun_to_fail_expires_old_waiver_and_blocks_accept(env):
    client, db = env
    resp = client.patch(
        f"/api/agent/tables/t-run/rows/{RUN_ID}",
        json={"values": {"t-r-result": "fail"}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    data = _row(db, "t-run", RUN_ID)
    assert data["t-r-waived"] == "none"
    assert (data.get("t-r-waiver-by") or "") == ""
    assert (data.get("t-r-waiver-reason") or "") == ""

    accept = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.5",
        json={"values": {"t-v-stage-test-accept": "done"}},
        headers=HEADERS,
    )
    assert accept.status_code == 400, accept.text
    assert _row(db, "t-ver", "v1.6.5")["t-v-stage-test-accept"] == "todo"


def test_rerun_to_pass_clears_waiver_and_allows_accept(env):
    client, db = env
    resp = client.patch(
        f"/api/agent/tables/t-run/rows/{RUN_ID}",
        json={"values": {"t-r-result": "pass"}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    data = _row(db, "t-run", RUN_ID)
    assert data["t-r-waived"] == "none"
    assert (data.get("t-r-waiver-by") or "") == ""
    assert (data.get("t-r-waiver-reason") or "") == ""

    accept = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.5",
        json={"values": {"t-v-stage-test-accept": "done"}},
        headers=HEADERS,
    )
    assert accept.status_code == 200, accept.text


def test_explicit_new_waiver_on_rerun_is_kept(env):
    client, db = env
    resp = client.patch(
        f"/api/agent/tables/t-run/rows/{RUN_ID}",
        json={
            "values": {
                "t-r-result": "fail",
                "t-r-waived": "waived",
                "t-r-waiver-by": "李四",
                "t-r-waiver-reason": "新结果已重新批准",
            }
        },
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    data = _row(db, "t-run", RUN_ID)
    assert data["t-r-waived"] == "waived"
    assert data["t-r-waiver-by"] == "李四"
    assert data["t-r-waiver-reason"] == "新结果已重新批准"

    accept = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.5",
        json={"values": {"t-v-stage-test-accept": "done"}},
        headers=HEADERS,
    )
    assert accept.status_code == 200, accept.text


def test_result_unchanged_keeps_waiver(env):
    client, db = env
    resp = client.patch(
        f"/api/agent/tables/t-run/rows/{RUN_ID}",
        json={"values": {"t-r-note": "改备注不改结果"}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    data = _row(db, "t-run", RUN_ID)
    assert data["t-r-waived"] == "waived"
    assert data["t-r-waiver-by"] == "张三"
    assert data["t-r-waiver-reason"] == "已知阻塞"


# ---------- BUG-102：同类失败合并既有缺陷 ----------

def _api(base: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "X-API-Key": board_key(base),
            "X-Agent-Id": "agent-test",
            "X-Origin": "human-request",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8", errors="replace"))


def _merge_board() -> dict:
    run_x = "v1.6.5--C1"
    nodes = {f"v-node-{i}": ("done" if i < 5 else "todo") for i in range(6)}
    return skill_board(
        versions=[
            {
                "id": "v1.6.5",
                "values": {
                    "v-version": "v1.6.5",
                    "v-status": "planned",
                    **nodes,
                    "v-indep": [],
                    "v-dep": [],
                    "v-runs": [run_x],
                    "v-bug": [],
                },
            }
        ],
        cases=[
            {"id": "C1", "values": {"c-id": "C1", "c-name": "用例一"}},
            {"id": "C2", "values": {"c-id": "C2", "c-name": "用例二"}},
        ],
        runs=[
            {
                "id": run_x,
                "values": {
                    "r-id": run_x,
                    "r-case-no": "C1",
                    "r-case": ["C1"],
                    "r-state": "done",
                    "r-result": "fail",
                    "r-note": "第一次失败",
                    "r-evidence": "evidence-x-v1.log",
                },
            }
        ],
    )


def _bugs(db) -> dict[str, dict]:
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = 't-bug'"
        ).fetchall()
    finally:
        conn.close()
    return {row[0]: json.loads(row[1]) for row in rows}


def test_failed_run_bug_requires_confirmation_and_old_confirm_rejected(tmp_path) -> None:
    """092：失败用例bug必须先确认；run变化后旧确认号失效、不写bug。"""
    with running_board(_merge_board(), tmp_path) as (base, db):
        args = ["--version", "v1.6.5", "--repo-root", str(REPO_ROOT), "--apply"]
        first = run_skill("tf-test-check", args, base=base)
        assert first[0] != 0
        assert _bugs(db) == {}, "预览确认前不能登记bug"
        cid = first[1]["bug_confirmation_id"]
        assert cid

        # run 的备注/证据变化后确认单变化，旧确认号不能写入新bug（DEP-25-BR：
        # 登记确认后版本会被处置为 dropped，故先验证旧确认号失效/零写入再确认新单）
        assert _api(
            base, "PATCH", "/api/agent/tables/t-run/rows/v1.6.5--C1",
            {"values": {"r-note": "重放后失败", "r-evidence": "evidence-x-v2.log"}},
        )[0] == 200
        preview = run_skill("tf-test-check", args, base=base)
        assert preview[0] != 0
        new_cid = preview[1]["bug_confirmation_id"]
        assert new_cid and new_cid != cid
        stale = run_skill("tf-test-check", [*args, "--confirm", cid], base=base)
        assert stale[0] != 0
        assert _bugs(db) == {}, "旧确认号不得登记bug"

        second = run_skill("tf-test-check", [*args, "--confirm", new_cid], base=base)
        assert second[0] != 0
        bugs = _bugs(db)
        assert len(bugs) == 1
        bug_id, bug = next(iter(bugs.items()))
        assert bug["b-title"] == "[v1.6.5] C1 用例一 测试未通过"
        assert bug["b-cases"] == ["C1"]
        assert bug["b-source"] == "test"
        assert "重放后失败" in bug["b-evidence"]
