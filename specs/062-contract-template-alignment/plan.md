# 实施计划：契约与建表模板对齐

**Feature**: `062-contract-template-alignment`
**Version**: v1.5.3
**Created**: 2026-12-02

## 覆盖场景

| 场景 | 实施动作 | 验收方式 |
|---|---|---|
| 062-US1-AS1 | 改契约的发布条件规则，补发现数条件 | 读`ver.gate.rule` |
| 062-US1-AS2 | 删 MS用例号，发现/解决版本改关联 | 查缺陷表字段清单 |
| 062-US1-AS3 | 补六个字段定义 | 查字段清单 |
| 062-US2-AS1 | 模板同步字段 | 用模板建临时库比对字段 |
| 062-US2-AS2 | 模板补发布条件 | 读模板的闸门配置 |
| 062-US2-AS3 | 模板建库后看缺陷两列 | 前端渲染临时库 |
| 062-US3-AS1 | 修重复键并跑结构检查 | 检查命令退出 0 |
| 062-US3-AS2 | 检查默认覆盖 board@5 | 跑默认检查 |
| 062-US3-AS3 | 三方比对命令 | 制造缺失后运行 |

## 实施步骤

### 1. 契约字段定义（US1）

改`specs/019-test-contract/board@5.yaml`：

- `ver.gate.rule`改为`and(ver.stage_done == true, ver.found_count == 0)`，note 同步
- 缺陷表删`bug.ms_case`；`bug.found_version`、`bug.fixed_version`改为关联，目标为版本表，带行必须存在约束
- 补字段：关联用例、单测结果、验证方式、测试版本号、本版发现、本版发现数
- `relation_direction`补第 4 条边（版本表到缺陷表的本版发现），注明系统维护
- 统一`rules.bug_columns`与发布条件表述，消除与 FR-008 的冲突

### 2. 结构合法性与元数据（US1、US3）

- 修`run.waiver_reason`下重复的`note`键
- 更新`meta.revised`、`revision_note`、迁移登记状态

### 3. 建表模板（US2）

`data/template_board5.py`：

- 缺陷表删 MS用例号，发现/解决版本改关联，补关联用例与单测结果
- 版本表补本版发现、本版发现数、测试版本号，发布条件加发现数条件
- 执行记录表补验证方式

### 4. 检查与比对（US3）

- `backend/scripts/check_contracts.py`默认契约列表加入`board@5.yaml`
- 新增`backend/scripts/check_contract_drift.py`：比对契约必需字段、模板必需字段、实际库必需字段，差异非零退出
- 持续集成增加契约结构与漂移检查

### 5. 测试（US2、US3）

- 更新`backend/tests/test_template_dep05.py`的字段数与闸门断言
- 新增模板字段集合测试与漂移检查测试

## 风险与回退

- 契约是文档，改动不影响运行中的服务，可独立回退
- 模板改动影响`--seed`重建；重建前有备份，且本次不动线上库
- 漂移检查在存量库上可能报差异（如验证方式只有 tableflow 有），按必需字段集合判定，项目自有字段与容差项白名单化
