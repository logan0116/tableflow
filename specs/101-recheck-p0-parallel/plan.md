# 实现计划：复评P0并行批（R04/R05/R07）

- **需求**：101-AR
- **规格**：`specs/101-recheck-p0-parallel/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.23）

## 实现项

### US1 预览等待确认（R04）

- 覆盖场景：101-US1-AS1、101-US1-AS2、101-US1-AS3
- 实现要点：`_register_new_requirements`等待确认设置`awaiting_confirmation`并结束；`main`检测等待/失败后直接返回，不进入`--to`内部编排；`_new_requirement_items`限定需求类型并拒绝bug输入；确认号/提交回读保持。
- 验证：T06（`--to 2`预览保持②todo/清单空/无internal_calls）；bug输入拒绝；确认后`--to 2`正常。

### US2 确认基线与同批追加（R05）

- 覆盖场景：101-US2-AS1、101-US2-AS2、101-US2-AS3
- 实现要点：`tf-register`新增行基线摘要辅助；in_place需求与追加bug的确认/计划写入baseline+precondition；`apply_plan`批写前refresh目标表核对；同一批重复更新同一目标预检拒绝并零写入。
- 验证：T07旧确认失败保留中间值；T08同批两条追加预检失败原证据不变；不同目标批量与确认重放正常。

### US3 混合版本逐项校验（R07）

- 覆盖场景：101-US3-AS1、101-US3-AS2、101-US3-AS3
- 实现要点：`tf-dev-plan`移除仅无规格/变更才查缺陷证据的分支，对所有有缺陷的版本逐条查证据；`tf-dev-implement`在写三类状态前统一预检缺陷（单测结果fail/空、na无依据、剩余事项未清等）与变更单（未passed/证据不足）并先收集全部缺项；保留有依据na；④旧约verifying例外限定旧契约。
- 验证：T09混合版失败不改任何状态；缺证据混合①拒绝；正常混合/纯修复/纯变更通过；旧约兼容测试通过。

## 验证

- 后端全量：`828 passed`（`tf-dev-implement`执行）。
- 规则/文档：更新P20/P32或新增P36；不改RULES_v2。
- 版本：`v1.20.23` / 101-AR 前四灯。
