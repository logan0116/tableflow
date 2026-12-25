# Feature Specification: 为 todo-cli 的列表输出增加 --json

**Feature Branch**: `001-json-export`

**Status**: Draft

**Input**: 需求 001-AR：给 `todo list` 增加 `--json` 选项，输出机器可读的任务数组，同时保持现有纯文本输出不变。

## Clarifications

### Session 2026-12-22

- Q: `--json` 是否改变存储格式？ → A: 不改变，只改变 `list` 的 stdout 格式。
- Q: 空列表输出什么？ → A: `list --json` 输出 `[]` 且退出码为 0。
- Q: 非 ASCII 文本是否转义？ → A: 使用 UTF-8 直接输出（不转义中文），仍必须是合法 JSON。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 导出结构化任务列表 (Priority: P1)

调用方可以用 `todo list --json` 拿到可被 `json.loads` 解析的任务数组，每项包含 id、text、done 三个字段。

**Independent Test**: 添加两条任务后执行 `todo list --json`，stdout 可被 JSON 解析且字段与顺序正确。

**Acceptance Scenarios**:

1. **Given** 存储中有两条未完成任务，**When** 执行 `todo list --json`，**Then** stdout 是合法 JSON 数组，每项含 id、text、done，且顺序与添加顺序一致（FR-001、FR-002、FR-003）。（US1-AS1）
2. **Given** 存储中包含中文、双引号与换行的任务，**When** 执行 `todo list --json`，**Then** JSON 解析后文本与写入时完全一致，退出码为 0（FR-004）。（US1-AS2）
3. **Given** 存储为空或文件不存在，**When** 执行 `todo list --json`，**Then** stdout 为 `[]`，退出码为 0（FR-006）。（US1-AS3）

### User Story 2 - 保持旧输出与拒绝非法参数 (Priority: P1)

不用 `--json` 的现有调用方仍得到原来的纯文本格式；不支持的参数明确报错，不产生半截 JSON。

**Independent Test**: 不带参数执行 `todo list` 得到原格式；带多余参数执行 `todo list --json extra` 返回退出码 2 且 stderr 有说明。

**Acceptance Scenarios**:

1. **Given** 存储中有一条任务，**When** 执行 `todo list`（不带 `--json`），**Then** stdout 与原纯文本格式完全一致（FR-005）。（US2-AS1）
2. **Given** 任意存储，**When** 执行 `todo list --json extra` 或未知选项，**Then** 退出码为 2，stderr 说明不支持该参数，stdout 不输出 JSON（FR-007）。（US2-AS2）

## Requirements *(mandatory)*

- **FR-001**: `todo list` MUST 接受唯一的可选参数 `--json`；其他参数按非法参数处理。
- **FR-002**: `--json` 模式下 MUST 输出 JSON 数组，每项 MUST 含 `id`、`text`、`done` 三个字段。
- **FR-003**: JSON 数组顺序 MUST 与任务存储顺序一致。
- **FR-004**: 非 ASCII 文本 MUST 原样保留；输出 MUST 为合法 JSON。
- **FR-005**: 不带 `--json` 的 `todo list` MUST 保持现有纯文本输出（含空列表的 `(empty)`）。
- **FR-006**: 空列表或存储文件不存在时，`list --json` MUST 输出 `[]` 且退出码 0。
- **FR-007**: 非法参数 MUST 返回非零退出码（2），stderr 给出说明，stdout MUST NOT 出现部分 JSON。

## Edge Cases

- 任务文本包含双引号、反斜杠、换行等 JSON 特殊字符时仍能 round-trip。
- 任务文本包含中文或 emoji 时不转义、不截断。
- 存储文件不存在与空数组文件两种空状态输出一致。
- `list --json` 后追加多余位置参数必须拒绝，而不是静默忽略。
- 既有 `add`、`done`、纯文本 `list` 行为不受影响。

## Success Criteria

- `todo list --json` 输出可被 `json.loads` 解析，字段与顺序正确。
- 纯文本输出格式与改造前逐字符一致。
- 非法参数返回退出码 2，且无 stdout 污染。
