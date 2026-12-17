# Feature Specification: tf-register bug登记内部调用用例能力

**Feature Branch**: `086-register-bug-case`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.7。修复`tf-register`的bug登记设计缺陷：不再直接写`bug.关联用例`；内部调用`tf-bug-link-case`（已有用例）和`tf-create-case`（用户自建bug验证用例）；确认单不展示用例；不新增`new_cases`字段。用例资产与版本解耦（085已修正）。

## 范围

本版只修`tf-register`的bug登记链路：

- `tf-register`不再直接写`bug.关联用例`；bug登记/追加中的`cases`（已有用例编号）由内部调用`tf-bug-link-case`写入；确认单不展示用例。
- 用户自建bug（`source=manual`）：登记bug后，按`tf-create-case`技能说明内部创建验证用例（`来源bug`指向该bug），再内部调用`tf-bug-link-case`挂到`bug.关联用例`；不新增`new_cases`输入字段、不预览用例。
- test-check发现bug（`source=test`）：不创建用例；复用已有用例，只内部调用`tf-bug-link-case`写`bug.关联用例`；用例原有来源字段不变。
- 已有bug追加：证据/关联规格按原方式写入；`cases`仍走内部`tf-bug-link-case`。
- `tf-register`内部调用视为skill组合，不跨包import；`tf-register`不把“目标版本”塞进bug登记；bug登记只写`发现版本号`。

**不在本版**：

- 版本与用例关联、run创建、第四灯后冻结版本清单（1.20.8 `tf-test-plan`）。
- `tf-test-check`自己的登记流程重构（如仍自查，本版只保证`tf-register`的bug链路；后续按调用关系收敛）。
- 新增bug“目标版本”字段、发现版本默认归属/转红/废弃。
- 用例内容进入确认单、新增`new_cases`字段。

## User Scenarios & Testing

### User Story 1 - tf-register不再直接写bug.关联用例 (Priority: P1)

bug登记/追加确认单只展示登记字段；已有用例关联由内部调用`tf-bug-link-case`完成，不进入确认单。

1. **Given** test来源bug登记带已有用例`cases`，**When** 生成确认单，**Then** 确认单不含`cases`字段；`--apply --confirm`后bug写入，`bug.关联用例`包含这些已有用例
2. **Given** manual来源bug登记带已有用例`cases`，**When** 确认后写入，**Then** bug写入且已有用例被关联，未创建新用例
3. **Given** 现有bug追加证据并带新`cases`，**When** 确认后写入，**Then** 证据/关联规格追加，`bug.关联用例`通过内部调用补齐
4. **Given** bug登记`cases`含不存在的用例号，**When** 预览，**Then** 预检失败，bug与关联均不写
5. **Given** 项目没有`关联用例`字段或缺少`tf-bug-link-case`脚本，**When** 带`cases`登记，**Then** 预检明确拒绝，不写bug

### User Story 2 - manual自建bug内部创建验证用例 (Priority: P1)

用户自建bug需要验证用例时，tf-register内部按create-case说明创建用例（来源bug），再内部调用bug-link-case关联；不新增输入字段。

1. **Given** manual来源bug登记完成，**When** 执行tf-register的bug用例内部流程，**Then** 按`tf-create-case`说明创建一条来源为`来源bug`的验证用例；不进入确认单
2. **Given** manual bug的验证用例已创建，**When** 执行bug用例关联，**Then** `case.来源bug`与`bug.关联用例`双向指向；不修改bug其他字段
3. **Given** 同一manual bug重复提交用例创建/关联，**When** 使用已有编号或重复关联，**Then** 幂等，不产生重复用例/重复关联项
4. **Given** 用户确认单请求预览，**When** 查看manual bug确认单，**Then** 不出现新用例内容/`new_cases`字段；确认后用例创建不二次确认

### User Story 3 - test-check bug复用已有用例、不创建 (Priority: P1)

test-check发现的bug复用已有规格用例；只写`bug.关联用例`，不改用例来源，不创建用例。

