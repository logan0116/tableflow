# 测试设计风险驱动覆盖分析与第二灯评审方法规范（170-AR 第二阶段）

本规范是 `tf-test-plan` 的只读方法说明与报告示例，建立在第一阶段 [测试用例设计方法规范](../../tf-create-case/references/test-case-design-method.md) 之上。不修改六节点流程、唯一测试责任、用例唯一来源、清单冻结/退灯或历史保留规则；**第一阶段不新增强制阻断条件**，只输出覆盖矩阵、缺口报告、第二灯设计评审提示与变化后受影响设计重分析。

## 1. 数据与字段边界

- 只读使用：现有规格（`specs/<目录>/spec.md`、条款/验收场景）、现行规则源、独立需求/依赖需求/缺陷对象、用例库既有字段（用例号、用例名、唯一来源、前置条件、操作步骤、预期结果、优先级）与版本 `用例清单`。
- **不强制新增第二套数据源、`test-plan.md` 或新业务字段**；不修改用例、版本清单、规则、规格或契约；报告输出到现有命令回执 JSON/现有报告通道，不生成需要维护的旁路文件。
- 报告区分“已有证据的覆盖”和“无证据/证据不足/不适用”；不把路径存在、来源关联或数量/百分比当作覆盖充分，不以用例数量或覆盖百分比作为唯一质量门禁。
- 旧契约 `board@5/6/7` 与历史/未迁移项目：按既有字段与显式绑定只读分析；不误套新字段、不静默迁移/补写、不回溯改写历史用例/清单/状态；旧项目缺少新字段时如实标注兼容信息，不伪造覆盖。

## 2. 分析入口与职责边界

| 入口 | 命令（只读，始终不写业务） | 用途 |
|---|---|---|
| 风险驱动覆盖分析 | `python3 scripts/tf_test_plan.py --version <v> --coverage-analysis --dry-run --repo-root .` | 风险分级、覆盖维度适用性、覆盖矩阵、缺口报告、评审提示 |
| 第二灯设计评审清单 | `python3 scripts/tf_test_plan.py --version <v> --design-review --dry-run --repo-root .` | 确定性错误 / 需 Agent 或人工复核风险 / 需用户决定业务问题的分层评审 |
| 变化后受影响设计重分析 | `python3 scripts/tf_test_plan.py --version <v> --reanalyze --change <变化说明> --dry-run --repo-root .` | 受影响规格/规则/维度/已有用例/缺口与复用建议 |

- 别名：`--analyze/--analysis/--coverage-report/--report`、`--review`、`--reanalysis/--impact-analysis`、`--changes/--change-type/--changed`；`--change` 可重复或逗号分隔，也可单独触发重分析。
- 分析/评审/重分析模式只读且与 `--select/--link-case/--reuse-from/--case` 互斥；不推进第二灯、不写审计业务数据、不改清单、不移交责任；`--apply` 在分析模式不会写业务（回执注明 `apply_ignored_read_only`）。
- **Agent/人工负责**：业务目标、风险分级与高风险业务确认、覆盖维度适用性判断、方法选择、设计质量、业务问题/取舍与用户决策。
- **脚本仅做确定性辅助**：基于现有数据的统计、覆盖矩阵构建、定位与缺失/证据不足/重复/断链引用提示、规格目录/结构等既有前置校验、报告生成；不新增未确认的硬拒绝、强制门禁、强制字段或业务表。
- **阻断口径**：覆盖缺口与风险提示仅为报告/评审提示，不阻断 `tf-test-plan` 清单写入或第二灯推进；既有已确认校验（来源唯一且存在、已知缺陷关联用例纳入、第四灯冻结/授权调整等）保持不变；BUG-v1.23.39-01 起需求不再设测试状态，不再要求每份独立规格至少一条来源用例、不自动全量纳入需求来源用例。未来若拟新增第二灯阻断条件，须另提具体规则、影响与回退方案并经用户确认。

## 3. 风险分级与深度匹配

### 3.1 八类高风险业务域

对规格/需求/规则/用例文本识别以下高风险域（最终由 Agent/人工按业务判断确认）：

