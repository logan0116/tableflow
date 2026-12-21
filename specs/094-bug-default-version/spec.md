# Feature Specification: bug默认发现版本与版本转红/废弃

**Feature Branch**: `094-bug-default-version`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.15 场景2遗留项：`tf-register`未指定bug发现版本时默认取最新已完成版本；新bug登记后若发现版本最后一灯为绿色，则最后一灯转红、发布状态dropped并写关闭理由/时间（含封版/已发布版本）；由`tf-register`调用`tf-release`的drop能力执行。

## 范围

- bug发现版本：显式`found_version`优先；未指定时取最新已完成版本（前五灯`done`、最后一灯`done`或`failed`，不按发布状态过滤，按版本号语义序最大）；无候选时拒绝并要求显式指定；确认单展示`found_version_source`（explicit/default_latest_completed）与`version_effect`，确认号绑定。
- 版本影响（DEP-25-BR 修订，见文末增补）：新bug登记（`action=create`）使发现版本「本版发现」非空时，无论发现版本`测试验收`登记前后为`done`/`todo`/`doing`/`failed`，确认后由`tf-register`内部调用`tf-release --drop-for-bug --apply --reason ...`，后端原子把该版本`测试验收=failed`、`发布状态=dropped`、写`关闭理由`/`关闭时间`；适用`planned`/封版`sealed`/`released`/已`dropped`版本；`released→planned`仍禁止。
- 旧口径（已被 DEP-25-BR 取代）：最后一灯已`failed`或非`done`只登记bug不改版本；追加已有bug不改版本。新口径下⑥failed/todo/doing 登记新 bug 仍转⑥failed+dropped，追加已有 bug 不触发。
- 版本影响只改上述字段，保留其余节点、范围、用例清单、run/测试版本号、缺陷关联、交付记录。
- 手工`tf-release --close`仍只允许planned未封版版本（092规则保持）；bug处置用`--drop-for-bug`。
- `tf-test-check`仍显式传当前版本且失败先写`测试验收=failed`；失败用例确认登记新 bug 后按 DEP-25-BR 由版本处置转 `dropped` 并补关闭理由/时间，保留失败 run/历史。

## User Scenarios & Testing

### User Story 1 - bug默认发现版本 (Priority: P1)

1. **Given** 存在已完成版本，**When** `tf-register --bug`未给`--found-version`，**Then** 自动取前五灯done+最后一灯done/failed中版本号最大的版本
2. **Given** 多个已完成版本（含released/dropped），**When** 未指定发现版本，**Then** 不按发布状态过滤，按版本号语义序取最大；更高但未完成的版本不是候选
3. **Given** 显式`--found-version`，**When** 登记bug，**Then** 使用显式版本；不存在则拒绝
4. **Given** 没有已完成版本，**When** 未指定发现版本，**Then** 拒绝并提示显式给`--found-version`

### User Story 2 - 最后一灯绿转红并废弃版本 (Priority: P1)

1. **Given** 发现版本最后一灯`done`、状态`planned`，**When** 确认新bug登记，**Then** 测试验收→failed、发布状态→dropped、写关闭理由/时间，其余节点保留
2. **Given** 发现版本为封版`sealed`或已发布`released`且最后一灯done，**When** 登记新bug，**Then** 同样转红+废弃；released→planned仍禁止；交付记录保留
3. **Given** 发现版本最后一灯已`failed`，**When** 登记新bug，**Then** 只登记bug且⑥保持failed、发布状态转dropped并写关闭理由/时间（DEP-25-BR修订）
4. **Given** 追加已有bug证据，**When** 确认，**Then** 不触发转红/废弃

### User Story 3 - 确认单影响展示与tf-release调用 (Priority: P1)

1. **Given** 新bug预览，**When** 发现版本最后一灯done，**Then** 确认单展示`version_effect`和`found_version_source`；确认号绑定
2. **Given** 确认单已确认，**When** `--apply --confirm`，**Then** 写入bug/关联用例后调用`tf-release --drop-for-bug`执行版本影响并报告`version_effects`
3. **Given** 旧契约缺本版发现字段且最后一灯非done，**When** 预览，**Then** `version_effect=null`，确认后不调用tf-release（有本版发现字段时 `version_effect` 非空）
4. **Given** `tf-release --drop-for-bug`，**When** `--apply`，**Then** 调用后端`bug-found`动作原子写版本字段；默认只读预览；与close/close-drafts/发布互斥

## Functional Requirements

