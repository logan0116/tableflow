# Feature Specification: 发布产git tag与GitHub Release、关闭过程稿

**Feature Branch**: `092-release-close`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.13 场景12：`tf-release`发布不再构建软件包/镜像，改为git tag + GitHub Release + 看板；关闭版本=发布状态dropped+关闭理由/关闭时间；发布成功自动清空版本号更低的planned未封版过程稿；支持`--close`/`--close-drafts`。

## 范围

- 发布：`tf-release --version X --apply`保留发布条件`六节点全部done + 本版发现数=0`、三处版本号一致、工作树干净；确保git tag并推送origin、创建GitHub Release、写`发布状态=released`/`发布时间`；**不构建软件包/镜像、不部署**。
- 关闭：版本表新增`关闭理由`/`关闭时间`；关闭=`发布状态=dropped`+理由+时间，不删行、不改六灯/范围/用例/run/证据；`released`/已封版不可关闭；`planned`未封版可关闭；`dropped`重复关闭幂等。
- 批量清空过程稿：`--close-drafts --reason ... [--before X] [--apply]`关闭planned未封版过程稿；发布成功时自动关闭版本号低于发布版本、其它planned未封版过程稿（方案A）；更高未来版本不动。
- 入口全部在`tf-release`；关闭不构建/不打tag/不创建Release。
- 场景13（拆分/解除关联/退回第2灯）单独后续版本，不在本版。

## User Scenarios & Testing

### User Story 1 - 发布产git tag与GitHub Release (Priority: P1)

1. **Given** 发布条件成立、版本号一致、工作树干净，**When** `tf-release --version X --apply`，**Then** 创建/校验本地tag、推送origin、创建GitHub Release、看板写released/发布时间
2. **Given** 本地或远端tag已存在，**When** 发布，**Then** 校验指向HEAD；不一致拒绝；GitHub Release已存在则跳过
3. **Given** 发布执行，**When** 完成，**Then** 不构建Docker镜像/软件包、不调用部署；版本号/干净树/发布条件校验保持
4. **Given** 发布条件不成立或版本已dropped，**When** `--apply`，**Then** 拒绝且不创建tag/Release

### User Story 2 - 关闭单个版本 (Priority: P1)

1. **Given** `planned`未封版版本，**When** `tf-release --version X --close --reason ... --apply`，**Then** 写`发布状态=dropped`、关闭理由、关闭时间；六灯/范围/用例/run保留
2. **Given** 已发布或已封版版本，**When** `--close`，**Then** 拒绝；`dropped`重复关闭幂等；缺`--reason`拒绝
3. **Given** 未带`--apply`或`--dry-run`，**When** `--close`，**Then** 只预览不写

### User Story 3 - 批量清空过程稿与发布自动收敛 (Priority: P1)

1. **Given** 多个`planned`未封版过程稿，**When** `tf-release --close-drafts --reason ... --before X --apply`，**Then** 将低于X的planned未封版版本置dropped并写理由/时间；已封版跳过；更高版本不动
2. **Given** 发布目标版本`--apply`成功，**When** 发布完成，**Then** 自动关闭版本号更低、其它planned未封版过程稿；更高版本/已发布/已封版不动
3. **Given** 版本表缺`关闭理由`/`关闭时间`字段，**When** 关闭，**Then** 仅写dropped并报告字段缺失（旧项目容错）；新字段由模板/迁移092补齐
4. **Given** 关闭无`--reason`或`--close-drafts`与`--version`同用，**When** 执行，**Then** 拒绝

## Functional Requirements

- **FR-001**: `tf-release --apply`发布MUST打/校验git tag并推送origin、创建/校验GitHub Release、写`released`/`发布时间`；MUST NOT构建软件包/镜像、MUST NOT部署。
- **FR-002**: 发布MUST保持：发布条件`六节点全done + 本版发现数=0`、三处版本号一致、工作树干净；不成立拒绝且零写入。
- **FR-003**: 版本表MUST新增`关闭理由`/`关闭时间`（模板、board@5契约、迁移092）；置`dropped`时若字段存在MUST要求理由与时间；已封版版本MUST拒绝关闭；`released`冻结不可改。
- **FR-004**: `tf-release --close --version X --reason ...`默认预览，`--apply`写`dropped`+关闭理由/时间；不删行、不改六灯/范围/用例/run；`dropped`重复关闭幂等；`released`/已封版拒绝；缺理由拒绝。
- **FR-005**: `tf-release --close-drafts --reason ... [--before X] [--apply]`关闭planned未封版过程稿；`--before`限定版本号低于X；已封版跳过；`--close-drafts`不与`--version`同用；缺理由拒绝。
- **FR-006**: 发布成功（`--apply`）MUST自动关闭版本号低于发布版本、其它planned未封版过程稿，理由记录发布收敛；版本号更高/已发布/已封版不动；已发布重放时也执行过程稿清理。
- **FR-007**: 关闭不构建软件包/镜像、不打tag/不创建GitHub Release；关闭失败/字段缺失报告清晰。
- **FR-008**: 规则P27、技能说明、规格/计划/任务/台账同步；092-AR与v1.20.13登记到8090（第一灯），不部署；`tableflow2`迁移关闭字段。

## Edge Cases

- 远端tag存在但指向非HEAD：拒绝发布，避免覆盖历史。
- GitHub Release已存在：跳过创建，仍写看板released（若门禁满足）。
- tag/Release已创建但看板写failed：重试时tag/Release幂等校验；已released重放执行过程稿清理。
- 过程稿中存在已封版版本：跳过并报告`drafts_skipped`，不视为失败。
- `--close-drafts`不传`--before`：关闭全部planned未封版过程稿；发布自动关闭只关更低版本。
- 旧项目缺关闭字段：仅写dropped并提示迁移，不阻断；新模板/迁移092补齐后强制理由/时间。
- `--close`与`--close-drafts`同用拒绝；`--version`与`--close-drafts`同用拒绝。

## Success Criteria

- **SC-001**: 发布只产git tag + GitHub Release + 看板released/发布时间；不构建软件包/镜像、不部署。
- **SC-002**: 关闭单个/批量过程稿为dropped并留理由/时间；released/已封版拒绝；六灯与证据保留。
- **SC-003**: 发布成功自动清空更低planned未封版过程稿；更高版本不动。
- **SC-004**: 模板/契约/迁移/校验/规则/文档/测试同步；092-AR/v1.20.13登记到8090。

## Deferred Rules

- 场景13：需求拆分/解除关联+退回第2灯（后续单独版本）。
- 场景2延后项：bug默认发现版本/最后一灯转红/版本废弃（单独一版）。
- 旧项目全量迁移；8090新镜像部署（新模板/后端关闭校验）。
