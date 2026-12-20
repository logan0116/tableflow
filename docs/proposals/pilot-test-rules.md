# 流程试点：测试规则（RULES_v2 §2.4.5–2.4.6）

**状态**：试点完成 · 2026-12-20  
**设计来源**：`RULES_v2.md@2bb5a06` §2.4.5–2.4.6（L568–662）；历史讨论参考 `git show 2bb5a06:docs/sessions/2026-12-16-session-94fc1482.md`（原文件已备份归档）。

| 设计原子 | 处理 | 目标规则 |
|---|---|---|
| 选版窗口与资格、version_delegations 字段、同 Agent/入口幂等、换人拒绝、选版不建 run/不改灯 | extend | R-TEST-001 |
| run 编号/字段/复用/清单外保留、执行写入与 pass 证据、ver.测试 done、旧项目兼容 | extend | R-TEST-002 |
| 验收通过/失败判定、有效放行、必测旅程、failed 先写、dry-run/no-stage | extend | R-TEST-003 |
| --to 2 两灯编排、同测试身份、失败返回确认信息、--select 互斥 | extend | R-TEST-004 |
| 放行/结果判据 | covered | R-TEST-005 |
| 失败用例确认单字段/确认号复核、test 来源登记、version_effect=null、bugs_registered 回读 | new | R-TEST-006 |
| 流程图示例与界面文案 | non_rule | 不入规则正文 |