1. 发布/关闭（发布、关闭、封版、预检、释放、drop）
2. 缺陷处置（本版发现、缺陷登记/处置、drop-for-bug、⑥failed）
3. 六灯推进（六节点/灯位/阶段推进/开发验收/测试验收）
4. 清单冻结/调整（用例清单、普通追加、冻结、授权 manifest/adjust）
5. 测试结论与责任归属（测试责任/委派、测试状态/结论、na、放行）
6. 数据迁移恢复（迁移、回退、恢复、备份）
7. 历史事实保留（历史版本/清单/证据/封存/审计/只读）
8. 跨版本顺延/重挂（跨版本、重挂、顺延、交接）

高风险业务必须重点核对六个方向：**合法成功、非法拒绝、临界状态、历史一致、失败恢复、下游判定**；报告对每个方向给出有/缺/证据不足及具体用例/断言定位与风险提示，而不仅统计用例数量。

### 3.2 普通查询、提示文案与低风险界面

- 按实际风险匹配深度：保留与风险相称的基本验收覆盖和可观察结果核对（字段/展示/提示文本/权限/可用性等按实际规格）。
- 不机械套用发布/关闭等高风险场景的数量或深度，不强制套用不适用维度（如无迁移/无跨版本/无失败恢复需求时不把它误报为缺口）；也不因低风险跳过必要的基本验收/可观察断言核对。
- 低风险项在报告中标注 `risk_level=low/正常` 与 `depth_policy=low_risk_basic_depth`。

## 4. 覆盖维度与适用性判断

覆盖维度（矩阵逐维输出）：

| 维度 key | 维度 | 判断与证据要求 |
|---|---|---|
| `business_rules` | 业务规则 | 规则/条款引用、规则源定义与可核对用例断言；引用规则缺失定义或仅路径无断言只提示风险/缺口，不伪造覆盖 |
| `acceptance_criteria` | 验收条件 | 规格 Acceptance Scenario/FR 与具体可判定预期用例；基础验收允许已有来源用例的具体预期证据 |
| `exception_branches` | 异常分支 | 非法/失败/错误/拒绝/冲突/无效分支用例与预期 |
| `boundaries` | 边界 | 空/首尾/临界/最大最小/状态窗口/边界值用例 |
| `state_combinations` | 状态组合 | 决策表/多状态组合/优先级等状态组合覆盖 |
| `lifecycle` | 生命周期 | 推进/关闭/冻结/迁移/回滚/重挂/顺延/封版等生命周期迁移 |
| `cross_object_version` | 跨对象/跨版本 | 跨表/关联/来源-目标版本/重挂/顺延/交接；无此需求时标不适用 |
| `historical_data` | 历史数据 | 历史存量/旧契约/封存/审计/原计划/历史事实保留；不适用则标注理由 |
| `failure_recovery` | 失败恢复 | 失败/回滚/重试/幂等/中断/超时/零写入/补建/对账；不适用则标注理由 |
| `ui_usability` | 界面实际可用性 | 真实入口/页面展示/文案/浏览器/可用性/可访问性；仅接口成功不等同界面可用 |

适用性输出三态：

- **已覆盖 (`covered`)**：适用且回链到有具体可判定断言的可核对用例/证据，附用例号、优先级、来源、断言片段与定位。
- **证据不足 (`insufficient_evidence`)**：找到相关用例但预期结果空泛/缺少可判定断言，或仅有文件/路径关联而无实际断言；不计入已覆盖，给出复核/补充动作。
- **缺口 (`gap`)**：适用维度没有可核对用例证据；定位到规格/规则/维度与建议动作。
- **不适用 (`not_applicable`)**：规格/规则明确无该维度或按实际风险不强制套用；必须给理由，**不列入缺口**，也不误计为已覆盖。

## 5. 覆盖矩阵与缺口报告

### 5.1 矩阵关系

每条矩阵行建立：风险级别/风险域、覆盖维度、规格/条款/验收条件/功能需求 ID、规则编号、已有用例号与来源、具体断言证据、定位与状态；同一用例可关联多个规则/验收条件但需保留其主来源和关系说明；矩阵不自动删改/创建用例。

### 5.2 缺口报告逐项定位

