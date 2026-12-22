# Implementation Plan: 版本清单修订生命周期、测试验收结论与发布判定一致性

- **规格**：`specs/152-version-manifest-lifecycle-gates/spec.md`
- **版本**：`v1.23.23`（范围 `152-AR` + 依赖需求 `DEP-27-BR`）
- **状态**：实现与任务已完成，待开发验收

## 设计要点

1. 清单冻结：`write_service` 以 `_manifest_closed_historically` 统一判定④曾闭合/已封版/已发布版本；依据当前④=done、历史 `business_changes` 中④新旧值曾为 done、测试版本号非空、交付记录存在。普通单行 PATCH、批量写、技能普通追加均进入同一校验；普通退回④不解除历史冻结。普通提交对 null/标量/对象/空成员/非法成员拒绝，不出现清空既有清单的路径；旧快照安全合并与真实新增退③④一次保持不变。
2. 受管调整：`lifecycle_flow.adjust_case_manifest` 在 planned 且无交付记录时允许；先校验发布状态与交付记录，再校验角色/原因/预期修订；`_manifest_rollback_plan` 在授权替换时同时把开发、开发验收、测试、测试验收退回 todo，使现有⑤⑥及原⑥验收结论失效，历史 run/证据/业务变更保留，审计记录调整原因。
3. 发布覆盖：`version_stage` 提供当前清单逐成员 run 映射与发布覆盖校验；`manifest_release_coverage_problems` 要求当前清单每条用例有执行记录且用例号/用例关联/编号一致、执行状态 done、结果 pass 或有效放行；历史多余 run 保留但不补缺、不参与当前成员判定。`version_release._check_common` 在预检与正式发布共用该校验，并由 `version_stage` 的⑤⑥门禁按当前清单范围判执行状态与结果。
4. 回归与兼容：旧契约无清单/字段时保持原有读取与拒绝语义；不删除/覆盖历史 run、证据与审计；既有 139/145/146/130-134/144/147 回归保持。

## 实现项

### US1 清单冻结保护与受管授权调整生命周期（P0）

- **覆盖场景**：152-US1-AS1、152-US1-AS2、152-US1-AS3、152-US1-AS4（对应 `R-MANIFEST-152-001`~`004`）
- **实现要点**：`backend/src/tableflow/write_service.py` 历史冻结判定与普通追加字段校验；`backend/src/tableflow/lifecycle_flow.py` 调整窗口/封版/发布拒绝与⑤⑥失效；`backend/src/tableflow/version_stage.py` 清单范围执行覆盖与状态/结果判定；保留历史 run/证据/验收事实。
- **影响面**：版本行普通 PATCH/批写、`manifest/adjust`、⑤/⑥节点门禁、发布预检/正式发布；老契约项目保持原兼容路径。
- **验证方式**：`backend/tests/test_manifest_lifecycle_152.py` 的 C01/C02/C03/C04/C11 场景；`test_case_manifest_append_146.py`、`test_case_append_rollback_130.py` 回归。

### US2 普通追加入口的字段语义统一与历史保留（P0）

- **覆盖场景**：152-US2-AS1、152-US2-AS2、152-US2-AS3（对应 `R-MANIFEST-152-005`~`007`）
- **实现要点**：普通单写与 `apply_row_batch` 共用 `update_row` 校验；缺失字段/null/非数组/非法成员/空数组成员拒绝，重复/无新增幂等且无审计噪声；混合非法整批回滚零写入；旧快照安全合并保留原顺序，仅实际新增触发③④退 todo 一次且②保持 done。
- **影响面**：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/app.py` 批写无变化短路；`skills/tf-test-plan` 普通追加入口经后端同一冻结判定。
- **验证方式**：`backend/tests/test_manifest_lifecycle_152.py` 的 C05/C06/C07；既有 146/130 回归。

### US3 发布预检与正式发布按当前清单逐成员重核执行覆盖（P0）

- **覆盖场景**：152-US3-AS1、152-US3-AS2、152-US3-AS3、152-US3-AS4（对应 `R-MANIFEST-152-008`~`011`）
- **实现要点**：当前清单成员逐项对应用例号/关联/编号，缺记录/成员不一致/未执行/未通过且无有效放行均拒绝并指出成员；历史多余 run 保留只读不补缺；授权调整后重新执行/重新完成⑥才可按其他门禁通过；`version_release.preflight_version_release` 与 `release_version` 复用同一校验。
- **影响面**：发布预检、正式发布、版本 stage ⑤/⑥门禁、清单调整后的重测重验链路。
- **验证方式**：`backend/tests/test_manifest_lifecycle_152.py` 的 C08/C09/C10/C11；`test_effective_scope_stage_gates_145.py`、`test_dual_state_117_118.py` 与全量回归。

## 验证

- 单测范围：`backend/tests/test_manifest_lifecycle_152.py`、`backend/tests/test_acceptance_gates_dep27.py` 及既有清单/范围/双状态/发布/旧契约回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；契约/漂移/规则/技能字段检查；前端 `npx tsc --noEmit && npm test && npm run build`。
- 结论：待全量验证记录写入 `release/_ops-8090-tableflow2-v12323/` 证据摘要。
