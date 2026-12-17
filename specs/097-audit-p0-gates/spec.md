# Feature Specification: RULES_v2一致性审计P0第二批（闸门收紧与发布fail-closed口径）

**Feature Branch**: `097-audit-p0-gates`

**Created**: 2026-12-18

**Status**: Draft

**Input**: `docs/RULES_v2-consistency-audit.md` 的 A5/A6/A8/B8 及 B9-C 文档口径：③开发闸门收紧到缺陷`closed`/变更单`passed`；⑤⑥空清单仅允许无独立规格且无已知缺陷的版本；未封版版本按run验收、已封版版本才强制必测旅程；`tf-release`缺`本版发现数`字段拒绝发布；`RULES.md`为现行标准、`RULES_v2`为评审稿、board@6为新项目默认绑定但契约文档待补全。

## 范围

- A8：`NODE_REQUIREMENTS["dev"]`收紧为 bug=`closed`、dep=`passed`；同步`specs/047`与`board@5.yaml`说明与测试。
- A5：⑤/⑥置done时，若本版`独立需求管理`或`关联的已知bug`（含旧`Bug管理`）非空且`测试用例`为空，拒绝；仅无独立规格且无已知缺陷（如纯变更/回归）允许空清单；`tf-test-implement`同步。
- A6（按B口径）：未封版版本⑥按run验收、不要求旅程；已封版版本仍由服务端校验必测用户旅程；同步`tf-test-check/SKILL.md`、`docs/RULES.md`与`AGENTS.md`口径说明。
- B8：`tf-release`缺`本版发现数`字段时直接拒绝（`SkillFailure`，不退化只看六灯）；`docs/release-process.md`按当前tag+GitHub Release+发布命令口径修正并删除退化说明。
- B9-C：不修改`docs/RULES_v2.md`用户评审稿；更新`AGENTS.md`/`docs/release-process.md`消除board@6、RULES关系、发布流程矛盾；不实现A4/A7。

## User Scenarios & Testing

### User Story 1 - ③开发闸门要求缺陷closed且变更单passed (Priority: P1)

1. **Given** 本版缺陷处于`fixing`或`verifying`，**When** 把「开发」置`done`，**Then** 返回400且不推进；缺陷改为`closed`后可推进
2. **Given** 本版变更单处于`doing`，**When** 把「开发」置`done`，**Then** 返回400且不推进；改为`passed`后可推进

### User Story 2 - ⑤⑥空清单限制在无独立规格且无已知缺陷 (Priority: P1)

1. **Given** 本版有独立规格或已知bug但`测试用例`为空，**When** 把「测试」或「测试验收」置`done`，**Then** 返回400并说明必须有用例执行记录
2. **Given** 本版无独立规格且无已知bug（仅变更单/纯回归），**When** 空清单推进测试/测试验收，**Then** 允许通过；`tf-test-implement`不再允许带bug空清单推进

### User Story 3 - 封版旅程口径、缺字段发布拒绝与文档一致 (Priority: P1)

1. **Given** 未封版版本，**When** 执行⑥测试验收，**Then** 只按run判据校验，不要求用户旅程；SKILL/RULES说明已按此口径更新
2. **Given** 已封版版本，**When** ⑥置done，**Then** 仍由服务端校验必测用户旅程（保持既有门禁）
3. **Given** `tf-release`版本行缺`本版发现数`字段，**When** 执行发布核验/`--apply`，**Then** 直接拒绝且不退化只看六灯、不打tag
4. **Given** 文档，**When** 检查`docs/release-process.md`与`AGENTS.md`，**Then** 不写发布镜像/人工置released/缺失字段退化；明确`RULES.md`现行、`RULES_v2`评审稿、board@6为新项目默认绑定但契约文档待补全

## Functional Requirements

- **FR-001**: `version_stage.NODE_REQUIREMENTS["dev"]`MUST要求本版缺陷全部`closed`、变更单全部`passed`；不再接受`fixing`/`verifying`/`doing`。
- **FR-002**: ⑤/⑥置done时，若本版`独立需求管理`或`关联的已知bug`/`Bug管理`非空且`测试用例`为空，MUST拒绝；仅无独立规格且无已知缺陷允许空清单。
- **FR-003**: `tf-test-implement`在无用例清单时，仅当本版无独立规格且无已知bug才允许空清单收口；有bug或规格MUST拒绝。
- **FR-004**: 未封版版本⑥MUST只按run判据；已封版版本继续由服务端校验必测旅程，不改变已封版门禁。
- **FR-005**: `tf-release`读取不到`本版发现数`时MUST拒绝（`SkillFailure`），不得按未迁移退化为只看六节点。
- **FR-006**: `docs/release-process.md`MUST按现行口径：tag+push+GitHub Release+发布命令写released，不构建镜像/不部署/不人工置released；无缺失字段退化说明。
- **FR-007**: `AGENTS.md`MUST明确：`docs/RULES.md`为现行标准、`RULES_v2`为评审稿；新项目默认绑定board@6/protocol@3但契约文档待补全；第3节点缺陷closed/变更单passed；保留技能入口说明。`specs/047`与`board@5.yaml`开发闸门说明同步更新。

## Edge Cases

- 本版同时有缺点、bug与run且run为空：拒绝⑤/⑥；有run但run非法由原run门禁处理。
- 本版仅挂依赖变更单、无独立规格无已知bug、run为空：允许空清单推进（v2 2.4.4例外）。
- 已封版版本未通过旅程：⑥仍拒绝；未封版版本无journey记录不影响⑥。
- 旧项目缺`本版发现数`字段但`本版发现`关系非空：发布仍拒绝；字段缺失本身即拒绝，不依赖关系兜底。

## Success Criteria

- **SC-001**: ③闸门仅`closed`/`passed`可过；A5空清单按范围判定；未封版/封版旅程口径与文档一致。
- **SC-002**: `tf-release`缺字段拒绝，不产生tag/GitHub Release/看板released写入；`docs/release-process.md`/`AGENTS.md`口径一致。
- **SC-003**: 回归测试先失败后通过；后端全量通过；`v1.20.19`前四灯完成并记录。
