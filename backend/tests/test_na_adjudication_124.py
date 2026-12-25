"""124-AR：测试状态 na 的本次裁决字段校验与统一门禁。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from tableflow import contracts, project_migration
from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed
from test_skill_e2e_083 import skill_board

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = REPO_ROOT / "docs" / "rules" / "contracts" / "board@8.yaml"


def _template8():
    path = REPO_ROOT / "data" / "template_board8.py"
    spec = importlib.util.spec_from_file_location("template_board8_124", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(**seed_kwargs):
        seed = _dual_seed(**seed_kwargs)
        field_ids = seed.pop("field_ids")
        db = tmp_path / f"na-{len(opened)}.db"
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
        keys = {item["role"]: item["api_key"] for item in resp.json()["keys"]}
        return client, db, keys, field_ids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _update_row_data(db: Path, table_id: str, row_id: str, values: dict) -> None:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()
        data = json.loads(row[0])
        data.update(values)
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row_id),
        )
        conn.commit()
    finally:
        conn.close()


def test_124_contract_template_and_migration_add_na_fields(tmp_path):
    data = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    expected = ["测试不适用理由", "测试裁决人", "测试证据"]
    built = {t["id"].rsplit("-", 1)[-1]: t for t in _template8().build_tables("t", "t")}
    for table_key in ("indep", "dep", "bug"):
        names = [f["name"] for f in data["tables"][table_key]["fields"]]
        for name in expected:
            assert name in names, (table_key, name)
        template_names = [f[1] for f in built[table_key]["fields"]]
        for name in expected:
            assert name in template_names

    db = tmp_path / "legacy-124.db"
    write_seed(db, skill_board())
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        agents = [
            {"id": "agent-dev", "name": "开发", "role": "dev"},
            {"id": "agent-test", "name": "测试", "role": "test"},
        ]
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices, entries,"
            " isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps(agents, ensure_ascii=False)),
        )
        indep_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-indep' AND name='验收状态'"
        ).fetchone()[0]
        conn.execute(
            "UPDATE row_records SET data = json_set(data, ?, 'accepted')"
            " WHERE table_id='t-indep' AND id='042-AR'",
            ("$." + indep_fid,),
        )
        conn.commit()
        checked = project_migration.preflight(conn, PROJECT, "board@8/protocol@5")
        assert all(len(t.get("na_fields") or []) == 3 for t in checked["dual_state_mapping"])
        started = project_migration.begin_migration(conn, PROJECT, "board@8/protocol@5")
        applied = project_migration.apply_migration(conn, started["migration_id"])
        assert applied["state"] == "applied"
        names = {
            r["table_id"] + ":" + r["name"]
            for r in conn.execute(
                "SELECT table_id, name FROM fields WHERE table_id IN ('t-indep','t-dep','t-bug')"
            )
        }
        for tid in ("t-indep", "t-dep", "t-bug"):
            for name in expected:
                assert f"{tid}:{name}" in names
        fids = {
            (r["table_id"], r["name"]): r["id"]
            for r in conn.execute(
                "SELECT table_id, id, name FROM fields WHERE table_id='t-indep'"
            )
        }
        row = json.loads(conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-indep' AND id='042-AR'"
        ).fetchone()[0])
        assert row[fids[("t-indep", "测试状态")]] == "na"
        for name in expected:
            assert str(row.get(fids[("t-indep", name)]) or "").strip()
        rolled = project_migration.rollback_migration(conn, started["migration_id"])
        assert rolled["state"] == "rolled_back"
        remaining = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM fields WHERE table_id IN ('t-indep','t-dep','t-bug')"
            )
        }
        for name in expected + ["测试状态", "开发状态"]:
            assert name not in remaining
        assert "验收状态" in remaining
    finally:
        conn.close()
    issues = contracts.check_contract(CONTRACT_PATH)
    assert issues == []


def test_124_na_write_requires_this_round_fields_on_three_tables(make_env):
    client, db, keys, fids = make_env()
    test_key, dev_key = keys["test"], keys["dev"]
    # BUG-v1.23.39-01：na 裁决仅适用于缺陷对象；独立需求/依赖需求不再设测试状态/na 裁决
    for table, row_id in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
        f = fids[table]
        for key in (test_key, dev_key):
            r = client.patch(
                f"/api/agent/tables/{table}/rows/{row_id}",
                json={"values": {f["测试状态"]: "na", f["测试不适用理由"]: "本次不适用",
                                 f["测试裁决人"]: "测试 Agent", f["测试证据"]: "本次裁决证据"}},
                headers=_h(key),
            )
            assert r.status_code == 400, (table, r.text)
            assert "不再设测试状态" in r.text
        assert client.get(f"/api/tables/{table}/rows/{row_id}").json()["row"]["values"][f["测试状态"]] == "pending"
    targets = (
        ("t-bug", "BUG-1", "证据", "历史复现证据"),
    )
    for table, row_id, history_field, history_text in targets:
        f = fids[table]
        # 先补齐历史证据/开发证据/剩余事项，验证仍不能替代本次三字段
        if "开发状态" in f:
            r = client.patch(
                f"/api/agent/tables/{table}/rows/{row_id}",
                json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
            )
            assert r.status_code == 200, r.text
        extra = {f[history_field]: history_text}
        if "剩余事项" in f:
            extra[f["剩余事项"]] = "历史剩余事项"
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": extra}, headers=_h(dev_key),
        )
        assert r.status_code == 200, r.text
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": {f["测试状态"]: "na"}}, headers=_h(test_key),
        )
        assert r.status_code == 400, r.text
        assert "测试不适用理由" in r.text and "测试裁决人" in r.text and "测试证据" in r.text
        row = client.get(f"/api/tables/{table}/rows/{row_id}").json()["row"]["values"]
        assert row[f["测试状态"]] == "pending"
        full = {
            f["测试状态"]: "na",
            f["测试不适用理由"]: "本次不适用理由",
            f["测试裁决人"]: "测试 Agent",
            f["测试证据"]: "本次裁决证据",
        }
        for missing_name in ("测试不适用理由", "测试裁决人", "测试证据"):
            partial = dict(full)
            partial.pop(f[missing_name])
            r = client.patch(
                f"/api/agent/tables/{table}/rows/{row_id}",
                json={"values": partial}, headers=_h(test_key),
            )
            assert r.status_code == 400, (table, missing_name, r.text)
            assert missing_name in r.text
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": full}, headers=_h(test_key),
        )
        assert r.status_code == 200, r.text
        row = client.get(f"/api/tables/{table}/rows/{row_id}").json()["row"]["values"]
        assert row[f["测试状态"]] == "na"
        for name in ("测试不适用理由", "测试裁决人", "测试证据"):
            assert row[f[name]] == full[f[name]]
        # 状态改回 pending 后裁决字段保留可审计
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": {f["测试状态"]: "pending"}}, headers=_h(test_key),
        )
        assert r.status_code == 200, r.text
        row = client.get(f"/api/tables/{table}/rows/{row_id}").json()["row"]["values"]
        assert row[f["测试状态"]] == "pending"
        for name in ("测试不适用理由", "测试裁决人", "测试证据"):
            assert row[f[name]] == full[f[name]]


def test_124_na_gates_sixth_light_release_preflight_and_release(make_env):
    client, db, keys, fids = make_env(version_done=("开发", "开发验收", "测试"))
    test_key = keys["test"]
    vfid = fids["t-ver"]
    indep, dep = fids["t-indep"], fids["t-dep"]
    # BUG-v1.23.39-01：na 裁决/⑥/发布闭环仅校验缺陷；REQ-1/DEP-1 不再参与
    bug = fids["t-bug"]
    _update_row_data(db, "t-indep", "REQ-1", {indep["开发状态"]: "done"})
    _update_row_data(db, "t-dep", "DEP-1", {dep["开发状态"]: "done"})
    # BUG-1：dev done + 无本次裁决字段的无效 na
    _update_row_data(db, "t-bug", "BUG-1", {
        bug["开发状态"]: "done",
        bug["测试状态"]: "na",
        bug["证据"]: "历史复现证据",
    })
    # ⑥测试验收：拒绝缺陷无效 na 与缺失字段
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试验收"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 400, r.text
    assert "BUG-1" in r.text and "测试不适用理由" in r.text
    row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert row[vfid["测试验收"]] == "todo"
    # 补齐有效 na 后 ⑥通过
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {
            bug["测试不适用理由"]: "本次不适用",
            bug["测试裁决人"]: "测试 Agent",
            bug["测试证据"]: "本次裁决证据",
        }},
        headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试验收"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text

    # 发布预检/正式发布：无效 na 版本拒绝且状态/数据不变
    client2, db2, keys2, fids2 = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    vf2, ind2, dep2, bug2 = (
        fids2["t-ver"], fids2["t-indep"], fids2["t-dep"], fids2["t-bug"]
    )
    _update_row_data(db2, "t-indep", "REQ-1", {ind2["开发状态"]: "done"})
    _update_row_data(db2, "t-dep", "DEP-1", {dep2["开发状态"]: "done"})
    _update_row_data(db2, "t-bug", "BUG-1", {
        bug2["开发状态"]: "done",
        bug2["测试状态"]: "na",
        bug2["证据"]: "历史复现证据",
    })
    # 直接改库后触发一次版本行写，确保计算字段（本版发现数）已落库
    r = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["变更说明"]: "na 门禁夹具"}}, headers=_h(keys2["dev"]),
    )
    assert r.status_code == 200, r.text
    pre = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(keys2["dev"]),
    )
    assert pre.status_code == 400, pre.text
    assert "BUG-1" in pre.text and "测试不适用理由" in pre.text
    rel = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(keys2["dev"]),
    )
    assert rel.status_code == 400, rel.text
    row2 = client2.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert row2[vf2["发布状态"]] == "planned"
    # 补齐本次裁决字段后预检与正式发布一致放行，原历史证据保留
    r = client2.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {
            bug2["测试不适用理由"]: "本次不适用",
            bug2["测试裁决人"]: "测试 Agent",
            bug2["测试证据"]: "本次裁决证据",
        }},
        headers=_h(keys2["test"]),
    )
    assert r.status_code == 200, r.text
    pre2 = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(keys2["dev"]),
    )
    assert pre2.status_code == 200, pre2.text
    rel2 = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(keys2["dev"]),
    )
    assert rel2.status_code == 200, rel2.text
    row2 = client2.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert row2[vf2["发布状态"]] == "released"
    bug_row = client2.get("/api/tables/t-bug/rows/BUG-1").json()["row"]["values"]
    assert bug_row[bug2["证据"]] == "历史复现证据"
    assert bug_row[bug2["测试证据"]] == "本次裁决证据"
