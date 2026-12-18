#!/usr/bin/env python3
"""155 生产重建：在全新 v1.20.25 库上创建 10 个受管项目并完成 onboard/connect/六表建表。

阶段 1（上线新库/新受管项目）使用；不迁移旧业务数据（数据迁移由 migrate_155_snapshot.py 负责）。

用法（先离线初始化全新 DB 并签发引导 Key，再启动服务后执行 provision）：
    backend/.venv/bin/python backend/scripts/provision_155_projects.py \
        --init-db /path/to/tableflow.db --bootstrap-key-file /safe/bootstrap-key.txt

    TABLEFLOW_ADMIN_TOKEN=... backend/.venv/bin/python backend/scripts/provision_155_projects.py \
        --base http://127.0.0.1:8090 --api-key-file /safe/bootstrap-key.txt \
        --credential-dir /safe/credentials --apply --report /tmp/provision-155.json

安全：不打印任何 API Key/管理口令明文；新 Agent 凭据由 tf-init 写入 0600 一次性凭据文件。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent


def _detect_repo_root() -> Path:
    env_root = os.environ.get("LEGACY_155_REPO_ROOT")
    candidates = ([Path(env_root)] if env_root else []) + [Path("/app"), SCRIPT_DIR.parent.parent]
    for candidate in candidates:
        if (candidate / "data" / "template_board5.py").is_file():
            return candidate
    return SCRIPT_DIR.parent.parent


REPO_ROOT = _detect_repo_root()
BACKEND_DIR = REPO_ROOT / "backend"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(BACKEND_DIR / "src") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "src"))

from _legacy_155 import (  # noqa: E402
    DEV_AGENT_NAME,
    DEVICE_IP,
    DEVICE_NAME,
    PROJECTS,
    TEST_AGENT_NAME,
)
from tableflow import auth  # noqa: E402
from tableflow.db import connect_write, init_schema  # noqa: E402

TF_INIT = REPO_ROOT / "skills" / "tf-init" / "scripts" / "tf_init.py"
TEMPLATE_FILE = REPO_ROOT / "data" / "template_board5.py"
ACTOR = "agent-provision-155"


def _load_template():
    spec = importlib.util.spec_from_file_location("template_board5", TEMPLATE_FILE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _err(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("error", "detail", "errors"):
            if payload.get(key):
                return str(payload[key])[:300]
    return str(payload)[:300]


def request(
    base: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    *,
    key: str | None = None,
    admin: str | None = None,
) -> tuple[int, Any]:
    headers = {
        "Accept": "application/json",
        "X-Agent-Id": ACTOR,
        "X-Origin": "human-request",
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if key:
        headers["X-API-Key"] = key
    if admin:
        headers["X-Admin-Token"] = admin
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"error": raw[:300]}
    except Exception as exc:  # noqa: BLE001
        return 0, {"error": f"{type(exc).__name__}: {exc}"}


def init_db(db_path: Path, key_file: Path) -> dict[str, Any]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect_write(db_path)
    try:
        init_schema(conn)
        record, raw = auth.issue_key(
            conn, ACTOR, note="155 生产重建引导 key（阶段 1 创建项目后吊销）",
            subject_id=ACTOR, project_id=None, scope=None,
        )
        conn.commit()
    finally:
        conn.close()
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(raw + "\n", encoding="utf-8")
    os.chmod(key_file, 0o600)
    return {
        "result": "success",
        "action": "init-db",
        "db": str(db_path),
        "bootstrap_key_id": record["id"],
        "bootstrap_key_file": str(key_file),
    }


def run_tf_init(args: list[str], *, base: str, project: str, key: str | None = None,
                admin_token: str | None = None) -> tuple[int, Any, str, str]:
    env = os.environ.copy()
    for name in ("TF_API_KEY", "TF_ADMIN_TOKEN", "TABLEFLOW_ADMIN_TOKEN"):
        env.pop(name, None)
    env.update({
        "TF_BASE": base,
        "TF_PROJECT": project,
        "TF_AGENT": ACTOR,
        "TF_ORIGIN": "human-request",
        "TF_REPO_ROOT": str(REPO_ROOT),
    })
    if key:
        env["TF_API_KEY"] = key
    if admin_token:
        env["TF_ADMIN_TOKEN"] = admin_token
        env["TABLEFLOW_ADMIN_TOKEN"] = admin_token
    proc = subprocess.run(
        [sys.executable, str(TF_INIT), *args],
        env=env, capture_output=True, text=True, timeout=300, cwd=str(REPO_ROOT),
    )
    report: Any = None
    if proc.stdout.strip():
        try:
            report = json.loads(proc.stdout)
        except ValueError:
            report = None
    return proc.returncode, report, proc.stdout, proc.stderr


def _project_map(base: str) -> dict[str, dict[str, Any]]:
    status, payload = request(base, "GET", "/api/projects")
    if status != 200 or not isinstance(payload, dict):
        raise RuntimeError(f"读取项目列表失败：{status} {_err(payload)}")
    items = payload.get("projects") or []
    return {item["id"]: item for item in items if isinstance(item, dict) and item.get("id")}


def _safe_err(report: Any, stdout: str, stderr: str) -> str:
    if isinstance(report, dict):
        for key in ("error", "detail", "errors"):
            if report.get(key):
                return str(report[key])[:400]
    return (stdout[-300:] + stderr[-300:]).strip()[:500]


def provision_one(base: str, admin_token: str, bootstrap_key: str, mapping: dict[str, str],
                  cred_dir: Path, template, *, apply: bool) -> dict[str, Any]:
    old_id, new_id = mapping["old_id"], mapping["new_id"]
    summary: dict[str, Any] = {"old_id": old_id, "new_id": new_id, "name": mapping["name"], "actions": []}
    existing = _project_map(base)
    cred_file = cred_dir / f"{new_id}-credentials.json"

    if new_id in existing:
        st, view = request(base, "GET", f"/api/projects/{new_id}/init")
        if st == 200 and view.get("managed_pilot") and len(view.get("agents") or []) == 2:
            # 已初始化：检查六表是否齐全
            tables_ok = True
            for t in template.build_tables(mapping["table_prefix"], mapping["field_prefix"]):
                ts, td = request(base, "GET", f"/api/tables/{t['id']}/table")
                if ts != 200 or not isinstance(td, dict) or len(td.get("fields") or []) < len(t["fields"]):
                    tables_ok = False
                    break
            if tables_ok and view.get("connectivity"):
                summary["result"] = "skipped"
                summary["detail"] = "项目已完整重置/初始化，跳过"
                summary["credential_file"] = str(cred_file)
                return summary
            raise RuntimeError(f"项目 {new_id} 已存在但初始化/六表不完整，拒绝重复 onboard，请人工检查")

    if not apply:
        summary["result"] = "preview"
        summary["planned"] = {
            "project": {"id": new_id, "name": mapping["name"]},
            "onboard": {
                "device": {"name": DEVICE_NAME, "ip": DEVICE_IP},
                "agents": [DEV_AGENT_NAME, TEST_AGENT_NAME],
                "credential_file": str(cred_file),
            },
            "connect": 2,
            "tables": [t["id"] for t in template.build_tables(mapping["table_prefix"], mapping["field_prefix"])],
        }
        return summary

    # 1) 创建空项目（默认绑定 board@6/protocol@3）
    st, created = request(
        base, "POST", "/api/agent/projects",
        {"id": new_id, "name": mapping["name"]}, key=bootstrap_key,
    )
    if st != 200:
        raise RuntimeError(f"创建项目 {new_id} 失败：{st} {_err(created)}")
    summary["actions"].append({"op": "project.create", "http": st})

    # 2) tf-init onboard（设备+开发/测试 Agent+项目绑 Key+隔离声明）
    cred_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(cred_dir, 0o700)
    except OSError:
        pass
    if cred_file.exists():
        cred_file.unlink()
    rc, report, stdout, stderr = run_tf_init(
        ["onboard", "--device-name", DEVICE_NAME, "--device-ip", DEVICE_IP,
         "--dev-name", DEV_AGENT_NAME, "--test-name", TEST_AGENT_NAME,
         "--credential-file", str(cred_file), "--apply"],
        base=base, project=new_id, admin_token=admin_token,
    )
    if rc != 0:
        raise RuntimeError(f"onboard {new_id} 失败：{_safe_err(report, stdout, stderr)}")
    os.chmod(cred_file, 0o600)
    cred_data = json.loads(cred_file.read_text(encoding="utf-8"))
    keys: dict[str, str] = {}
    for item in cred_data.get("credentials") or []:
        role = item.get("role")
        raw_key = item.get("api_key")
        if role in ("dev", "test") and raw_key:
            keys[role] = raw_key
    if set(keys) != {"dev", "test"}:
        raise RuntimeError(f"onboard {new_id} 凭据文件缺少开发/测试 Key（roles={sorted(keys)}）")
    summary["actions"].append({
        "op": "onboard", "http": 200, "credential_file": str(cred_file),
        "agent_count": len(cred_data.get("credentials") or []),
    })

    # 3) 开发/测试 Agent 各做一次连通性校验
    for role, key in (("dev", keys["dev"]), ("test", keys["test"])):
        rc, rep, out, err = run_tf_init(["connect", "--apply"], base=base, project=new_id, key=key)
        if rc != 0:
            raise RuntimeError(f"connect {new_id}/{role} 失败：{_safe_err(rep, out, err)}")
        summary["actions"].append({"op": f"connect.{role}", "http": 200})

    # 4) 按当前 board@6 模板建六表（表/字段 id 沿用旧项目前缀，便于快照映射）
    definitions = template.build_tables(mapping["table_prefix"], mapping["field_prefix"])
    for table in definitions:
        st, payload = request(
            base, "POST", f"/api/agent/projects/{new_id}/tables",
            {"id": table["id"], "name": table["name"], "order": table["order"],
             "kind": table.get("kind", "board")},
            key=keys["dev"],
        )
        if st not in (200, 201):
            raise RuntimeError(f"建表 {table['id']} 失败：{st} {_err(payload)}")
    pending: list[tuple[str, tuple[Any, ...], int]] = []
    for table in definitions:
        st, payload = request(base, "GET", f"/api/tables/{table['id']}/table")
        if st != 200 or not isinstance(payload, dict):
            raise RuntimeError(f"读表 {table['id']} 失败：{st} {_err(payload)}")
        existing_fields = {f["id"] for f in payload.get("fields") or []}
        for index, (fid, name, ftype, options) in enumerate(table["fields"]):
            if fid not in existing_fields:
                pending.append((table["id"], (fid, name, ftype, options), index + 1))
    for _ in range(20):
        if not pending:
            break
        deferred: list[tuple[str, tuple[Any, ...], int]] = []
        progressed = False
        for tid, spec, order in pending:
            fid, name, ftype, options = spec
            st, payload = request(
                base, "POST", f"/api/agent/tables/{tid}/fields",
                {"id": fid, "name": name, "type": ftype, "options": options,
                 "order": order, "visible": 1},
                key=keys["dev"],
            )
            if st in (200, 201):
                progressed = True
            else:
                deferred.append((tid, spec, order))
        pending = deferred
        if not progressed:
            break
    if pending:
        raise RuntimeError(f"建字段未完成：{len(pending)} 个（首个 {pending[0][0]}/{pending[0][1][0]}）")
    summary["actions"].append({"op": "tables.create", "count": len(definitions), "fields": sum(len(t["fields"]) for t in definitions)})

    # 5) 回读校验
    st, init_view = request(base, "GET", f"/api/projects/{new_id}/init")
    if st != 200 or not isinstance(init_view, dict):
        raise RuntimeError(f"回读初始化视图失败：{st} {_err(init_view)}")
    problems = []
    if not init_view.get("managed_pilot"):
        problems.append("managed_pilot 非 true")
    roles = sorted(a.get("role") for a in init_view.get("agents") or [])
    if roles != ["dev", "test"]:
        problems.append(f"Agent 角色不符合：{roles}")
    if len(init_view.get("connectivity") or []) < 2:
        problems.append(f"连通性校验不足：{len(init_view.get('connectivity') or [])}")
    if init_view.get("defaults") or init_view.get("settings"):
        problems.append("defaults/settings 非空")
    if len(init_view.get("devices") or []) != 1:
        problems.append(f"设备数不为1：{len(init_view.get('devices') or [])}")
    for table in definitions:
        st, payload = request(base, "GET", f"/api/tables/{table['id']}/table")
        if st != 200 or not isinstance(payload, dict):
            problems.append(f"读表失败 {table['id']}")
            continue
        if len(payload.get("fields") or []) != len(table["fields"]):
            problems.append(f"{table['id']} 字段数 {len(payload.get('fields') or [])} != {len(table['fields'])}")
    if problems:
        raise RuntimeError("回读校验失败：" + "；".join(problems))
    summary["result"] = "success"
    summary["detail"] = {
        "device_id": (init_view.get("devices") or [{}])[0].get("id"),
        "agents": [{"id": a.get("id"), "name": a.get("name"), "role": a.get("role")}
                   for a in init_view.get("agents") or []],
        "entries": [{"id": e.get("id"), "agent_id": e.get("agent_id")}
                    for e in init_view.get("entries") or []],
        "connectivity_count": len(init_view.get("connectivity") or []),
        "tables": [t["id"] for t in definitions],
        "credential_file": str(cred_file),
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="155 新版本受管项目重建（阶段 1）")
    parser.add_argument("--init-db", type=Path, default=None, help="离线初始化全新 DB 并签发引导 Key")
    parser.add_argument("--bootstrap-key-file", type=Path, default=None, help="引导 Key 文件（0600）")
    parser.add_argument("--base", default="http://127.0.0.1:8090")
    parser.add_argument("--api-key-file", type=Path, default=None, help="创建项目所用引导 Key 文件")
    parser.add_argument("--admin-token-file", type=Path, default=None)
    parser.add_argument("--credential-dir", type=Path, default=None)
    parser.add_argument("--project", action="append", default=[], help="只处理指定旧项目 id（可重复）")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.init_db:
        if not args.bootstrap_key_file:
            parser.error("--init-db 需要 --bootstrap-key-file")
        result = init_db(args.init_db, args.bootstrap_key_file)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if not args.api_key_file or not args.credential_dir:
        parser.error("需要 --api-key-file 与 --credential-dir（或使用 --init-db 模式）")
    admin_token = ""
    if args.admin_token_file:
        admin_token = args.admin_token_file.read_text(encoding="utf-8").strip()
    else:
        admin_token = (os.environ.get("TABLEFLOW_ADMIN_TOKEN") or os.environ.get("TF_ADMIN_TOKEN") or "").strip()
    if args.apply and not admin_token:
        parser.error("apply 需要管理口令（TABLEFLOW_ADMIN_TOKEN/TF_ADMIN_TOKEN 或 --admin-token-file）")
    bootstrap_key = args.api_key_file.read_text(encoding="utf-8").strip()
    if not bootstrap_key:
        parser.error("引导 Key 文件为空")
    template = _load_template()
    mappings = [p for p in PROJECTS if not args.project or p["old_id"] in set(args.project)]
    if not mappings:
        parser.error("未匹配任何项目")
    apply = bool(args.apply and not args.dry_run)
    results = []
    failed = 0
    for mapping in mappings:
        try:
            item = provision_one(
                args.base, admin_token, bootstrap_key, mapping,
                args.credential_dir, template, apply=apply,
            )
            results.append(item)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            results.append({"old_id": mapping["old_id"], "new_id": mapping["new_id"],
                            "result": "failed", "error": str(exc)[:500]})
    report = {
        "action": "provision-155-projects",
        "mode": "apply" if apply else "preview",
        "base": args.base,
        "projects": results,
        "success": sum(1 for r in results if r.get("result") in ("success", "skipped")),
        "failed": failed,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("action", "mode", "success", "failed")}, ensure_ascii=False))
    for item in results:
        print(f"- {item.get('old_id')} -> {item.get('new_id')}: {item.get('result')}"
              + (f" ({str(item.get('error'))[:160]})" if item.get("error") else ""))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
