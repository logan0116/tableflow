# Feature Specification: 测试验收只看测试与tf-test-implement执行两灯

**Feature Branch**: `091-test-accept-two-lights`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.12，合并场景10（`tf-test-check`只验测试、失败用例bug经确认后由`tf-register`登记）与场景11更正（`tf-test-implement`执行两灯：测试实施连带测试验收）。

## 范围

- 场景10：`tf-test-check`只检查测试工作：本版`run`全部`done`且每条`结果=pass`或有效放行；不再读取`依赖需求`/`缺陷`旁证，不再自动登记“变更回归未通过”bug。
- 不通过时先写`测试验收=failed`；对“已完成但未通过”的run逐条生成bug候选，经独立skill`tf-register`生成确认单（不写）；用户确认后带`--confirm <id>`重跑，由`tf-register`写入（来源`test`、发现版本=当前版本、关联该run的用例）。
- 场景11：`tf-test-implement --to 2`（别名`--execute-until 2`）测试域执行两灯：测试实施推进第5灯后内部调用`tf-test-check`；测试验收失败时停止并返回bug确认信息，不自动写bug。
- 不封版、不发布；已封版版本075用户实测/journey保持。

## User Scenarios & Testing

### User Story 1 - test-check只验收测试 (Priority: P1)

1. **Given** 本版run全部done且结果pass/有效放行，**When** `tf-test-check`执行，**Then** 写`测试验收=done`并回读，不产生bug确认单
2. **Given** 存在未放行的失败run，**When** 执行，**Then** 先写`测试验收=failed`，返回失败run的bug确认单（未确认不写bug）
3. **Given** 仅有待执行run，**When** 执行，**Then** 写`测试验收=failed`，不生成bug候选
4. **Given** 依赖需求未passed或本版存在缺陷，**When** 测试工作全部通过，**Then** 不影响测试验收，不自动登记bug（不再读旁证）

### User Story 2 - 失败run确认后由tf-register登记 (Priority: P1)

1. **Given** 一条已完成但未通过的run，**When** 生成确认单，**Then** 一条bug候选（标题含版本+用例、来源test、发现版本=当前版本、关联用例=该run用例）
2. **Given** 三条失败run，**When** 预览/确认，**Then** 三条bug候选、确认后各登记一条bug
3. **Given** 用户确认确认号，**When** 重跑`tf-test-check --confirm <id>`，**Then** 通过独立skill`tf-register`写入bug；测试验收仍为`failed`
4. **Given** 确认号不一致或run状态已变化，**When** 带旧确认号重跑，**Then** 拒绝，不写bug
5. **Given** `--severity critical`，**When** 预览并确认，**Then** bug严重度为critical

### User Story 3 - tf-test-implement执行两灯 (Priority: P1)

1. **Given** `tf-test-implement --to 2 --all-pending --result pass ...`，**When** 执行，**Then** 推进第5灯并内部调用`tf-test-check`，写`测试验收=done`
2. **Given** 测试执行为fail，**When** `--to 2`，**Then** 第5灯done、第6灯failed，命令失败并返回bug确认信息，不自动写bug
3. **Given** 测试实施仍有待执行记录/第5灯未done，**When** `--to 2`，**Then** 不调用测试验收，命令失败
4. **Given** `--to 2 --dry-run`，**When** 执行，**Then** 不写run、不调用测试验收
5. **Given** 默认不传`--to`（或`--to 1`），**When** 执行，**Then** 只做测试实施（保持既有行为）

## Functional Requirements

- **FR-001**: `tf-test-check`MUST只读`ver`/`run`/`case`；MUST NOT读取`依赖需求`/`缺陷`旁证，MUST NOT自动登记“变更回归未通过”bug。
- **FR-002**: `tf-test-check`通过条件MUST为：本版run全部`done`且每条`结果=pass`或有效放行；全部通过写`测试验收=done`。
- **FR-003**: 判定不通过时MUST先写`测试验收=failed`（dry-run/no-stage不写）；待执行run只导致failed，不生成bug候选。
- **FR-004**: 对每条完成但未通过的run MUST生成一条bug候选；来源`test`、发现版本=当前版本、关联用例=该run的用例、标题含版本与用例、证据含run结果/备注/证据；严重度默认`major`，可由`--severity`覆盖。
- **FR-005**: bug候选MUST经独立skill`tf-register`生成确认单（不跨包import，子进程调用）；未确认MUST NOT写bug；确认后带`--confirm <id>`重跑，由`tf-register`按确认号一次写入；确认号不一致/run变化后旧确认号MUST拒绝且不写bug。
- **FR-006**: `tf-test-implement`MUST支持`--to 2`（别名`--execute-until 2`）两灯编排；第5灯done后内部调用`tf-test-check`；测试验收失败时停止并返回bug确认信息，不自动登记bug；测试灯未done不调用测试验收。
- **FR-007**: `tf-test-implement --to 2 --dry-run`MUST不写run、不调用测试验收；`--select`与`--to 2`同用拒绝；默认`--to 1`保持原有测试实施行为。
- **FR-008**: 测试验收失败不回退测试灯；不封版/不发布；075封版/journey流程保持；规则/技能说明/文档同步；091-AR与v1.20.12登记到8090（第一灯），不部署。

## Edge Cases

- 失败run的`用例`关系缺失：标题退回run编号，bug候选不带case；不写悬空关联。
- `blocked`/`skip`等非pass且未有效放行的已完成run都进入bug候选；用户可在确认单中修改/移除。
- 用户修改确认单（如严重度/标题）后重跑须使用新的确认号；旧确认号拒绝。
- 测试验收已`failed`时带确认号重跑仍可登记bug；测试验收仍保持`failed`。
- `--no-stage`：不写节点仍可预览确认单；`--dry-run`不能确认写入。
- 旧项目缺`放行标记`字段：不可放行；已有失败run仍生成bug候选。

## Success Criteria

- **SC-001**: `tf-test-check`通过/失败只由run完成和结果决定；依赖/缺陷旁证不再阻断、不再生成变更回归bug。
- **SC-002**: 失败先用`failed`，bug候选逐条经`tf-register`确认；确认后写bug且确认号校验有效，旧号不写。
- **SC-003**: `tf-test-implement --to 2`能完成两灯；失败时带确认信息停止；未完成/dry-run/select边界正确。
- **SC-004**: 规则P25/P26、091-AR/v1.20.12登记与文档同步；后端全量通过。

## Deferred Rules

- 场景13需求拆分/解除关联+退回第2灯；场景2延后项。
- 测试域部署/统一测试执行；封版语义/位置调整。
- 旧项目字段迁移、测试报告页面展示。
