# Feature Specification: tf 技能与现行规则一致性修复

**Feature Branch**: `171-tf-skill-rule-consistency`

**Created**: 2026-12-22

**Status**: Draft

**Input**: 2026-12-22 规则/技能一致性评审：tf-* 技能与 `docs/rules/current` 存在多处口径冲突，包括 127/128 身份模型建版与测试选版规则滞后、tf-dev-plan 版本范围口径冲突、tf-dev-implement 表作用域/不做段自相矛盾、tf-work 引用已清退命令且初始工作链路悬空、tf-test-check 对象测试状态闭环预检缺口、tf-dev-check 封版触发与表作用域文档偏差及若干文档残留；需在新修复版本中统一规则源、映射、技能文档/脚本、提示词/参考与回归证据。

## 范围

- **规则源修复**：将 127/128 已实现并经测试验证的身份模型行为准确写入规则源，明确区分 `board@8/protocol@5` 身份模型与 `board@5/6/7` 旧契约受管试点两条分支；不倒退、不放宽旧契约校验，不改变 128/169/170/155/158 等已确认业务行为。
- **技能/文档修复**：消除 13 个 `tf-*` 技能中与现行规则、脚本实现、后端行为相互矛盾的表述、表作用域、错误/帮助/docstring 与旧命令残留；明确 `tf-work` 初始工作的生产职责；明确 `tf-test-check` 对象测试状态闭环与“不读依赖/缺陷旁证”的职责边界并让 dry-run 与 apply 判据一致；明确 `tf-dev-check` 封版触发条件与受管交付写入边界。
- **映射与验证**：登记 `R-SCOPE-128-*` 规则并同步 `docs/proposals/rules-id-map.yaml`、生成 `docs/RULES.md`；同步技能参考/提示词（如内容受影响）；执行静态检查、技能/规则/身份模型/双状态/DEP-25 定向与全量回归、真实浏览器验证（涉及技能/界面行为时）；同步仓库技能与 `~/.dsh/skills` 并校验 `MANIFEST.sha256`。
- **非目标**：不改变六节点流程、门禁语义、数据库结构/业务数据、权限模型、测试责任/发布/关闭规则；不新增业务表、必填字段、接口或第二数据源；不静默迁移/补写历史；不改 v1.23.37 及以前版本的用例/清单/历史 run/证据；不发布部署。

## User Scenarios & Testing

### User Story 1 - 规则源准确区分身份模型与旧契约建版/选版口径 (Priority: P0)

作为规则维护者与执行 Agent，我需要规则源准确反映 127/128 已落地的身份模型行为，同时保留旧契约受管试点校验，从而让规则、技能、后端与测试对建版和测试选版资格给出同一判定。

**Independent Test**: 检查 R-PLAN-008、R-INIT-001/004/005/006/008、R-TEST-001 与新增 R-SCOPE-128-001~008 的规则正文及映射，并分别用无 `project_inits` 的全新身份项目、保留旧 `project_inits` 的迁移身份项目、缺少联测/入口的旧契约项目验证规则预期与程序/测试行为一致。

**Acceptance Scenarios**:

1. **Given** 全新 `board@8/protocol@5` 身份项目且无 `project_inits`、设备、入口、联测记录，**When** 开发 Agent 用自身有效 Key 经 `tf-dev-plan` 建版并追加范围，**Then** 规则明确仅按身份模型 Key+项目+角色+版本窗口与范围规则放行，不再要求旧 `project_inits`/`managed_pilot`/入口/联测，且写入开发责任与有效委派。
2. **Given** 已显式迁移到 `board@8` 且保留旧 `project_inits`（`managed_pilot=true`、旧入口/委派不完整）的项目，**When** 读规则并执行建版/追加范围/测试选版，**Then** 规则明确旧拓扑记录只读保留、不作为身份模型动作阻断；唯一 active 测试 Agent 默认绑定 `test_agent`、`status=effective`、`test_entry=None`，无旧联测阻断；多测试 Agent 时明确由测试 Agent 显式 `--select` 建立唯一责任。
3. **Given** 未迁移旧契约 `board@5/6/7` 项目缺少 `managed_pilot`、有效入口或联测，**When** 开发 Agent 调用建版/追加范围或测试域命令，**Then** 规则保留既有旧契约受管试点/设备/入口/联测校验与错误语义，不放宽、不回退 `X-Agent-Id` 或无 Key 放行。
4. **Given** 执行规则一致性静态检查与身份模型/旧契约回归，**When** 运行 `check_rules.py`、`build_rules_doc.py --check`、`check_skill_fields.py --strict` 与 `tests/test_identity_scope_128.py`、`tests/test_identity_111_113.py`，**Then** 新增 R-SCOPE-128 规则在映射表与 `docs/RULES.md` 完整可追溯、静态检查通过、正确行为与旧契约拒绝行为回归均通过。

