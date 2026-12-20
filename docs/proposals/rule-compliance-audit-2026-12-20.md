# 规则一致性审计报告

**日期**：2026-12-20  
**范围**：`docs/rules/current/` 152 条现行规则为本轮主审计对象；`pending` 2 条、`deprecated` 1 条、legacy `protocol@2` 46 条单独计数；同时运行仓库级静态校验、后端全量测试与前端测试/构建。  
**矩阵产物**：`docs/proposals/rule-compliance-matrix.yaml`（由 `backend/scripts/audit_rule_compliance.py` 生成）  
**性质**：只读审计；本报告不修改业务行为，问题留给下一个版本按优先级处理。

## 审计方法

审计分五层，从低成本到高成本，避免只靠“堆用例”：

1. **规则源文件与生成物一致性（L1）**
   - `check_rules.py`：规则 YAML 结构、状态/范围/执行方、编号/别名唯一性、映射表覆盖、过渡旧段清理；
   - `build_rules_doc.py --check`：`docs/RULES.md` 与规则源一致；
   - `check_contracts.py` / `check_contract_drift.py` / `check_skill_fields.py --strict`：契约、模板、字段引用一致。
2. **规则元数据与测试引用矩阵（L2）**
   - 读取每条现行规则的 `enforced_by`、`scope`、`aliases`、`tests`；
   - 检查测试文件存在性、测试函数数量、测试文件文本中是否出现规则新编号或旧编号；
   - 输出每条规则的 `evidence_level`：
     - `test_alias_reference`：测试文件文本中出现规则编号/旧编号（相对最强）
     - `test_path_only`：测试文件存在，但未出现规则编号（只能证明“有相关测试路径”，仍需人工核对断言）
     - `no_test_reference`：无测试路径
     - `test_file_without_test_function`：测试文件无测试函数（本轮未出现）
3. **静态实现抽查（L3）**
   - 对无测试引用的规则、RULES_v2 试点新增的设计规则、board@7/protocol@4 新绑定做代码/测试抽查；
   - 检查契约/协议版本常量、默认绑定、旧契约兼容分支；
   - 扫描前端技术栈、canvas/WebGL、i18n 等宪法相关高风险项的静态线索（抽样，不代替行为证明）。
4. **可执行回归（L4）**
   - 后端全量 pytest；
   - 前端 `npm test` 与 `npm run build`；
   - 关键脚本与 CI 检查命令。
5. **人工复核与分级（L5）**
   - 证据薄弱项按“实现缺失 / 测试缺失 / 仅文档或 Skill 描述 / 需人工判断 / 待生效规则”分类，形成下一版本候选范围。
   - 明确边界：`pending` 不作为失败；`deprecated` 不作为实现要求；legacy 规则按旧项目兼容单独处理；文本未出现规则编号不等于一定未覆盖，但必须人工复核。

## 执行结果

### 自动命令

| 检查 | 结果 |
|---|---|
| `check_rules.py` | 通过：current=152 pending=2 deprecated=1 legacy=46 migrated=201/201 |
| `build_rules_doc.py --check` | 通过：`docs/RULES.md` 与规则源一致 |
| `check_contracts.py` | 通过：`docs/rules/contracts/board@7.yaml` 结构完整 |
| `check_contract_drift.py` | 通过：契约与模板字段一致 |
| `check_skill_fields.py --strict` | 通过：94 个字段引用全部匹配 |
| 后端全量 pytest | **801 passed**（约 79s） |
| 前端 `npm test` | **36 passed** |
| 前端 `npm run build` | 通过 |
| 全仓库 `ruff check .` | 80 条存量告警（本轮未修复，主要是未使用变量/导入等；不等于规则违背） |

### 规则证据统计

现行 152 条规则：

- `test_alias_reference`：9 条
- `test_path_only`：137 条
- `no_test_reference`：6 条
- `test_file_without_test_function`：0 条

待生效 2 条（`R-MIG-004`、`R-MIG-005`）不纳入本轮失败项；废止 1 条（`R-DEP-001`）；legacy 46 条按旧项目兼容处理。

无测试引用的 6 条现行规则：

- `R-BUG-003` bug 完成判据
- `R-BUG-004` bug 未完成判据
- `R-BUG-005` bug 状态流转
- `R-BUG-008` 严重度只记录影响程度
- `R-BUG-009` 缺陷关联规格可为空表示暂未归因
- `R-BUG-010` 缺陷直接进入 bug 表，不走走需求分类树

