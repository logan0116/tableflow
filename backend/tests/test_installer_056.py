"""056：技能一键安装脚本。

十五个独立技能 + `scripts/install-skills.sh`：一条命令装齐、目标目录由调用者决定、
重复安装即升级、不带缓存。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER = REPO_ROOT / "scripts" / "install-skills.sh"
SKILLS = REPO_ROOT / "skills"

EXPECTED = (
    "tf-dev-plan", "tf-dev-implement", "tf-dev-check",
    "tf-test-plan", "tf-test-implement", "tf-test-check",
    "tf-register", "tf-release", "tf-lifecycle", "tf-init", "tf-work",
    "tf-create-case", "tf-bug-link-case", "tf-two-agent-lead",
    "tf-rule-consistency",
)


def _run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(INSTALLER), *args],
        capture_output=True, text=True, cwd=cwd or REPO_ROOT, timeout=120,
    )


def test_nine_independent_skills_exist() -> None:
    """056/096-FR-001：十五个技能目录各自带 SKILL.md 与脚本。"""
    for name in EXPECTED:
        assert (SKILLS / name / "SKILL.md").is_file(), name
        assert any((SKILLS / name / "scripts").glob("*.py")), name


def test_merged_package_removed() -> None:
    """056-FR-007：合并包已移除，不并存两套入口。"""
    assert not (SKILLS / "tableflow").exists()


def test_install_all_into_target(tmp_path: Path) -> None:
    """056/096-US1-AS1：一条命令装出十五个技能目录。"""
    result = _run(str(tmp_path))
    assert result.returncode == 0, result.stderr
    installed = sorted(p.name for p in tmp_path.iterdir() if p.is_dir())
    assert installed == sorted(EXPECTED)
    for name in EXPECTED:
        assert (tmp_path / name / "SKILL.md").is_file()


def test_install_creates_missing_target(tmp_path: Path) -> None:
    """056-US2-AS3：目标目录不存在时自动创建。"""
    target = tmp_path / "nested" / "skills"
    result = _run(str(target))
    assert result.returncode == 0, result.stderr
    assert (target / "tf-dev-plan" / "SKILL.md").is_file()


def test_install_without_target_prints_usage() -> None:
    """056-US1-AS3：不给目标目录时打印用法并非零退出。"""
    result = _run()
    assert result.returncode == 2
    assert "用法" in result.stderr


def test_install_excludes_cache(tmp_path: Path) -> None:
    """056-US3-AS2：安装结果不带 __pycache__。"""
    source = SKILLS / "tf-dev-plan" / "scripts"
    cache = source / "__pycache__"
    cache.mkdir(exist_ok=True)
    try:
        result = _run(str(tmp_path))
        assert result.returncode == 0, result.stderr
        assert not list(tmp_path.rglob("__pycache__"))
        assert not list(tmp_path.rglob("*.pyc"))
    finally:
        for item in cache.glob("*"):
            item.unlink()
        cache.rmdir()


def test_reinstall_is_idempotent(tmp_path: Path) -> None:
    """056-US3-AS1/AS3：重复安装目录数量不变。"""
    assert _run(str(tmp_path)).returncode == 0
    first = sorted(p.name for p in tmp_path.iterdir() if p.is_dir())
    assert _run(str(tmp_path)).returncode == 0
    second = sorted(p.name for p in tmp_path.iterdir() if p.is_dir())
    assert first == second


def test_install_subset(tmp_path: Path) -> None:
    """056 边界：只装指定技能。"""
    result = _run(str(tmp_path), "tf-dev-plan", "tf-register")
    assert result.returncode == 0, result.stderr
    installed = sorted(p.name for p in tmp_path.iterdir() if p.is_dir())
    assert installed == ["tf-dev-plan", "tf-register"]


def test_install_tf_work_and_script_manifest(tmp_path: Path) -> None:
    """DEP-13：tf-work 可单独安装，脚本摘要清单可核验。"""
    result = _run(str(tmp_path), "tf-work")
    assert result.returncode == 0, result.stderr
    installed = sorted(p.name for p in tmp_path.iterdir() if p.is_dir())
    assert installed == ["tf-work"]
    manifest = tmp_path / "MANIFEST.sha256"
    assert manifest.is_file()
    lines = manifest.read_text(encoding="utf-8").splitlines()
    entries = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in lines if "  " in line}
    assert "tf-work/scripts/tf_work.py" in entries
    assert "tf-work/SKILL.md" in entries
    import hashlib
    digest = hashlib.sha256((tmp_path / "tf-work" / "scripts" / "tf_work.py").read_bytes()).hexdigest()
    assert entries["tf-work/scripts/tf_work.py"] == digest


def test_install_unknown_skill_fails(tmp_path: Path) -> None:
    """056 边界：技能名不存在时报错而不是静默跳过。"""
    result = _run(str(tmp_path), "tf-not-exist")
    assert result.returncode != 0
    assert "缺少技能" in result.stderr


def test_install_removes_retired_release_status(tmp_path: Path) -> None:
    """v1.17.0：安装器清掉 tf-release-status，避免与 tf-release 并存。"""
    retired = tmp_path / "tf-release-status"
    retired.mkdir(parents=True)
    (retired / "SKILL.md").write_text("old", encoding="utf-8")
    result = _run(str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert not retired.exists()
    assert (tmp_path / "tf-release" / "SKILL.md").is_file()


def test_install_includes_case_skills_and_register_locates_them(tmp_path: Path) -> None:
    """096-A3：安装15个技能，tf-register 能在安装目标内找到两个用例技能脚本。"""
    result = _run(str(tmp_path))
    assert result.returncode == 0, result.stderr
    for name in ("tf-create-case", "tf-bug-link-case"):
        assert (tmp_path / name / "SKILL.md").is_file(), name
    manifest = (tmp_path / "MANIFEST.sha256").read_text(encoding="utf-8")
    assert "tf-create-case/scripts/tf_create_case.py" in manifest
    assert "tf-bug-link-case/scripts/tf_bug_link_case.py" in manifest
    import os
    import subprocess
    import sys
    env = os.environ.copy()
    env["TF_SKILLS_DIR"] = str(tmp_path)
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import tf_register;"
        "print(tf_register._bug_link_case_script()); print(tf_register._create_case_script())"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, str(REPO_ROOT / "skills" / "tf-register" / "scripts")],
        capture_output=True, text=True, env=env, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert lines[0].endswith("tf-bug-link-case/scripts/tf_bug_link_case.py")
    assert lines[1].endswith("tf-create-case/scripts/tf_create_case.py")
    from pathlib import Path as _Path
    assert _Path(lines[0]).is_file() and _Path(lines[1]).is_file()
