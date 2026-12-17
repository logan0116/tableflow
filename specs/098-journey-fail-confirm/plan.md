# 实现计划：用户旅程失败只返回缺陷候选与确认信息（A7方案A）

- **需求**：098-AR
- **规格**：`specs/098-journey-fail-confirm/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.20）

## 实现项

### US1 失败只返回候选与确认信息（P1）

- 覆盖场景：098-US1-AS1、098-US1-AS2、098-US1-AS3
- 实现要点：`journey_flow.record_attempt`失败分支构造`defect_candidate`（复用原缺陷字段口径，不写库），不调用`_create_defect`/`_create_fix_work`/`ensure_successor`/不写`delivery_vetoes`；事件/响应增加候选/确认字段；`_sync_run_row`保留失败；`_require_gate`仍按失败尝试阻断⑥。
- 验证：改造`test_journey_075.py`失败类测试，覆盖候选字段/无副作用/重放/重复失败/后续pass仍阻断。

### US2 后继/阻塞兼容与文档同步（P1）

- 覆盖场景：098-US2-AS1、098-US2-AS2、098-US2-AS3
- 实现要点：后继类测试改为断言失败不建后继/链接；保留环境阻塞测试；更新`specs/075`/`specs/076`/`skills/tf-test-implement/SKILL.md`/`docs/RULES.md`（新增P33）；不改`docs/RULES_v2.md`。
- 验证：`test_successor_076.py`适配/精简为A7-A行为+既有接口兼容；文档断言测试；全量回归。

## 验证

- 后端全量：`802 passed`（`tf-dev-implement`执行）。
- 版本：`v1.20.20` / 098-AR 前四灯。
