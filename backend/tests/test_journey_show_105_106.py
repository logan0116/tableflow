"""BUG-105/106 回归：tf_journey show 六种读取接受 HTTP 200 裸载荷。

用真实 uvicorn 临时库封版一份交付，再以子进程按用户用法运行
``tf_journey.py show --what ...``，覆盖 target/checklist/journey/
successors/inheritance/deployments 六种读取。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from types import SimpleNamespace

from test_delivery_073 import (
    PROJECT,
    RELEASE,
    VERSION,
    _insert_init_state,
    _issue,
    _payload,
    _seed_data,
)
from test_skill_e2e_083 import REPO_ROOT, running_board

SCRIPT = REPO_ROOT / "skills" / "tf-test-implement" / "scripts" / "tf_journey.py"
WHATS = ("target", "checklist", "journey", "successors", "inheritance", "deployments")


def _post_json(url: str, body: dict, key: str) -> tuple[int, dict]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "X-API-Key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - 本机回环
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8", "replace"))


def _get_json(url: str, key: str) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers={"X-API-Key": key})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - 本机回环
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _run_show(base: str, key: str, delivery_id: str, what: str):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-b",
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "show", "--delivery-id", delivery_id,
         "--what", what],
        capture_output=True, text=True, env=env, timeout=60, cwd=str(REPO_ROOT),
    )
    report = None
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        pass
    return proc.returncode, report, proc.stdout + proc.stderr


def test_tf_journey_show_accepts_six_bare_payloads(tmp_path, monkeypatch) -> None:
    release_dir = tmp_path / "release"
    artifact = release_dir / "sealed" / VERSION / "pkg.tar"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"journey-show-regression-artifact")
    monkeypatch.setenv("TABLEFLOW_RELEASE_DIR", str(release_dir))

    with running_board(_seed_data(), tmp_path) as (base, db):
        _insert_init_state(db)
        key_a = _issue(db, "agent-a-dev", "agent-a", ["delivery", "work"])["key"]
        key_b = _issue(db, "agent-b-test", "agent-b", ["delivery", "work"])["key"]

        status, sealed = _post_json(
            f"{base}{RELEASE}", _payload(SimpleNamespace(artifact=artifact)), key_a
        )
        assert status == 200, sealed
        delivery_id = sealed["delivery_id"]

        # 前置确认：服务端读接口确实是 HTTP 200 裸载荷，没有 result 信封。
        status, direct = _get_json(f"{base}{RELEASE}/{delivery_id}/target", key_b)
        assert status == 200 and "result" not in direct
        assert direct["delivery_id"] == delivery_id

        for what in WHATS:
            code, report, raw = _run_show(base, key_b, delivery_id, what)
            assert code == 0, f"{what} 读取失败：\n{raw[-3000:]}"
            assert report is not None, raw[-3000:]
            assert report["result"] == "success", (what, report)
            assert report["http"] == 200, (what, report)
            assert report["error"] is None, (what, report)
            assert report["payload"]["delivery_id"] == delivery_id, (what, report)
