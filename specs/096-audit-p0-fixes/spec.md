# Feature Specification: RULES_v2一致性审计P0第一批（发布发现数校验与技能安装层）

**Feature Branch**: `096-audit-p0-fixes`

**Created**: 2026-12-18

**Status**: Draft

**Input**: `docs/RULES_v2-consistency-audit.md` 的P0-1（A1发布命令本版发现数校验失效）与P0-2/P0-3（A2已安装技能层过期、A3安装脚本缺两个用例技能）；不包含需用户决策的A4/A5/A6/A7/A8。

## 范围

- A1：发布领域命令与交付发布路径读取`本版发现数`计算字段的有效值（override优先，同读侧口径），并同时检查`本版发现`关系；本版发现数非0或关系非空时拒绝发布，版本保持`planned`。
- A2/A3：`scripts/install-skills.sh`的`ALL`补齐`tf-create-case`、`tf-bug-link-case`共13个技能；安装测试同步13个并验证安装后`tf-register`能找到内部用例脚本；重装`~/.minimax/skills`并核对`MANIFEST.sha256`。
- 同步修正`test_board_consistency_083.py`发布条件夹具（补`本版发现数==0`）；不改需决策的旅程/权限/闸门口径。
- 不触碰155/118；不改变业务表字段语义。

## User Scenarios & Testing

### User Story 1 - 发布命令拒绝本版发现数非0的版本 (Priority: P1)

1. **Given** 版本六灯均`done`、`本版发现数`计算值为1（或`本版发现`关系非空），**When** 调用`POST /api/agent/projects/{p}/versions/{v}/release`，**Then** 返回400/409拒绝且`发布状态`仍为`planned`
2. **Given** 版本六灯均`done`、`本版发现数`为0且`本版发现`为空，**When** 调用发布命令，**Then** 发布成功，`发布状态=released`
3. **Given** `本版发现数`计算值来自`computed_values`且存在override，**When** 发布命令读取，**Then** 按override优先的有效值与关系共同判定，任一非0即拒绝
4. **Given** 交付发布路径读取同一版本，**When** `本版发现数`非0，**Then** 使用与发布命令相同的有效值判定并拒绝

### User Story 2 - 安装脚本覆盖全部13个技能并可发现内部脚本 (Priority: P1)

1. **Given** 安装到新目录，**When** 执行`scripts/install-skills.sh <target>`，**Then** 安装13个技能目录（含`tf-create-case`、`tf-bug-link-case`），清退`tf-release-status`，生成`MANIFEST.sha256`
2. **Given** 已安装目录，**When** 使用`TF_SKILLS_DIR=<target>`运行`tf-register`内部脚本定位，**Then** 能找到`tf-bug-link-case`与`tf-create-case`脚本
3. **Given** 正式安装目录`~/.minimax/skills`，**When** 执行重装并核对，**Then** 目录为13个技能、无`tf-release-status`、`MANIFEST.sha256`与仓库`skills/`一致

## Functional Requirements

- **FR-001**: 发布领域命令`version_release.py`MUST读取`computed_values`中`本版发现数`的有效值（`override_value`优先，为空取`value`，JSON解码），并按读侧同口径判定；MUST同时检查`本版发现`关系非空。
- **FR-002**: `本版发现数`有效值非0或`本版发现`关系非空时，发布命令MUST拒绝且不得把`发布状态`改为`released`。
- **FR-003**: `delivery_flow.py`的发布前校验MUST复用同一有效值/关系判定，不得只读`row_records.data`。
- **FR-004**: `scripts/install-skills.sh`的`ALL`MUST包含`tf-create-case`与`tf-bug-link-case`（总计13个）；安装输出与`MANIFEST.sha256`MUST覆盖这13个技能。
- **FR-005**: `backend/tests/test_installer_056.py`MUST同步期望13个技能，并验证安装后`tf-register`能找到内部脚本；保留清退`tf-release-status`与排除缓存测试。
- **FR-006**: 已安装目录`~/.minimax/skills`MUST重装为13个技能且`MANIFEST.sha256`可核对；`test_board_consistency_083.py`发布条件夹具MUST包含`本版发现数==0`。

## Edge Cases

- `computed_values`无该行但`本版发现`关系非空：按发现缺陷拒绝发布。
- `本版发现数`有效值为字符串`"0"`或数字`0`：视为0；为`"1"`/1：拒绝。
- `computed_values`的`override_value`与`value`不一致：override优先；但`本版发现`关系非空仍拒绝。
- 安装到已有旧目录：清退`tf-release-status`、覆盖旧技能、不保留`__pycache__`/`.pyc`；子集安装只装指定技能并生成对应manifest。

## Success Criteria

- **SC-001**: 有本版发现缺陷时发布命令与交付发布路径均拒绝，版本状态不变；无发现时正常发布。
- **SC-002**: 安装器安装13个技能且`MANIFEST.sha256`可核验；重装`~/.minimax/skills`后无旧代际残留。
- **SC-003**: 新增回归测试先失败后通过；后端全量测试通过。
