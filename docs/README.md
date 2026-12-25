# TableFlow 文档

当前处于规则迁移前的清理状态，`docs/` 只保留迁移必需文件；其余历史文档已完整备份，不在仓库内保留。

## 保留文件

| 用途 | 文件 |
|---|---|
| 现行规则 | [RULES.md](RULES.md) |
| 规则目录（迁移目标） | [rules/README.md](rules/README.md) |
| 规则迁移计划 | [proposals/rules-migration-plan.md](proposals/rules-migration-plan.md) |
| 规则新旧编号与迁移映射 | [proposals/rules-id-map.yaml](proposals/rules-id-map.yaml) |
| 版本划分 | [version-policy.md](version-policy.md) |
| 发布规程 | [release-process.md](release-process.md) |
| 本轮改造需求清单 | [2026-12-20-redesign-requirements.md](product/next/2026-12-20-redesign-requirements.md) |
| 三个Agent协作手册 | [three-agent-playbook.md](three-agent-playbook.md) |
| 测试用例设计方法规范（169-AR） | [test-case-design-method.md](product/test-case-design-method.md) |
| 测试 Agent 用例设计提示词（169-AR） | [test-agent-design-prompt.md](product/test-agent-design-prompt.md) |
| 测试设计风险驱动覆盖规范（170-AR） | [test-case-design-phase2-method.md](product/test-case-design-phase2-method.md) |
| 测试 Agent 第二灯设计提示词（170-AR） | [test-agent-test-plan-prompt.md](product/test-agent-test-plan-prompt.md) |
| 最高约束（宪法） | [.specify/memory/constitution.md](../.specify/memory/constitution.md) |
| Agent 工作约定 | [AGENTS.md](../AGENTS.md) |

## 备份

清理前的整个 `docs/`（含当前未提交改动）已完整备份为：

`release/_backups/docs-20261220-161913.tar.gz`

该备份位于 `.gitignore` 忽略的 `release/` 目录，不入库。规则迁移按 [迁移计划](proposals/rules-migration-plan.md) 逐步进行。