- **FR-001**: `tf-register`新bug未指定`found_version`时MUST取最新已完成版本（前五灯done、最后一灯done/failed，不按发布状态过滤，版本号语义序最大）；显式值优先；无候选拒绝并提示显式给。
- **FR-002**: 确认单MUST包含`found_version_source`与`version_effect`；确认号绑定，状态变化后旧确认号失效。
- **FR-003**: 新bug（action=create）使发现版本「本版发现」非空时，确认后MUST使该版本`测试验收=failed`、`发布状态=dropped`、`关闭理由`/`关闭时间`写入（已存在关闭字段保留不重复改写），与登记前⑥为done/todo/doing/failed无关；适用于planned、封版sealed、released、已dropped版本；`released→planned`仍禁止。
- **FR-004**: 版本影响MUST由`tf-register`内部调用独立skill`tf-release --drop-for-bug`执行，不直接PATCH版本；`tf-release`调用后端领域动作`POST /api/agent/projects/{p}/versions/{v}/bug-found`；不构建/不部署。
- **FR-005**: 版本影响MUST只改测试验收/发布状态/关闭理由/关闭时间；保留其余六节点、范围、用例清单、run/测试版本号、缺陷关联、delivery记录。
- **FR-006**: 追加已有bugMUST不产生版本影响；旧契约缺「本版发现」字段且最后一灯非done时不产生版本影响；本版发现非空（含先登记后⑥尝试done）MUST阻止⑥done并统一拒绝发布/普通关闭绕过。
- **FR-007**: `tf-release --drop-for-bug`默认只读预览，`--apply`写；与`--close`/`--close-drafts`/发布互斥；手工`--close`规则不变但仍须遵守本版发现非空不得绕过缺陷处置；`tf-test-check`显式当前版本+先写failed，失败用例确认登记后按 DEP-25-BR 联动版本处置。
- **FR-008**: 规则P30、技能说明、规格/测试/台账同步；094-AR与v1.20.15登记到8090第一灯；不部署。

## Edge Cases

- 最新已完成版本为`released`/`dropped`：仍是候选；最后一灯done时转红+废弃（released→planned仍禁止）。
- 版本已封版（有delivery）：最后一灯done时仍转红+废弃；delivery记录不变。
- 版本最后一灯done但已`dropped`：只补测试验收failed及关闭字段（如缺），幂等。
- 无候选版本（用户认为正常流程不存在）：防御性拒绝默认归属，要求显式给发现版本。
- `--apply`前发现版本被改为failed/别人已转红：重新预览确认号变化；apply仍幂等（无变化）。
- 批量混合需求+bug：只有新bug项产生版本影响；多bug命中同一版本时后端幂等。
- 旧项目缺测试验收/发布状态字段：无版本影响；缺关闭字段时跳过对应字段写入（新模板已含）。

## DEP-25-BR 增补（v1.23.21）

本节修订 FR-003/FR-006 与 US2-AS3/US3-AS3：只要版本「本版发现」非空，⑥测试验收不得为 `done`，版本应转为 `测试验收=failed`、`发布状态=dropped`、写 `关闭理由`/`关闭时间`、`发布条件=false`、`alive=false`；覆盖六灯全 done 后登记新 bug、先登记 bug 后⑥尝试通过、⑥失败后登记 bug、封版/已发布/已 dropped 兼容与幂等、同批多 bug 只处置一次、通用写/受管写/发布预检/发布/普通关闭统一拒绝绕过、登记分步失败恢复与确认号版本基线绑定、保留其他五灯/范围/清单/run/测试版本号/缺陷关联/历史证据。

## Success Criteria

- **SC-001**: `tf-register`未给发现版本时取正确最新已完成版本；显式优先；确认单展示来源与版本影响。
- **SC-002**: 最后一灯done的新bug确认后转failed、版本dropped、关闭理由/时间写入；封版/已发布版本同样生效；其余数据保留。
- **SC-003**: 旧契约缺本版发现字段且⑥非done时不产生版本影响；追加已有bug不产生版本影响；有本版发现字段时⑥failed/todo/doing/done 登记新bug均转⑥failed+dropped，tf-test-check失败登记保留失败run历史并联动处置。
- **SC-004**: `tf-release --drop-for-bug`后端动作与规则/文档/测试同步；094-AR/v1.20.15第一灯登记。

## Deferred Rules

- `tf-register`是否拆分为`register-requirement`/`register-bug`：本版保持单一入口，后续评估（O-020）。
- 新后端部署到8090/8091与统一测试。
