# Feature Specification: 本版发现非空时版本处置补全

**Feature Branch**: `DEP-25-BR-found-bug-disposal`

**Created**: 2026-12-21

**Status**: Implemented（v1.23.21 开发实现，待测试 Agent 独立测试验收）

**Input**: 依赖需求 `DEP-25-BR`（关联 `094-AR` / `specs/094-bug-default-version`）：补全“版本已完成（或⑥未完成）后登记新 bug”的版本处置，与 test-check 失败登记口径统一。

## User Scenarios & Testing

### User Story 1 - 新 bug 命中本版发现即统一处置 (Priority: P1)

1. **Given** 版本六灯全 done、planned、发布条件 true，**When** 通过 tf-register 登记新 bug 指向该版，**Then** 确认单展示 `version_effect`，登记后⑥测试验收=failed、发布状态=dropped、关闭理由/关闭时间写入、发布条件=false，其余五灯/范围/清单/run/测试版本号/缺陷关联/历史保留
2. **Given** ⑥为 todo/doing/failed，**When** 先登记新 bug 使本版发现非空，**Then** 版本同步转⑥failed+发布状态dropped并写关闭理由/时间；后续 tf-test-check 或通用/受管写尝试⑥done 被拒绝
3. **Given** 测试验收失败（存在失败 run/历史），**When** 登记失败用例新 bug，**Then** 保留⑥failed 与失败 run 历史，版本转 dropped 并写关闭理由/时间，不覆盖首次失败证据

### User Story 2 - 幂等、生命周期兼容与门禁统一 (Priority: P1)

1. **Given** planned/sealed/released 且⑥done 的版本，**When** 登记新 bug，**Then** 均按规则转⑥failed+dropped，保留发布时间/交付记录/封存原件，released→planned 仍禁止
2. **Given** 已 dropped 但⑥仍 done 的版本，**When** 处置/重放，**Then** 仅补⑥failed 与缺失关闭字段，已有理由/时间不改写，重复/同批多 bug 命中同版只处置一次
3. **Given** 本版发现非空版本，**When** 通用写/受管写尝试⑥done、发布预检/发布、普通关闭/--close-drafts，**Then** 统一拒绝且不可绕过（不得删空本版发现或把本版发现 bug 挂入关联的已知 bug）
4. **Given** 旧契约缺「本版发现」或关闭字段，**When** 登记 bug，**Then** 保持 094 兼容且安全跳过缺失字段，不崩溃、不误写

### User Story 3 - 登记原子性、失败恢复与技能/规则同步 (Priority: P1)

1. **Given** 登记后版本处置步骤失败或确认号过期，**When** 重试/重放，**Then** 版本处置字段成套变化、无半成品，只补未完成步骤，不撤销已登记 bug/用例关联，不重复改写关闭时间/历史
2. **Given** 规则/契约/技能/文档，**When** 实施完成，**Then** P30/R-REL-007/008、R-TEST-003/006、R-REG-002/003、R-VER-010、R-BUG-011、board@8 契约、tf-register/tf-release/tf-test-check 技能与 RULES.md 同步，静态检查与既有回归通过

## Functional Requirements

- **FR-001**: 只要版本「本版发现」非空，无论登记前⑥为 done/todo/doing/failed，⑥不得为 done，版本 MUST 转 `测试验收=failed`、`发布状态=dropped`、写`关闭理由`/`关闭时间`、`alive=false`、`发布条件=false`。
- **FR-002**: 版本处置 MUST 由 tf-register 内部调用 tf-release --drop-for-bug / 后端 bug-found 领域动作完成；后端在同一事务复核本版发现并成套写入字段，保留其余五灯/范围/清单/run/测试版本号/缺陷关联/交付与历史。
- **FR-003**: planned/sealed/released/已 dropped 版本语义一致；已 dropped 但⑥done 仅补⑥failed 与缺失关闭字段；重复请求、同批多 bug 同版只处置一次且不改写首次关闭时间/历史；released→planned 仍禁止。
- **FR-004**: 本版发现非空时，通用 PATCH/受管写置⑥done、tf-test-check 写⑥done、发布预检/正式发布、普通关闭/--close-drafts 统一拒绝且不可绕过；不得删空本版发现或把本版发现 bug 挂入关联的已知bug。
- **FR-005**: tf-register 确认单展示 version_effect 并绑定版本行基线；版本状态变化后旧确认号失效；登记分步失败恢复只补未完成步骤。
- **FR-006**: 旧契约缺「本版发现」字段保留 094 兼容语义；缺关闭字段安全跳过；不误写、不崩溃。
- **FR-007**: 规则/契约/文档/技能/MANIFEST/回归测试同步；不改测试用例（DEP-25-BR-C01~C08）或第二灯；不发布、不部署。

## Edge Cases

- 同批多 bug 命中同一版本只调用一次版本处置；后续追加同版 bug 幂等跳过已处置版本。
- 已发布/封版版本缺陷处置保留发布事实与交付；不得改回 planned。
- 旧契约缺本版发现字段且⑥非 done 不触发；缺关闭字段时跳过对应字段写入。
- 并发/重复登记先取得写锁再读版本行，保证关闭时间与业务历史只写一次。

## Success Criteria

- **SC-001**: C01~C08 八条测试用例覆盖的后端/技能/规则/门禁场景均有对应回归测试并通过。
- **SC-002**: 后端全量 pytest、ruff、契约/漂移/规则/技能字段检查、前端测试构建全部通过，既有 094/098/100/134 等回归不回退、未删除/弱化断言。
