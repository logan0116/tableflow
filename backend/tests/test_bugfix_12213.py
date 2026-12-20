"""v1.22.13：契约 status_definitions.contract 与 existing_projects 新默认/旧契约列表一致。"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_contracts_status_and_existing_projects_cover_new_and_old():
    for name in ("board@7.yaml", "board@8.yaml"):
        data = yaml.safe_load(
            (REPO_ROOT / "docs/rules/contracts" / name).read_text(encoding="utf-8")
        )
        contract_def = data["status_definitions"]["contract"]
        assert contract_def["values"] == [
            "board@5/protocol@2",
            "board@6/protocol@3",
            "board@7/protocol@4",
            "board@8/protocol@5",
        ], name
        note = contract_def["note"]
        assert "新身份模型项目默认 board@8/protocol@5" in note, name
        assert "新项目默认 board@6/protocol@3" not in note, name
        for section in ("contract_binding", "compatibility"):
            existing = data[section]["existing_projects"]
            for token in ("board@5/protocol@2", "board@6/protocol@3", "board@7/protocol@4"):
                assert token in existing, (name, section, token)
        assert data["contract_binding"]["default_new_projects"] == "board@8/protocol@5"
        assert data["compatibility"]["new_projects"] == "board@8/protocol@5"
        assert "board@8/protocol@5" in data["contract_binding"]["values"]
