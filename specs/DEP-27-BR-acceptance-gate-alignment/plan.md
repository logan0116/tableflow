# Implementation Plan: ⑤/⑥测试门禁口径统一与 R-ACCEPT-007 对齐 145-AR

- **规格**：`specs/DEP-27-BR-acceptance-gate-alignment/spec.md`
- **关联规格**：`145-AR` / `specs/145-effective-scope-stage-gates/spec.md`（DEP-27-BR 增补）
- **版本**：`v1.23.23`（依赖需求 `DEP-27-BR`）

## 设计要点

1. 规则口径：修订 `docs/rules/current/platform/dual-state.yaml` `R-ACCEPT-007`，明确⑤开始不要求对象测试状态全部 passed/⑥done，⑤完成只要求闭合清单每条 run 执行状态 done（pass/fail/blocked/skip 均算已执行），⑥/发布才要求全部 pass 或有效放行、必测旅程独立通过、本版发现为空；同步生成 `docs/RULES.md` 与 145-AR 增补说明。
2. 实现门禁：`version_stage` 的⑤门禁只按清单覆盖与 run 执行状态判定；⑥门禁校验 pass/有效放行（三字段齐备、结果变化自动失效重核）、本版发现/交付旅程既有门禁；`dual_state` 保持对象测试状态与 run 结果分离、有效 na 三字段/轮次规则；`identity`/版本阶段校验保持测试责任与前置灯位/有效范围一致性。
3. 技能与帮助：`skills/tf-test-implement` 与 `skills/tf-test-check` 的 SKILL.md、脚本 docstring/帮助同步⑤/⑥口径，并按当前清单范围核对 run（历史多余记录保留不阻断）；不改变旧契约兼容路径。
4. 回归与证据：新增 `backend/tests/test_acceptance_gates_dep27.py` 覆盖⑤开始/完成/缺项、⑥通过/放行/无效放行/结果变化重核/na/本版发现/失败 run 联动、对象测试状态权限、规则文档与技能同步；保持 118/142/145/DEP-25-BR/旧契约回归通过。

## 实现项

### US1 ⑤测试阶段按测试执行事实推进，不提前要求测试验收通过（P0）

- **覆盖场景**：DEP-27-BR-US1-AS1、DEP-27-BR-US1-AS2、DEP-27-BR-US1-AS3（对应 `R-GATE-27-001`~`003`）
- **实现要点**：`version_stage._check_serial`/`_check_gate` 让⑤开始只按测试责任、①至④就绪与有效范围/顺延校验；⑤完成按当前闭合清单每条 run 存在且执行状态 done 判定，失败/阻塞/跳过也算已执行；缺 run/未执行/缺关联记录列出缺项拒绝。
- **影响面**：版本节点写侧门禁、清单覆盖映射、`tf-test-implement` 技能；旧契约无清单项目保持原行为。
- **验证方式**：`backend/tests/test_acceptance_gates_dep27.py` 的⑤开始/完成/缺项测试；既有 145/118/090 回归。

### US2 ⑥测试验收与发布按通过结果、有效放行、必测旅程和本版发现判定（P0）

- **覆盖场景**：DEP-27-BR-US2-AS1、DEP-27-BR-US2-AS2、DEP-27-BR-US2-AS3、DEP-27-BR-US2-AS4（对应 `R-GATE-27-004`~`007`）
- **实现要点**：⑥门禁仅在当前清单 run 全部 done 且每条 pass 或有效放行、必测旅程/本版发现等既有门禁满足时 done；失败 run 可完成⑤但阻断⑥；不自动改写 run 结果或对象测试状态；放行结果变化后自动失效；本版发现非空按 DEP-25-BR 统一拒绝并处置。
- **影响面**：`version_stage`、`version_release`、`dual_state`、`tf-test-check` 技能确认单与失败候选流程。
- **验证方式**：`backend/tests/test_acceptance_gates_dep27.py` 的⑥与失败联动/本版发现测试；`test_found_bug_version_disposal_dep25.py`、`test_journey_075.py` 回归。

### US3 对象测试状态、run 结果、有效放行/有效 na 边界与规则同步（P1）

- **覆盖场景**：DEP-27-BR-US3-AS1、DEP-27-BR-US3-AS2、DEP-27-BR-US3-AS3（对应 `R-GATE-27-008`~`010`）
- **实现要点**：对象测试状态由当前测试责任 Agent 按证据写入，开发 done 不等于测试 passed；na 三字段（测试不适用理由/测试裁决人/测试证据）当轮齐备且离开后需新裁决，有效 na 不冒充 passed/不替代旅程或 run 通过；旧契约继续使用旧验收/回归字段兼容。
- **影响面**：`dual_state`（既有 142 轮次逻辑）、技能说明/帮助、规则源与生成文档、145-AR 规格增补。
- **验证方式**：`backend/tests/test_acceptance_gates_dep27.py` 的对象权限/na/规则对齐测试；`test_na_adjudication_124.py`、`test_na_adjudication_round_role_142.py`、`test_dual_state_117_118.py` 与旧契约回归。

## 验证

- 单测范围：`backend/tests/test_acceptance_gates_dep27.py`、`backend/tests/test_manifest_lifecycle_152.py` 及 118/142/145/DEP-25-BR/旧契约回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；契约/漂移/规则/技能字段检查；前端 `npx tsc --noEmit && npm test && npm run build`。
- 结论：待全量验证记录写入 `release/_ops-8090-tableflow2-v12323/` 证据摘要。
