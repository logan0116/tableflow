# 流程试点：迁移规则（RULES_v2 §2.7 / §2.7.1）

**状态**：试点完成 · 2026-12-20  
**设计来源**：`RULES_v2.md@2bb5a06` §2.7、§2.7.1（L804–825）。

| 设计原子 | 处理 | 目标规则 |
|---|---|---|
| 指定项目、预览/备份/事务、重复迁移幂等 | extend | R-MIG-001 |
| case 来源改名/新旧并存规则/补依赖与来源bug；用例清单回填；关闭记录字段 | extend | R-MIG-001 |
| 迁移 frozen 窗口、migration_frozen、成功改绑解冻、失败中止留账本、账本字段 | extend | R-MIG-002 |
| write_epoch 回退限制、停写对账、保留账本与备份 | covered | R-MIG-003 |
| 旧接口清退与旧项目迁移窗口（待生效） | pending | R-MIG-004/005 |
| 历史 bug 来源迁移映射 | covered | R-MIG-006 |
| 缺用例清单时 test-plan 停止、dev-check 跳过；有字段空清单仍校验 | new | R-MIG-007 |
| 表格示例与运维细节 | non_rule/实现引用 | 不入规则正文 |
