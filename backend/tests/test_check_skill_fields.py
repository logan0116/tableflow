"""字段引用检查脚本自身的行为。

脚本是为了拦住「契约字段改名、代码还按旧名调用」这类静默失效，
所以这里要同时验证两件事：当前仓库是干净的，以及把字段改成契约里没有的名字时能被抓到。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend" / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend" / "scripts"))

import check_skill_fields as chk  # noqa: E402


def test_contract_names_are_loaded():
    names = chk.contract_field_names()
    assert len(names) >= 80
    assert "关联的已知bug" in names
    assert "本版发现" in names


def test_alias_registers_old_name():
    aliases = chk.alias_names()
    assert "Bug管理" in aliases


def test_current_tree_has_no_unknown_field_refs():
    known = chk.contract_field_names() | chk.alias_names()
    assert chk.scan(known) == []


def test_scan_reports_unknown_field(tmp_path, monkeypatch):
    sample = tmp_path / "skills" / "fake" / "scripts"
    sample.mkdir(parents=True)
    (sample / "fake_skill.py").write_text(
        'def run(ver):\n    return ver.relation("v1.0.0", "不认识的中文字段")\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(chk, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(chk, "SCAN_ROOTS", ("skills",))
    problem = chk.scan(chk.contract_field_names())
    assert len(problem) == 1
    assert problem[0][2] == "不认识的中文字段"
