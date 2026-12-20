# 流程试点：登记规则（RULES_v2 §2.2）

**状态**：试点完成 · 2026-12-20  
**设计来源**：`RULES_v2.md@2bb5a06` §2.2（L144–313）；争议与历史讨论参考 `git show 2bb5a06:docs/sessions/2026-12-16-session-94fc1482.md`（原文件已备份归档）。

| 设计原子 | 处理 | 目标规则 |
|---|---|---|
| 混合批只出一张确认单、用例不另行确认、错项整批不写、提交前核对确认号、登记后分别执行关联/版本处置 | extend | R-REG-002 |
| 新 bug 必填与编号生成、不填解决版本、重算本版发现与发布条件 | extend | R-REG-003 |
| 追加已有 bug 保留字段、编号不存在拒绝、不触发转红 | extend | R-REG-004 |
| 显式/默认发现版本、来源标签、version_effect、测试验收显式传入 | extend | R-REG-006 |
| 需求分类、新需求字段与初始状态、原地修订边界 | new | R-REG-008 |
| 依赖需求目标全 accepted、写入字段、保留原独立需求结论 | new | R-REG-009 |
| create-case 字段默认值、编号生成、预检失败整批不写、不写版本/清单/六灯 | new | R-REG-010 |
| bug 登记后关联用例路径、确认单不展示用例 | covered | R-REG-005 |
| 登记唯一入口、分类与 cross-skill 调用 | covered | R-REG-007 |
| 图表中的示例与界面文案 | non_rule | 不入规则 |

**边界**：`tf-create-case`/`tf-bug-link-case` 的已有对象规则已在 objects/case、objects/bug 迁移；本试点把 §2.2.5 的写入操作边界落入 R-REG-010。RULES_v2 §2.2.6 的“缺陷或用例编号不存在不写入、保留 case 原文与 bug 状态”与既有 R-BUG-001 一致，后续对象复核时补充 design_refs。
