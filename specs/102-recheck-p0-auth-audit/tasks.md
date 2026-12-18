# 任务清单：复评P0收口（R08/R09）

- **需求**：102-AR
- **规格**：`specs/102-recheck-p0-auth-audit/spec.md`
- **计划**：`specs/102-recheck-p0-auth-audit/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.24）

- [x] T001 先写R08/R09失败回归（T05审计/配置白名单/凭据哨兵/run角色/⑥failed/跨项目批写/scope矩阵）（覆盖场景：102-US1-AS1、102-US1-AS2、102-US1-AS3、102-US2-AS1、102-US2-AS2、102-US2-AS3、102-US2-AS4）｜证据：`test_audit_p0_102.py`6项先红；实现后6项通过
- [x] T002 实现R08拒绝审计/冻结与写入代次/隔离白名单/onboard凭据文件与无明文报告（覆盖场景：102-US1-AS1、102-US1-AS2、102-US1-AS3）｜证据：`app.py`拒绝路径`record_auth_failure`、成功路径冻结/record_write；`init_flow._normalize_isolation`白名单拒绝unknown/verified且保留defaults；`tf-init`写0600凭据文件、report prompts无明文
- [x] T003 实现R09 run写入角色/⑥todo、failed角色校验、批写项目归属与scope矩阵（覆盖场景：102-US2-AS1、102-US2-AS2、102-US2-AS3、102-US2-AS4）｜证据：`init_flow.validate_run_write`接入write_service非internal；`validate_version_write`纳入failed；`apply_row_batch`统一项目归属；`contract_binding._required_scopes`补version.*；回归通过
- [x] T004 更新规则/文档、跑后端全量并推进`v1.20.24`前四灯与部署（覆盖场景：102-US1-AS1、102-US2-AS4）｜证据：P37规则（总数51）；后端全量`835 passed`；复评20项全部转绿；第三/四灯通过、测试版本`v1.20.24test`；8090已部署`tableflow:1.20.24`（commit `c68ec37`，healthy）
