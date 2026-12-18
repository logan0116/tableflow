# 实现计划：复评P0收口（R08/R09）

- **需求**：102-AR
- **规格**：`specs/102-recheck-p0-auth-audit/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.24）

## 实现项

### US1 R08 审计/白名单/凭据

- 覆盖场景：102-US1-AS1、102-US1-AS2、102-US1-AS3
- 实现要点：`app.py` `/init/project`拒绝路径写脱敏失败审计、成功路径check冻结/record_write；`init_flow._normalize_isolation`字段白名单且拒绝`verified`；`tf-init onboard`凭据写0600文件，report prompts不含明文。
- 验证：T05失败审计增量与无明文；verified/未知字段/defaults拒绝；onboard哨兵明文不出报告/stdout/审计且文件0600。

### US2 R09 角色/批写/scope

- 覆盖场景：102-US2-AS1、102-US2-AS2、102-US2-AS3、102-US2-AS4
- 实现要点：`init_flow.validate_run_write`接入write_service create/update非internal；`validate_version_write`含failed迁移角色校验；`apply_row_batch`统一项目归属预检；`contract_binding._required_scopes`补version/受管动作scope映射。
- 验证：开发Key写run 403；测试Agent ⑥todo可写；开发Key置⑥failed 403；跨项目批写零写入；scope无关Key 403。

## 验证

- 后端全量：`835 passed`（`tf-dev-implement`执行）。
- 规则/文档：新增/更新P37；不改RULES_v2。
- 版本：`v1.20.24` / 102-AR 前四灯。
