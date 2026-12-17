# Feature Specification: 项目配置写入仅管理口令与Agent Key显式scope（A4）

**Feature Branch**: `099-init-admin-auth`

**Created**: 2026-12-18

**Status**: Draft

**Input**: `docs/RULES_v2-consistency-audit.md` A4；用户确认按方案A：`/init/project`改管理口令/管理会话授权；任意项目Agent Key（含`scope=None`）不能改写项目名册；`create_agent`签发Key显式scope；`tf-init onboard`改用管理凭据保存配置。

## 范围

- `POST /api/agent/projects/{project_id}/init/project`（保持路径兼容）只接受有效`X-Admin-Token`（管理口令）；Agent API Key（含有效`scope`含`init`或旧`scope=None`）一律403拒绝且不写入。
- 未配置管理口令时管理接口fail-closed（503）；无口令/错误口令且无API Key时401；带API Key时403并明确提示仅管理口令可改项目配置。
- `init_flow.save_project_init`内部校验改为仅接受管理身份（`auth_mode=admin`）；`management_flow`内部管理写通过`_admin_caller`管理身份；`create_agent`/设备/删除Agent等既有管理路由继续走`X-Admin-Token`。
- `management_flow.create_agent`签发Agent Key时显式写入业务scope（非None）；`tf-init onboard`保存项目配置改用管理口令（不再拿新Agent明文Key调`/init/project`）；`/init/connectivity`仍由Agent自有Key发起。
- 同步规则/文档与测试；不改业务事实写权限模型（旧`scope=None`Key仍可按既有业务写规则使用，但不能写项目配置）。

## User Scenarios & Testing

### User Story 1 - 项目配置只认管理口令 (Priority: P1)

1. **Given** 项目Agent Key（含`scope=["init"]`或`scope=None`），**When** 调用`/init/project`写名册/隔离，**Then** 返回403且项目配置零写入
2. **Given** 有效`X-Admin-Token`，**When** 调用`/init/project`保存名册/隔离/受管开关，**Then** 返回200并写入/回读一致
3. **Given** 未配置或错误的管理口令，**When** 调用`/init/project`，**Then** 分别503/401拒绝且无写入；`tf-init onboard --apply`用管理口令完成保存配置并生成Agent Key

### User Story 2 - Agent Key显式scope与既有管理兼容 (Priority: P1)

1. **Given** 管理页/onboard创建Agent，**When** 签发Key，**Then** Key的`scope`显式非空（覆盖业务/连通性所需），不是`None`；测试/开发Agent Key均不能写`/init/project`
2. **Given** Agent用自身Key调用`/init/connectivity`或业务写接口，**When** 名册已由管理口令保存，**Then** 既有连通性/业务操作保持可用
3. **Given** `management_flow`通过管理路由创建设备/Agent/删除Agent，**When** 内部调用`save_project_init`，**Then** 以管理身份通过校验并正常写审计

## Functional Requirements

- **FR-001**: `/init/project`MUST只接受有效`X-Admin-Token`管理口令；缺失/错误按503/401（带API Key且无有效管理口令时403明确拒绝）；MUST NOT接受任何Agent API Key（含`scope`含`init`或`scope=None`）。
- **FR-002**: `init_flow.save_project_init`MUST拒绝非管理身份（`auth_mode != "admin"`）；`management_flow._admin_caller`MUST为管理身份；内部设备/Agent/删除管理写保持成功并写审计。
- **FR-003**: `management_flow.create_agent`签发Key时MUST显式传非空业务scope（包含`init`、`work`、`delivery`以兼容连通性与既有业务写），不再产生`scope=None`的新Agent Key。
- **FR-004**: `skills/tf-init/scripts/tf_init.py` onboard保存配置MUST使用`X-Admin-Token`管理口令，不再用Agent明文Key调`/init/project`；`/init/connectivity`仍用Agent Key。
- **FR-005**: 既有管理路由（设备/Agent/密钥/吊销/解锁）行为和fail-closed保持一致；`/init/project`写入留`write_audit`（成功/失败）。
- **FR-006**: 测试适配并先红后绿：Agent Key改名册403、管理口令成功、onboard仍成功、create_agent scope非空；同步`AGENTS.md`/`docs/RULES.md`（P34）/规则计数；不修改`docs/RULES_v2.md`。

## Edge Cases

- 管理口令未配置（`TABLEFLOW_ADMIN_TOKEN`缺失/过短）：`/init/project`返回503，任何Key均不能写配置。
- 同时带错误管理口令与Agent API Key：403/401拒绝，零写入且失败审计可查。
- 旧项目已有`scope=None`Agent Key：可继续业务写/连通性（沿用既有业务scope行为），但调用`/init/project`一律403。
- Agent通过`X-API-Key`+正确`X-Admin-Token`：按管理口令请求处理（管理身份），响应/审计兼容。

## Success Criteria

- **SC-001**: 任意Agent Key（含`scope=None`/`scope=["init"]`）不能修改项目名册/拓扑/隔离；管理口令可以。
- **SC-002**: `create_agent`新Key显式scope；onboard用管理口令保存配置并成功生成团队；既有连通性/业务写不回归。
- **SC-003**: 回归测试先失败后通过；后端全量通过；`v1.20.21`前四灯完成并记录。
