"""051：开发与测试环境硬件隔离。

覆盖部署脚本的环境解析（无环境参数即拒绝、未知环境拒绝）与执行记录的环境约束
（显式 dev 拒绝、test 放行），以及版本号校验接受 `test` 后缀（050 的落地点之一）。
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY = REPO_ROOT / "deploy" / "deploy.sh"
TEST_IMPL = REPO_ROOT / "skills" / "tf-test-implement" / "scripts"
if str(TEST_IMPL) not in sys.path:
    sys.path.insert(0, str(TEST_IMPL))

import _tf_common  # noqa: E402
import tf_test_implement  # noqa: E402


def _run_deploy(*args: str, script: Path | None = None) -> subprocess.CompletedProcess:
    path = script or DEPLOY
    env = {k: v for k, v in os.environ.items() if k not in ("HOST", "DEV_HOST", "TEST_HOST")}
    return subprocess.run(
        ["bash", str(path), *args],
        capture_output=True, text=True, env=env,
        cwd=path.parent, timeout=60,
    )


def _isolated_script(tmp_path: Path) -> Path:
    """复制脚本到没有 .env 的目录，模拟「环境地址未配置」。"""
    (tmp_path / "deploy").mkdir(exist_ok=True)
    target = tmp_path / "deploy" / "deploy.sh"
    target.write_text(DEPLOY.read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path / "deploy"


def test_deploy_without_env_refuses() -> None:
    """051-US1-AS3：不给环境参数也没有 HOST 时直接报错，不落到任何机器。"""
    result = _run_deploy()
    assert result.returncode == 2
    assert "必须指定目标环境" in result.stderr


def test_deploy_unknown_env_refuses() -> None:
    result = _run_deploy("--env", "staging")
    assert result.returncode == 2
    assert "只能是 dev 或 test" in result.stderr


def test_deploy_env_missing_host_refuses(tmp_path: Path) -> None:
    """051-US1-AS2：环境地址未配置时报错并指出缺哪个配置项。"""
    script_dir = _isolated_script(tmp_path)
    result = _run_deploy("--env", "test", script=script_dir / "deploy.sh")
    assert result.returncode != 0
    assert "TEST_HOST" in result.stderr


def test_deploy_script_syntax() -> None:
    assert subprocess.run(["bash", "-n", str(DEPLOY)], capture_output=True).returncode == 0


class StubReport:
    def __init__(self) -> None:
        self.notes: list[tuple] = []
        self.checks: list[tuple] = []

    def note(self, key: str, value) -> None:
        self.notes.append((key, value))

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append((name, ok, detail))


def test_test_env_dev_refused(monkeypatch) -> None:
    """051-US2-AS1：开发环境写执行记录被拒绝。"""
    monkeypatch.setenv("TF_ENV", "dev")
    with pytest.raises(tf_test_implement.SkillFailure) as exc:
        tf_test_implement.require_test_env(StubReport())
    assert "只能在测试环境" in str(exc.value)


def test_test_env_test_allowed(monkeypatch) -> None:
    """051-US2-AS2：测试环境正常写入。"""
    monkeypatch.setenv("TF_ENV", "test")
    report = StubReport()
    tf_test_implement.require_test_env(report)
    assert any(name == "执行环境为测试环境" and ok for name, ok, _ in report.checks)


def test_test_env_undeclared_allowed_with_hint(monkeypatch) -> None:
    monkeypatch.delenv("TF_ENV", raising=False)
    report = StubReport()
    tf_test_implement.require_test_env(report)
    assert any("未声明" in detail for _, _, detail in report.checks)


@pytest.mark.parametrize(
    "value,expected",
    [("v1.1.0test", True), ("v1.1.0", True), ("1.1.0", False), ("v1.1.0-rc1", False)],
)
def test_version_regex_accepts_test_suffix(value: str, expected: bool) -> None:
    """050-US3：带 test 后缀的版本号通过校验，原形态不回归，其他后缀仍拒绝。"""
    assert bool(_tf_common.RUN_VERSION_RE.match(value)) is expected


# ---------- 050：测试版本号写入 ----------

DEV_CHECK = REPO_ROOT / "skills" / "tf-dev-check" / "scripts"
if str(DEV_CHECK) not in sys.path:
    sys.path.insert(0, str(DEV_CHECK))

import tf_dev_check  # noqa: E402


class StubVer:
    def __init__(self, field_exists: bool = True, current: str | None = None):
        self.field_exists = field_exists
        self.current = current
        self.value_calls = 0

    def fid(self, name: str, required: bool = True):
        return "tf-v-test-version" if self.field_exists else None

    def value(self, row_id: str, name: str, default=None):
        self.value_calls += 1
        return self.current


class StubClient:
    def __init__(self) -> None:
        self.writes: list[dict] = []

    def write_verified(self, *args, **kwargs):
        self.writes.append({"args": args, "kwargs": kwargs})
        return {"state": "success"}


class Args:
    def __init__(self, version: str = "v1.1.0", dry_run: bool = False):
        self.version = version
        self.dry_run = dry_run


def _report(report_cls=StubReport):
    report = report_cls()
    if not hasattr(report, "write"):
        report.write = lambda *a, **k: None  # type: ignore[attr-defined]
    return report


def test_test_version_skipped_when_field_missing() -> None:
    """050 边界：版本表没有「测试版本号」字段时跳过，不阻断开发验收。"""
    client = StubClient()
    tf_dev_check.record_test_version(client, StubVer(field_exists=False), Args(), _report())
    assert client.writes == []


def test_test_version_idempotent() -> None:
    """050-US1-AS2：已有值时不覆盖。"""
    client = StubClient()
    tf_dev_check.record_test_version(client, StubVer(current="v1.1.0test"), Args(), _report())
    assert client.writes == []


def test_test_version_written_once() -> None:
    """050-US1-AS1：空值时写入 <版本号>test。"""
    client = StubClient()
    tf_dev_check.record_test_version(client, StubVer(current=None), Args(), _report())
    assert len(client.writes) == 1
    assert "v1.1.0test" in str(client.writes[0])


def test_test_version_dry_run_no_write() -> None:
    client = StubClient()
    tf_dev_check.record_test_version(client, StubVer(current=None), Args(dry_run=True), _report())
    assert client.writes == []