## 主要发现与风险

### 1. 规则与生成物/契约文档一致性：通过

- 规则来源唯一，`docs/RULES.md` 自动生成且同步；
- `board@7.yaml` 与模板字段一致，94 个字段引用全部匹配；
- 旧 `rules.py`、`/api/rules`、旧契约文档和 `docs/archive/` 已清理，当前契约入口为 `board@7.yaml` / `protocol@4.md`。

### 2. 测试追溯强度不足：137 条为 `test_path_only`

目前规则记录的 `tests` 是文件路径，绝大多数测试没有在名字/注释中标注 `R-*` 或旧编号，因此只能证明“这个文件可能覆盖”，不能自动证明每条规则都被断言过。  
风险：以后修改测试或实现时，规则与测试之间没有机器可读的绑定，回归可能悄悄丢失。  
建议：下一个版本逐步把关键规则的测试改为可追溯（例如 docstring/测试名带规则编号，或维护 `rule_id -> test node` 映射），不要一次性重写全部测试。

### 3. 6 条缺陷规则没有显式测试引用

`R-BUG-003/004/005/008/009/010` 均由模板/契约字段承载或依赖通用写流程，但没有专门回归测试。人工抽查发现：

- 缺陷状态枚举和字段约束存在于模板/契约（`BUG_STATUS_VALUES`、`BUG_SEVERITY`、缺陷表字段）；
- **`R-BUG-005` 的状态流转顺序与 closed 终态限制**在代码中未发现专门的写入期转换校验，当前主要依赖枚举值域与业务约定；需确认这是“规则只需枚举”还是“缺少流转校验”，并补对应测试或修正规则表述；
- `R-BUG-008/009/010` 主要是模板字段/登记流程行为，需补最少一条断言或将其标注为人工/流程约束。

### 4. RULES_v2 试点新增规则的测试证据偏弱

`R-REL-009`（发布标签/Release 幂等与失败对账）、`R-REL-010`（bug 登记与版本处置失败恢复）、`R-STAGE-017/018`、`R-REG-008/009/010`、`R-INIT-007/008`、`R-PLAN-008` 等设计来源规则在矩阵中多为 `test_path_only`；现有测试主要覆盖原 P 规则，新增边界需要逐条补端到端断言。  
这是本轮审计最重要的专项验证缺口之一。

### 5. board@7/protocol@4 新绑定的覆盖

- 新项目默认绑定、`capabilities`、迁移目标与规则校验已通过测试；
- `contract_binding.py` 已支持 board@6/protocol@3 与 board@7/protocol@4 同属受管新约；
- 缺口：缺少专门的“board@6/protocol@3 项目保持兼容”“board@6 → board@7 显式迁移”以及 `/api/agent/v3` 路由下 protocol@4 行为回归用例；建议下个版本补上。

### 6. 待生效与历史规则边界

- `R-MIG-004/005` 仍为 pending，旧接口/旧项目迁移口径未作为失败项；
- 旧 `board@1/2/4` 仅作为历史兼容测试夹具保留在 `backend/tests/fixtures/legacy_contracts/`；
- `legacy/protocol@2.yaml` 46 条规则仍保留，因代码继续支持 board@5/protocol@2 旧项目。

## 结论

**本轮没有发现“规则源/契约/生成物不一致”或“全量测试失败”级别的问题；当前系统处于可运行、结构一致的基线状态。**  
但“完全服从规则设计”尚不能由现有证据完全证明：主要短板是测试与规则的追溯弱、6 条缺陷规则无显式测试、RULES_v2 新增设计规则缺少专项断言，以及 board@7 新旧契约兼容缺少专门回归。

## 下一个版本建议范围

1. 高优先级：为 `R-BUG-003/004/005/008/009/010` 补测试并确认 R-BUG-005 的流转校验口径；
2. 高优先级：为 RULES_v2 新增设计规则补专项用例（发布重放/失败恢复、登记确认边界、建版事务、初始化和第二灯选取）；
3. 中优先级：补 board@6→board@7 迁移与 board@6/protocol@3 兼容用例；
4. 中优先级：为高风险规则补规则编号到测试节点的可追溯映射；
5. 低优先级：清理全仓库 80 条 ruff 存量告警，保持规则源与生成物持续通过 CI。
