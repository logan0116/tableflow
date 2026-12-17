# 实现计划：发布产git tag与GitHub Release、关闭过程稿

- **需求**：092-AR
- **规格**：`specs/092-release-close/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.13）

## 实现项

### US1 发布git tag+GitHub Release（P1）

- 覆盖场景：092-US1-AS1、092-US1-AS2、092-US1-AS3、092-US1-AS4
- 实现要点：`tf-release`移除Docker镜像/软件包构建；`--apply`校验门禁/版本号/干净树，确保本地tag指向HEAD、推送origin、`gh release create --verify-tag`，写released/发布时间。
- 验证：`test_ensure_tag_and_github_release_commands`、`test_release_apply_creates_tag_and_github_release_and_auto_closes_lower_drafts`、既有`test_release_status_041`。

### US2 关闭单个版本（P1）

- 覆盖场景：092-US2-AS1、092-US2-AS2、092-US2-AS3
- 实现要点：版本表新增`关闭理由`/`关闭时间`（模板、board@5、迁移092、后端校验）；`--close`默认预览、`--apply`写dropped+理由+时间；released/已封版拒绝；dropped幂等；缺理由拒绝。
- 验证：`test_close_single_version_writes_dropped_reason_time`、`test_close_rejects_released_and_sealed_and_missing_reason`、`test_backend_dropped_requires_close_reason_and_time`、`test_backend_sealed_version_cannot_close`。

### US3 批量清空过程稿与自动收敛（P1）

- 覆盖场景：092-US3-AS1、092-US3-AS2、092-US3-AS3、092-US3-AS4
- 实现要点：`--close-drafts`（`--before`限定、跳过已封版）；发布成功自动关闭更低planned未封版版本；旧项目缺字段容错；参数冲突拒绝。
- 验证：`test_close_drafts_closes_only_planned_unsealed_below_before`、`test_release_apply_creates_tag_and_github_release_and_auto_closes_lower_drafts`。

## 验证

- 后端全量：后端全量771 passed。
- 新增测试：`backend/tests/test_release_close_092.py`（7项）。
- 迁移：`backend/scripts/migrate_version_close_fields_092.py`；已对`tableflow2`执行（备份见报告）。
- 规则：P27，规则总数41；`rules.md`重生成。
- 前端无改动。