缺口报告以明细列表输出，不以单一百分比替代；每项包含 `category/type`、`spec_id`、`rule_ids`、`dimension/dimension_key`、`case_ids`、`locator`、`reason`、`suggested_action`、`blocking=false` 等：

- 缺覆盖 / 证据不足：规格/规则/维度/条款定位与建议动作；
- 重复/近似用例：列出双方用例号、相似度/原因，提示复用或合并，不自动删改；
- 无效/断链引用：用例来源指向不存在/已删除对象、多来源/无来源、版本清单引用不存在用例；确定性错误归入既有校验提示，不自动修复；
- 适用范围不明：不在本版来源范围且未在版本清单的用例，提示复核是否由 `--link-case`/复用进入；
- 高风险规则缺映射/无测试引用：提示核实规则源/追踪关系，不自动改写追踪映射；
- 同一用例多引用标注主来源/关系；历史空泛预期不自动回溯改写，只列证据不足复核。

## 6. 第二灯设计评审清单（三类分层）

报告固定分为三类且互不混淆，每项包含依据、定位、责任方、建议动作与非阻断标识：

1. **`deterministic_errors`（确定性错误）**：仅限既有已确认校验或明确格式/来源/清单/引用一致性错误（如无来源/多来源/断链引用、版本清单引用不存在的用例、规格没有来源用例、规格目录/结构等既有前置校验）。保留 `blocking_write=true` 表示既有写入门禁，不是本轮新增阻断。
2. **`agent_review_risks`（需 Agent/人工复核的风险提示）**：高风险域六方向覆盖薄弱/缺口、证据空泛/可判定性不足、重复/近似用例、适用范围不明、规则追踪弱/缺映射等；明确标注为复核提示，`blocking=false`、`new_gate=false`。
3. **`user_decisions`（需用户决定的业务问题）**：规格/条款中出现待确认、口径冲突、候选方案、是否接受风险等需用户拍板的业务口径；列出依据、候选/影响、需拍板点、责任方与建议动作，不包装成确定性错误或自动阻断。

## 7. 变化后受影响设计重分析与用例复用

支持的变化来源（通过 `--change` 传入，可带目标 ID，如 `requirement_added:NEW-AR`、`rule_changed:R-REL-001`、`case_invalidated:CASE-1`）：

- 新增需求 / 需求变更 / 历史缺陷；
- 需求拆分 / 解除关联 / 版本范围调整；
- 用例新增 / 修改 / 失效；
- 测试责任变化；
- 规则源更新（风险规则/验收条件变化）；
- 版本用例清单变化。

输出 `reanalysis`：`changes`（变化来源与依据）、`affected_specs`、`affected_rules`、`affected_dimensions`、`affected_cases`/`existing_cases`、`reuse_suggestions`/`reuse_case_ids`、`new_gaps`、`diff_summary`、`frozen_manifest`、`manifest_action`。要求：

- 复用已有具体可判定用例并保留来源关系，不强制为受影响项重复新建用例；不破坏唯一来源、优先级、编号规则；不自动创建/修改用例。
- 不自动修改版本用例清单；版本已第四灯 done/冻结/已封版时仅报告并沿用既有受权 `manifest/adjust`（权限、预期修订、原因、审计、历史语义），不绕过冻结直接写清单/灯位。
- 重分析不篡改历史与当前业务事实；失效用例不冒充覆盖，变化后缺口如实提示。
- 历史版本、冻结清单与旧契约项目只读重分析可用，不静默迁移/补写字段/重建数据源。

## 8. 报告 JSON 示例（实际输出结构）

