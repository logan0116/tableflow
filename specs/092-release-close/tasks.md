# 任务清单：发布产git tag与GitHub Release、关闭过程稿

- **需求**：092-AR
- **规格**：`specs/092-release-close/spec.md`
- **计划**：`specs/092-release-close/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.13）

- [x] T001 版本表新增`关闭理由`/`关闭时间`：模板、board@5契约、迁移092、后端置dropped校验（理由/时间/已封版拒绝）（覆盖场景：092-US2-AS1、092-US2-AS2、092-US3-AS3）｜证据：`template_board5.py`、`board@5.yaml`、`migrate_version_close_fields_092.py`、`version_stage._check_dropped_close`；`test_backend_dropped_requires_close_reason_and_time`、`test_backend_sealed_version_cannot_close`
- [x] T002 `tf-release`发布改为git tag+推送+GitHub Release；移除Docker镜像/软件包构建；保持门禁/版本号/干净树（覆盖场景：092-US1-AS1、092-US1-AS2、092-US1-AS3、092-US1-AS4）｜证据：`_ensure_release_tag`、`_ensure_github_release`；`test_ensure_tag_and_github_release_commands`
- [x] T003 `tf-release --close`单版关闭：默认预览/`--apply`写dropped+理由+时间；released/已封版拒绝；缺理由拒绝；dropped幂等（覆盖场景：092-US2-AS1、092-US2-AS2、092-US2-AS3）｜证据：`test_close_single_version_writes_dropped_reason_time`、`test_close_rejects_released_and_sealed_and_missing_reason`
- [x] T004 `tf-release --close-drafts`批量清空过程稿（`--before`限定、已封版跳过）；发布成功自动关闭更低planned未封版版本；参数冲突拒绝（覆盖场景：092-US3-AS1、092-US3-AS2、092-US3-AS4）｜证据：`test_close_drafts_closes_only_planned_unsealed_below_before`、`test_release_apply_creates_tag_and_github_release_and_auto_closes_lower_drafts`
- [x] T005 新增P27规则、tf-release技能说明与规则文档；同步README/14-scenarios/open-issues/规格（覆盖场景：092-US1-AS1、092-US2-AS1、092-US3-AS1）｜证据：`rules.py`P27（41条）；`rules.md`；`skills/tf-release/SKILL.md`
- [x] T006 对`tableflow2`执行092关闭字段迁移并备份（覆盖场景：092-US3-AS3）｜证据：`release/_ops-8090-v1213/migrate-close-apply.json`；字段`关闭理由`/`关闭时间`已存在
- [x] T007 跑后端全量回归（覆盖全部场景）｜证据：后端全量771 passed；新增7项通过
- [x] T008 在8090登记`092-AR`与`v1.20.13`第一灯；不部署、不实际发布/关闭（覆盖场景：092-US1-AS1）｜证据：`092-AR`已登记`tableflow2`（确认号`1351a6132bee`），`v1.20.13`前四灯`done`、`测试版本号=v1.20.13test`、`用例清单=11`、run=0；未部署/未实际发布关闭；见`release/_ops-8090-v1213/report.md`
