# 任务清单：RULES_v2一致性审计P0第一批

- **需求**：096-AR
- **规格**：`specs/096-audit-p0-fixes/spec.md`
- **计划**：`specs/096-audit-p0-fixes/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.18）

- [x] T001 先写发布发现数校验失败回归，再实现统一计算值/关系读取并接入`version_release.py`/`delivery_flow.py`（覆盖场景：096-US1-AS1、096-US1-AS2、096-US1-AS3、096-US1-AS4）｜证据：`test_audit_p0_096.py`先红（发布非0/override/helper共3失败）后绿；`version_stage.found_bug_problem`+`effective_computed_value`；`version_release.py`/`delivery_flow.py`接入
- [x] T002 同步`test_board_consistency_083.py`发布条件夹具补`本版发现数==0`（覆盖场景：096-US1-AS1、096-US1-AS2）｜证据：夹具新增`本版发现`/`本版发现数`/`t-bug`，新增`test_gate_stays_false_when_version_has_found_bug`通过
- [x] T003 安装脚本补`tf-create-case`/`tf-bug-link-case`并同步13技能测试与内部脚本定位测试（覆盖场景：096-US2-AS1、096-US2-AS2）｜证据：`scripts/install-skills.sh` ALL 13；`test_installer_056.py`先红后绿；新增安装后`tf_register._bug_link_case_script/_create_case_script`定位测试
- [x] T004 重装`~/.minimax/skills`并核对13技能+`MANIFEST.sha256`（覆盖场景：096-US2-AS3）｜证据：`bash scripts/install-skills.sh ~/.minimax/skills`安装13技能、清退`tf-release-status`、`MANIFEST.sha256`存在且`sha256sum -c`通过
- [x] T005 跑后端全量测试并推进`v1.20.18`前四灯、更新报告台账（覆盖场景：096-US1-AS1、096-US2-AS3）｜证据：后端全量`798 passed`；第三灯`tf-dev-implement`通过、096-AR accepted；第四灯`tf-dev-check`通过、测试版本`v1.20.18test`；8090已部署`tableflow:1.20.18`（commit `ffbe7f5`，healthy）
