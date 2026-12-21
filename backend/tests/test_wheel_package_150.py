"""150-AR：wheel 模板包资源、源码树外安装初始化与交付范围核对回归。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from test_skill_e2e_083 import REPO_ROOT

BACKEND = REPO_ROOT / "backend"
SPEC_DIR = REPO_ROOT / "specs" / "150-wheel-template-resources"
PROJECT = "wheel150"
ADMIN = "admin-wheel150-secret-not-printed"


def _build_wheel(out_dir: Path) -> Path:
    """优先 uv build；离线失败时允许联网重试，受限环境再用缓存 hatchling 直接构建。"""
    cache_dir = os.environ.get("UV_CACHE_DIR") or str(Path.home() / ".cache" / "uv")
    base_env = {**os.environ, "UV_CACHE_DIR": cache_dir}
    env = {**base_env, "UV_OFFLINE": "1"}
    proc = subprocess.run(
        [
            "uv", "build", "--offline", "--wheel",
            "--directory", str(BACKEND), "--out-dir", str(out_dir),
        ],
        capture_output=True, text=True, env=env, timeout=180,
    )
    wheels = sorted(out_dir.glob("*.whl"))
    if proc.returncode == 0 and wheels:
        return wheels[0]
    # CI 的临时 UV 缓存不一定预置构建后端；允许联网重试（本地隔离环境通常已离线命中）。
    online = subprocess.run(
        [
            "uv", "build", "--wheel",
            "--directory", str(BACKEND), "--out-dir", str(out_dir),
        ],
        capture_output=True, text=True, env=base_env, timeout=180,
    )
    wheels = sorted(out_dir.glob("*.whl"))
    if online.returncode == 0 and wheels:
        return wheels[0]
    # 受限沙箱中 uv 缓存只读时，使用同机 hatchling 缓存直接调用构建后端。
    cache_root = Path(cache_dir) / "archive-v0"
    paths = [str(p) for p in cache_root.glob("*") if p.is_dir()] if cache_root.is_dir() else []
    if paths:
        env2 = {**os.environ, "PYTHONPATH": os.pathsep.join(paths)}
        fallback = subprocess.run(
            [
                sys.executable, "-c",
                "import sys, hatchling.build; "
                "print(hatchling.build.build_wheel(sys.argv[1]))",
                str(out_dir),
            ],
            cwd=str(BACKEND), capture_output=True, text=True, env=env2, timeout=180,
        )
        wheels = sorted(out_dir.glob("*.whl"))
        if fallback.returncode == 0 and wheels:
            return wheels[0]
        raise AssertionError(
            f"uv build 离线失败：{proc.stderr[-500:]}\n"
            f"uv build 在线失败：{online.stderr[-500:]}\n"
            f"hatchling 回退失败：{fallback.stderr[-800:]}"
        )
    raise AssertionError(
        f"uv build 失败且无可用 hatchling 缓存："
        f"离线={proc.stderr[-600:]}；在线={online.stderr[-600:]}"
    )


def test_150_delivery_review_records_evidence_and_pending_scope():
    review = (SPEC_DIR / "delivery-review.md").read_text(encoding="utf-8")
    for token in (
        "README", "Dockerfile", "backend/pyproject.toml", "uv.lock",
        ".github/workflows/ci.yml", "docs/release-process.md",
    ):
        assert token in review, token
    assert "源码运行" in review and "Docker" in review
    assert "待确认" in review and "wheel" in review.lower()
    for field in ("依据", "影响面", "未验证内容", "复验方式", "待确认事项"):
        assert field in review, field
    # 不得把独立 wheel 安装冒充已确认正式支持
    assert "正式交付支持范围**待确认**" in review
    assert "不将" in review and "冒充" in review


def test_150_bootstrap_uses_package_resources_and_source_compat():
    scripts = BACKEND / "src"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from importlib import resources
    from tableflow import bootstrap

    package_root = resources.files("tableflow.templates")
    for name in ("template_board8.py", "template_board5.py"):
        assert package_root.joinpath(name).is_file(), name
    tables = bootstrap._load_template8()
    assert {t["id"].rsplit("-", 1)[-1] for t in tables} == {
        "ver", "indep", "dep", "case", "run", "bug",
    }
    source = (BACKEND / "src/tableflow/bootstrap.py").read_text(encoding="utf-8")
    assert "importlib.resources" in source
    assert 'tableflow.templates' in source
    # data 路径在源码运行/Docker 兼容保留，但仍转发到包内资源
    for legacy in ("data/template_board8.py", "data/template_board5.py"):
        assert (REPO_ROOT / legacy).is_file(), legacy


def test_150_wheel_contains_templates_and_isolated_empty_bootstrap(tmp_path):
    wheel_dir = tmp_path / "wheel-out"
    wheel_dir.mkdir()
    wheel = _build_wheel(wheel_dir)
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        for required in (
            "tableflow/bootstrap.py",
            "tableflow/templates/template_board8.py",
            "tableflow/templates/template_board5.py",
        ):
            assert required in names, required
        # 解包到源码树外临时 site-packages（等价安装后包目录）
        site = tmp_path / "site-packages"
        archive.extractall(site)
    cwd = tmp_path / "outside-cwd"
    cwd.mkdir()
    db_path = tmp_path / "iso.db"
    log_path = tmp_path / "server.log"
    env = {
        **os.environ,
        "PYTHONPATH": str(site),
        "TABLEFLOW_DB": str(db_path),
        "TABLEFLOW_AUTH_MODE": "enforced",
        "TABLEFLOW_ADMIN_TOKEN": ADMIN,
        "PYTHONUNBUFFERED": "1",
    }
    # 清除可能指向源码树的路径环境变量
    env.pop("TABLEFLOW_STATIC_DIR", None)
    # 空库 schema：只从已安装的 wheel 包执行，不使用源码树或仓库 data/
    init_db = subprocess.run(
        [sys.executable, "-c",
         "import os; from pathlib import Path; from tableflow.db import connect_write, init_schema; "
         "c = connect_write(Path(os.environ['TABLEFLOW_DB'])); init_schema(c); c.close()"],
        capture_output=True, text=True, env=env, cwd=str(cwd), timeout=30,
    )
    assert init_db.returncode == 0, init_db.stderr
    port_probe = subprocess.run(
        [sys.executable, "-c",
         "import socket; s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1]); s.close()"],
        capture_output=True, text=True, env=env, cwd=str(cwd), timeout=30,
    )
    assert port_probe.returncode == 0, port_probe.stderr
    port = int(port_probe.stdout.strip())
    log = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tableflow.app:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        import time
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(base + "/api/health", timeout=2):
                    break
            except urllib.error.HTTPError as exc:
                # 空库尚未签发 key 时 health 返回 503 degraded，但服务已可达
                if exc.code in (200, 503):
                    break
                if proc.poll() is not None:
                    raise AssertionError(log_path.read_text(encoding="utf-8")[-2000:])
                time.sleep(0.2)
            except Exception:
                if proc.poll() is not None:
                    raise AssertionError(log_path.read_text(encoding="utf-8")[-2000:])
                time.sleep(0.2)
        else:
            raise AssertionError("wheel 安装后的服务未在超时内就绪")

        def request(method: str, path: str, body: dict | None = None, headers=None):
            req = urllib.request.Request(
                base + path,
                data=None if body is None else json.dumps(body).encode(),
                method=method,
            )
            if body is not None:
                req.add_header("Content-Type", "application/json")
            for key, value in (headers or {}).items():
                req.add_header(key, value)
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return resp.status, json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read().decode() or "{}")

        status, data = request(
            "POST",
            f"/api/admin/projects/{PROJECT}/identity/init",
            {"name": "Wheel 150", "agents": [
                {"name": "开发 Agent", "role": "dev"},
                {"name": "测试 Agent", "role": "test"},
            ]},
            {"X-Admin-Token": ADMIN},
        )
        assert status == 200, (status, data)
        assert data["ready"] is True and data["contract"] == "board@8/protocol@5"
        assert len(data["business_tables"]["created_tables"]) == 6
        dev_key = next(k["api_key"] for k in data["keys"] if k["role"] == "dev")
        status, created = request(
            "POST",
            f"/api/agent/projects/{PROJECT}/versions",
            {"version": "v1.0.0"},
            {"X-API-Key": dev_key, "X-Origin": "agent"},
        )
        assert status == 200, (status, created)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
    log_text = log_path.read_text(encoding="utf-8")
    assert "FileNotFoundError" not in log_text
    assert "template_board8" not in log_text
    assert dev_key not in log_text and ADMIN not in log_text
    assert not (cwd / "data").exists()


def test_150_dockerfile_source_and_data_static_consistency():
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY backend/src ./backend/src" in dockerfile
    assert "COPY data ./data" in dockerfile
    assert "PYTHONPATH=/app/backend/src" in dockerfile
    # 模板已在 backend/src/tableflow/templates 包内，随 COPY backend/src 进入镜像
    assert (BACKEND / "src/tableflow/templates/template_board8.py").is_file()
    assert (BACKEND / "src/tableflow/templates/template_board5.py").is_file()