1. **Given** test来源bug带已有规格用例，**When** 登记并关联，**Then** 不创建新case；已有case的`来源独立需求`/`来源依赖需求`/`来源bug`均不变；`bug.关联用例`包含该用例
2. **Given** test来源bug不带用例，**When** 登记，**Then** 只写bug；不创建case、不自动补用例
3. **Given** 版本第四灯已绿、处于测试阶段，**When** 登记test bug并关联已有用例，**Then** 允许；不写版本、不建run
4. **Given** 关联用例已被多个bug复用，**When** 再关联到新bug，**Then** 允许；不修改case行
5. **Given** bug登记没有“目标版本”输入，**When** 登记，**Then** 只写`发现版本号`；不要求bug挂到`版本.关联的已知bug`

## Functional Requirements

- **FR-001**: `tf-register`MUST NOT直接写`bug.关联用例`；所有已有用例关联MUST内部调用独立skill `tf-bug-link-case`完成。
- **FR-002**: `tf-register`MUST NOT在确认单中展示用例（`cases`/新用例预览）；MUST NOT新增`new_cases`输入字段。
- **FR-003**: bug登记/追加的`cases`只接受已存在用例编号；预览阶段MUST校验`关联用例`字段、用例存在和`tf-bug-link-case`技能可用，失败时不写任何行且不关联。
- **FR-004**: test来源bugMUST只复用已有用例，不创建case；已有case的来源字段与内容MUST保持不变；`bug.关联用例`由内部`tf-bug-link-case`追加。
- **FR-005**: manual来源bugMUST按`tf-create-case`技能说明内部创建验证用例（`来源bug`），再内部调用`tf-bug-link-case`关联；创建用例不走确认单、不写版本/run。
- **FR-006**: `tf-register`内部调用`tf-bug-link-case`按独立skill方式执行（子进程/技能调用），MUST NOT跨包import其脚本。
- **FR-007**: 内部关联失败时MUST明确报告；bug写入成功而关联失败MUST可回读核对并补链；重复关联MUST幂等。
- **FR-008**: `tf-register`MUST不新增/不修改bug的“目标版本”字段；bug登记只写`发现版本号`；不写版本关系、不建run。
- **FR-009**: `tf-register`的`build_plan`/`apply_plan`子函数调用MUST同样走内部关联，保证`tf-dev-plan`等其他调用方不绕过`tf-bug-link-case`。
- **FR-010**: 1.20.7 MUST NOT实现版本与用例关联、版本清单冻结或run创建（1.20.8）。

## Edge Cases

- `cases`为空：不调用`tf-bug-link-case`，不展示用例确认项。
- `cases`含已关联用例：预检通过，内部调用幂等，不报错、不重复追加。
- `cases`含不存在用例：预览失败，bug不写、关联不写。
- 现有bug追加只有新`cases`、证据无变化：仍允许通过内部关联补齐；无任何写入变化时拒绝。
- 缺少`关联用例`字段或找不到`tf-bug-link-case`脚本：带`cases`的预览拒绝；不带`cases`的bug登记不受影响。
- 内部关联失败：bug已写入，报告失败并给出补链信息；不把失败伪装成成功。
- 用例来源为独立需求/依赖需求且被test bug复用时：保留原来源，不写`来源bug`。
- manual bug的验证用例创建时若发现版本已四灯绿/未挂任何版本：create-case已与版本解耦，不阻止创建；版本清单冻结由1.20.8处理。

## Success Criteria

- **SC-001**: `tf-register`带`cases`的bug登记/追加不再直接写`bug.关联用例`，而由内部`tf-bug-link-case`完成；确认单无`cases`。
- **SC-002**: test bug只复用已有用例、不创建、不改来源；manual bug可内部创建`来源bug`用例并双向关联。
- **SC-003**: 预览预检失败零写入；内部调用失败可识别；重复关联幂等。
- **SC-004**: 无`new_cases`字段、无目标版本字段、无版本/run写入。
- **SC-005**: 规格/计划/任务、技能说明、测试、规则与文档同步。

## Deferred Rules

- 1.20.8：`tf-test-plan`版本与用例关联、run创建、第四灯后版本清单冻结。
- `tf-test-check`自身登记流程的调用方收敛（如果仍独立实现，后续统一）。
- bug默认发现版本归属/最后一灯转红/版本废弃（T-07/V-11）。

## Key Entities

缺陷、测试用例、来源独立需求/来源依赖需求/来源bug、`bug.关联用例`、`tf-register`、`tf-create-case`、`tf-bug-link-case`、确认单、内部调用。