### User Story 2 - 技能文档与脚本口径同现行规则一致且无自相矛盾 (Priority: P0)

作为使用 tf-* 技能的 Agent，我需要技能说明、帮助、错误信息与脚本实际作用域均与现行规则一致，避免按文档执行被引擎拒绝或漏做应写步骤。

**Independent Test**: 逐项核对 `tf-dev-plan`、`tf-dev-implement`、`tf-work`、`tf-init`、`tf-test-plan`、`tf-test-check`、`tf-dev-check`、`tf-register` 的 SKILL/脚本 docstring/帮助/错误文案，并用对应技能场景与回归测试验证其行为与规则一致。

**Acceptance Scenarios**:

1. **Given** 纯回归/仅执行记录的版本范围场景，**When** 查看 `tf-dev-plan` 文档与运行 dry-run/校验，**Then** 文档与脚本共同明确范围只能由独立需求、依赖需求或缺陷界定，只有 `测试用例/runs` 时拒绝并提示先建测试专用需求；不再出现“测试用例可作为范围”的表述。
2. **Given** 含依赖需求/已知缺陷的版本运行 `tf-dev-implement` 全量收口，**When** 查看 SKILL 表作用域/不做段、脚本 docstring/帮助并检查写入，**Then** 文档与实际作用域一致（读写 ver/indep/dep/bug，不碰 case/run/测试状态），明确全量收口写三类对象开发侧状态，不出现“不碰 bug/dep/不处理依赖需求”的矛盾表述。
3. **Given** 版本已建好委派但尚无初始工作，**When** 经 `tf-dev-plan`/受管建版路径创建版本后读取 `tf-work next`，**Then** 初始开发工作按版本委派幂等生成（`W-first-<project>-<version>`）或文档明确实际行为且无虚假承诺；`tf-work` 文档/错误信息不再引用已清退的 `tf-init version`，改为指向 `tf-dev-plan`/有效委派，且重复查看不重复创建工作。
4. **Given** 完整本版 run 均已通过/有效放行但有效范围内存在对象测试状态非 `passed`/有效 `na`，**When** 以 `tf-test-check --dry-run` 或 `--apply` 验收，**Then** 两种模式均按 `R-ACCEPT-007` 识别并列出未闭环对象、不返回成功、不写 `测试验收=done`；有效范围外/有效顺延豁免对象不误报，且技能不把对象状态当作 run 通过/放行/必测旅程的替代旁证。

### User Story 3 - 残留口径清理、兼容与可复验交付 (Priority: P1)

作为评审与交付负责人，我需要修复后的规则/技能/参考文档/映射与旧契约/历史/安装副本保持一致，并有可重复的自动化和真实浏览器证据。

**Independent Test**: 检查残留文案、规则目录说明、`tf-dev-check` 封版/表作用域、`tf-test-plan` 选版与复用回退说明；运行静态、技能端到端、双状态、身份模型、DEP-25/155/158、全量测试与真实浏览器验证；比对仓库与已安装技能及 MANIFEST。

**Acceptance Scenarios**:

1. **Given** 已迁移到 `board@8` 且遗留 `project_inits.managed_pilot=true` 的项目，**When** 查看 `tf-dev-check` 文档并运行 `--dry-run`/正常④推进，**Then** 文档明确该身份项目不因旧 `managed_pilot` 自动进入封版，需显式 `--seal`；表作用域/受管交付写入边界（读 ver/indep/dep/bug/case，写 ver；封版经受管 deliveries/work 动作）与脚本一致。
2. **Given** 新旧规则文档与技能残留检查，**When** 扫描全部 tf-* SKILL/脚本/帮助与规则目录说明，**Then** 不再出现 `tf-update`、`tf-init version`、规则目录 `protocol@4`（新项目）等过时引用；`tf-init` 的旧联测限制、`tf-test-plan` 的选版“联测”/复用空清单回退说明、`tf-dev-plan` 脚本表作用域等均准确限定身份模型/旧契约或实际行为。
3. **Given** 修复后的仓库与安装目录，**When** 运行 `check_rules.py`、`build_rules_doc.py --check`、`check_skill_fields.py --strict`、`check_contracts.py`、`check_contract_drift.py`、`check_rules.py`、前端 tsc/test/build、后端全量/定向回归，并比对 `skills/tf-*` 与 `~/.dsh/skills` 及 `MANIFEST.sha256`，**Then** 全部通过且旧契约/历史行为未回归，技能改动已同步并校验清单，证据脱敏、无发布部署。
4. **Given** 真实浏览器中的技能相关可观察行为（如 `tf-work` 初始待办展示、规则/技能帮助输出若影响页面/CLI 回执），**When** 在临时 SQLite + 环回服务执行端到端验证，**Then** 实际输出与规则/技能文档一致、旧契约兼容、无意外写库/迁移、无 pageerror/异常，证据与截图保存 `release/`。

## Functional Requirements

- **FR-001**: 规则源必须区分身份模型与旧契约建版资格：更新 R-PLAN-008、R-INIT-001/004/005/006/008、R-TEST-001（必要时拆分规则）使 `board@8/protocol@5` 仅按有效 Key/项目/角色/版本窗口/身份委派判定，不要求旧 `project_inits`/设备/入口/联测/`managed_pilot`；旧契约受管试点条件与错误语义原样保留。
- **FR-002**: 登记 128 身份模型规则 `R-SCOPE-128-001` 至 `R-SCOPE-128-008`（覆盖全新/迁移身份项目、测试域、旧契约隔离、鉴权 fail-closed、capabilities/契约绑定、默认/显式测试责任、拒绝路径），同步 `docs/proposals/rules-id-map.yaml`、`docs/RULES.md` 与必要 `design_refs`，`check_rules.py`/`build_rules_doc.py --check` 通过。
- **FR-003**: 规则明确 `board@8` 建版时唯一 active 测试 Agent 默认绑定 `test_agent` 且 `status=effective`、`test_entry=None`，`dev_entry=None`；多测试 Agent 需显式选版建立唯一责任；旧契约测试选版保留入口/联测与委派语义。
- **FR-004**: `tf-dev-plan` SKILL/脚本注释/帮助统一按 R-PLAN-006：范围只由独立需求、依赖需求或关联已知 bug 界定；仅 `测试用例/runs` 不构成范围，纯回归版必须先建测试专用需求；删除旧注释与矛盾表格。
- **FR-005**: `tf-dev-implement` SKILL/脚本 docstring/帮助统一为读/写 `ver/indep/dep/bug`、不碰 `case/run` 与测试状态；撤销“不碰 dep/bug”“不处理依赖需求”等矛盾表述，保留全量收口写三类对象开发侧状态与 `--spec` 子集边界。
- **FR-006**: `tf-work` 移除已清退的 `tf-init version` 引用，错误信息/文档指向 `tf-dev-plan` 或有效版本委派；初始开发工作职责落到实际生产建版路径：经 `tf-dev-plan`/受管建版成功后按版本委派幂等生成 `W-first-<project>-<version>`（身份模型与旧契约兼容；重复不重复创建、失败事务不留下孤儿工作），`tf-work next` 可读取初始待办，或按经用户确认的等价方案落地并同步规则/测试；不得保留虚假承诺或仅测试调用的死代码作为生产承诺。
- **FR-007**: `tf-test-check` 在 dry-run 与 apply 使用一致的⑥判据：按 `R-ACCEPT-007` 只读检查有效范围内对象测试状态是否全部 `passed` 或有效 `na`（有效范围外/有效顺延豁免不误报；无效 na 列出原因），不把对象状态作为 run 通过/放行或必测旅程替代旁证；明确并同步 R-TEST-003 与 R-ACCEPT-007 的职责/表述，拒绝时列出未闭环对象且不写 `测试验收=done`。
- **FR-008**: `tf-dev-check` 文档明确身份模型/显式迁移到 board@8 的项目即使遗留旧 `project_inits.managed_pilot=true` 也不自动封版，需显式 `--seal`；修正脚本 docstring/表作用域，明确读 `ver/indep/dep/bug/case`、写受管交付/待办边界，旧契约受管试点自动封版规则不变。
- **FR-009**: 清理全部评审残留：`tf-register` 删除/标注 `tf-update`；`tf-init` 旧联测/设备限制仅限定旧契约并说明身份 `init` 行为；`docs/rules/README.md` 修正 `protocol@5`；`tf-test-plan` 明确正式 `--select` 在身份/旧契约下是否读取/记录何类联测且不读取旧 `project_inits` 阻断，并补充 `--reuse-from` 源版空清单回退旧 `测试用例` 执行编号说明；`tf-dev-plan` 脚本 docstring 表作用域含 `bug` 只读。
- **FR-010**: 同步变更技能文档/脚本/帮助到 `~/.dsh/skills` 并校验 `MANIFEST.sha256`；更新/新增规则与技能端到端回归（含 128/169/170/155/158 既有行为、旧契约、歧义/拒绝/幂等/零写入断言），保持既有测试断言不删弱；运行静态、前端与后端全量/定向、必要真实浏览器验证，证据脱敏保存 `release/`，不发布部署、不改历史版本与业务数据。

