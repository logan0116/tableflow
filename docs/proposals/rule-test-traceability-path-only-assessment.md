# 高风险规则测试追踪：R-BUG-011 核实与 59 条 path_only 治理评估

- **日期**：2026-12-22
- **范围**：`DEP-28-BR`（依赖 `108-AR`）；只读评估现行规则源、追踪映射、审计矩阵与测试断言。
- **基线**：`backend/scripts/rule_traceability.py --check` 原为高风险规则 71 条、covered 11 / path_only 59 / gaps 0，唯一缺失映射为 `R-BUG-011`。修复后为 **71 条，covered 12 / path_only 59 / gaps 0**。
- **边界**：本需求只补齐 `R-BUG-011` 的准确追踪关系并给出下方专项建议；**不逐一改写其余 59 条 path_only 映射**，不自动将测试路径升级为 covered，不改变规则高风险域/优先级/规则语义、契约或业务实现。

## 1. R-BUG-011 已有测试实际覆盖核实

核实对象为规则源 `docs/rules/current/objects/bug.yaml` 的 `R-BUG-011`（发现版本挂载新缺陷触发版本处置）的规则、check 与 counterexample。逐项阅读并核对以下真实测试函数/断言（不按文件名或路径存在推断）：

| R-BUG-011 语义/检查点 | 实际覆盖测试函数 | 实际断言依据 |
|---|---|---|
| 本版发现非空 → ⑥failed、发布状态 dropped、关闭理由/时间、发布条件 false、alive=false | `test_dep25_bug_found_disposes_found_version_and_is_idempotent`；`test_c03_valid_findings_disposal_atomic_and_idempotent`；`test_planned_green_last_light_turns_red_and_dropped` | 断言⑥=`failed`、发布状态=`dropped`、关闭理由/时间非空、alive=false、发布条件/其他灯/范围/清单/run/测试版本号保留 |
| 与登记前⑥ done/todo/doing/failed 无关 | `test_dep25_found_bug_blocks_or_disposes_before_last_done`（todo/doing/failed 参数化）；`test_dep25_register_effect_done_todo_doing_failed_and_replay`（done/todo/doing/failed）；`test_c04_c05_c07_findings_block_ordinary_close_and_release` | 每种⑥前置状态登记/处置后断言⑥failed+dropped，且通用写⑥done 被拒/零改写 |
| 已封版/已发布/已 dropped 同样处置并保留发布、交付、封存与历史证据 | `test_released_and_sealed_versions_also_turn_red_and_dropped`；`test_dep25_dropped_done_preserves_close_fields_and_missing_close_safe`；`test_dep25_register_effect_done_todo_doing_failed_and_replay` | released/sealed 版本断言⑥failed+dropped 且 delivery 记录仍在；已 dropped 仅补⑥failed 并保留首次关闭理由/时间；重放 changed=false 且关闭时间不变 |
| 重复/同批同版幂等；版本处置回执 | `test_dep25_bug_found_disposes_found_version_and_is_idempotent`；`test_dep25_register_multi_bug_same_version_single_disposition`；`test_dep25_tf_release_drop_close_and_release_gates`；`test_c03_valid_findings_disposal_atomic_and_idempotent` | 重复 POST 返回 changed=false，关闭理由/时间不变、业务变更数不增；同批多 bug 只一次 version_effect/关闭时间写入；drop-for-bug 重放 changed=false |
| 追加已有缺陷证据或关联不触发处置 | `test_dep25_register_old_contract_and_append_boundaries`；`test_c04_c05_c07_findings_block_ordinary_close_and_release` | 追加已有 bug 后断言 version_effect 为空/版本仍 planned；追加证据后再次处置 changed=false 且关闭字段不变 |
| ⑥置 done、发布预检/发布、普通关闭、批量关闭不得绕过 | `test_dep25_release_and_generic_gates_reject_bypass`；`test_dep25_tf_release_drop_close_and_release_gates`；`test_c04_c05_c07_findings_block_ordinary_close_and_release`；`test_c06_batch_close_prechecks_whole_batch_and_writes_nothing`；`test_dep25_tf_test_check_failed_registers_and_drops` | 断言通用写⑥done/清空发现/普通关闭/发布预检/正式发布均 400/409、版本字段 unchanged；批量关闭前整批校验全零写入；发现非空时 tf-test-check 拒绝⑥done |
| 新契约字段存在但空/无值/计数 0（空/0） → 无发现、不关版、可预检 | `test_c01_new_contract_empty_found_bug_found_no_close_and_preflight_ok` | 断言处置返回 changed=false、版本行逐字段不变、⑥仍 done、发布状态 planned、关闭理由/时间为空、预检通过 |
| 关系/计数不一致 → 数据异常拒绝，报告缺陷编号/计数，不清空 | `test_c08_relation_present_bad_count_rejected_by_all_entrypoints`；`test_c09_empty_relation_bad_count_rejected_by_all_entrypoints`；`test_c06_batch_close_prechecks_whole_batch_and_writes_nothing` | 构造计数 0/None/-1/abc/2/True 等，断言普通关闭/处置/发布预检/发布均 400/409 并含 `BUG-F`/`本版发现`/异常计数，版本行与计数保持原样 |
| 缺陷测试 passed/closed 后关系/计数保留，不可删除/清空/改挂已知bug 绕过 | `test_c10_bug_closed_keeps_found_relation_and_cannot_bypass` | 断言缺陷 passed 后关系/计数仍在；清空关系、挂关联已知bug、删除缺陷均被拒；普通关闭与发布仍拒绝 |
| 仅旧契约缺字段按旧兼容、不误关版 | `test_dep25_dropped_done_preserves_close_fields_and_missing_close_safe`（缺关闭字段）；`test_dep25_register_old_contract_and_append_boundaries`（缺本版发现字段）；`test_failed_last_light_no_effect`（旧契约无发现/⑥failed 不误处置） | 断言旧契约缺字段不崩溃、安全跳过缺失字段，⑥failed planned 不误触发；缺本版发现字段的旧契约保持既有兼容 |

