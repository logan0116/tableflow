# Feature Specification: 四步启动、tf-init 与独立凭据交付

**Feature Branch**: `112-startup-credential-flow`

**Created**: 2026-12-20

**Status**: Draft

**Input**: 110-AR 总纲 D1–D3：四步启动项目，本地/受控管理会话创建项目与默认开发/测试 Agent，分别复制/取回 Prompt/Key，不生成合并凭据文件，支持中断幂等恢复与 Key 换发/吊销审计。

## User Scenarios & Testing

### User Story 1 - 四步启动与 tf-init 幂等初始化 (Priority: P1)

作为项目负责人，我需要按启动步骤在项目工作区运行初始化，创建/复用项目及默认开发/测试 Agent 与独立 Key，过程中不需要登记设备、IP 或运行独立联测。

**Independent Test**: 在临时工作区/空项目执行初始化，验证项目身份、双 Agent、独立 Key、输出提示与重跑幂等，确认不产生设备/入口/合并凭据文件。

**Acceptance Scenarios**:

1. **Given** Web 服务已启动、技能已安装且项目为空，**When** 在项目工作区执行本地初始化并完成受控授权，**Then** 创建/复用项目并登记默认开发/测试 Agent 及各自独立 API Key，不要求设备/IP/入口/联测（`R-INIT-UI-001`）
2. **Given** 初始化已完成或中途中断，**When** 在同一项目/工作区重跑初始化，**Then** 回读已有项目/Agent/Key，不重复创建 Agent、不意外换发 Key，并补齐缺失项（`R-INIT-UI-002`）
3. **Given** 初始化命令输出与凭据文件，**When** 检查结果，**Then** 分别提供开发/测试两份 Prompt 与各自 Key 的受控交付，不生成包含双 Agent Key 的合并凭据文件（`R-INIT-UI-003`）

### User Story 2 - 项目页分别复制 Prompt/Key 与 Key 生命周期 (Priority: P1)

作为项目负责人，我需要在新项目页查看开发/测试 Agent 并分别复制 Prompt/Key，且 Key 换发/吊销有受控授权与审计，不影响另一主体。

**Independent Test**: 打开项目页验证两类 Agent 的独立复制入口、重新取回/复制 Key 的授权与审计、换发/吊销后新旧 Key 行为；验证拓扑页/设备管理入口不再作为启动路径。

**Acceptance Scenarios**:

1. **Given** 项目已初始化身份模型，**When** 打开项目页，**Then** 分别展示开发 Agent 与测试 Agent 的 Prompt/Key 复制入口，不要求设备/IP/拓扑录入（`R-INIT-UI-004`）
2. **Given** 未通过受控管理会话授权，**When** 尝试复制/取回某 Agent 的 Key 明文，**Then** 拒绝并说明授权要求；授权后按 Agent 单独取回并记录审计（`R-INIT-UI-005`）
3. **Given** 项目已有双 Agent Key，**When** 换发或吊销测试 Agent Key，**Then** 旧 Key 立即失效、新 Key 可用，开发 Agent Key 不受影响，审计记录操作者/目标/结果且不含明文（`R-INIT-UI-006`）
4. **Given** 旧项目仍使用设备/入口拓扑，**When** 读取其旧视图，**Then** 保留历史可读；新项目页不展示设备拓扑录入入口（兼容路径见 111-AR）（`R-INIT-UI-007`）

## Functional Requirements

- **FR-001**: 提供四步启动命令/技能路径（启动服务→安装技能→工作区初始化→项目页复制 Prompt/Key），初始化调用 111-AR 身份模型，不创建设备/入口/联测记录。
- **FR-002**: 本地初始化在受控授权下创建/复用项目，登记默认一开发一测试 Agent 和各自独立 Key；不要求 IP/设备。
- **FR-003**: 初始化中断/重跑按项目/工作区标识幂等回读已有项，不重复创建 Agent/Key、不覆盖已有名册并补齐缺项；重复执行结果一致。
- **FR-004**: 凭据交付分离：开发与测试各自 Prompt/Key 可单独交付/复制；禁止在工作区或输出生成包含双 Agent Key 的合并凭据文件，日志/报告不输出明文 Key。
- **FR-005**: 项目页移除设备拓扑录入作为新项目启动路径，提供双 Agent 身份、Prompt/Key 分开复制和授权提示；旧项目旧视图兼容可读。
- **FR-006**: Key 取回需受控管理会话/授权，单次按 Agent 取回并记审计；换发/吊销与 `111-AR` 身份接口一致，旧 Key 失效且不影响另一 Agent。
- **FR-007**: 前端/技能/API 错误能区分未授权、服务不可达、Key 无效/吊销、跨项目与名册冲突；页面窄屏/键盘可完成复制和提示操作。
- **FR-008**: 补充初始化幂等、凭据分离、项目页/授权/换发吊销与旧项目兼容回归；不实现 114-AR 的②责任设计，不改写 117-AR 对象双状态字段。

## Edge Cases

- 初始化在创建第一个 Agent 后中断/超时：重跑先回读已建 Agent/Key 并只补剩余项，不产生重复 Agent 或重复 Key。
- 同一工作区对应多个项目或同名项目：必须明确项目 ID，不能误建同名项目、覆盖已有数据或复用错误项目 Key。
- 管理会话未授权/过期、浏览器刷新后无口令：Key 明文取回被拒绝，但已交付给 Agent 的 Key 仍可工作；授权不写 URL/localStorage/日志。
- 旧项目没有身份模型 Agent 记录时，项目页按兼容只读展示旧拓扑历史，不伪造默认新 Agent 或自动换发 Key。

## Success Criteria

- **SC-001**: 从空工作区走完四步能确认项目 ID、看板地址、已安装技能与双 Agent 独立 Prompt/Key；重跑不重复/不覆盖。
- **SC-002**: 工作区和输出中不存在合并双 Key 凭据文件；日志/审计无明文 Key。
- **SC-003**: 项目页可独立复制双 Prompt/Key，换发/吊销测试 Key 不影响开发 Key 且审计完整；旧项目兼容可读。
