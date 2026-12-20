# 旧项目过渡与废止记录（迁移归档）

### 7. 旧项目过渡与废止规则

#### 7.1 仍有效的旧项目过渡

- 迁移前，现有旧项目仍按`board@5/protocol@2`读写；这是现状描述，不是新标准推荐；新项目按`board@6/protocol@3`，同一项目不能同时使用两套资格（宪法XII）。
- `P5`的旧演练兼容、`080/081`的旧项目默认分工/旧演练说明只在旧项目过渡期有效，新项目不得使用；按`T-06`删除。
- 旧项目的数据迁移与重新`tf-init`流程由`T-12`单独讨论；不得据此在新项目中保留旧入口。

#### 7.2 已废止、不得再使用

| 废止项 | 替代 |
|---|---|
| 旧`tf-init project`手工配置/默认开发验收对 | 新项目`tf-init onboard`；版本`tf-dev-plan`；见T-01/T-06 |
| 旧`tf-init version`成对版本委派 | 版本由`tf-dev-plan`创建并写开发责任；测试责任后续选择；见T-01/T-02 |
| 旧`tf-init drill` A→B→A演练及旧演练兼容 | Agent自己的`tf-init connect`连通性校验；见T-06 |
| 旧`X-Agent-Id`未受管回退 | 项目绑定API Key；见B6-04/P3-21 |
| `managed_pilot=false`绕过 | 所有新项目受管；旧接口删除；见T-06 |
| 通用写接口直接创建版本/绕过受管对象 | `tf-dev-plan`创建版本；通用写拒绝受管对象；见T-01/T-06 |
| `tf-test-check`自动登记“变更回归未通过”bug | test-check只验测试，未通过用例经`tf-register`登记；见T-08/T-09 |
| `specs/044-auto-bug-registration`的旧自动登记规则 | 由T-08/T-09取代 |
| `docs/archive/019-test-contract-spec.md`（board@4）FR-011旧测试验收规则 | 本文件B5-62及052后的测试验收口径 |
| `specs/025-version-stage/spec.md`旧的测试验收/不自动回退规则 | 以本文件B5规则和T-05/T-07/T-08为准 |
| `AGENTS.md`、`README.md`、`docs/roadmap.md`中的旧阶段/旧契约/旧规则表述 | 以本文件与`docs/v1.20.x`台账为准；待回接 |
