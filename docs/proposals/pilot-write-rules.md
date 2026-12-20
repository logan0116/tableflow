# 流程试点：写协议规则（RULES_v2 §2.7 / protocol@3）

**状态**：试点完成 · 2026-12-20  
**设计来源**：`RULES_v2.md@2bb5a06` §2.7、`docs/RULES.md` protocol@3 旧段。

| 设计原子 | 处理 | 目标规则 |
|---|---|---|
| 幂等 operation_id/指纹/expected_revision/冲突码 | extend | R-WRITE-001 |
| 写服务同事务、业务变更、审计与失败审计、凭据不入日志 | extend | R-WRITE-002 |
| 契约解析、capabilities 入口、统一信封、三态语义 | covered | R-WRITE-003～006 |
| 未知结果归类/查原操作/有限重试、错误码集合、HTTP 与业务解耦 | covered | R-WRITE-007～009 |
| 原子状态推进、只追加事实、操作查询无副作用 | covered | R-WRITE-010～012 |