**核实结论**：`R-BUG-011` 的每项关键语义均已有真实测试断言覆盖，不需要新增业务行为测试来凑覆盖；原先缺失的是测试函数中未显式引用规则编号/别名导致追踪工具只能看到 `path_only` 且规则缺少映射。本次只在上述真实覆盖的 19 个测试函数 docstring 中添加准确规则编号锚点，并将 `test_bug_found_effect_094.py` 加入规则源测试引用；未修改任何断言语义、夹具或业务实现，未给无关测试添加锚点。未发现需要新增或放宽 `R-BUG-011` 行为断言的关键缺口；后续新增语义须同步补充真实断言与追踪证据。

## 2. 其余 59 条 path_only 映射初筛评估

读取修复前映射中全部 59 条 `path_only` 高风险规则及其规则源/测试文件/测试函数，在不修改映射的前提下做只读初筛。分类采用“规则标题/条款语义与测试函数名称/断言文本相关性 + 测试是否存在实际断言 + 覆盖范围”的启发式分组，仅作为专项治理的初筛输入，**不等同于最终逐条结论**；所有条目仍保持原 `status=path_only`。

| 分类 | 数量 | 判断依据 | 代表样例（规则 → 测试文件/函数） |
|---|---|---|---|
| A. 大概率真实覆盖但未显式引用规则号/别名 | 8 | 测试文件含实际断言且测试函数名/内容与规则条款语义相关，仅测试函数文本缺少规则编号/别名锚点 | `R-REG-005` → `test_skill_tf_register_086.py::test_register_bug_internal_links_existing_case_and_hides_cases`；`R-STAGE-001` → `test_stage_evidence_038.py::test_done_without_evidence_is_rejected`；`R-BUG-002` → `test_bug_fields_057.py` / `test_skill_tf_register_086.py`；`R-STAGE-011` → `test_version_stage_025.py` |
| B. 部分覆盖或宽泛套件覆盖 | 22 | 测试文件存在且函数数与断言存在，但多条规则共用较大套件，函数/断言与规则条款仅部分对应或粒度过粗，需逐条核对实际断言并补最小断言 | `R-BUG-001` → `test_bug_case_link_052.py` / `test_skill_tf_register_086.py`；`R-REG-010` → `test_skill_tf_case_085.py`；`R-STAGE-008`/`R-STAGE-009` → `test_stage_evidence_038.py`；`R-PLAN-008` → `test_version_create_083.py` / `test_rules_v2_process_cases_106.py` |
| C. 关联弱/映射可能过期或需重新核实 | 29 | 测试路径虽有文件/函数，但规则语义与测试文本关联弱、仅指向宽泛套件或历史映射可能已过期，不能凭路径宣称为 covered | `R-REL-008` → `test_bug_found_effect_094.py` / `test_skill_register_bug_default_094.py`；`R-REG-006` → `test_skill_register_bug_default_094.py`；`R-PLAN-002` → `test_version_scope_append_084.py`；`R-REL-002` → `test_release_guard_115.py` / `test_audit_p0_097.py` |
| **合计** | **59** | 覆盖当前全部 path_only 条目；A/B/C 互斥分组 | 详见规则追踪映射与 `audit_rule_compliance.py` 输出 |

