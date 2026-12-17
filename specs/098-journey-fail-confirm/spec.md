# Feature Specification: 用户旅程失败只返回缺陷候选与确认信息（A7方案A）

**Feature Branch**: `098-journey-fail-confirm`

**Created**: 2026-12-18

**Status**: Draft

**Input**: `docs/RULES_v2-consistency-audit.md` A7；用户确认按方案A：旅程失败停止，返回缺陷候选/确认信息，不自动登记缺陷、不自动创建派修/继任版本、不写永久否决；登记须用户经`tf-register`确认（确认号）。

## 范围

- `journey_flow.record_attempt`失败分支：保留`journey_attempts`失败尝试与run结果记录、delivery事件、revision递增；不调用`_create_defect`/`_create_fix_work`/`successor_flow.ensure_successor`，不写`delivery_vetoes`；响应返回`defect_candidate`（包含title/severity/source/found_version/evidence/case_id/attempt_id/delivery_id/requires_confirmation与下一步说明）与`requires_confirmation=true`。
- 同操作号重放返回同一尝试与同一候选信息；重复失败只追加尝试，不自动登记缺陷；后续pass尝试仍保留失败尝试，⑥因失败尝试被阻断（不再出现“永久否决”）。
- 环境阻塞路径不变（block不记缺陷/不建后继）；`/journey`视图仍返回既有字段，新失败不产生veto。
- 同步`specs/075`/`specs/076`/`skills/tf-test-implement/SKILL.md`/`docs/RULES.md`口径；不修改`docs/RULES_v2.md`评审稿；不改A4。
- 用户经`tf-register`确认后按既有登记/094版本影响链路执行（不在本接口内自动登记）。

## User Scenarios & Testing

### User Story 1 - 旅程失败返回缺陷候选且不自动写入副作用 (Priority: P1)

1. **Given** 已封版交付的用户旅程尝试`fail`，**When** 提交尝试，**Then** 返回`defect_candidate`（含标题/发现版本/证据/用例/`requires_confirmation=true`），`defect_id`/`fix_work_id`/`successor`为空、`vetoed=false`，数据库无新增bug、无派修待办、无`delivery_vetoes`、无后继版本/链接
2. **Given** 同一`operation_id`重放失败尝试，**When** 再次提交，**Then** 返回同一`attempt_id`与同一候选信息，不重复写尝试/业务行
3. **Given** 后续提交同用例的`pass`尝试，**When** 未解决先前失败，**Then** 失败尝试保留，测试验收仍因存在失败尝试被拒绝，错误不再声称永久否决

### User Story 2 - 后继流程、阻塞与文档同步 (Priority: P1)

1. **Given** 旅程失败，**When** 检查版本表与继任数据，**Then** 不派生新版本、不写`successor_links`、不改原交付其他字段
2. **Given** 环境阻塞，**When** 报告block，**Then** 原有行为保持：不记缺陷、不建后继、保留待验并阻断⑥
3. **Given** 文档与技能说明，**When** 检查`specs/075`/`specs/076`/`skills/tf-test-implement/SKILL.md`/`docs/RULES.md`，**Then** 已更新为A7方案A口径，不包含“旅程失败自动登记/永久否决/自动建继任”

## Functional Requirements

- **FR-001**: 旅程`outcome=fail`时MUST保留失败尝试、run失败事实、delivery attempt事件与revision递增；MUST NOT创建bug、派修待办、继任版本/链接或`delivery_vetoes`。
- **FR-002**: 失败响应MUST含`defect_candidate`（`type=bug`、title、severity、source=test、found_version、evidence、case_id、attempt_id、delivery_id、specs、requires_confirmation=true、next_step）及`requires_confirmation=true`；`defect_id`/`fix_work_id`/`successor`为`null`，`vetoed=false`。
- **FR-003**: 同一`operation_id`重放MUST返回同一尝试与候选；重复失败MUST只追加尝试，不自动登记bug。
- **FR-004**: 后续pass尝试MUST不改写已记录的失败尝试/run失败结论；测试验收在存在失败尝试时MUST拒绝，提示失败尝试而非永久否决。
- **FR-005**: 环境阻塞、既有veto读取、后继展示/部署接口MUST保持兼容；既有历史veto记录仍按既有逻辑阻断，不新写veto。
- **FR-006**: 同步`specs/075-user-journey`、`specs/076-successor`、`skills/tf-test-implement/SKILL.md`、`docs/RULES.md`（新增/更新规则）为A7方案A口径；不修改`docs/RULES_v2.md`；`tf-journey`输出能展示候选信息。

## Edge Cases

- 无bug表/无work表或缺字段：失败仍只返回候选，不报错、不写业务行。
- 失败后同交付再提交pass：仍保留失败尝试并阻断⑥；须按确认流程登记后在新的正式版本复验。
- `independent`与`mandatory`失败：都只返回候选；`mandatory`失败保留在最低清单对应case状态。
- 历史交付已有`delivery_vetoes`：读取/阻断保持原样；新失败不再新增veto。

## Success Criteria

- **SC-001**: 旅程失败不再自动建bug/派修/继任/否决；响应给出可交给`tf-register`的缺陷候选与确认信息。
- **SC-002**: 重放与重复失败幂等/追加正确；失败尝试继续阻断⑥。
- **SC-003**: 回归测试先失败后通过；相关旧测试适配新口径；后端全量通过；`v1.20.20`前四灯完成。
