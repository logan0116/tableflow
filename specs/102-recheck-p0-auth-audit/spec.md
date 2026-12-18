# Feature Specification: 复评P0收口（R08权限审计与配置白名单、R09受管角色/批写/scope矩阵）

**Feature Branch**: `102-recheck-p0-auth-audit`

**Created**: 2026-12-18

**Status**: Draft

**Input**: `docs/v1.20.x/consistency-recheck-2026-12-18.md` P0剩余 R08/R09（T05及补充矩阵）。

## 范围

- **R08**：
  - `/init/project`鉴权/校验拒绝（Agent Key 403、无/错管理口令401/503、配置写错误）留脱敏失败审计；管理写补齐冻结校验/写入代次/失败审计；输出不含任何凭据明文或令牌。
  - 管理写配置白名单：隔离输入只接受声明字段（`entry_id`/`credential`/`process`/`data`/`basis`），拒绝`independent_proven`/`entry_verification`等结论字段与管理口令写入`verified`结论；管理写不可写`defaults`分工事实；`independent_proven`仅由主体联测/实测记录计算。
  - `tf-init onboard`报告/终端/错误/审计不输出API Key明文；明文只写入独立受控一次性凭据文件（0600），报告只给主体、凭据引用与文件路径；测试用哨兵断言无明文泄漏且文件权限0600。
- **R09**：
  - 受管试点执行记录（run）写入仅允许本版有效测试责任Agent（最新委派test_agent==执行主体、委派effective且无开发贡献冲突）且版本`测试验收=todo`；通用写/批写/创建/更新均覆盖；内部同步（journey sync）不受外部role限制。
  - 版本节点`failed`迁移与doing/done同等做受管角色校验：只有对应责任Agent可推进/置failed（如开发主体不得在⑤前把⑥写failed；测试责任未生效不得写⑥）。
  - 批写统一核对每个目标表项目归属，跨项目/与凭据项目不符整批拒绝零写入。
  - board@6动作scope矩阵补齐：`version.*`/受管命令等逐项声明所需scope（`init`/`work`/`delivery`），无scope/不含所需scope的Key拒绝（旧约/兼容路径保持显式范围）；关键正反角色/撤权/重派/退灯路径回归。
- 不处理P1/P2；不修改`docs/RULES_v2.md`评审稿。

## User Scenarios & Testing

### User Story 1 - 配置拒绝可审计、配置字段白名单与凭据不落报告（R08）

1. **Given** Agent Key（无管理口令）提交`/init/project`，**When** 返回403，**Then** 业务零写入且`write_audit`新增一条脱敏失败审计，无Key/令牌明文
2. **Given** 管理口令提交`/init/project`，**When** 请求含`verified`隔离结论/`independent_proven`等未知结论字段/非空`defaults`，**Then** 400拒绝且零写入；只接受声明型隔离配置，`independent_proven`仍由联测计算
3. **Given** `tf-init onboard --apply`，**When** 生成报告与凭据文件，**Then** 报告/stdout/错误/`write_audit`无API Key明文；API Key仅存在于0600一次性凭据文件，报告列主体、凭据引用与文件路径

### User Story 2 - 受管run/⑥只由有效测试责任写、批写不跨项目（R09）

1. **Given** 受管项目版本已有测试责任，**When** 开发主体更新run执行结果，**Then** 403拒绝且run不变；有效测试责任在⑥todo时写入成功
2. **Given** 受管项目版本⑤尚未完成，**When** 开发主体把⑥置`failed`，**Then** 拒绝并保持原值；测试责任Agent/开发责任Agent只能改各自负责节点
3. **Given** 两个项目的临时库与项目A的Key，**When** 批写同时含项目A/B的行，**Then** 整批拒绝零写入；同项目合法批写正常
4. **Given** board@6项目与仅含无关scope的Key，**When** 调用受管version/业务动作，**Then** 按动作scope矩阵403拒绝；具备所需scope的有效Key通过

## Functional Requirements

- **FR-001**: `/init/project`所有拒绝路径（Agent Key 403、AdminError 401、AdminDisabled 503）MUST写一条不含凭据/令牌的失败审计；成功路径写`write_audit`并调用`contract_binding.assert_not_frozen`与`record_write`。
- **FR-002**: 管理写`save_project_init`MUST对isolation输入字段白名单；拒绝未知字段、`verified`结论；`defaults`非空拒绝；`independent_proven`只由`_isolation_view`基于联测记录计算；管理写不得改变联测/演练/贡献事实。
- **FR-003**: `tf-init onboard`MUST NOT在stdout/report/error/审计输出明文Key；MUST写0600一次性凭据文件（默认临时文件或`--credential-file`指定）；report的prompts只含角色/主体/凭据引用/文件路径与获取说明。
- **FR-004**: 受管项目run表create/update（非internal）MUST校验调用Key主体为版本最新有效测试责任Agent且版本`测试验收`为`todo`；拒绝返回403/409并零写入；撤权/重派/退灯/开发贡献冲突路径按最新事实判定。
- **FR-005**: `validate_version_write`MUST把节点`failed`迁移与doing/done同等按角色校验；开发主体不得置测试节点failed，测试责任未生效不得推进/置failed测试节点；旧项目保持放行。
- **FR-006**: `apply_row_batch`MUST核对所有目标表属同一项目且与`caller_project_id`一致；不符整批拒绝零写入；单项目内既有校验/审计保持。
- **FR-007**: `contract_binding._required_scopes`MUST为`version.*`及受管动作逐项声明范围（与现有签发scope兼容：包含`init`/`work`/`delivery`）；无关scope/旧约scope=None行为按现有兼容策略明确并测试；`write_audit`错误不泄漏凭据。
- **FR-008**: 新增回归覆盖T05、配置白名单、凭据哨兵、run角色/⑥failed、批写跨项目与scope矩阵；全量测试、前四灯与部署记录。

## Edge Cases

- 管理口令未配置时用Agent Key请求`/init/project`：fail-closed且留脱敏失败审计，不生成凭据文件。
- isolation声明`shared/user_declared/unverified`允许；任何一项`verified`或`independent_proven`管理写拒绝；既有历史已存记录读取不变。
- onboard多个设备/Agent时凭据文件包含全部Agent凭据但仅0600可读；文件路径写入report，不写入`write_audit`。
- run写入在⑥已done/failed时拒绝；退灯把⑥重置todo后有效测试责任可重新记录；重派后旧测试AgentKey拒绝、新测试Agent通过；撤权Key在鉴权层拒绝。
- 批写目标表不存在/跨项目/与Key项目不符：在任何行写入前拒绝；同一项目不同表允许；`scope=None`旧Key沿用现有兼容但在新Key显式范围内覆盖。

## Success Criteria

- **SC-001**: T05转绿；配置白名单/失败审计/凭据无明文回归通过。
- **SC-002**: 受管run/⑥角色、退灯/撤权/重派、批写跨项目、scope矩阵回归通过。
- **SC-003**: 后端全量通过；`v1.20.24`前四灯与部署记录。