## Edge Cases

- 全新身份项目无 `project_inits` 行且唯一测试 Agent 未执行 `--select`：建版默认绑定该测试 Agent 为 `effective`；再次执行 `--select` 幂等返回已绑定，不重复写委派/审计/退灯。
- 迁移身份项目保留 `project_inits.managed_pilot=true` 与旧 `managed_pilot`/入口/联测不完整：建版/追加/测试域/④推进不被旧数据阻断，但 `tf-dev-check` 不因旧 `managed_pilot` 自动封版；显式 `--seal` 才走封版预检。
- 多测试 Agent 且无显式选版：建版不随便绑定默认测试责任，测试域写入/⑤⑥被拒绝并报告需选版；重复选版/换人按既有规则处理。
- 初始工作生成与建版失败/重试：建版事务失败不留孤儿工作；重复建版请求幂等或拒绝不重复生成；旧契约受管项目同样可读取自身初始待办。
- ⑥对象测试状态边界：有效范围内对象存在 `pending/doing/failed` 或缺少当轮有效 `na` 三字段时 dry-run/apply 均失败并列出对象；有效范围外或在有效顺延/重挂载账本内豁免对象不误报；全部 `passed` 或有效 `na` 且 run 通过/有效放行、必测旅程通过、发现为空时可做 dry-run 成功预判，apply 仍由引擎复算门禁。
- 旧契约项目与历史版本：所有新规则/技能改动保持旧契约字段/状态/错误语义与历史 run/清单/证据只读兼容，不静默迁移或补写新字段；规则/技能曾产生的旧字符串残留只作为历史证据保留，不回溯改写历史 spec/证据。

## Success Criteria

- **SC-001**: 规则源、`rules-id-map.yaml`、`docs/RULES.md`、技能 SKILL/脚本 docstring/帮助与代码行为在评审列出的全部不一致项上口径一致，静态校验 0 错误。
- **SC-002**: 身份模型全新/迁移项目建版、追加、唯一测试 Agent 默认绑定与旧契约联测/入口拒绝语义均有规则与自动化回归证明，40+ 既有定向测试及全量测试通过。
- **SC-003**: `tf-work` 初始待办可经真实建版路径生成/读取（或经确认的等价方案），`tf-test-check` dry-run 与 apply 对对象测试状态闭环判定一致，`tf-dev-check` 封版触发/写入边界文档与代码一致。
- **SC-004**: 仓库与已安装技能一致且 `MANIFEST.sha256` 校验通过；全部变更证据脱敏保存，既有断言未删弱，未发布部署、未改历史/业务数据。
