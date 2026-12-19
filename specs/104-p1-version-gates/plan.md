# 实现计划：复评P1批次A（R11/R14）

- **需求**：104-AR
- **规格**：`specs/104-p1-version-gates/spec.md`
- **生成时间**：2026-12-19
- **基线修订**：首次
- **生成者**：手工设计（v1.20.26）

## 实现项

### US1 R11 版本号与历史缺陷校验

- 覆盖场景：104-US1-AS1、104-US1-AS2、104-US1-AS3、104-US1-AS4
- 实现要点：新增后端共享版本号键与历史缺陷校验函数；`version_create`（含目标版本格式、状态、发现版本存在/严格早于）与`version_scope.append`复用；`board_rules.semver_key`/`successor_flow`/`overview`同键；`tf-register._semver_key`与`tf-release._version_key`同步；回归覆盖数字顺序、四段、后缀、未来/同版/未知/关闭缺陷、重复追加。
- 验证：`test_audit_p1_104.py`创建/追加/默认版本/关闭候选断言；现有083/084测试全绿。

### US2 R14 ①②范围门禁

- 覆盖场景：104-US2-AS1、104-US2-AS2、104-US2-AS3、104-US2-AS4
- 实现要点：`version_stage`增加①②门禁：①要求当前范围非空+缺陷证据；②重查范围非空+独立需求来源用例/已知缺陷关联用例覆盖；旧契约缺字段兼容；保留纯变更空清单、无变化重放；`tf-test-plan`补齐空范围显式拒绝；回归空版本/缺证据/unlink最后一条/补覆盖/split/重放。
- 验证：`test_audit_p1_104.py`直接行写与技能路径；现有025/093/097及全量回归。

## 验证

- 后端全量：`847 passed`（`tf-dev-implement`执行）。
- 规则/文档：新增P38；不改RULES_v2。
- 版本：`v1.20.26` / 104-AR 前四灯。
