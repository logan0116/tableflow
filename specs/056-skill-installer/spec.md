# Feature Specification: 技能一键安装脚本

**Feature Branch**: `056-skill-installer`
**Created**: 2026-12-01
**Status**: Accepted

## 背景与问题证据

同事装技能要逐个复制目录，九个目录加一个已弃用的文档目录，装一次要重复十遍，升级也要重复十遍。这是当前最直接的摩擦。

参照 speckit 的安装方式：技能以目录为单位落盘，一次命令把一批目录放进技能目录即可。我们缺的只是一个这样的命令，以及九个独立技能目录本身——v1.1.4 把它们合并成了一个包，斜杠命令随之收敛为一个。

合并包与「九个独立命令」的需求相反，需要恢复到九个独立目录，并提供一个安装脚本。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 一条命令装齐九个技能 (Priority: P1)

执行一次安装脚本并给出目标目录，九个技能目录全部落到该目录下，每个都有自己的 `SKILL.md` 与脚本。

**Why this priority**: 这是本需求的核心动机，装一次就够。

**Independent Test**: 指定一个空目录执行安装，检查目录下出现九个技能目录，每个都有 `SKILL.md`。

**Acceptance Scenarios**:

1. **Given** 一个空的目标目录，**When** 执行安装脚本并传入该目录，**Then** 目录下出现九个技能目录
2. **Given** 安装完成，**When** 查看任意一个技能目录，**Then** 存在 `SKILL.md` 与该技能的脚本
3. **Given** 未给出目标目录，**When** 执行安装脚本，**Then** 打印用法并以非零退出码结束

### User Story 2 - 安装目录由使用者决定 (Priority: P1)

安装位置不写死：可以装到用户级技能目录，也可以装到某个项目的技能目录，由调用者传参决定。

**Why this priority**: 技能的使用范围不同，装到用户级与项目级各有场景，脚本不该替人决定。

**Independent Test**: 分别装到两个不同目录，各自都能用。

**Acceptance Scenarios**:

1. **Given** 调用者传入用户级技能目录，**When** 执行安装，**Then** 技能落在该目录
2. **Given** 调用者传入项目级技能目录，**When** 执行安装，**Then** 技能落在该目录
3. **Given** 目标目录不存在，**When** 执行安装，**Then** 脚本创建该目录而不是报错退出

### User Story 3 - 重复安装等于升级 (Priority: P1)

已经装过的情况下再次执行安装，文件被覆盖为新版本，不产生重复目录、不残留缓存。

**Why this priority**: 升级路径要和首次安装一样简单，否则升级会退回到手工复制。

**Independent Test**: 连续执行两次安装，目录数量不变，文件内容为最新。

**Acceptance Scenarios**:

1. **Given** 目标目录已装过旧版本，**When** 再次执行安装，**Then** 文件被覆盖为当前版本
2. **Given** 源目录含 `__pycache__`，**When** 执行安装，**Then** 目标目录不出现缓存文件
3. **Given** 安装完成，**When** 重复执行安装，**Then** 目录数量与首次一致

### Edge Cases

- 目标目录里已有同名技能但属于其他人维护：覆盖前提示，避免悄悄替换
- 目标路径含空格或中文：引号处理正确
- 仓库里缺少某个技能目录：安装脚本报告缺失项而不是静默跳过
- 只装单个技能：脚本支持可选参数只装指定的几个

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 仓库 MUST 恢复九个独立技能目录，各自带 `SKILL.md` 与脚本
- **FR-002**: 安装脚本 MUST 一次安装全部九个技能，无需逐个执行
- **FR-003**: 安装目标 MUST 由调用者通过参数指定，脚本 MUST NOT 写死默认路径
- **FR-004**: 目标目录不存在时脚本 MUST 自动创建
- **FR-005**: 重复安装 MUST 覆盖旧文件，不产生重复目录
- **FR-006**: 安装结果 MUST NOT 包含 `__pycache__`、`.pyc` 等缓存
- **FR-007**: 合并包 `skills/tableflow` MUST 被移除，避免两套入口并存
- **FR-008**: 安装脚本 MUST 在完成时列出已安装的技能名与目标路径

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 一条命令装出九个技能目录，每个都有 `SKILL.md`
- **SC-002**: 连续执行两次，目录数量不变且内容为最新
- **SC-003**: 安装结果不含缓存文件

## Key Entities

- **技能目录**：九个独立单元，各自带 `SKILL.md`
- **安装脚本**：`scripts/install-skills.sh`，接收目标目录参数

## DEP-12-BR 增补（v1.7.0）

- 技能清单新增可独立安装的 `tf-init`，在同一入口下提供 `project`、`version` 两个初始化动作（另有演示收件 `drill` 子命令）；只读预览默认，写入需显式 `--apply`。
- 安装器支持十技能全装与按名单装；`_tf_common.py` 副本保持 10 份一致。

## DEP-13-BR 增补（v1.8.0）

- 技能清单在 `tf-init` 基础上新增独立技能 `tf-work`（共 11 个），支持按需单装（`install-skills.sh <目标> tf-work`）与全量安装；11 份 `scripts/_tf_common.py` 保持同一摘要。
- 安装器生成 `MANIFEST.sha256` 脚本摘要清单（相对路径与 SHA-256），可用清单核验已安装技能文件；安装输出列出技能名、目标路径与清单位置。
