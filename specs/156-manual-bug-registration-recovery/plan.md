# 实现计划：手工缺陷登记失败恢复完整性与职责分工

- **需求**：156-AR
- **规格**：`specs/156-manual-bug-registration-recovery/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 预览明确手工登记与测试用例创建职责及后续步骤条件（P0）

- 覆盖场景：156-US1-AS1、156-US1-AS2、156-US1-AS3
- 实现要点：`tf-register` 预览/确认单新增 `next_steps`（按来源/影响裁剪的登记→版本处置→创建/复用→关联步骤顺序与条件）、每步 `required_roles`/`required_role`/`required_credential`/`condition`/`recovery`/`status` 与顶层 `next_steps`；通过只读 capabilities 判断当前主体角色（身份模型项目 dev/test，旧契约标注未核实），输出 `caller.can_complete_all_required_steps`、缺失角色要求；手工来源验证用例创建/关联明确需测试主体角色与自身项目 API Key（测试凭据），开发主体不能替代；确认单仍不展示用例、不新增 `new_cases`，确认号绑定步骤条件与调用主体，内容/目标/发现版本/version_effect/步骤条件变化后旧确认失效；不新增业务表/字段/契约，旧契约保持兼容。
- 影响面：`skills/tf-register/scripts/tf_register.py`、`skills/tf-register/SKILL.md`、`backend/src/tableflow/identity.py`（身份项目缺陷关联用例测试主体维护）。
- 验证方式：`backend/tests/test_registration_recovery_156.py::test_156_preview_steps_roles_and_no_new_cases`；既有 `test_skill_tf_register_082.py`（确认号/编辑失效）与 `test_skill_tf_register_086.py`（确认单不展示用例）。

### US2 分步中断后按实际回读只补未完成步骤，不重复登记且不遗漏验证用例（P0）

- 覆盖场景：156-US2-AS1、156-US2-AS2、156-US2-AS3、156-US2-AS4
- 实现要点：`apply_plan` 拆分缺陷批写、版本处置对账/补齐、验证用例创建与 `tf-bug-link-case` 关联；任一必需步骤失败/角色不足/冲突时保留已成功缺陷/版本处置/用例/关联事实，不撤销、不重复登记缺陷、不重复建第二条用例/不重复关联、不覆盖首次关闭理由/时间；回执区分 `steps`/`completed_steps`/`pending_steps`/`recovery` 并明确所需角色/凭据/恢复入口，整体不返回 `success`；`reconcile` 不再跳过 manual 建例/关联，先回读实际状态只补缺项；缺陷不存在的中断按正常新登记补齐全部步骤。
- 影响面：`skills/tf-register/scripts/tf_register.py`、`skills/tf-register/SKILL.md`；`backend/src/tableflow/identity.py`（用例表/缺陷关联用例角色隔离）、既有 `tf-bug-link-case`/`tf-create-case` 能力复用。
- 验证方式：`test_registration_recovery_156.py::test_156_dev_apply_partial_then_dev_retry_then_test_recovery_and_idempotent`、`test_156_new_bug_before_write_retry_and_version_reconcile`；既有 `test_skill_tf_register_086.py`、`test_bugfix_1213.py`、`test_found_bug_version_disposal_dep25.py`。

### US3 幂等、换主体与版本处置回执对账且旧契约兼容（P1）

- 覆盖场景：156-US3-AS1、156-US3-AS2、156-US3-AS3、156-US3-AS4、156-US3-AS5
- 实现要点：全部必需步骤完成后同主体/测试主体重复恢复幂等，不重复缺陷/用例/关联/版本处置，关闭字段与历史不变；版本处置先核对 version_effects 语义与版本实际字段（本版发现关系/计数、⑥failed、发布状态 dropped、关闭理由/时间、alive=false、发布条件 false）；只补安全缺失关闭字段并保留首次关闭理由/时间，对账关系/计数/处理冲突时停止该缺陷后续建例/关联并报告具体差异、不重写历史/不假成功；回读发现已有来源 bug 用例时复用不新建，已有缺陷不重插、已有验证用例不新建第二条、并发/未知先回读；混合批次/追加已有缺陷/test 来源按既有规则只补各自缺项，其他项失败不撤销成功项；旧契约缺字段按可判定事实对账并标注未核实，不新增业务表/必填字段/契约/new_cases/不静默迁移。
- 影响面：`skills/tf-register/scripts/tf_register.py`、`skills/tf-register/SKILL.md`、`backend/src/tableflow/identity.py`、`backend/tests/test_registration_recovery_156.py`。
- 验证方式：`test_registration_recovery_156.py` 全部用例及 `test_skill_tf_register_082.py`、`test_skill_tf_register_086.py`、`test_skill_register_bug_default_094.py`、`test_bugfix_1213.py`、`test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、旧契约/双状态相关回归。

## 验证

- 单测范围：`backend/tests/test_registration_recovery_156.py`、`test_confirmation_baseline_157.py`、既有登记/版本处置/缺陷处置/双状态/旧契约回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；契约/漂移/技能字段/规则/规则文档检查。
- 结论：结果与证据记录于 `release/_ops-8090-tableflow2-v12328/verify-summary.md`；未修改 v1.23.28 用例/第二灯清单，未改 v1.23.29 spec/用例/灯位，未发布部署。

## v1.23.31 修复补充（BUG-v1.23.28-01 / BUG-v1.23.28-02）

- **FIX-156-001（BUG-v1.23.28-01 / 156-AR-C11）**：`identity.validate_row_write` 将缺陷「关联用例」角色校验前移到双状态对象表早退与旧契约兼容早退之前；身份模型项目及旧契约/未迁移项目拨发/解析调用者角色（project_agents、project_inits 名册/入口凭据、凭据标签保守识别，未配置角色历史兼容键保持兼容），非测试主体 PATCH/批量写关联用例一律 403 零写入零写代次并留脱敏失败审计（含角色/对象/动作/拒绝原因，无凭据）；测试主体自身凭据可维护。
- **FIX-156-002 / FIX-156-003（BUG-v1.23.28-02 / 156-AR-C12）**：新增只读确认单状态查询（既有写审计，不新增表/字段/契约）与客户端同主体/同请求摘要幂等重放：并行两个相同确认号 `--apply` 串行收敛为单次真实写入；后续回执按实际回读等待并输出一致成功成功步骤/写入目标摘要（相同 action/result），不出现确认单过期/基线变化/已存在等误失败；缺陷/验证用例/关联各 1 条，版本处置关闭时间/历史/写代次/成功批写审计只记录真实一次、无多余失败审计；其他主体/外部基线变化仍明确拒绝零写入并永久失效旧确认；旧契约保持既有确认单失效兼容语义。
- **验证**：新增 `backend/tests/test_bugfix_v12331_156_157.py` 覆盖 BUG-v1.23.28-01/02/03 及并发多轮；既有 156/157 回归与全量后端/前端/静态检查通过；证据见 `release/_ops-8090-tableflow2-v12331/verify-summary.md`。