```json
{
  "skill": "tf-test-plan",
  "version": "v1.23.27",
  "mode": "dry-run",
  "read_only": true,
  "analysis_mode": ["coverage-analysis"],
  "result": "success",
  "data_sources": {
    "used": ["spec.md/specs", "规则源", "独立需求/依赖需求/缺陷条款", "用例库", "版本.用例清单"],
    "existing_only": true,
    "new_data_source_required": false,
    "test_plan_md_required": false,
    "new_business_fields_required": false
  },
  "risk_levels": {"high": [{"item_id": "170-AR", "risk_domains": [{"key": "release_close", "label": "发布/关闭"}]}], "normal": [], "low": []},
  "risk_analysis": [{"item_id": "170-AR", "risk_level": "high", "domains": [{"domain": "release_close", "directions": {"valid_success": {"status": "covered", "case_ids": ["CASE-1"]}, "invalid_reject": {"status": "gap"}}}]}],
  "coverage_dimensions": [{"key": "business_rules", "label": "业务规则"}],
  "dimension_applicability": [{"spec_id": "170-AR", "dimension": "跨对象/跨版本", "status": "not_applicable", "reason": "规格未要求跨版本"}],
  "coverage_matrix": [{"spec_id": "170-AR", "rule_ids": ["R-REL-001"], "dimension": "业务规则", "dimension_key": "business_rules", "risk_level": "high", "status": "covered", "case_ids": ["CASE-1"], "evidence": [{"case_id": "CASE-1", "expect_excerpt": "发布预检返回 409 且版本状态保持 planned"}], "locator": "specs/170-test-case-design-capability-phase2/spec.md#dimension:business_rules", "blocking": false}],
  "gap_report": [{"category": "missing_coverage", "type": "gap", "spec_id": "170-AR", "rule_ids": ["R-REL-001"], "dimension": "异常分支", "dimension_key": "exception_branches", "case_ids": [], "locator": "specs/...#dimension:exception_branches", "reason": "适用维度没有可核对的已有用例证据", "suggested_action": "补充「异常分支」维度用例并回链规格/规则", "blocking": false}],
  "review_checklist": {
    "deterministic_errors": [{"category": "deterministic_error", "code": "invalid_case_reference", "basis": "用例来源指向不存在对象", "responsible_party": "系统既有校验/测试 Agent 修复", "suggested_action": "核实断链引用", "blocking_write": true, "new_gate": false}],
    "agent_review_risks": [{"category": "agent_review_risk", "code": "high_risk_depth_gap", "basis": "高风险域「发布/关闭」/ 方向「非法拒绝」", "responsible_party": "测试 Agent/人工复核", "suggested_action": "补充可观察断言", "blocking": false}],
    "user_decisions": [{"category": "user_decision", "basis": "口径冲突：是否接受该风险待用户确认", "responsible_party": "用户/产品负责人", "decision_needed": "请确认采用的口径/取舍", "blocking": false}]
  },
  "reanalysis": {
    "changes": [{"input": "rule_changed:R-REL-001", "category": "rule_changed", "targets": ["R-REL-001"]}],
    "affected_specs": [{"spec_id": "170-AR", "reason": "受影响规则引用"}],
    "affected_rules": [{"rule_id": "R-REL-001", "reason": "规则变化"}],
    "affected_dimensions": [{"spec_id": "170-AR", "dimension": "业务规则"}],
    "existing_cases": [{"case_id": "CASE-1", "source": "indep:170-AR", "reuse": true, "covered_dimensions": ["业务规则"]}],
    "reuse_suggestions": [{"case_id": "CASE-1", "source": "indep:170-AR", "diagnosis": "复用已有有效用例，不强制重复新建", "preserve_source": true}],
    "new_gaps": [],
    "auto_manifest_write": false,
    "manifest_action": "report_only; use existing authorized manifest/adjust if frozen",
    "frozen_manifest": false
  },
  "non_blocking": true,
  "new_blocking_gate": false,
  "writes": [],
  "errors": []
}
```

## 9. 既有第二灯行为与旧契约保留

- 保留 `tf-test-plan` 既有写路径：首次/预览只读零副作用、`--select --dry-run` 零副作用且失败/未知语义一致、不强制每份独立规格来源用例入清单（按需显式选例）、已知缺陷全部关联用例纳入、版本 `用例清单` 安全合并/顺序/重复/非法项处理、第四灯 done 后普通追加拒绝、授权 `manifest/adjust` 权限/预期修订/原因/审计/历史、唯一测试责任与旧契约兼容。
- 不因新增分析入口静默改写规则源、用例、清单或历史；不把当前实现反向当作业务需求；不把开发自动化测试结果冒充测试 Agent 独立设计。
- `DEP-28-BR` 的 59 条 `path_only` 治理结论与建议见 `docs/proposals/rule-test-traceability-path-only-assessment.md`；本规范不自动修改规则追踪映射。
