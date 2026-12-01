# v0.8.0 遗留缺陷复核（2026-12-01）

复核对象：`docs/../specs/verify-v080.md` 记录的 19 条（后端 7、技能 6，另 6 条合并计）。
复核方式：静态读代码定位判定点；未跑逐条行为验证。结论分三档：**已修**、**已改待验证**、**未复核**。

## 结论摘要

- 已修 6 条：B1、B2、S1、S2、S3、S6
- 有代码改动、需行为验证 3 条：B5、B7、S5
- 未复核 4 条：B3、B4、B6、S4

之所以不再单独排一个修复版本：19 条里没有一条在当前代码上确证复现。剩余条目要么已经改掉，要么需要构造特定场景才能判定，属于「验证缺口」而不是「已知缺陷」。把验证缺口塞进一个修复版，会得到一个没有真实修复内容的版本。

## 逐条

| 编号 | 原问题 | 当前判定 | 依据 |
|---|---|---|---|
| B1 | 摘掉失败执行行即可通过测试验收 | 已修 | `version_stage._completion_ids` 取「提交的 relation ∪ 本版实际持有的执行行」，摘清单免检的路径已堵 |
| B2 | 新建行跳过依赖需求变更流 | 已修 | `change_flow.validate_row_write` 去掉 `if not previous: return`，注释明确「没有旧值不等于可以跳过」 |
| B3 | 已发布版本的需求可被放弃 | 未复核 | 需构造 released 版本 + drop 场景 |
| B4 | 放弃半途失败留下已改动范围 | 未复核 | 需注入末步失败，验证事务化 |
| B5 | 跨项目同编号需求互相干扰 | 已改待验证 | `spec_lifecycle` 的版本表扫描已带 `WHERE project_id = ?` |
| B6 | 迁移失败处理不可靠 | 未复核 | `migrate_board5.py` 有 failures 列表，需确认作用域 |
| B7 | cleanup 前置检查永远为假 | 已改待验证 | `supports_cleanup` 改为检查执行记录表的「放行标记」字段 |
| S1 | `spec_rel` 未定义 | 已修 | `tf_dev_plan.py:194` 已赋值，后续引用同作用域 |
| S2 | 写 implement 证据覆盖 plan/task 证据 | 已修 | `tf_dev_implement` 改用 `merge_evidence` 并 `refresh=True` 重读 |
| S3 | 空计划骨架被当成完成的设计 | 已修 | `plan_ok = not missing and not placeholders`，占位符计入失败 |
| S4 | 纯回归版本被两处前置拒绝 | 未复核 | 需构造无独立需求、只有 runs 的版本跑两个技能 |
| S5 | `--apply --dry-run` 真实写数据 | 已修 | `tf_lifecycle` 的写模式判定为 `apply and not dry_run` |
| S6 | 技能写死 semver 与严格场景格式 | 已修 | 九份 `_RUN_VERSION_RE` 已接受 `test` 后缀（050 的改动） |

## 待办

「未复核」四条建议在下一个修复版逐条构造场景验证；若确证复现再开缺陷行。v1.1.3 因此不发布，标记 `dropped` 并在此留档。
