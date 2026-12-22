# 实现计划：tf 技能与现行规则一致性修复

- **需求**：171-AR
- **规格**：`specs/171-tf-skill-rule-consistency/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 规则源准确区分身份模型与旧契约建版/选版口径（P0）

- 覆盖场景：171-US1-AS1、171-US1-AS2、171-US1-AS3、171-US1-AS4
- 实现要点：按 127/128 已落地并经回归验证的行为更新 `docs/rules/current/process/plan.yaml`（R-PLAN-008）、`init.yaml`（R-INIT-001/004/005/006/008）、`test.yaml`（R-TEST-001），明确 `board@8/protocol@5` 身份项目仅按有效 Key+项目+active 角色+版本窗口+范围规则/身份委派判定，不要求旧 `project_inits`/`managed_pilot`/设备/入口/联测；显式迁移身份项目保留旧拓扑/旧委派只读历史且不阻断新契约动作；唯一 active 测试 Agent 建版默认绑定 `test_agent`、`test_entry=None`、`status=effective`，多测试 Agent 待显式选版；旧契约 `board@5/6/7` 受管试点、唯一入口、当前有效联测/P5 校验与错误语义原样保留，不放宽、不回退无 Key/旧 `X-Agent-Id` 放行。新增 `docs/rules/current/platform/scope.yaml` 的 `R-SCOPE-128-001~008` 覆盖全新/迁移身份、测试域、旧契约隔离、鉴权 fail-closed、capabilities/契约绑定、默认/显式测试责任、contract_mismatch 拒绝；同步 `docs/proposals/rules-id-map.yaml`（含 `platform/scope.yaml: SCOPE` 与 `design_refs`）并运行 `build_rules_doc.py` 生成 `docs/RULES.md`。
- 影响面：`docs/rules/current/process/{plan,init,test}.yaml`、`docs/rules/current/platform/scope.yaml`、`docs/proposals/rules-id-map.yaml`、`docs/RULES.md`、`backend/tests/test_tf_skill_rule_consistency_171.py`。
- 验证方式：`backend/scripts/check_rules.py`、`build_rules_doc.py --check`、`rule_traceability.py --check`、`tests/test_identity_scope_128.py`、`tests/test_identity_111_113.py`、`tests/test_tf_skill_rule_consistency_171.py::test_171_rules_mapping_and_skill_docs_consistent`。

### US2 技能文档与脚本口径同现行规则一致且无自相矛盾（P0）

- 覆盖场景：171-US2-AS1、171-US2-AS2、171-US2-AS3、171-US2-AS4
- 实现要点：`tf-dev-plan` 统一 R-PLAN-006 口径：范围只由独立需求/依赖需求/关联已知缺陷界定，`测试用例/runs` 不构成范围，纯回归版须先建测试专用需求；删除脚本旧注释“缺陷或已收录用例界定”，同步表作用域含 `bug` 只读与身份委派默认绑定说明。`tf-dev-implement` 统一读/写 `ver/indep/dep/bug`（只写开发侧状态）、不碰 `case/run`/测试状态；删除“不碰 dep/bug”“不处理依赖需求（037 另行承担）”矛盾表述，保留全量收口写三类对象开发侧状态、解决版本号、剩余事项/单测结果与 `--spec` 子集边界。`tf-work` 移除 `tf-init version`，指向 `tf-dev-plan`/有效委派；后端 `version_create.py` 在同一建版事务内调用 `work_flow.ensure_initial_work` 生成 `W-first-<project>-<version>`（身份/旧契约均兼容、重复幂等、失败整体回滚无孤儿）；`work_flow.py` 增加身份模型项目委派解析（按 `project_agents`+`version_delegations`，不读旧 `project_inits` 阻断）并允许 `dev_ready` 的开发初始工作可读/领取，保持旧契约/071 行为。`tf-test-check` 按 R-ACCEPT-007 以只读版本进度视图检查 board@8 有效范围内对象测试状态全部 `passed` 或有效 `na`（有效 na 三字段齐备且本轮有效，范围外/有效顺延豁免不误报），dry-run/apply 同判据，未闭环/非法 na 列出对象、不返回成功、不写测试验收 done；不把对象状态作为 run 通过/放行/必测旅程替代旁证，同步改 R-TEST-003 与 R-ACCEPT-007 职责表述。
- 影响面：`skills/tf-dev-plan/{SKILL.md,scripts/tf_dev_plan.py}`、`skills/tf-dev-implement/{SKILL.md,scripts/tf_dev_implement.py}`、`skills/tf-work/{SKILL.md,scripts/tf_work.py}`、`skills/tf-test-check/{SKILL.md,scripts/tf_test_check.py}`、`skills/tf-test-plan/SKILL.md`、`backend/src/tableflow/{version_create,work_flow,init_flow}.py`、`docs/rules/current/{process/test,platform/dual-state}.yaml`。
- 验证方式：`tests/test_tf_skill_rule_consistency_171.py` 的规则/文档静态检查、身份建版初始工作 next/claim/幂等/失败回滚、多测试 Agent 待选与显式选版、旧契约建版初始工作与受管拒绝、`_object_closure_check` 合法/非法/旧契约/范围外豁免测试；`release/_ops-8090-tableflow2-v12338/evidence/cli-e2e-evidence.json`（真实 uvicorn + 技能子进程 dry-run/apply 与 tf-work next）；既有 `test_work_071.py`、`test_identity_scope_128.py`、`test_identity_111_113.py`、`test_skill_dual_state_121.py`、`test_skill_e2e_083.py`、`test_found_bug_version_disposal_dep25.py`。

### US3 残留口径清理、兼容与可复验交付（P1）

- 覆盖场景：171-US3-AS1、171-US3-AS2、171-US3-AS3、171-US3-AS4
- 实现要点：`tf-dev-check` SKILL/frontmatter/脚本帮助与 docstring 明确身份模型及显式迁移 board@8 项目即使遗留 `project_inits.managed_pilot=true` 也不自动封版，需显式 `--seal`；旧契约受管试点自动封版规则不变；表作用域统一为读 `ver/indep/dep/bug/case`、写 `ver` 节点及受管 `deliveries`/待办动作边界，不写三类对象状态/测试验收；脚本 `_seal_required` 保留既有 identity 判定。清理残留：`tf-register` 删除 `tf-update`；`tf-init` 将未联测限制限定旧契约受管项目并说明身份 `init` 行为，脚本提示词限定；`docs/rules/README.md` 修正新项目契约指向 `protocol@5.md`、`protocol@4.md` 标注旧契约兼容；`tf-test-plan` 明确身份/旧契约选版校验与旧拓扑不阻断、补充 `--reuse-from` 源版空清单回退旧 `测试用例` 执行编号说明；`tf-dev-plan` 脚本表作用域同步。同步仓库 `skills/` 到 `.dsh/skills` 与 `~/.dsh/skills` 并校验 `MANIFEST.sha256`；运行静态检查、后端全量/定向、前端 tsc/test/build、对比度与真实 Chrome 看板证据；所有证据脱敏保存 `release/_ops-8090-tableflow2-v12338/`，不发布部署、不改历史/其他版本/业务数据。
- 影响面：`skills/tf-dev-check/{SKILL.md,scripts/tf_dev_check.py}`、`skills/tf-register/SKILL.md`、`skills/tf-init/{SKILL.md,scripts/tf_init.py}`、`skills/tf-test-plan/SKILL.md`、`docs/rules/README.md`、`backend/tests/test_tf_skill_rule_consistency_171.py`、安装目录与 MANIFEST、`release/_ops-8090-tableflow2-v12338/` 证据。
- 验证方式：静态扫描断言（`tf-update`/`tf-init version`/旧 `protocol@4` 新项目口径清零）、`test_bugfix_1228.py::test_bug_1226_02_cli_help_syncs_roles_and_stop_points`、`test_skill_tf_dev_check_083.py`、`test_skill_dev_check_seal_073.py`、`scripts/install-skills.sh .dsh/skills` 与 `~/.dsh/skills` + `sha256sum -c MANIFEST.sha256`、`release/_ops-8090-tableflow2-v12338/evidence/browser-v12338-board.{png,json}`、`pytest-full.log`、静态/前端日志与 `verify-summary.md`。

## 验证

- 单测范围：`backend/tests/test_tf_skill_rule_consistency_171.py`、`test_identity_scope_128.py`、`test_identity_111_113.py`、`test_skill_dual_state_121.py`、`test_skill_e2e_083.py`、`test_found_bug_version_disposal_dep25.py`、`test_acceptance_gates_dep27.py`、`test_skill_test_plan_087.py`、`test_skill_tf_dev_plan_083.py`、`test_skill_tf_dev_check_083.py`、`test_skill_tf_work_071.py`、`test_bugfix_1228.py` 及后端全量。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`、`check_rules.py`、`build_rules_doc.py --check`、`rule_traceability.py --check`；前端 `npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`。
- 结论：自动化证据、CLI/真实浏览器证据与看板回读见 `release/_ops-8090-tableflow2-v12338/verify-summary.md`（含 `evidence/` 与 `final-readback.json`）。
