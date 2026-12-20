# 身份与双状态改造收口说明（120-AR）

**状态**：已定稿（2026-12-20）  
**范围**：111-AR 至 119-AR 全链路技能、规则、契约、协议、前端、测试与追溯映射收口；保留旧契约只读与显式迁移兼容。

## 1. 收口结论

- 新身份模型项目默认契约 `board@8/protocol@5`：项目双 Agent（开发/测试）独立 API Key，六灯按开发/测试分段执行，②由测试 Agent 独立完成，用例库与版本用例清单为设计真源。
- 三表（独立需求/依赖需求/缺陷）统一 `开发状态`/`测试状态` 双状态；开发解决与测试通过分离；未闭环对象跨版本需显式顺延并留目标/原因。
- 旧契约 `board@5/6/7` 保持只读兼容与显式迁移；迁移按确定性状态映射并记录历史理由，不伪造测试验收。

## 2. 111–120 追溯矩阵

| 需求 | 内容 | 规格/设计 | 实现要点 | 测试/证据 |
|---|---|---|---|---|
| `111-AR` | 去拓扑项目双 Agent 身份模型 | `specs/111-project-agent-model/` | `identity.py`、身份/迁移接口 | `test_identity_111_113.py` |
| `112-AR` | 四步启动、独立凭据与项目页 | `specs/112-startup-credential-flow/` | `skills/tf-init`、`IdentityPage.tsx` | `test_startup_credential_112.py`、前端 test/build |
| `113-AR` | 开发/测试角色动作权限与首调连通性 | `specs/113-role-permission-boundary/` | `identity.py` 角色/字段校验、连通性记录 | `test_identity_111_113.py` |
| `114-AR` | ②灯归测试 Agent 设计定稿 | `specs/114-test-design-ownership-design/` | `2026-12-20-test-design-ownership-design.md` | `test_test_design_ownership_114.py` |
| `115-AR` | 六灯技能与编排改造 | `specs/115-six-lights-orchestration/` | 六灯技能脚本/帮助/说明 | `test_orchestration_manifest_115_116.py` |
| `116-AR` | 版本测试责任与清单生命周期门禁 | `specs/116-case-manifest-lifecycle/` | `version_test.py`、`identity.py`、`write_service.py` | `test_orchestration_manifest_115_116.py` |
| `117-AR` | 三表双状态结构与契约/迁移 | `specs/117-object-dual-state-schema/` | `board@8.yaml`、`template_board8.py`、`project_migration.py` | `test_dual_state_117_118.py` |
| `118-AR` | 双验收状态权限与门禁 | `specs/118-dual-acceptance-gates/` | `dual_state.py`、`identity.py`、`version_release.py` | `test_dual_state_117_118.py` |
| `119-AR` | 跨版本显式顺延与发布/关闭 | `specs/119-cross-version-carry-over/` | `carry_flow.py`、`version_carryovers` 表、发布/关闭门禁 | `test_carryover_closure_119_120.py` |
| `120-AR` | 全链路技能/规则/文档/测试收口 | `specs/120-redesign-rollout-closure/` | 本收口文档、13 技能口径、追溯映射 | `test_carryover_closure_119_120.py` |

## 3. 全链路技能口径（13 个）

`tf-init`、`tf-register`、`tf-create-case`、`tf-bug-link-case`、`tf-lifecycle`、`tf-dev-plan`、`tf-test-plan`、`tf-dev-implement`、`tf-dev-check`、`tf-test-implement`、`tf-test-check`、`tf-release`、`tf-work` 均已在 `SKILL.md` 声明：新契约 board@8/protocol@5、双状态开发/测试分离、未闭环显式顺延、旧契约只读兼容与迁移说明。

## 4. 规则、契约、前端与字段检查

- 契约/协议：`docs/rules/contracts/board@8.yaml`、`protocol@5.md`；旧契约 `board@5/6/7` 保留；README 与规则目录同步收口入口。
- 模板/字段：`data/template_board8.py` 生成双状态三表；`check_contract_drift.py` 字段一致。
- 静态检查：`check_contracts.py`、`check_contract_drift.py`、`check_rules.py`、`build_rules_doc.py --check`、`check_skill_fields.py --strict` 通过。
- 前端：项目身份页（双 Agent 独立 Prompt/Key）与旧拓扑兼容；`npm test` 与 `npm run build` 通过。

## 5. 旧契约迁移与退出说明 / 已知限制

- 旧项目未迁移保持只读兼容；迁移到 `board@8/protocol@5` 需显式 preflight/begin/apply，旧状态映射与理由入账；迁移后写入递增 epoch，有新写入时拒绝回退。
- 显式顺延仅用于身份模型新契约且仅开发 Agent 执行；旧契约项目按旧生命周期/发布规则运行，不套用新顺延门禁。
- 已知限制：显式顺延历史记录只追加/幂等，不允许删除；跨版本环、已闭环对象、非 planned/封版/发布目标一律拒绝；旧项目回退后历史双状态字段保留迁移账本供追溯。

## 6. 验收清单与复验命令

- [x] 13 个技能 `SKILL.md` 同步新口径与旧契约兼容说明（本文件 + 技能文档）。
- [x] 111–119 规格、计划、任务与测试证据可定位；追溯矩阵覆盖 111–120。
- [x] 后端全量测试：`(cd backend && .venv/bin/python -m pytest -q)`（860 passed）。
- [x] 静态检查：`ruff check .`、`check_contracts.py`、`check_contract_drift.py`、`check_rules.py`、`build_rules_doc.py --check`、`check_skill_fields.py --strict`。
- [x] 前端：`(cd frontend && npm test && npm run build)`。
- [x] 收口材料：合约/协议/迁移说明/已知限制/提交证据与验证命令；独立验收由测试 Agent 在 `v1.22.9` 执行，不混淆本地回归与独立验收。
