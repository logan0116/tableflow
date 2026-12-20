# 流程试点：版本规则（RULES_v2 §2.3.1–2.3.3）

**状态**：试点完成 · 2026-12-20  
**设计来源**：`RULES_v2.md@2bb5a06` §2.3.1–2.3.3（L315–405）；历史讨论参考 `git show 2bb5a06:docs/sessions/2026-12-16-session-94fc1482.md`（原文件已备份归档）。

| 设计原子 | 处理 | 目标规则 |
|---|---|---|
| 追加窗口、责任人、全已挂接只重验①、不合规不变 | extend | R-PLAN-001 |
| 有新增才重置前四灯、同事务、保留清单/run/不改 bug、只在用例库建用例不退灯 | extend | R-PLAN-002 |
| 追加 bug 历史版本与 open/fixing、不改 bug | covered | R-PLAN-003 |
| 默认①停止、--to2/4 同开发主体、空版不能连跑、跳过已完成灯、dry-run/no-stage、传参、失败即停 | extend | R-PLAN-004 |
| 新需求预览等待确认即停、确认单行基线、同批同目标预检、混合版逐项证据 | covered | R-PLAN-005 |
| 版本范围由需求/变更/缺陷界定，run 不单独构成范围 | covered | R-PLAN-006 |
| 版本仅 tf-dev-plan 创建、版本号询问、空版本、新需求先登记、新 bug 先登记再挂版 | extend | R-PLAN-007 |
| 建版资格（已联测唯一入口开发 Agent）、建版字段、version_delegations、事务回滚 | new | R-PLAN-008 |
| 流程图示例、字段/表名实现细节 | non_rule/实现引用 | 不入规则正文 |

**发现**：RULES_v2 的建版表字段（project_inits/entries/version_delegations 等）与状态写入属于可验证契约，已概括进 R-PLAN-008；表字段级定义后续由契约/对象文件承载，不重复列入规则正文。
