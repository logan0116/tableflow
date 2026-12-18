# 实现计划：复评P0第一批（R01/R02/R03/R06）

- **需求**：100-AR
- **规格**：`specs/100-recheck-p0-release-gates/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.22）

## 实现项

### US1 交付失败与发布资格一致（R01）

- 覆盖场景：100-US1-AS1、100-US1-AS2、100-US1-AS3
- 实现要点：`journey_flow.delivery_eligibility_problems`统一检查否决/阻塞/全部失败尝试/必测证据/清单摘要/归档摘要；`_require_gate`、`delivery_flow.release_delivery`、`version_release.release_version`复用；封版版本经版本发布时同时更新版本与交付；加发布预检钩子。
- 验证：T01（独立反例阻塞⑥）、T02/T03（晚到失败阻塞两发布入口）、正常双发布成功。

### US2 发现数fail-closed与tf-release预检/回读（R02）

- 覆盖场景：100-US2-AS1、100-US2-AS2、100-US2-AS3
- 实现要点：`found_bug_problem`缺字段/无计算值/非整数/负值/关系非空均阻塞；`version_release`增加只读preflight接口；`tf-release`标签前调用preflight、客户端校验发现关系/整数、记账后刷新回读并仅在一致时清理过程稿。
- 验证：T04缺字段拒绝；无计算值/非数字/关系非空拒绝；tf-release预检失败不打tag；回读失败不清理。

### US3 ⑤⑥设计清单覆盖（R03）

- 覆盖场景：100-US3-AS1、100-US3-AS2、100-US3-AS3
- 实现要点：`version_stage`新增设计覆盖校验（清单非空时检查执行记录归属/前缀/用例号/用例关联/重复/清单外）；⑤⑥共用；旧项目无清单或合法空清单兼容。
- 验证：T10缺第二例拒绝；错链/重复/清单外拒绝；旧项目/合法空清单通过。

### US4 ④闭合与清单冻结（R06）

- 覆盖场景：100-US4-AS1、100-US4-AS2、100-US4-AS3
- 实现要点：④闸门校验用例清单（有范围非空、用例存在、无重复）；`FROZEN_SCOPE_FIELDS`加`用例清单`；`write_service`④后/封版后拒绝改清单；`delivery_flow._snapshot_related`优先取设计清单cases/acceptance_minimum；补④有设计无run→封版→⑤端到端。
- 验证：清单缺失/重复/空范围拒绝；④后改清单拒绝；④无run封版清单含设计用例；后续gen runs/⑤/⑥通过。

## 验证

- 后端全量：`821 passed`（`tf-dev-implement`执行）。
- 规则/文档：更新P32/P31/P20相关或新增P35；`docs/RULES.md`同步；不改RULES_v2。
- 版本：`v1.20.22` / 100-AR 前四灯。
