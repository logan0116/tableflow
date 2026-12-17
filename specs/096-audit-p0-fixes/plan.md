# 实现计划：RULES_v2一致性审计P0第一批

- **需求**：096-AR
- **规格**：`specs/096-audit-p0-fixes/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.18）

## 实现项

### US1 发布发现数校验（P1）

- 覆盖场景：096-US1-AS1、096-US1-AS2、096-US1-AS3、096-US1-AS4
- 实现要点：`version_stage.py`新增读取`computed_values`有效值及`本版发现`关系的统一辅助；`version_release.py`与`delivery_flow.py`复用；`test_board_consistency_083.py`夹具补`本版发现数==0`门禁；新增失败先行的回归测试。
- 验证：`backend/tests/test_audit_p0_096.py`（发现数非0拒绝、发现数0发布、override、关系非空、交付路径）。

### US2 安装脚本与技能层（P1）

- 覆盖场景：096-US2-AS1、096-US2-AS2、096-US2-AS3
- 实现要点：`scripts/install-skills.sh`的`ALL`补`tf-create-case`/`tf-bug-link-case`；`test_installer_056.py`同步13个并验证`tf-register`内部脚本定位；重装`~/.minimax/skills`并核对manifest。
- 验证：安装器测试、`test_audit_p0_096.py`安装端到端测试、目录/manifest核对。

## 验证

- 后端全量：`798 passed`（`tf-dev-implement`执行）。
- 安装层：`bash scripts/install-skills.sh ~/.minimax/skills`后13目录+manifest核对。
- 版本：`v1.20.18` / 096-AR 前四灯。
