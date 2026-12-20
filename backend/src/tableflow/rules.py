"""旧规则目录的只读兼容接口。业务校验由各领域模块直接执行。"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    meaning: str
    expr: str
    impl: str
    counterexample: str
    enforced: str
    since: str


RULES: tuple[Rule, ...] = ()
BY_ID: dict[str, Rule] = {rule.id: rule for rule in RULES}


def get(rule_id: str) -> Rule | None:
    return BY_ID.get(rule_id)


def as_dicts(prefix: str | None = None) -> list[dict[str, object]]:
    """保留旧接口的前缀过滤和列表格式。"""
    items = RULES if not prefix else tuple(r for r in RULES if r.id.startswith(prefix))
    return [asdict(rule) for rule in items]
