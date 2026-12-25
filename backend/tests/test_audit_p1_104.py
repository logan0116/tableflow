"""104：复评P1批次A R11（版本号/历史缺陷）与R14（①②范围门禁）回归。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from test_version_create_083 import (  # noqa: F401
    PROJECT,
    _create_requirement,
    env,
)

_ = env  # pytest fixture 通过模块导入；显式引用避免 F811

ROOT = Path(__file__).resolve().parents[2]
KEY_HEADERS = lambda key: {"X-API-Key": key}  # noqa: E731


def _fields(client: TestClient, table_id: str) -> dict[str, str]:
    table = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def _create_bug(client: TestClient, key: str, bug_id: str, *, found: str = "v1.20.2",
                status: str = "open", evidence: str = "复现证据", cases: list[str] | None = None):
    fields = _fields(client, "tf-bug")
    values = {
        fields["编号"]: bug_id, fields["标题"]: f"缺陷 {bug_id}", fields["状态"]: status,
        fields["严重度"]: "major", fields["来源"]: "manual",
        fields["发现版本号"]: [found], fields["证据"]: evidence,
    }
    if cases is not None and "关联用例" in fields:
        values[fields["关联用例"]] = cases
    return client.post(f"/api/agent/tables/tf-bug/rows/{bug_id}",
                       json={"values": values}, headers=KEY_HEADERS(key))


def _create_case(client: TestClient, key: str, case_id: str, *, spec: str | None = None,
                 bug: str | None = None):
    fields = _fields(client, "tf-case")
    values = {
        fields["用例号"]: case_id, fields["用例名"]: f"用例 {case_id}",
        fields["操作步骤"]: "执行步骤", fields["预期结果"]: "用例写入后回读用例名、来源、步骤与预期结果均与提交一致且版本表不变",
    }
    if spec:
        values[fields["来源独立需求"]] = [spec]
    if bug:
        values[fields["来源bug"]] = [bug]
    return client.post(f"/api/agent/tables/tf-case/rows/{case_id}",
                       json={"values": values}, headers=KEY_HEADERS(key))


def _create_dep(client: TestClient, key: str, dep_id: str, spec_id: str):
    fields = _fields(client, "tf-dep")
    values = {fields["编号"]: dep_id, fields["条款"]: "变更条款"}
    if "关联的独立规格需求" in fields:
        values[fields["关联的独立规格需求"]] = [spec_id]
    if "影响面" in fields:
        values[fields["影响面"]] = "兼容性"
    if "回归状态" in fields:
        values[fields["回归状态"]] = "todo"
    resp = client.post(f"/api/agent/tables/tf-dep/rows/{dep_id}",
                       json={"values": values}, headers=KEY_HEADERS(key))
    assert resp.status_code == 200, resp.text
    return resp


def _create_version(env, version: str, *, requirements=(), bugs=()):
    return env.client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version, "requirements": list(requirements), "bugs": list(bugs)},
        headers=KEY_HEADERS(env.keys["dev"]["key"]),
    )


def _version_row(client: TestClient, version: str) -> dict | None:
    table = client.get("/api/tables/tf-ver/table").json()
    fmap = {f["name"]: f["id"] for f in table["fields"]}
    row = next((r for r in table["rows"] if r["id"] == version), None)
    return {name: row["values"].get(fid) for name, fid in fmap.items()} if row else None


def _patch_ver(env, version: str, **values):
    fields = _fields(env.client, "tf-ver")
    payload = {fields[name]: value for name, value in values.items()}
    return env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{version}",
        json={"values": payload}, headers=KEY_HEADERS(env.keys["dev"]["key"]),
    )


def _force_bug_evidence(db: Path, bug_id: str, evidence: str) -> None:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        fields = {
            r["name"]: r["id"]
            for r in conn.execute("SELECT id, name FROM fields WHERE table_id = 'tf-bug'")
        }
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = 'tf-bug' AND id = ?", (bug_id,)
        ).fetchone()["data"]
        data = json.loads(raw)
        data[fields["证据"]] = evidence
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = 'tf-bug' AND id = ?",
            (json.dumps(data, ensure_ascii=False), bug_id),
        )
        conn.commit()
    finally:
        conn.close()


def _force_bug_found(db: Path, bug_id: str, found: list[str]) -> None:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        fields = {
            r["name"]: r["id"]
            for r in conn.execute("SELECT id, name FROM fields WHERE table_id = 'tf-bug'")
        }
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = 'tf-bug' AND id = ?", (bug_id,)
        ).fetchone()["data"]
        data = json.loads(raw)
        data[fields["发现版本号"]] = found
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = 'tf-bug' AND id = ?",
            (json.dumps(data, ensure_ascii=False), bug_id),
        )
        conn.commit()
    finally:
        conn.close()


# ---------- R11 ----------

def test_r11_create_historical_bug_validation(env):
    client = env.client
    _create_bug(client, env.keys["dev"]["key"], "BUG-EARLY", found="v1.20.2")
    ok = _create_version(env, "v1.20.4", bugs=["BUG-EARLY"])
    assert ok.status_code == 200, ok.text
    assert _version_row(client, "v1.20.4")["关联的已知bug"] == ["BUG-EARLY"]

    # 未来发现版本：先有 v1.20.5，再把发现版 v1.20.5 的缺陷挂到更早的 v1.20.3
    assert _create_version(env, "v1.20.5").status_code == 200
    _create_bug(client, env.keys["dev"]["key"], "BUG-FUTURE", found="v1.20.5")
    bad_future = _create_version(env, "v1.20.3", bugs=["BUG-FUTURE"])
    assert bad_future.status_code == 400 and "发现版本" in bad_future.json()["error"]
    assert _version_row(client, "v1.20.3") is None

    # 已关闭缺陷
    _create_bug(client, env.keys["dev"]["key"], "BUG-CLOSED", found="v1.20.2", status="closed")
    bad_closed = _create_version(env, "v1.20.6", bugs=["BUG-CLOSED"])
    assert bad_closed.status_code == 400
    assert _version_row(client, "v1.20.6") is None

    # 未知发现版本（模拟旧数据）
    _create_bug(client, env.keys["dev"]["key"], "BUG-UNKNOWN", found="v1.20.2")
    _force_bug_found(env.db, "BUG-UNKNOWN", ["v9.9.9"])
    bad_unknown = _create_version(env, "v1.20.7", bugs=["BUG-UNKNOWN"])
    assert bad_unknown.status_code == 400 and "发现版本" in bad_unknown.json()["error"]
    assert _version_row(client, "v1.20.7") is None

    # 目标版本号格式无效
    bad_version = _create_version(env, "v1.2")
    assert bad_version.status_code == 400
    assert _version_row(client, "v1.2") is None


def test_r11_version_order_four_segment_and_suffix(env):
    client = env.client
    # 数字序：1.10.0 > 1.9.0（字符串比较会判反）
    assert _create_version(env, "v1.9.0").status_code == 200
    _create_bug(client, env.keys["dev"]["key"], "BUG-NUM", found="v1.9.0")
    ok = _create_version(env, "v1.10.0", bugs=["BUG-NUM"])
    assert ok.status_code == 200, ok.text

    # 四段：v1.9.0.2 > v1.9.0.1
    assert _create_version(env, "v0.1.3.0").status_code == 200
    assert _create_version(env, "v0.1.3.1").status_code == 200
    _create_bug(client, env.keys["dev"]["key"], "BUG-FOUR", found="v0.1.3.1")
    ok4 = _create_version(env, "v0.1.3.2", bugs=["BUG-FOUR"])
    assert ok4.status_code == 200, ok4.text

    # 后缀：V1.20.4-011 核心数字仍为 1.20.4，可挂发现版 1.20.2
    _create_bug(client, env.keys["dev"]["key"], "BUG-SUFFIX", found="v1.20.2")
    oks = _create_version(env, "v1.20.4-011", bugs=["BUG-SUFFIX"])
    assert oks.status_code == 200, oks.text


def test_r11_append_and_idempotent_use_same_validation(env):
    client = env.client
    assert _create_version(env, "v1.20.4").status_code == 200
    assert _create_version(env, "v1.20.5").status_code == 200
    assert _create_version(env, "v1.20.6").status_code == 200
    _create_bug(client, env.keys["dev"]["key"], "BUG-OK", found="v1.20.2")
    _create_bug(client, env.keys["dev"]["key"], "BUG-SAME", found="v1.20.5")
    _create_bug(client, env.keys["dev"]["key"], "BUG-FUTURE2", found="v1.20.6")
    _create_bug(client, env.keys["dev"]["key"], "BUG-CLOSED2", found="v1.20.2", status="closed")
    _create_bug(client, env.keys["dev"]["key"], "BUG-UNKNOWN2", found="v1.20.2")
    _force_bug_found(env.db, "BUG-UNKNOWN2", ["v9.9.9"])

    def append(vid, bugs):
        return env.client.post(
            f"/api/agent/projects/{PROJECT}/versions/{vid}/scope",
            json={"bugs": bugs}, headers=KEY_HEADERS(env.keys["dev"]["key"]),
        )

    for bug in ("BUG-SAME", "BUG-FUTURE2", "BUG-CLOSED2", "BUG-UNKNOWN2"):
        resp = append("v1.20.5", [bug])
        assert resp.status_code == 400, (bug, resp.text)
        assert _version_row(client, "v1.20.5")["关联的已知bug"] == []
    ok = append("v1.20.5", ["BUG-OK"])
    assert ok.status_code == 200 and ok.json()["changed"] is True, ok.text
    again = append("v1.20.5", ["BUG-OK"])
    assert again.status_code == 200 and again.json()["changed"] is False
    assert _version_row(client, "v1.20.5")["关联的已知bug"] == ["BUG-OK"]


def _load_skill(dirname: str, filename: str):
    scripts = ROOT / "skills" / dirname / "scripts"
    saved_path = list(sys.path)
    sys.modules.pop("_tf_common", None)
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location(f"{filename}_104", scripts / f"{filename}.py")
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("_tf_common", None)


def test_r11_skill_register_and_release_use_same_version_order():
    reg = _load_skill("tf-register", "tf_register")
    rel = _load_skill("tf-release", "tf_release")
    for fn in (reg._semver_key, rel._version_key):
        assert fn("v1.10.0") > fn("v1.9.0")
        assert fn("v0.1.3.1") is not None and fn("v0.1.3.1") > fn("v0.1.3")
        assert fn("v1.20.4-011") == fn("v1.20.4")
        assert fn("not-a-version") is None

    class FakeVer:
        rows = {"v1.9.0": None, "v1.10.0": None, "v0.1.3.1": None}

        def fid(self, name, required=False):
            return "f"

        def value(self, row_id, name, default=None):
            if name == "测试验收":
                return "failed"
            return "done"

    assert reg._default_found_version(FakeVer()) == "v1.10.0"


# ---------- R14 ----------

def test_r14_plan_requires_range_and_bug_evidence(env):
    client = env.client
    key = env.keys["dev"]["key"]
    # 空范围直接置①done -> 拒绝
    assert _create_version(env, "v1.20.30").status_code == 200
    empty = _patch_ver(env, "v1.20.30", 版本需求设计="done")
    assert empty.status_code == 400 and "范围" in empty.json()["error"]
    assert _version_row(client, "v1.20.30")["版本需求设计"] == "todo"

    # 混合范围中缺陷缺证据 -> 拒绝
    _create_requirement(client, key, "104-REQ")
    assert _create_bug(client, key, "BUG-NOEV", found="v1.20.2", evidence="暂存").status_code == 200
    _force_bug_evidence(env.db, "BUG-NOEV", "")
    with_bug = _create_version(env, "v1.20.31", requirements=["104-REQ"], bugs=["BUG-NOEV"])
    assert with_bug.status_code == 200, with_bug.text
    no_ev = _patch_ver(env, "v1.20.31", 版本需求设计="done")
    assert no_ev.status_code == 400 and "证据" in no_ev.json()["error"]
    assert _version_row(client, "v1.20.31")["版本需求设计"] == "todo"

    # 有范围且有证据 -> ①done 成功
    _create_requirement(client, key, "104-REQ2")
    _create_bug(client, key, "BUG-EV", found="v1.20.2", evidence="复现证据")
    okver = _create_version(env, "v1.20.32", requirements=["104-REQ2"], bugs=["BUG-EV"])
    assert okver.status_code == 200, okver.text
    ok = _patch_ver(env, "v1.20.32", 版本需求设计="done")
    assert ok.status_code == 200, ok.text


def test_r14_test_design_rechecks_range_after_unlink(env):
    client = env.client
    key = env.keys["dev"]["key"]
    _create_requirement(client, key, "104-REQ")
    assert _create_case(client, key, "104-CASE", spec="104-REQ").status_code == 200
    assert _create_version(env, "v1.20.34", requirements=["104-REQ"]).status_code == 200
    assert _patch_ver(env, "v1.20.34", 版本需求设计="done").status_code == 200
    ok2 = _patch_ver(env, "v1.20.34", 用例清单=["104-CASE"], 测试设计="done")
    assert ok2.status_code == 200, ok2.text
    # unlink 最后一条需求 -> 范围为空；①保留 done，②重跑必须拒绝
    unlink = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.34/unlink",
        json={"spec": "104-REQ"}, headers=KEY_HEADERS(key),
    )
    assert unlink.status_code == 200, unlink.text
    row = _version_row(client, "v1.20.34")
    assert row["版本需求设计"] == "done" and row["测试设计"] == "todo"
    blocked = _patch_ver(env, "v1.20.34", 测试设计="done")
    assert blocked.status_code == 400 and "范围" in blocked.json()["error"]
    assert _version_row(client, "v1.20.34")["测试设计"] == "todo"
    # 实际追加恢复范围后，补齐覆盖再推进②通过
    append = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.34/scope",
        json={"requirements": ["104-REQ"]}, headers=KEY_HEADERS(key),
    )
    assert append.status_code == 200, append.text
    assert _patch_ver(env, "v1.20.34", 版本需求设计="done").status_code == 200
    ok_again = _patch_ver(env, "v1.20.34", 用例清单=["104-CASE"], 测试设计="done")
    assert ok_again.status_code == 200, ok_again.text


def test_r14_test_design_checks_spec_and_bug_coverage(env):
    client = env.client
    key = env.keys["dev"]["key"]
    # BUG-v1.23.39-01：需求不再自动全量纳入来源用例；仅挂需求未显式选例时②可按需 done
    _create_requirement(client, key, "104-COV")
    assert _create_version(env, "v1.20.36", requirements=["104-COV"]).status_code == 200
    assert _patch_ver(env, "v1.20.36", 版本需求设计="done").status_code == 200
    ok_empty = _patch_ver(env, "v1.20.36", 用例清单=[], 测试设计="done")
    assert ok_empty.status_code == 200, ok_empty.text
    # 创建来源用例不会自动回写版本清单/自动全量纳入
    assert _create_case(client, key, "104-COV-P1", spec="104-COV").status_code == 200
    row = client.get("/api/tables/tf-ver/rows/v1.20.36").json()["row"]["values"]
    assert row[_fields(client, "tf-ver")["用例清单"]] in (None, [], "[]")

    # 已知缺陷无关联用例 -> ②拒绝；关联并纳入清单后通过
    assert _create_bug(client, key, "BUG-COV", found="v1.20.2", evidence="复现证据").status_code == 200
    assert _create_case(client, key, "104-BUG-P1", bug="BUG-COV").status_code == 200
    assert _create_version(env, "v1.20.37", bugs=["BUG-COV"]).status_code == 200
    assert _patch_ver(env, "v1.20.37", 版本需求设计="done").status_code == 200
    no_link = _patch_ver(env, "v1.20.37", 用例清单=["104-BUG-P1"], 测试设计="done")
    assert no_link.status_code == 400 and "缺陷" in no_link.json()["error"]
    # 关联缺陷用例后，清单未纳入该案例仍拒绝；纳入后通过
    bug_fields = _fields(client, "tf-bug")
    # v1.23.31 FIX-156-001：缺陷关联用例仅测试主体可维护
    link = client.patch(
        "/api/agent/tables/tf-bug/rows/BUG-COV",
        json={"values": {bug_fields["关联用例"]: ["104-BUG-P1"]}},
        headers=KEY_HEADERS(env.keys["test"]["key"]),
    )
    assert link.status_code == 200, link.text
    not_manifest = _patch_ver(env, "v1.20.37", 用例清单=[], 测试设计="done")
    assert not_manifest.status_code == 400 and "缺陷" in not_manifest.json()["error"]
    ok_bug = _patch_ver(env, "v1.20.37", 用例清单=["104-BUG-P1"], 测试设计="done")
    assert ok_bug.status_code == 200, ok_bug.text


def test_r14_pure_change_and_noop_replay_allowed(env):
    client = env.client
    key = env.keys["dev"]["key"]
    # 纯变更：范围非空、无独立需求/已知缺陷，空清单允许②
    _create_requirement(client, key, "104-DEP-SPEC")
    indep_fields = _fields(client, "tf-indep")
    accepted = client.patch(
        "/api/agent/tables/tf-indep/rows/104-DEP-SPEC",
        json={"values": {indep_fields["验收状态"]: "accepted"}},
        headers=KEY_HEADERS(key),
    )
    assert accepted.status_code == 200, accepted.text
    assert _create_dep(client, key, "D104", "104-DEP-SPEC").status_code == 200
    holder = _create_version(env, "v1.20.35", requirements=["104-DEP-SPEC"])
    assert holder.status_code == 200, holder.text
    pure_ver = _create_version(env, "v1.20.40", requirements=["D104"])
    assert pure_ver.status_code == 200, pure_ver.text
    assert _patch_ver(env, "v1.20.40", 版本需求设计="done").status_code == 200
    ok = _patch_ver(env, "v1.20.40", 用例清单=[], 测试设计="done")
    assert ok.status_code == 200, ok.text
    # 无变化重放①/②保持200
    assert _patch_ver(env, "v1.20.40", 版本需求设计="done").status_code == 200
    assert _patch_ver(env, "v1.20.40", 测试设计="done").status_code == 200
