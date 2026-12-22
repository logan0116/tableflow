"""156-AR：手工缺陷登记失败恢复完整性与职责分工回归。"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

from test_dual_state_117_118 import ADMIN, _dual_seed
from test_skill_e2e_083 import PROJECT, REPO_ROOT, running_board

SKILLS = REPO_ROOT / "skills"
VERSION = "v1.0.0"
BUG_ARGS = [
    "--bug", "--title", "手工缺陷恢复", "--severity", "major",
    "--source", "manual", "--found-version", VERSION, "--evidence", "复现步骤：点击无响应",
]


def run_register(base: str, key: str, args: list[str], timeout: float = 120.0):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-tf-role",
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(SKILLS / "tf-register" / "scripts" / "tf_register.py"), *args],
        capture_output=True, text=True, env=env, timeout=timeout, cwd=str(REPO_ROOT),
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


def _row(db: Path, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _table_rows(db: Path, table_id: str) -> dict[str, dict]:
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id=?", (table_id,)
        ).fetchall()
    finally:
        conn.close()
    return {rid: json.loads(data) for rid, data in rows}


def _computed(db: Path, table_id: str, row_id: str, field_id: str):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT value FROM computed_values WHERE table_id=? AND row_id=? AND field_id=?",
            (table_id, row_id, field_id),
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw and raw[0] is not None else None


def _field_id(db: Path, table_id: str, name: str) -> str:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT id FROM fields WHERE table_id=? AND name=?", (table_id, name)
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, (table_id, name)
    return row[0]


def _exec(db: Path, sql: str, params: tuple = ()) -> None:
    conn = sqlite3.connect(db)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


@contextlib.contextmanager
def identity_board(
    tmp_path: Path,
    monkeypatch,
    *,
    version_done: tuple[str, ...] = ("开发", "开发验收", "测试"),
    keep_seed_bug: bool = False,
):
    seed = _dual_seed(version_done=version_done)
    seed.pop("field_ids", None)
    if not keep_seed_bug:
        for table in seed["projects"][0]["tables"]:
            if table["id"] == "t-bug":
                table["rows"] = []
            if table["id"] in ("t-case", "t-run"):
                table["rows"] = []
            if table["id"] == "t-ver":
                link_fields = {
                    f["id"] for f in table["fields"]
                    if f.get("name") in ("关联的已知bug", "用例清单", "测试用例")
                }
                for row in table["rows"]:
                    for field_id in link_fields:
                        row["values"].pop(field_id, None)
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with running_board(seed, tmp_path) as (base, db):
        req = urllib.request.Request(
            f"{base}/api/admin/projects/{PROJECT}/identity/init",
            data=b"{}",
            headers={"X-Admin-Token": ADMIN, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            init = json.loads(resp.read().decode("utf-8"))
        keys = {item["role"]: item["api_key"] for item in init["keys"]}
        yield base, db, keys


def _preview_apply(base: str, key: str, args: list[str]):
    code, preview, raw = run_register(base, key, args)
    assert code == 0, raw[-3000:]
    assert preview["result"] == "success"
    assert preview["writes"] == []
    assert "cases" not in json.dumps(preview["confirmation"], ensure_ascii=False)
    assert "new_cases" not in json.dumps(preview, ensure_ascii=False)
    code2, applied, raw2 = run_register(
        base, key, [*args, "--apply", "--confirm", preview["confirmation_id"]]
    )
    return code2, preview, applied, raw2


def test_156_preview_steps_roles_and_no_new_cases(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch) as (base, db, keys):
        code, dev_preview, raw = run_register(base, keys["dev"], BUG_ARGS)
        assert code == 0, raw[-3000:]
        conf = dev_preview["confirmation"][0]
        assert conf["caller"]["role"] == "dev"
        assert conf["caller"]["role_verified"] is True
        assert conf["caller"]["can_complete_all_required_steps"] is False
        assert any("测试主体" in item for item in conf["caller"]["pending_role_requirements"])
        steps = conf["next_steps"]
        assert [step["key"] for step in steps] == [
            "register_bug", "dispose_version", "create_validation_case", "link_validation_case",
        ]
        assert [step["order"] for step in steps] == [1, 2, 3, 4]
        by_key = {step["key"]: step for step in steps}
        for key_name in ("create_validation_case", "link_validation_case"):
            assert by_key[key_name]["required_roles"] == ["test"]
            assert "测试主体" in by_key[key_name]["required_role"]
            assert "测试主体" in by_key[key_name]["required_credential"]
            assert "测试主体" in by_key[key_name]["condition"]
        assert dev_preview.get("next_steps")
        assert "cases" not in json.dumps(dev_preview["confirmation"], ensure_ascii=False)
        assert "new_cases" not in json.dumps(dev_preview, ensure_ascii=False)
        assert _table_rows(db, "t-bug") == {}
        ver_before = _row(db, "t-ver", VERSION)

        code2, test_preview, raw2 = run_register(base, keys["test"], BUG_ARGS)
        assert code2 == 0, raw2[-3000:]
        conf2 = test_preview["confirmation"][0]
        assert conf2["caller"]["role"] == "test"
        assert conf2["caller"]["role_verified"] is True
        assert conf2["caller"]["can_complete_all_required_steps"] is True
        assert conf2["caller"]["pending_role_requirements"] == []
        for field_name in (
            "title", "severity", "source", "evidence", "found_version",
            "found_version_source", "version_effect", "version_baseline",
        ):
            assert conf2[field_name] == conf[field_name], field_name
        assert [(s["key"], s["order"], s["condition"]) for s in conf2["next_steps"]] == [
            (s["key"], s["order"], s["condition"]) for s in steps
        ]
        assert dev_preview["confirmation_id"] != test_preview["confirmation_id"]
        assert _table_rows(db, "t-bug") == {}
        assert _row(db, "t-ver", VERSION) == ver_before


def test_156_dev_apply_partial_then_dev_retry_then_test_recovery_and_idempotent(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch) as (base, db, keys):
        code, preview, applied, raw = _preview_apply(base, keys["dev"], BUG_ARGS)
        assert code != 0, raw[-3000:]
        assert applied["result"] == "failed"
        assert applied["completed_steps"]
        assert any("缺陷登记" in s for s in applied["completed_steps"])
        assert any("版本处置" in s for s in applied["completed_steps"])
        assert any("创建来源bug验证用例" in s for s in applied["pending_steps"])
        assert any("关联验证用例" in s for s in applied["pending_steps"])
        assert any("测试主体" in err for err in applied["errors"])
        bugs = _table_rows(db, "t-bug")
        assert list(bugs) == ["BUG-v1.0.0-01"]
        bug_id = "BUG-v1.0.0-01"
        assert bug_links(db, bug_id) == []
        ver = _row(db, "t-ver", VERSION)
        assert ver[_field_id(db, "t-ver", "发布状态")] == "dropped"
        assert ver[_field_id(db, "t-ver", "测试验收")] == "failed"
        assert ver[_field_id(db, "t-ver", "关闭理由")]
        first_reason = ver[_field_id(db, "t-ver", "关闭理由")]
        first_closed = ver[_field_id(db, "t-ver", "关闭时间")]
        assert first_closed
        assert ver[_field_id(db, "t-ver", "alive")] is False
        assert _computed(db, "t-ver", VERSION, _field_id(db, "t-ver", "发布条件")) is False
        assert bug_id in ver[_field_id(db, "t-ver", "本版发现")]
        assert _computed(db, "t-ver", VERSION, _field_id(db, "t-ver", "本版发现数")) == 1
        assert _table_rows(db, "t-case") == {}
        # 失败审计保留且脱敏（无 API Key）
        conn = sqlite3.connect(db)
        try:
            audits = conn.execute(
                "SELECT payload, result FROM write_audit WHERE result='failed'"
            ).fetchall()
        finally:
            conn.close()
        assert audits
        for payload, _result in audits:
            assert keys["dev"] not in (payload or "")
            assert keys["test"] not in (payload or "")

        # 原开发主体重试：只回读并尝试缺项，因测试角色失败，不得假成功/不重复缺陷/不改写首次关闭字段
        code2, preview2, applied2, raw2 = _preview_apply(base, keys["dev"], BUG_ARGS)
        assert code2 != 0, raw2[-3000:]
        assert applied2["confirmation"][0]["action"] == "reconcile"
        assert applied2["result"] == "failed"
        assert any("创建来源bug验证用例" in s for s in applied2["pending_steps"])
        assert len(_table_rows(db, "t-bug")) == 1
        assert _table_rows(db, "t-case") == {}
        assert bug_links(db, bug_id) == []
        ver2 = _row(db, "t-ver", VERSION)
        assert ver2[_field_id(db, "t-ver", "关闭理由")] == first_reason
        assert ver2[_field_id(db, "t-ver", "关闭时间")] == first_closed

        # 测试主体重新预览确认恢复：不重复缺陷/不重复版本处置，只建一条来源bug验证用例并关联
        code3, preview3, applied3, raw3 = _preview_apply(base, keys["test"], BUG_ARGS)
        assert code3 == 0, raw3[-4000:]
        assert applied3["confirmation"][0]["action"] == "reconcile"
        assert applied3["result"] == "success"
        assert applied3["pending_steps"] == []
        assert applied3["steps"][0]["all_required_completed"] is True
        assert len(_table_rows(db, "t-bug")) == 1
        cases = _table_rows(db, "t-case")
        assert len(cases) == 1
        case_id = next(iter(cases))
        assert case_id == "BUG-v1.0.0-01-C01"
        assert cases[case_id][_field_id(db, "t-case", "来源bug")] == [bug_id]
        assert bug_links(db, bug_id) == [case_id]
        ver3 = _row(db, "t-ver", VERSION)
        assert ver3[_field_id(db, "t-ver", "关闭理由")] == first_reason
        assert ver3[_field_id(db, "t-ver", "关闭时间")] == first_closed

        # 已完成后的同主体/测试主体重试幂等
        for role in ("dev", "test"):
            code4, preview4, applied4, raw4 = _preview_apply(base, keys[role], BUG_ARGS)
            assert code4 == 0, raw4[-4000:]
            assert applied4["confirmation"][0]["action"] == "reconcile"
            assert applied4["result"] == "success"
            assert applied4["pending_steps"] == []
            assert applied4["steps"][0]["all_required_completed"] is True
        assert len(_table_rows(db, "t-bug")) == 1
        assert len(_table_rows(db, "t-case")) == 1
        assert bug_links(db, bug_id) == [case_id]
        ver4 = _row(db, "t-ver", VERSION)
        assert ver4[_field_id(db, "t-ver", "关闭时间")] == first_closed


def bug_links(db: Path, bug_id: str) -> list[str]:
    row = _row(db, "t-bug", bug_id)
    if not row:
        return []
    field_id = _field_id(db, "t-bug", "关联用例")
    value = row.get(field_id) or []
    return value if isinstance(value, list) else ([value] if value else [])


def test_156_new_bug_before_write_retry_and_version_reconcile(tmp_path, monkeypatch):
    # 缺陷写入前中断（无缺陷行）后测试主体重新预览确认，按正常新流程补齐全部步骤
    with identity_board(tmp_path, monkeypatch) as (base, db, keys):
        code, preview, applied, raw = _preview_apply(base, keys["test"], BUG_ARGS)
        assert code == 0, raw[-4000:]
        assert applied["result"] == "success"
        assert applied["pending_steps"] == []
        assert len(_table_rows(db, "t-bug")) == 1
        cases = _table_rows(db, "t-case")
        assert len(cases) == 1
        case_id = next(iter(cases))
        assert cases[case_id][_field_id(db, "t-case", "来源bug")] == ["BUG-v1.0.0-01"]
        assert bug_links(db, "BUG-v1.0.0-01") == [case_id]
        ver = _row(db, "t-ver", VERSION)
        assert ver[_field_id(db, "t-ver", "发布状态")] == "dropped"
        assert ver[_field_id(db, "t-ver", "测试验收")] == "failed"

    # 版本处置部分缺失：只补缺失字段、保留首次关闭理由/时间，并继续补齐验证用例
    with identity_board(tmp_path / "reconcile", monkeypatch) as (base, db, keys):
        code, preview, applied, raw = _preview_apply(base, keys["dev"], BUG_ARGS)
        assert code != 0
        # 构造部分处置：保留首次关闭理由，移除关闭时间并恢复 alive=true
        reason_fid = _field_id(db, "t-ver", "关闭理由")
        closed_fid = _field_id(db, "t-ver", "关闭时间")
        alive_fid = _field_id(db, "t-ver", "alive")
        row = _row(db, "t-ver", VERSION)
        first_reason = row[reason_fid]
        row[closed_fid] = ""
        row[alive_fid] = True
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(row, ensure_ascii=False), VERSION),
        )
        code2, preview2, applied2, raw2 = _preview_apply(base, keys["test"], BUG_ARGS)
        assert code2 == 0, raw2[-4000:]
        assert applied2["result"] == "success"
        assert "版本处置" in "".join(applied2["completed_steps"])
        ver2 = _row(db, "t-ver", VERSION)
        assert ver2[reason_fid] == first_reason
        assert ver2[closed_fid]
        assert ver2[alive_fid] is False
        cases = _table_rows(db, "t-case")
        assert len(cases) == 1
        case_id = next(iter(cases))
        assert cases[case_id][_field_id(db, "t-case", "来源bug")] == ["BUG-v1.0.0-01"]
        assert bug_links(db, "BUG-v1.0.0-01") == [case_id]

    # 版本本版发现关系与回执不一致：停止报告冲突、不重写关系/不假成功
    with identity_board(tmp_path / "conflict", monkeypatch) as (base, db, keys):
        code, preview, applied, raw = _preview_apply(base, keys["dev"], BUG_ARGS)
        assert code != 0
        ver_row = _row(db, "t-ver", VERSION)
        found_fid = _field_id(db, "t-ver", "本版发现")
        count_fid = _field_id(db, "t-ver", "本版发现数")
        before = copy_row(ver_row)
        ver_row[found_fid] = []
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(ver_row, ensure_ascii=False), VERSION),
        )
        _exec(
            db, "UPDATE computed_values SET value='0' WHERE table_id='t-ver' AND row_id=? AND field_id=?",
            (VERSION, count_fid),
        )
        reason_fid = _field_id(db, "t-ver", "关闭理由")
        reason_before = before[reason_fid]
        code2, preview2, applied2, raw2 = _preview_apply(base, keys["test"], BUG_ARGS)
        assert code2 != 0, raw2[-3000:]
        assert applied2["result"] == "failed"
        assert any("本版发现关系" in err or "对账冲突" in err for err in applied2["errors"])
        ver_after = _row(db, "t-ver", VERSION)
        assert ver_after[found_fid] == []
        assert ver_after[reason_fid] == reason_before
        assert len(_table_rows(db, "t-bug")) == 1
        assert _row(db, "t-bug", "BUG-v1.0.0-01")


def copy_row(row: dict) -> dict:
    return json.loads(json.dumps(row, ensure_ascii=False))
