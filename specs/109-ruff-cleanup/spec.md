# Feature Specification: 清理后端全仓库 ruff 存量告警

**Feature Branch**: `109-ruff-cleanup`

**Created**: 2026-12-20

**Status**: Draft

**Input**: 规则一致性审计收尾⑤：清理后端全仓库 `ruff check .` 的存量告警（约 80 条），不改变业务行为，保持全量测试通过。

## User Scenarios & Testing

### User Story 1 - 后端 ruff 告警清零 (Priority: P1)

作为维护者，我希望后端 `ruff check .` 不再报告存量告警，同时不通过宽松忽略规则掩盖问题。

**Independent Test**: 在 `backend` 目录运行 `.venv/bin/ruff check .`，确认退出码为 0，并检查代码改动未引入大范围 `noqa`/排除配置。

**Acceptance Scenarios**:

1. **Given** 清理前的 ruff 告警基线（约 80 条），**When** 执行清理后运行 `ruff check .`，**Then** 告警数为 0 且退出码为 0
2. **Given** 规则触发原因是未使用导入、可简化代码或风格问题，**When** 修复代码，**Then** 以最小等价改动消除告警，不新增宽泛 `ignore` 或文件排除
3. **Given** 存在无法用等价安全改动消除的告警，**When** 保留 `noqa`，**Then** 必须限定到具体规则和原因且经测试验证，不能批量屏蔽
4. **Given** 清理包含测试文件，**When** 检查 `git diff`，**Then** 不得删除或跳过测试来换取告警清零

### User Story 2 - 清理不改变业务行为并保持质量门禁通过 (Priority: P1)

作为维护者，我需要确认 ruff 清理只是等价重构，所有既有行为与质量检查保持不变。

**Independent Test**: 运行后端全量测试及相关规则/契约检查，核对通过；检查改动未改变运行时输出。

**Acceptance Scenarios**:

1. **Given** 清理完成，**When** 运行后端全量 pytest，**Then** 全部测试通过且数量不少于清理前基线
2. **Given** 清理完成，**When** 运行 `check_rules.py`、`build_rules_doc.py --check`、`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`，**Then** 全部通过
3. **Given** 代码改动涉及后端实现，**When** 检查公开接口与错误语义，**Then** 不改变既有 API 行为、返回三态或业务规则

## Functional Requirements

- **FR-001**: 在 `backend` 目录运行 `.venv/bin/ruff check .` 返回退出码 0，无剩余告警。
- **FR-002**: 优先采用等价、最小化的代码修复；禁止新增全局 `ignore`、目录排除或批量 `noqa` 规避告警。
- **FR-003**: 若必须保留单条 `noqa`，需写明具体规则编号与原因，并有测试或等价性说明。
- **FR-004**: 不改变业务行为、API 契约、错误语义和技能接口；不删除、跳过或弱化测试断言。
- **FR-005**: 后端全量 pytest 通过且测试数量不少于清理前基线，并运行规则、契约、文档与技能字段检查。
- **FR-006**: 记录清理前后 ruff 告警数量与验证结果，提交时按代码改动一并提交；不混入无关功能变更。

## Edge Cases

- 自动修复可能改变代码格式或语义时，必须人工复核并跑相关测试，不使用 `--unsafe-fixes` 掩盖差异。
- 测试夹具中的未使用变量/导入清理不得改变测试前置条件或被断言的副作用。
- 兼容旧 board/protocol 的代码路径即使当前少用，也不能因清理而被删除或改写行为。
- 若某告警修复需要修改公共函数签名，应通过等价 wrapper 或保持兼容，不得破坏调用方。

## Success Criteria

- **SC-001**: `backend/.venv/bin/ruff check .` 退出码为 0，告警 0 条。
- **SC-002**: 后端全量测试通过且数量不少于清理前基线，五类规则/契约检查全部通过。
- **SC-003**: 改动 diff 中无新增全局 lint 忽略、无测试删除或跳过、无业务行为改变。