> 分类说明：A 类（8 条）优先做“核实真实断言 → 仅在真实覆盖函数补准确锚点”；B 类（22 条）需确认条款覆盖范围，补充最小针对性断言并只记录真实函数节点；C 类（29 条）需先复核测试是否仍对应当前规则语义，过期路径应如实修正/降级为 gap，不能用无关路径凑数。启发式评分不替代人工断言审计，禁止据此批量自动补锚点或批量升级 covered。

## 3. 是否另立规则覆盖质量提升专项：结论与建议

**结论：值得另立“规则覆盖质量提升专项”分类治理，但不得一刀切将 path_only 等同未覆盖或已覆盖。** 59 条占高风险规则大多数（59/71），且混合了“已有真实测试仅缺规则号锚点”“宽泛套件/部分条款覆盖”“映射过期/需重新核实”等不同原因；继续用单一 `--check` 通过/计数无法证明测试覆盖质量。本需求只修复 `R-BUG-011` 映射并保留 59 条原样，专项应独立立项、独立证据、独立验收。

### 3.1 范围

- 对象：其余 59 条既有 `path_only` 高风险规则（修复 `R-BUG-011` 后统计为 71 总/12 covered/59 path_only），覆盖 `R-BUG`、`R-REL`、`R-STAGE`、`R-REG`、`R-PLAN`、`R-INIT`、`R-TEST` 七个高风险域。
- 不在范围：本需求已修复的 `R-BUG-011`、既有 12 条 covered 规则（除非复核发现断言/映射不一致）、规则业务语义/高风险域/优先级定义、契约字段与旧契约兼容边界、测试用例冻结/第二灯流程。

### 3.2 优先级

1. **P0／先做 C 类（29 条，关联弱/可能过期）**：先核实测试路径与当前规则版本是否仍对应，避免保留虚假关联；对真正未覆盖条目如实保留 gap 并安排补测。
2. **P1／再做 B 类（22 条，部分/宽泛覆盖）**：逐条补齐缺失条款的最小真实断言，只用实际覆盖函数作为追踪节点，不扩展无关测试。
3. **P1／A 类（8 条，真实覆盖仅缺锚点）**：确认断言逐条对应规则条款后，仅在实际覆盖函数添加准确规则编号/别名锚点，更新审计矩阵/追踪映射；禁止批量文本替换或无断言路径补锚点。

### 3.3 分类处理策略

- **真实覆盖但缺锚点**：人工核对断言 → 在真实覆盖测试函数添加准确 `R-...` 锚点 → 重新生成/校验矩阵与映射 → 报告 diff 仅目标规则与元数据/统计。
- **部分/宽泛覆盖**：明确规则哪些条款有断言、哪些缺失；补充最小针对性回归断言（保留既有断言不删弱），映射只记录实际函数节点并写清覆盖范围。
- **映射过期/弱关联**：先核实测试文件与规则语义对应关系；过期/无关路径从映射更正或移除，不能为通过检查保留无关路径；确实缺测试则保持/标注 gap 并给出负责人和补测计划。
- **真实缺口**：如实记录 gap 与原因，不伪报 covered，不以路径存在或测试数量替代断言证据。

### 3.4 验收与复核口径

- 机器检查：`rule_traceability.py --check` 通过；`audit_rule_compliance.py` 审计矩阵与规则源/映射/测试函数一致；`check_rules.py`、契约/漂移/技能字段/规则文档检查通过；规则源/高风险域/优先级未被修改规避。
- 真实断言复核：每条 covered 记录到规则条款→测试文件/函数→实际断言清单，由非实现者/测试 Agent 独立抽检；映射 `matched_nodes` 只能包含真实覆盖函数，`evidence_level` 与实际一致，不虚增。
- 行为与回归：相关规则测试与后端全量测试通过；不改变缺陷处置/发布门禁/旧契约语义；每条规则单独提交可回滚证据（映射 diff、断言清单、测试日志），日志脱敏；开发自动化结果与测试 Agent 独立设计验收证据分别记录。
- 指标口径：同时报告完成条目数、遗留 gap 数、部分覆盖数、被移除的过期路径数和独立复核通过数；不以单一覆盖百分比作为质量门禁。

## 4. 本轮边界确认

- 本轮只补齐 `R-BUG-011` 映射与真实测试锚点，并记录本评估/建议；**其余 59 条 path_only 映射的状态、路径、test_nodes、matched_nodes、gap 保持原样**，未批量补锚点、未批量升级 covered。
- 未新增业务字段/表/契约，未修改业务实现、既有断言、规则语义、高风险域/优先级定义、108-AR 既有规格语义或旧契约兼容；未发布、未部署。
