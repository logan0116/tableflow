# TableFlow v1.20.x 总入口

> 本文件是 v1.20.x 系列的资料导航入口：14个场景台账、遗留问题、各版规格和文档审计从这里进入。**所有规则的唯一标准已统一到 [`docs/RULES.md`](../RULES.md)**；其他文件只作实现、历史或待清理材料。

**更新时间**：2026-12-17

## 一页看现状

| 版本 | 需求 | 内容 | 当前状态 |
|---|---|---|---|
| v1.20.0 | 080-AR | 项目层团队初始化；项目与版本解耦 | 六灯完成，发布状态`planned` |
| v1.20.1 | 081-AR | Agent自助连通性校验；未联测Agent不得创建版本 | 六灯完成，发布状态`planned` |
| v1.20.2 | 082-AR | `tf-register`统一登记需求与bug、确认单、重复追加 | A侧前四灯完成；B测试完成，测试验收`failed`；本版发现2个open bug（`BUG-v1.20.2-01`、`BUG-v1.20.2-02`）；待修复重验；测试版本`v1.20.2test` |
| v1.20.3 | 无新需求（修复版） | 修复`v1.20.2`的`BUG-v1.20.2-01`、`BUG-v1.20.2-02` | 前四灯`done`；两bug已`closed`；测试版本`v1.20.3test`；2条缺陷用例执行记录`todo`，待B复验；8091已部署`tableflow:1.20.3`（提交`d3f3169`）；原“版本创建”场景延后另行排期 |
| v1.20.4 | 083-AR | `tf-dev-plan`创建版本、开发责任、挂接需求/历史bug、旧接口清退 | 规格/计划/任务、代码与旧接口清退完成，后端/前端回归通过；8090已部署`tableflow:1.20.4`（commit `d11cdc6`）；新项目`tableflow2`已建立，`v1.20.4`已建版、挂`083-AR`并推进第一灯（`版本需求设计=done`，开发责任`agent-7babe86b`）；旧`tableflow`保留未迁移；之后版本在`tableflow2`开展；本版不纳入测试Agent选择 |

部署/迁移状态见[遗留问题O-016](open-issues.md)；8090协调端已切到`v1.20.4`（`tableflow:1.20.4`，commit `d11cdc6`），8091仍为`v1.20.3`；新项目`tableflow2`已建立并承载`v1.20.4`（第一灯`done`），之后版本在`tableflow2`开展；旧`tableflow`保留历史、迁移另行讨论。

## 三个入口

### 1. 规则唯一标准在哪里

[`docs/RULES.md`](../RULES.md)

所有规则（规则注册表C/L/S/D/P、board@6新约、board@5基础、protocol@3、protocol@2旧项目过渡、已确认待生效规则）都汇集在`docs/RULES.md`。它是除宪法外的唯一标准；其他文件中的规则条款与本文件冲突时以本文件为准。

当前`rules.py`/`rules.md`、`board@5/6`、`protocol@2/3`仍保留机器可读定义，需继续与`RULES.md`回接；`AGENTS.md`、`README.md`等旧文档中的规则表述已不再具有独立标准地位，待清理项见[O-018](open-issues.md)和[文档审计](doc-audit.md)。

### 2. 14个场景在哪里

[`docs/v1.20.x/14-scenarios.md`](14-scenarios.md)

保留用户确认的14条原始场景，逐条记录当前状态、已确认口径、对应规格和遗留问题。场景按v1.20.x系列逐个确认、逐个开发；不要一次性实现后续场景。

### 3. 遗留问题在哪里

[`docs/v1.20.x/open-issues.md`](open-issues.md)

收录：初始14场景评审发现的8个问题、后续讨论中已定但未实现的规则、尚未讨论清楚的问题、环境/部署待办。每条都有编号、状态和下一步。

## 场景与规格索引

| 场景 | 规格 | 版本 | 状态 |
|---|---|---|---|
| 1 项目初始化（创建+联测） | [`080-project-team-init`](../../specs/080-project-team-init/spec.md)、[`081-agent-connectivity`](../../specs/081-agent-connectivity/spec.md) | v1.20.0、v1.20.1 | 已实现并完成B测试 |
| 2 需求/bug登记 | [`082-unified-registration`](../../specs/082-unified-registration/spec.md) | v1.20.2 | A侧完成；B实测发现2个bug，测试验收failed；默认发现版本/转红/废弃和调用方接入延后 |
| 3/4 创建版本、挂需求/bug | [`083-version-creation`](../../specs/083-version-creation/spec.md) | v1.20.4（083-AR） | 场景3实现完成，场景4延后；本版不纳入测试Agent选择 |
| 5-14 其余场景 | 待逐场景确认 | 后续版本 | 见台账与遗留问题 |

## 更新纪律

每过完一个场景，按顺序更新：

1. 在本目录的14场景台账写清已确认口径和状态；
2. 把新规则编号写进`rules.py`、执行代码和测试，重生成`rules.md`；
3. 规格/计划/任务落到`specs/<编号>-.../`；
4. 关闭或新增`open-issues.md`条目；
5. 在本文件更新版本状态；需要流程图时再更新图示。

不要把已确认但未实现的口径只留在聊天里；不要在`rules.md`之外另维护一套“规则表”。

## 文档一致性

当前顶层文档的冲突、过期和待修项见[`docs/v1.20.x/doc-audit.md`](doc-audit.md)。`AGENTS.md`、`README.md`、`docs/roadmap.md`、旧合同注释和旧规格尚未自动修完；审计列出了建议归属和优先级。

## 历史资料

- 最初14个场景的原文：2026-12-16 会话用户消息（已摘录进[14场景台账](14-scenarios.md)）。
- 080/081流程图草稿：`docs/v1.20.x-flow-080-081.html`（当前是本地未跟踪文件，暂未纳入本索引的稳定链接）。
- 070-078产品计划：`docs/product/next/README.md`（v2.0.0路线；与v1.20.x分开）。
