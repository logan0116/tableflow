# TableFlow 规则总集

**自动生成，请勿手改。** 规则源：`docs/rules/current/`、`docs/rules/pending/`、`docs/rules/deprecated.yaml`。
迁移状态与新旧编号对照见 `docs/proposals/rules-id-map.yaml`。

生成命令：

```bash
python3 backend/scripts/build_rules_doc.py
```

## 对象规则

#### R-BUG-001　bug 用例关联只写 bug.关联用例

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`P15`
- 校验测试：`backend/tests/test_bug_case_link_052.py`, `backend/tests/test_skill_tf_register_086.py`

**规则**

bug-link-case 只把已存在的用例追加到 bug.关联用例；支持多个用例、重复幂等、
一个用例可挂多个 bug；不创建用例、不改用例来源字段、不改 bug 其他字段。

**判定**

bug_link_case ⇒ 追加 bug.关联用例 ∧ 不创建 case
∧ 不改 case 来源字段 ∧ 不改 bug 其他字段

**反例**

通过 bug 关联流程创建用例，或顺手修改用例来源字段/bug 状态。

#### R-BUG-002　用例归属与用户自建 bug 验证用例双向写入

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`P16`, `B5-55`
- 校验测试：`backend/tests/test_bug_fields_057.py`, `backend/tests/test_skill_tf_register_086.py`

**规则**

用例归属为「来源独立需求」「来源依赖需求」「来源bug」或「被缺陷的关联用例引用」，
至少满足其一。用户自建 bug 产生的验证用例：create-case 写 case.来源bug，
bug-link-case 写 bug.关联用例；test-check 发现 bug 复用已有用例时只写
bug.关联用例，不改用例原来的来源独立需求/来源依赖需求。

**判定**

user_bug_case ⇒ case.来源bug=bug ∧ bug.关联用例∋case
；reuse_case ⇒ 只写 bug.关联用例

**反例**

复用规格用例时把它的来源改成来源bug，或用户自建 bug 用例只写单边。

#### R-BUG-003　bug 完成判据（旧契约/双状态）

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-39`
- 校验测试：`backend/tests/test_bug_rules_105.py`, `backend/tests/test_dual_state_117_118.py`

**规则**

旧契约 bug.status == closed 为唯一完成判据；board@8/protocol@5 双状态项目以
bug.测试状态 == passed 为测试通过/关闭判据（bug.开发状态 == done 仅表示开发已解决，
不等同于测试通过/关闭）；测试状态 na 必须带当轮理由/裁决人/证据，不冒充 passed。

**判定**

旧契约 bug.status == closed；board@8 bug.测试状态 == passed（有效 na 为不适用裁决，
不等于 passed）

**反例**

旧契约把 closed 之外状态视为完成；board@8 仅开发状态=done 就视为关闭/测试通过；
na 无当轮理由/裁决人/证据。

#### R-BUG-004　bug 未完成判据（旧契约/双状态）

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-40`
- 校验测试：`backend/tests/test_bug_rules_105.py`, `backend/tests/test_dual_state_117_118.py`

**规则**

旧契约 bug.status != closed；board@8 双状态项目 bug.测试状态 != passed（开发状态=done 但
测试状态 pending/doing/failed 仍为未通过/未闭环）。

**判定**

旧契约 bug.status != closed；board@8 bug.测试状态 != passed

**反例**

把旧契约非 closed 或 board@8 测试状态非 passed（含仅开发 done）当成已完成。

#### R-BUG-005　bug 状态流转（旧契约/双状态）

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-41`
- 校验测试：`backend/tests/test_bug_rules_105.py`, `backend/tests/test_skill_dual_state_121.py`

**规则**

旧契约缺陷状态枚举为 open（待修）→ fixing（修复中）→ verifying（已修待验）→ closed
（已关闭）；closed 是完成判据的唯一终态状态，没有 na。经 105-AR 核对：引擎已强制旧契约
状态值域与完成判据，不设独立写入期顺序/不可逆状态机校验，中间流转由开发/测试技能流程遵守。
board@8 项目缺陷使用开发状态（pending/doing/done/rejected/dropped，开发 Agent 写）与
测试状态（pending/doing/passed/failed/na，测试 Agent 写；tf-test-check 按失败/通过结果
登记并梳理来源缺陷，来源为既有缺陷时登记原缺陷 failed 并复用、不关闭不新建，通过登记
passed；BUG-v1.23.39-02）：开发完成不等同测试关闭，测试 passed 才闭环，测试 na 需当轮
理由/裁决人/证据；开发 Agent 写测试状态/passed/closed 被拒绝并零写入。需求对象
（独立需求/依赖需求）不再设测试状态，测试状态/不适用裁决写入被拒绝（BUG-v1.23.39-01）。

**判定**

旧契约 status ∈ {open, fixing, verifying, closed} ∧ 无 na；
board@8 开发状态 ∈ {pending, doing, done, rejected, dropped} ∧ 测试状态 ∈ {pending,
doing, passed, failed, na} ∧ 开发只写开发状态/测试只写测试状态 ∧ na 三字段齐备

**反例**

开发 Agent 写测试状态=passed/closed；测试 Agent 写开发状态；旧契约出现未定义状态；
board@8 仅开发 done 就标记测试关闭；na 缺当轮裁决字段；需求对象仍接受测试状态写入。

#### R-BUG-006　bug 关闭须有修复证据或不修复结论

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-42`
- 校验测试：`backend/tests/test_gate_integrity_064.py`

**规则**

旧契约 closed 必须满足其一：修复版本有值且证据指向可核验的修复（提交号/构建/用例号）；
或证据写明「不修复」的结论与依据，且剩余事项为空。两者都不满足不得置 closed（写入期校验）。
board@8 双状态项目测试通过/关闭同样须以修复版本与可核验修复证据或明确不修复结论且剩余
事项为空支撑，不得仅凭状态空转置测试状态 passed。

**判定**

旧契约 closed ⇒ (修复版本有值 ∧ 修复证据可核验)
∨ (证据含不修复结论与依据 ∧ 剩余事项为空)；
board@8 测试状态 passed ⇒ 修复证据/不修复结论与剩余事项规则同样成立

**反例**

修复版本和证据都为空，或证据没有任何结论就把 bug 置为 closed/passed。

#### R-BUG-007　修复版本只记录修复所在版本

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-43`
- 校验测试：`backend/tests/test_contract_046.py`

**规则**

修复版本只记录「修在哪一版」，不参与完成判定；不修复时留空。

**判定**

修复版本 → 仅记录信息，不参与完成判定

#### R-BUG-008　严重度只记录影响程度

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-44`
- 校验测试：`backend/tests/test_bug_rules_105.py`

**规则**

严重度只记录影响程度，不进任何闸门；发布条件只看六节点与本版发现数，
不数未解决数，避免同一问题两个真相。

**判定**

严重度 ∉ 闸门条件

#### R-BUG-009　缺陷关联规格可为空表示暂未归因

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-45`
- 校验测试：`backend/tests/test_bug_rules_105.py`

**规则**

关联规格为空数组即「暂未归因」，允许存在；归因不改变缺陷状态与任何判定。

**判定**

关联规格 == [] ⇒ 暂未归因，允许存在

#### R-BUG-010　缺陷直接进入 bug 表，不走走需求分类树

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 旧编号：`B5-46`
- 校验测试：`backend/tests/test_bug_rules_105.py`

**规则**

缺陷不走需求分类树，发现即进 bug 表；缺陷引发的规格改动才按 classify 走
（改已 accepted 规格 → 依赖需求）。

**判定**

bug_intake ⇒ 直接进入 bug 表

#### R-BUG-011　发现版本挂载新缺陷触发版本处置

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/objects/bug.yaml`
- 校验测试：`backend/tests/test_found_bug_version_disposal_dep25.py`, `backend/tests/test_found_bug_empty_guard_155.py`, `backend/tests/test_bug_found_effect_094.py`

**规则**

新建缺陷使发现版本「本版发现」非空后，该版本⑥测试验收不得为 done，必须转为
failed、发布状态 dropped、写关闭理由/关闭时间、发布条件 false，并同步 alive=false；
与登记前⑥为 done/todo/doing/failed 无关。已封版/已发布/已 dropped 版本同样按幂等
口径处置并保留发布、交付、封存与历史证据；追加已有缺陷证据或关联不触发。
版本⑥置 done、发布预检/发布、普通关闭均不得绕过本版发现非空。
新契约字段存在但空/无值/计数 0 时无发现，处置不得关版；关系/计数不一致按数据异常
拒绝并报告具体缺陷编号与实际计数值，不擅自清空；缺陷测试 passed/closed 后仍保留关系
与计数历史事实，不得删除/清空关系或改挂关联已知bug 绕过；仅旧契约缺字段按旧兼容。

**判定**

register_new_bug ∧ found_version.本版发现非空 ⇒ ⑥failed ∧ dropped
∧ 关闭理由/时间 ∧ 发布条件 false ∧ alive=false；重复/同批同版幂等一次；
本版发现非空 ⇒ ⑥done/发布/关闭绕过统一拒绝
；新契约空/0 ⇒ 无发现不关版；关系/计数不一致 ⇒ 数据异常拒绝不清空
；缺陷关闭后关系/计数保留且不可绕过；旧契约缺字段旧兼容

**反例**

先登记 bug 后仍把⑥写 done；封版/已发布版本发现 bug 后仍保留 planned/done；
普通关闭只转 dropped 而不转⑥failed；重复处置改写关闭时间/历史。

#### R-CASE-001　用例必须有唯一来源且来源存在

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 旧编号：`P14`, `B5-51`
- 校验测试：`backend/tests/test_skill_tf_case_085.py`

**规则**

create-case 创建的每条用例必须且只能带「来源独立需求」「来源依赖需求」「来源bug」之一；
来源目标行必须存在；不检查来源版本关联、发现版本或第四灯状态。
085 起用例来源为三选一，并保留「被缺陷关联用例引用」的复用归属；创建时校验归属。
用例资产与版本解耦。

**判定**

create_case ⇒ source ∈ {来源独立需求, 来源依赖需求, 来源bug}
∧ 来源存在 ∧ 不检查来源版本/发现版本/第四灯

**反例**

同一用例填多个来源/无来源，或来源行不存在仍创建用例。

#### R-CASE-002　测试用例是规格验收场景的派生投影

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 旧编号：`B5-50`
- 校验测试：`backend/tests/test_skill_tf_case_085.py`

**规则**

测试用例是规格验收场景的派生投影，不是真源。一条 Acceptance Scenario 对应一条用例，
行 id 即场景号（如 008-US1-AS1）；spec 改动后由同步脚本按场景号幂等更新，
禁止在看板上手工改写步骤与预期。085 起 tf-create-case 可按 spec 设计新增自定义场景用例
（<来源>-Cnn），仍不修改 spec；真源是 spec，用例是单向记录。

**判定**

一条 Acceptance Scenario 对应一条用例；同步脚本按场景号幂等更新；
看板不得手工改写步骤与预期；自定义用例不修改 spec

#### R-CASE-169-001　tf-create-case 给出可执行九步标准设计流程

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`

**规则**

tf-create-case SKILL.md 与测试 Agent 设计提示词/方法规范必须完整给出“理解目标→识别
实体角色状态→提取规则验收与不可破坏事实→识别潜在错误结果及影响→选择适用方法→设计
正常/异常/边界/组合/关联场景→编写可观察可复核预期→复核已有用例复用与缺口→记录”
九步标准流程，每步有输入、判断要点与可产出物，流程可实际执行而非关键词罗列。

**判定**

docs/SKILL/prompt 含完整九步顺序与每步输入/判断/产出
∧ 测试 Agent 可按流程产出目标/实体状态/规则/风险/方法/场景/预期/复核记录

**反例**

仅罗列方法关键词无流程；缺少步骤/输入/产出；无法据文档实际设计交付。

#### R-CASE-169-002　方法规范完整覆盖八类测试设计方法及适用条件示例

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`

**规则**

方法规范必须覆盖等价类划分、边界值分析、决策表、状态迁移、业务场景串联、异常恢复、
数据一致性、探索性测试八类方法，逐类写明适用条件、选择建议/判断问题与可理解示例；
Agent 能按规格特征选择组合并解释不适用理由，而非只按既有验收场景抄录。

**判定**

八类方法均有适用条件/选择建议/示例 ∧ 可按规格特征选择方法组合并记录依据
∧ 不适用方法说明理由

**反例**

缺任一方法；只给方法名无适用条件/示例；仅逐条抄录既有场景无方法选择依据。

#### R-CASE-169-003　预期结果八要素与标准用例正反例完整可套用

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`

**规则**

文档必须明确预期结果覆盖应变化、必须保持不变、关联对象、计算结果、历史事实、下游
业务、失败原子性、幂等八类观察维度，并提供可直接套用的标准用例模板、具体可判定
正例与空泛反例；示例只使用现有用例字段，强调可观察可复核、避免主观结论。

**判定**

预期结果细则含八要素 ∧ 标准用例模板可用现有字段 ∧ 正例具体可判定、反例为空泛短语
∧ 明确应变化与必须保持不变

**反例**

只说“预期具体”未列八要素；无模板/正反例；示例要求新增字段或依赖主观结论。

#### R-CASE-169-004　高风险反向思考清单覆盖越权异常原子性幂等与历史下游并产出用例或缺口

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`

**规则**

方法规范/SKILL.md 的高风险反向思考清单必须要求主动考虑越权/非法输入、边界与异常、
失败原子性与回滚、幂等/重复操作、历史事实与下游业务影响；按清单可产出对应用例，
对确实不适用项写明缺口/排除理由，不局限于正常路径或正向验收场景。

**判定**

清单覆盖越权/非法输入、边界异常、失败原子性回滚、幂等重复、历史下游
∧ 高风险片段可产出对应用例或明确缺口/排除理由 ∧ 设计不止于正常路径

**反例**

只设计正常路径；清单缺幂等/回滚/历史下游；不适用项无理由或静默跳过。

#### R-CASE-169-005　新增或更新空泛预期结果硬拒绝零写入批量原子并定位条目

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

新增用例或更新时本次显式提交/修改预期结果，若为空、空白、仅标点或仅由“结果正确/
操作正常/符合预期/正常/成功”等已确认空泛短语及其标点/斜杠组合构成，tf-create-case
必须在写入前硬拒绝并给出清晰原因（预期结果不具体/需写明可观察对象与判定依据），
业务表零写入且既有记录不变；批量任一项空泛时整批零写入并定位拒绝项。

**判定**

create/update_vague_expect ⇒ 写入前拒绝 ∧ 明确原因 ∧ 业务零写入/既有不变
∧ 批量任一项空泛 ⇒ 整批零写入 ∧ 定位条目；dry-run 同样预检拒绝

**反例**

空泛预期被写入；批量部分写入；错误无原因/定位；dry-run 不校验却 apply 拒绝。

#### R-CASE-169-006　具体可判定预期通过且不因长度业务术语或轻微泛化误拒

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

预期结果包含可观察的具体对象、字段/状态变化、HTTP 状态/错误码、权限/越权、历史或
下游结果等可判定信息时，脚本必须通过校验并正常记录/更新；长文本、业务术语及“具体
可观察结果+轻微泛化措辞”（如提示错误且历史记录保持不变）不得被长度阈值或禁用词误拒；
仅空泛短语对照仍被拒绝。

**判定**

concrete_expect ⇒ 通过写入/更新 ∧ 回读一致
∧ 长文本/业务术语/具体+轻微泛化不误拒 ∧ 仅空泛仍拒绝

**反例**

按长度或关键词误拒具体断言；具体+轻微泛化被拒；空泛对照被放行。

#### R-CASE-169-007　历史存量空泛预期读取与无关字段更新不回溯且显式新空泛仍拒绝

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

历史存量空泛预期用例必须可正常读取；通过 tf-create-case 更新标题、操作步骤、前置
条件或优先级等未提交预期结果的字段时不得回溯拒绝或改写旧预期，允许只提交 case_id
与变更字段；本次显式提交新空泛预期仍拒绝且旧值不变；将历史空泛预期显式改为具体
可判定断言允许通过并保留历史其他字段。

**判定**

read_history_vague ⇒ 正常返回不改写；update_unrelated_without_expect ⇒ 成功 ∧ 旧预期原样
∧ 显式新空泛 ⇒ 拒绝 ∧ 旧值不变；update_history_to_concrete ⇒ 成功

**反例**

读取历史用例被拒；更新无关字段被回溯拒绝或改写旧预期；显式新空泛被放行。

#### R-CASE-169-008　前置条件缺失与重复近似用例输出分级警告且不阻断

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

前置条件缺失、与已有用例完全重复、或标题/步骤/预期近似但不同的用例，以及同批内
重复/近似，tf-create-case 必须输出可定位的分级警告：缺失前置条件为中等级、完全重复
为高等级、近似重复为低等级（至少区分较高与较低等级），警告指向用例位置/字段或
重复目标；均不得阻断新增/更新、不得升级为强制门禁。

**判定**

missing_precondition ⇒ 中等级 warning 定位用例/字段 ∧ 写入成功
；exact_duplicate ⇒ 高等级 warning 指向目标 ∧ 写入成功
；near_duplicate ⇒ 低等级 warning 指向目标 ∧ 写入成功；warnings 不入 errors

**反例**

缺前置条件被拒或静默；重复/近似无警告或等级不区分；警告阻断写入或成强制门禁；
批量同批重复漏报。

#### R-CASE-169-009　沿用现有用例字段与契约且既有来源优先级编号校验保持

- 状态：active ｜ 范围：new ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

本轮能力建设只能沿用现有用例字段（用例号、用例名、来源三选一、前置条件、操作步骤、
预期结果、优先级等），不新增业务表、不新增必填字段、不修改契约；既有来源唯一且
存在、优先级 P0/P1/P2、编号/用例号与必需字段校验、来源多选/缺失拒绝等语义保持，
不因预期校验改变旧行为。

**判定**

无新增业务表/必填字段/契约字段 ∧ 现有用例字段与来源/优先级/编号/来源存在校验保持
∧ 空泛预期边界与具体预期语义正确

**反例**

新增第二套用例表/必填字段/契约；来源多选或非法优先级被放行；编号规则退化。

#### R-CASE-169-010　现有测试夹具空泛预期同步为具体可判定断言且不改弱测试

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`, `backend/tests/test_skill_tf_register_086.py`

**规则**

必须扫描并同步调整现有测试夹具中空泛预期结果（如“预期/预期结果/结果正确/回归通过/
不再复现/e”等）为与场景一致的具体可观察、可判定断言，保留并增强原断言，不删除测试、
不降低覆盖，不改变来源唯一性/优先级/契约；不把开发自动化测试结果当作测试 Agent
独立设计结论。

**判定**

现有夹具 vague expected 同步为具体断言 ∧ 原断言不删弱 ∧ 来源/优先级/契约不变
∧ 自动化测试与测试 Agent 独立设计分别记录

**反例**

夹具仍大量写“预期/结果正确”；为通过校验删除断言或测试；把开发自动化当独立设计。

#### R-CASE-169-011　旧契约和历史项目按显式绑定兼容不回溯不静默迁移

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

旧契约 board@5/6/7 或未迁移/历史项目继续按既有字段与显式绑定读取/执行既有流程，
不因新增空泛预期校验回溯拒绝历史存量、不静默补救或迁移数据、不误写新字段；
兼容说明明确新增硬拒绝仅作用新增或更新时本次显式提交的预期结果。

**判定**

legacy_contract/history ⇒ 读取与既有流程兼容 ∧ 历史空泛不回溯 ∧ 不补写/迁移字段
∧ 兼容说明写清作用边界

**反例**

旧项目历史数据被新校验拒绝或改写；静默补写新字段/迁移；兼容说明缺失或与行为矛盾。

#### R-CASE-169-012　Agent 与脚本职责边界清晰且不新增未确认硬拒绝或门禁

- 状态：active ｜ 范围：new ｜ 执行方：skill, human
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

文档必须明确 Agent 负责业务目标理解、实体角色状态识别、规则/不可破坏事实提取、
方法选择、高风险判断与业务断言正确性；脚本仅执行已确认确定性规则（空泛预期硬拒绝、
缺失前置条件与重复/近似分级警告、既有必需/来源/优先级校验），不得在未确认范围外新增
硬拒绝或强制门禁，不用脚本/开发自动化测试替代测试 Agent 独立设计。

**判定**

文档列明 Agent/脚本分工 ∧ 脚本硬拒绝仅限已确认口径（空泛预期）∧ 警告不阻断
∧ 无未确认新增门禁/强制字段

**反例**

脚本代替业务判断；新增未确认阻断条件；把自动化测试结果冒充独立设计。

#### R-CASE-169-013　清单调整缺陷处置跨版本与界面实际可用性验收案例可执行

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`

**规则**

方法规范/验收案例必须至少覆盖清单调整、缺陷处置决策表、跨版本进度、界面实际可用性
四类场景，展示适用方法、具体预期结果（应变化与必须保持不变）、正例/反例及已有用例
复用/缺口复核；不得用当前实现行为反推业务需求。

**判定**

四类案例均含方法选择、应变化、必须保持不变、正反例、复用/缺口复核
∧ 预期可观察可判定 ∧ 不依赖当前实现细节反推需求

**反例**

缺任一案例；只有方法名无具体预期；正反例模糊；照抄当前实现代替业务需求设计。

#### R-CASE-169-014　自动化回归与静态检查覆盖硬拒绝历史分级警告夹具与旧回归

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`, `backend/tests/test_skill_tf_register_086.py`

**规则**

必须补充自动化回归覆盖空泛预期硬拒绝零写入/批量原子定位、具体预期通过、历史存量
不回溯与无关字段局部更新、缺失前置条件与重复/近似分级警告、夹具具体断言同步、
旧契约与既有来源/优先级/编号行为；静态检查（ruff、契约/漂移/规则/技能字段/规则
文档）与后端全量/前端测试构建保持通过，既有断言不删弱。

**判定**

专项回归覆盖确认硬拒绝/历史/警告/夹具/旧契约路径 ∧ 旧回归与静态/前端检查全绿
∧ 未删弱既有断言

**反例**

只测单个函数漏批量/历史/警告；既有测试被删弱；静态/全量检查失败。

#### R-CASE-169-015　证据区分测试 Agent 独立设计样例与开发自动化测试结果

- 状态：active ｜ 范围：new ｜ 执行方：human
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_169.py`, `backend/tests/test_skill_tf_case_085.py`

**规则**

验收证据必须分别记录测试 Agent 独立设计样例与开发自动化测试结果，互不冒充；
说明已确认硬拒绝/警告范围之外无新增门禁，历史与失败证据保持可追溯且日志脱敏；
不以开发自动化测试通过代替测试 Agent 独立设计验收。

**判定**

独立设计证据与开发自动化证据分别归档/标注 ∧ 未冒充 ∧ 未新增确认外门禁
∧ 证据可核对、失败/历史脱敏保留

**反例**

用开发自动化测试日志充当测试 Agent 独立设计验收；证据混在一起无法区分；
未确认门禁被静默加入。

#### R-CASE-170-001　风险驱动覆盖分析沿用现有规格规则用例清单且不新增数据源/文件/字段

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

覆盖分析只使用现有规格、规则源、用例库与版本用例清单，不强制新增第二套数据源、test-plan.md 或新业务字段，重复只读运行可复核；不破坏唯一来源与既有字段。

**判定**

仅用既有规格/规则/用例/清单输出风险分级/矩阵；无新增数据源/test-plan.md/字段，重复运行一致

**反例**

强制新增第二套数据源/test-plan.md/业务字段；改写清单或唯一来源

#### R-CASE-170-002　高风险八类业务识别合法成功非法拒绝临界状态历史一致失败恢复与下游判定

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

发布/关闭、缺陷处置、六灯推进、清单冻结/调整、测试结论与责任归属、数据迁移恢复、历史事实保留、跨版本顺延/重挂八类高风险业务需识别并核对六方向，给出可定位风险提示与覆盖项，不以数量替代判断。

**判定**

八类高风险域命中 ⇒ 六方向检查/风险提示/定位；业务风险判断由 Agent/人工复核

**反例**

仅统计用例数量；漏高风险域或方向；把风险判断包装成机器定论

#### R-CASE-170-003　普通查询提示文案低风险界面按实际风险匹配深度且保留必要可观察核对

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

普通查询/列表/提示文案/低风险界面按风险匹配设计深度，保留基本验收与可观察结果核对，不机械套用高风险数量/深度，不把不适用维度误报为缺口，也不跳过必要结果验证。

**判定**

低风险 ⇒ basic 深度 ∧ 基本验收可观察证据 ∧ 非必要高风险维度标 not_applicable 不列缺口

**反例**

低风险机械套高风险深度；或跳过基本可观察结果验证；不适用误报缺口

#### R-CASE-170-004　覆盖维度适用性区分适用/不适用/证据不足并回链可核对用例断言

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

覆盖分析对业务规则、验收条件、异常分支、边界、状态组合、生命周期、跨对象/跨版本、历史数据、失败恢复、界面实际可用性逐维标注适用/不适用/证据不足及理由；不适用不列缺口，无实际断言不报已覆盖，适用项回链具体用例/证据。

**判定**

维度状态 ∈ covered/gap/insufficient_evidence/not_applicable ∧ 有理由/定位；仅真实断言计 covered

**反例**

把不适用报缺口；把无证据/空泛预期报 covered；仅凭路径存在宣称覆盖

#### R-CASE-170-005　覆盖矩阵与缺口报告建立风险维度规则验收用例证据关系并定位问题

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

覆盖矩阵回链风险/维度/规格或规则/验收条件/已有用例/证据；缺口报告逐项列出缺覆盖、证据不足、重复/近似用例、无效/断链引用、适用范围不明及定位与建议动作，不以单一百分比替代，不自动删改用例。

**判定**

矩阵行含风险/维度/规格规则/验收/用例/断言/定位；缺口明细含问题/定位/建议；no auto modify

**反例**

仅给数量/百分比；缺口无定位/建议；自动删改用例或伪造覆盖

#### R-CASE-170-006　第二灯设计评审三层清单区分确定性错误、风险复核与用户决定

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

设计评审清单分层输出确定性错误（仅既有已确认格式/来源/清单/引用一致性校验）、需 Agent/人工复核风险提示、需用户决定业务问题，互不混淆；每项含依据、责任方、建议动作与定位，风险不是确定失败，用户决策列候选/影响/需拍板点。

**判定**

review_checklist 三列表互斥分层 ∧ 每项 basis/owner/action/locator ∧ 用户决策含候选/影响/拍板点

**反例**

把业务判断包装成确定性错误；风险提示与用户决策混淆；缺依据/责任方/动作

#### R-CASE-170-007　第一阶段缺口与风险提示不新增阻断且既有流程责任冻结历史不变

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

第一阶段缺口/风险提示仅为报告与评审提示，不阻断清单写入或第二灯推进；既有已确认校验、六节点流程、唯一测试责任、清单冻结/退灯、历史保留保持不变；未来新增阻断须另提具体规则/影响/回退经用户确认。

**判定**

gap/risk ⇒ 不阻断既有清单写入/②推进 ∧ 既有确认校验仍生效 ∧ 无未确认新增门禁/字段

**反例**

以新增风险报告阻断写入/②；放松既有校验；擅自新增未确认强制门禁

#### R-CASE-170-008　评审与缺口报告可重复可定位且历史存量清单不被自动改写或回溯补字段

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

风险覆盖/缺口/评审入口可重复只读运行，输出稳定可定位；不自动改写历史存量、既有清单、用例、字段/契约，不回溯补写新字段或第二数据源；可在现有查询/回执输出复核。

**判定**

重复运行结果稳定 ∧ 定位到规格/规则/用例/缺口/动作 ∧ 运行前后历史/清单/用例/契约不变

**反例**

运行改写业务数据/历史；要求维护第二套文件；输出不稳定或不可定位

#### R-CASE-170-009　新增需求变更历史缺陷拆分解除范围用例责任规则变化后输出受影响设计重分析

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

新增/变更需求、历史缺陷、拆分解除、范围调整、用例新增/修改/失效、测试责任变化、规则更新后，重分析列出受影响规格/规则/维度/已有用例/需补充或复核缺口与依据，支持复用避免重复设计，不误报未受影响项、不遗漏明显受影响项，不篡改业务事实。

**判定**

change ⇒ affected specs/rules/dimensions/cases + gaps + reuse basis ∧ 未受影响项不误报 ∧ 不改写事实

**反例**

重分析无输出/漏受影响项/全量误报；自动改业务事实

#### R-CASE-170-010　重分析复用已有有效用例并保留来源且不自动改清单或绕过冻结

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

重分析优先复用已有可判定用例并保留来源、优先级、唯一来源与编号，不强制重复新建；不自动创建/修改用例或版本清单；冻结/④done 版本仅报告并沿用既有受权 manifest/adjust 权限/预期修订/原因/审计/历史语义，不绕过冻结。

**判定**

复用建议含 case_id/source/依据 ∧ 不强制新建 ∧ no auto manifest write ∧ 冻结仅提示既有受权入口

**反例**

为受影响规则强制重复建例；自动改清单/绕过冻结；破坏唯一来源/优先级

#### R-CASE-170-011　历史版本冻结清单与旧契约项目只读重分析兼容不静默迁移补字段

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

历史版本、冻结清单与旧契约 board@5/6/7/未迁移项目可只读重分析，按既有绑定/历史语义解释，不误套新字段/数据源，不静默迁移/补写字段或改写历史清单/用例/版本状态；清单变更仅走既有受管入口；新契约项目分析正常。

**判定**

历史/旧契约 ⇒ 只读分析可用 ∧ 不误套/不迁移/不补写/不改写历史 ∧ 清单变更仅既有受权路径

**反例**

历史项目分析报缺新字段；静默迁移/补写；自动改历史清单

#### R-CASE-170-012　脚本与Agent人工职责边界清晰且不新增未确认硬拒绝门禁

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

文档与实现明确 Agent/人工负责业务理解、风险分级、维度适用性、方法选择、设计质量与用户决策；脚本仅做既有数据上的确定性统计/矩阵/定位/提示/既有规格前置校验与报告，不新增未确认硬拒绝/强制门禁/字段/表，不改变流程/冻结/历史，不把开发自动化测试当独立设计。

**判定**

Agent/脚本职责写入文档 ∧ 脚本无未确认硬拒绝/门禁/字段/表 ∧ 帮助/docstring/SKILL/提示词一致

**反例**

脚本代替业务判断；新增未确认门禁；自动化测试冒充独立设计

#### R-CASE-170-013　tf-test-plan 文档提示词与报告示例覆盖全部第二阶段能力及旧契约兼容

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

更新 tf-test-plan SKILL/提示词/方法规范/报告示例，覆盖风险驱动、维度适用性、矩阵/缺口、评审三层、重分析/复用、报告字段示例、脚本/Agent 边界与旧契约兼容；示例可套用且与输出一致，不要求新增第二数据源/test-plan.md/字段，不反推需求或混淆自动化与独立设计。

**判定**

文档/示例含全部能力与字段 ∧ 与脚本输出结构一致 ∧ 无新增数据源/文件/字段要求 ∧ 旧契约说明完整

**反例**

文档缺能力/示例与输出不一致；要求新数据源/文件/字段；删弱既有流程说明

#### R-CASE-170-014　既有tf-test-plan行为保留含来源用例缺陷关联清单冻结调整责任与预览零副作用

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

保留既有第二灯行为：已知缺陷关联用例全部纳入、版本用例清单安全写入与顺序/重复/非法项语义、④done 冻结/普通追加拒绝、授权 manifest/adjust、唯一测试责任、--select --dry-run 零副作用与旧契约兼容；BUG-v1.23.39-01 起需求对象不再设测试状态，不再强制每份独立规格至少一条来源用例入清单、也不因需求历史测试状态自动全量纳入其全部来源用例，仅按本次变更/回归所需与已知缺陷关联用例选例；不因新增分析改变拒绝/放行或删弱断言。

**判定**

既有 ② 来源/缺陷关联/清单/冻结/授权/责任/预览零副作用/旧契约行为回归全绿 ∧ 未删弱断言

**反例**

分析入口旁路或改变既有门禁；删弱断言；破坏预览零副作用/旧契约

#### R-CASE-170-015　专项与全量自动化回归及静态检查覆盖170全部路径与既有回归

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/case.yaml`
- 校验测试：`backend/tests/test_case_design_170.py`

**规则**

新增专项回归覆盖风险分级/八域六方向/低风险匹配/维度适用性/矩阵缺口/评审三层/无新增阻断/变化重分析复用/旧契约/边界非法；运行既有 146/148/152/118/142 等回归、后端全量、ruff、契约/漂移/规则/技能字段/规则文档与前端测试构建，断言不删弱、证据可核对、独立设计不被自动化冒充。

**判定**

170 专项测试与既有回归/静态/前端检查全绿 ∧ 关键路径覆盖 ∧ 未删弱/跳过/伪造 ∧ 证据区分独立设计

**反例**

漏关键路径；测试删弱/跳过；静态或全量失败；自动化冒充独立设计

#### R-DLV-001　交付状态枚举

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/delivery.yaml`
- 旧编号：`P3-16`
- 校验测试：`backend/tests/test_delivery_073.py`

**规则**

交付状态为 sealed / released；尝试结果为 pass / fail；阻塞为 open / resolved；
后继为 bound / verified / released。

**判定**

delivery.state ∈ {sealed, released}
∧ attempt.result ∈ {pass, fail}
∧ block.status ∈ {open, resolved}
∧ successor.state ∈ {bound, verified, released}

#### R-JRN-001　用户旅程失败只返回缺陷候选与确认信息

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/journey.yaml`
- 旧编号：`P33`
- 校验测试：`backend/tests/test_journey_075.py`

**规则**

旅程尝试 outcome=fail 时只记录失败尝试、run 失败事实、attempt 事件与 revision 递增，
不自动创建缺陷、派修待办、继任版本/链接或 delivery_vetoes；响应含 defect_candidate
（type=bug、标题/严重度/来源/发现版本/证据/用例/requires_confirmation/next_step）
与 requires_confirmation=true，defect_id/fix_work_id/successor 为 null、vetoed=false；
登记须用户经 tf-register 确认单+确认号后续执行；同操作重放返回同一尝试/候选；
重复失败只追加尝试；失败尝试继续阻断⑥；历史 veto 与后继只读接口兼容。

**判定**

journey_fail ⇒ 记录 attempt ∧ 返回 defect_candidate ∧ requires_confirmation
；不写 bug/work/successor/veto；重放同回执；⑥遇 failed attempt 拒绝
；用户确认后 tf_register 登记

**反例**

旅程失败自动建 bug/派修/继任/永久否决；无确认号自动登记；
失败后 pass 改判⑥通过；重放重复写；删除历史 veto 兼容读取。

#### R-REQ-001　独立需求跨版本唯一

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`C1`, `B5-07`
- 校验测试：`backend/tests/test_board_rules_033.py`

**规则**

同一独立需求在所有版本的「独立需求管理」中最多出现一次。
写入期校验：违规返回 400，并指出已占用的版本号与该需求编号。

**判定**

count({ver | spec_id ∈ ver.specs}) ≤ 1

**反例**

026-AR 已属 v0.7.1，再把它加入 v0.8.0 的独立需求管理。

#### R-REQ-002　依赖需求跨版本唯一

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`C2`, `B5-08`
- 校验测试：`backend/tests/test_board_rules_033.py`

**规则**

同一依赖需求在所有版本的「依赖需求管理」中最多出现一次。
写入期校验：违规返回 400，并指出已占用的版本号。

**判定**

count({ver | dep_id ∈ ver.changes}) ≤ 1

**反例**

DEP-06-BR 已属 v0.7.3，再把它加入另一个版本。

#### R-REQ-003　依赖需求不早于其独立需求

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`C3`, `B5-09`
- 校验测试：`backend/tests/test_board_rules_033.py`

**规则**

依赖需求所在版本不得早于其关联的任一独立需求所在版本；允许同版本。
关联多份规格时，以其中最晚交付者作为比较基准。

**判定**

ver(dep) ≥ max(ver(indep) | indep ∈ dep.specs)

**反例**

026-AR 交付于 v0.7.1，把关联它的依赖需求挂到 v0.7.0。

#### R-REQ-004　依赖需求只关联已验收的规格

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`C4`, `B5-10`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

依赖需求的前提是目标规格已 accepted；规格尚未 accepted 时按 classify.in_place
直接改规格与其独立需求行，不开依赖需求。

**判定**

∀spec ∈ dep.specs: spec.acceptance == accepted

**反例**

034-AR 仍是 pending，为它新开一条依赖需求。

#### R-REQ-005　dropped 是终态

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`L1`, `B5-28`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

已放弃的独立需求不得改回 pending/accepted/rejected。

**判定**

previous.acceptance == dropped ⇒ merged.acceptance == dropped

**反例**

034-AR 已 dropped，再把它改成 accepted。

#### R-REQ-006　已放弃的需求不得挂版本

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`L4`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

dropped 的独立需求不能再加入任何版本。

**判定**

merged.acceptance == dropped ⇒ spec ∉ ver.specs

**反例**

把已 dropped 的 034-AR 加入 v0.8.0。

#### R-REQ-007　已放弃的规格不得新开依赖需求

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`L5`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

已放弃的规格不得新开依赖需求：能力未建立时没有可修改的对象，要重做请新建独立需求。

**判定**

∀spec ∈ dep.specs: spec.acceptance ≠ dropped

**反例**

为已 dropped 的 034-AR 新建 DEP-09-BR。

#### R-REQ-008　回归置 passed 须完成完整变更

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`D1`, `B5-12`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

受影响条款、一致性检查、集成验收三项都必须非空；缺任一项返回 400。
补丁不因规模小免除流程，但可复用既有设计与宪法并记录来源。

**判定**

merged.regress == passed ∧ previous.regress ≠ passed ⇒ 三项均非空

**反例**

DEP-A 从 doing 改成 passed，三项流程字段全空。

#### R-REQ-009　规格修订 not_needed 须写判定依据

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`D2`, `B5-13`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

规格修订取 not_needed 时必须同时给出判定依据（证据字段非空），
说明为什么本次改动不产生规格内容变化。

**判定**

merged.spec_revision == not_needed ∧ previous ≠ not_needed ⇒ 证据 ≠ ''

**反例**

规格修订选 not_needed，证据为空。

#### R-REQ-010　独立需求完成判据

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-01`
- 校验测试：`backend/tests/test_board_rules_033.py`

**规则**

spec.acceptance == accepted。

**判定**

spec.acceptance == accepted

#### R-REQ-011　依赖需求完成判据

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-02`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

change.regress == passed。

**判定**

change.regress == passed

#### R-REQ-012　依赖需求状态流转

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-03`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

todo（未合入）→ doing（已合入待验）→ passed / failed；没有 na。

**判定**

todo → doing → passed / failed；无 na

#### R-REQ-013　依赖需求通过须能指向证据

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-04`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

passed 必须能指到证据（提交号/构建/截图/用例号）；确认不受影响也记 passed，
理由写进证据。

**判定**

passed ⇒ 证据可指向提交号/构建/截图/用例号

#### R-REQ-014　独立需求进入 accepted 的前置条件

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-05`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

只有 implement == done 时才允许置 accepted（写入期校验）。

**判定**

acceptance == accepted ⇒ implement == done

#### R-REQ-015　置 accepted 后交付记录冻结

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-06`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

置 accepted 后冻结的是该次交付记录（范围、结论、证据不再改写），规格内容不冻结；
再改动一律开变更单（dep）并形成新修订，原独立需求不重新打开。

**判定**

accepted ⇒ 交付记录冻结；规格内容可经依赖需求修订

#### R-REQ-016　依赖需求是一次完整变更

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-11`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

037：依赖需求是一次完整变更，依次具备——增量说明、每份目标规格的基线修订与受影响条款、
统一设计与任务、逐份一致性检查、各目标验证与跨规格集成验收、产出新修订。
缺项不得置 passed。

**判定**

完整变更六项齐全；缺项不得置 passed

#### R-REQ-017　依赖需求产出的规格修订标识

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-14`
- 校验测试：`backend/tests/test_per_spec_revision_037.py`

**规则**

依赖需求产出的规格修订标识 = <依赖需求编号>@<所在版本>；
规格的当前生效修订据此推导。

**判定**

修订标识 = <依赖需求编号>@<所在版本>

#### R-REQ-018　无实际增量的关联不构成依赖需求

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-15`
- 校验测试：`backend/tests/test_change_flow_037.py`

**规则**

没有实际增量（无受影响条款）的关联不构成依赖需求；仅仅把几份规格连起来不产生交付工作，
应使用规格之间的关联而不是依赖需求。

**判定**

无受影响条款 ⇒ 不构成依赖需求

#### R-REQ-019　规格结构下限

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-16`
- 校验测试：`backend/tests/test_spec_structure_039.py`

**规则**

039：每份规格必须具备 User Scenarios & Testing、Functional Requirements、Edge Cases
三个章节，且 User Story ≥2、验收场景 ≥5、功能需求 ≥6、边界情况 ≥3。低于下限或缺章节
不得置 speckit-specify 状态=done，也不得推进版本需求设计节点。

**判定**

三个章节齐全 ∧ US≥2 ∧ 场景≥5 ∧ FR≥6 ∧ 边界≥3

#### R-REQ-020　验收场景必须写成 Given/When/Then 形式

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-17`
- 校验测试：`backend/tests/test_spec_structure_039.py`

**规则**

验收场景必须写成 `1. **Given** … **When** … **Then** …` 的可判定形式；
缺任一要素的场景不会被派生为用例，属于静默丢失，必须作为缺陷修正，不得忽略。

**判定**

场景行含 Given ∧ When ∧ Then

#### R-REQ-021　功能需求与验收场景应建立可追溯引用

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-18`
- 校验测试：`backend/tests/test_spec_structure_039.py`

**规则**

039：功能需求与验收场景应建立可追溯引用——场景行内标（FR-001），
或需求行列出覆盖它的场景号。存量规格大多未建立引用，当前在结构报告里呈现为缺口
而不是门禁；新规格应从正文起就带引用。

**判定**

场景行内标（FR-xxx）∨ 需求行列出覆盖场景号

#### R-REQ-022　规格当前生效修订的判定

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-24`
- 校验测试：`backend/tests/test_per_spec_revision_037.py`

**规则**

规格的当前生效修订 = 最近一条「回归状态=passed 且 规格修订=done」的依赖需求。
没有任何此类依赖需求时，当前修订为首次修订，来源指向它的独立需求。

**判定**

current_revision = 最近 passed ∧ 修订 done 的依赖需求；否则首次修订

#### R-REQ-023　原独立需求验收结论只覆盖当时交付范围

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-25`
- 校验测试：`backend/tests/test_per_spec_revision_037.py`

**规则**

原独立需求的验收结论只覆盖它当时交付的范围，不得用于证明后续修订已通过；
后续修订的验证结论由产生它的依赖需求自带。

**判定**

原需求 accepted ⇏ 后续修订通过；后续修订结论取自其依赖需求

#### R-REQ-024　独立需求终态只有 accepted 与 dropped

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-26`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

独立需求的终态只有两个：accepted（完成）与 dropped（放弃）；
pending 与 rejected 都是过程态，不得当作终态使用。

**判定**

terminal ∈ {accepted, dropped}；pending/rejected 为过程态

#### R-REQ-025　放弃独立需求的记录与前置条件

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`L2`, `L3`, `B5-27`
- 校验测试：`backend/tests/test_spec_lifecycle_034.py`

**规则**

置 dropped 时必须同时给出放弃理由与放弃时间；必须先摘除该需求与所有版本的关联，
仍在版本里的需求不得直接放弃；放弃保留当时的阶段状态与未完成结论，
不得回写为 accepted。

**判定**

merged.acceptance == dropped ⇒ 放弃理由 ≠ '' ∧ 放弃时间 ≠ null
∧ {ver | spec ∈ ver.specs} == ∅ ∧ 不回写 accepted

**反例**

只把验收状态改成 dropped，不给理由和时间；或还挂在版本就直接置 dropped。

#### R-REQ-026　拆分独立需求的记录与条件

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`L6`, `B5-29`
- 校验测试：`backend/tests/test_split_034.py`

**规则**

拆分（034）：仅当独立需求尚未 accepted 时允许；已 accepted 的需求不接受拆分，
范围变化走依赖需求。把部分条款或场景移交给一条新建的关联需求，原需求保留其余部分
继续交付；原需求必须记录拆分时间、移交条目与承接方编号，承接方必须反向指回原需求。
被移交条目从原需求移出，不得两处同时生效。

**判定**

拆分记录 ≠ '' ∧ previous ≠ '' ⇒ merged.acceptance ≠ accepted
∧ 记录拆分时间/移交条目/承接方编号 ∧ 承接方反向引用 ∧ 条目不得两处生效

**反例**

036-AR 已 accepted，还给它写拆分记录。

#### R-REQ-027　拆分不是终态

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/requirement.yaml`
- 旧编号：`B5-30`
- 校验测试：`backend/tests/test_split_034.py`

**规则**

拆分不是终态，是范围调整动作；原需求继续存在，最终按其保留范围判定 accepted 或 dropped。

**判定**

拆分 ⇏ 终态；原需求继续存在并按保留范围判定终态

#### R-RUN-001　run 状态与结果一致性

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/run.yaml`
- 旧编号：`B5-38`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

写入期校验：run.state == todo 时 run.result 必须为空；run.state == done 时
run.result 必须非空。两者不一致返回 400。

**判定**

run.state == todo ⇒ run.result 为空
∧ run.state == done ⇒ run.result 非空

**反例**

todo 状态带 result，或 done 状态不带 result。

#### R-RUN-002　执行记录只由版本表的 runs 持有

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/run.yaml`
- 旧编号：`B5-56`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

执行记录只由版本表的 runs 持有；run 行不得再有指向版本的字段
（引擎禁双向，且会造成两个真相）。

**判定**

run.版本字段不存在；版本.runs 是唯一持有关系

#### R-RUN-003　每条执行记录必须指向一条用例

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/run.yaml`
- 旧编号：`B5-57`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

每条执行记录必须指向一条用例（run.case 非空）；未纳入本版本的用例不建记录行。

**判定**

run.case 非空；未纳入本版本的用例不建记录

#### R-RUN-004　同一版本同一用例只允许一条执行记录

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/run.yaml`
- 旧编号：`B5-58`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

同一版本内同一用例只允许一条执行记录；重跑就地更新该行（结果/证据/时间/执行人），
不新建。

**判定**

count(run | version ∧ case) ≤ 1；重跑就地更新

#### R-RUN-005　放行标记落在执行行上

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/run.yaml`
- 旧编号：`B5-60`
- 校验测试：`backend/tests/test_test_accept_036.py`

**规则**

放行标记落在执行行上：waived=waived 时必须同时给出批准人与理由；缺任一视为未放行。
执行结果重跑为 pass 后标记失效，不再计入放行清单。

**判定**

waived=waived ⇒ 批准人非空 ∧ 理由非空；重跑为 pass ⇒ 标记失效

**反例**

只标 waived 没有批准人或理由仍视为放行；重跑 pass 后仍保留放行。

#### R-VER-001　已记录验收结论不可被后续版本改写

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B6-08`, `B5-61`
- 校验测试：`backend/tests/test_test_accept_036.py`

**规则**

已记录验收结论不可被后续版本改写；当前资格与历史结论分开，读取按当前事实复算。
版本测试验收结论一经记录，不因后续版本修复同一缺陷而改变；重新验收必须在本版本内
补齐证据后进行，并保留前后两次结论与证据。

**判定**

recorded_acceptance ⇒ 后续版本不可改写
∧ 当前资格按当前事实复算 ∧ 历史结论与证据保留

#### R-VER-002　版本表结构识别 fail-closed

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B6-09`, `P3-25`
- 校验测试：`backend/tests/test_stage_schema_115.py`

**规则**

版本表身份由表 id 的 -ver 约定、发布状态字段或至少两个节点候选识别；节点按契约字段
标签或字段 id 的 stage-* 语义段识别。标记为版本表时，缺少节点、重复节点、类型或
值域不符、存在未归属六节点的同值域枚举字段，一律拒绝节点推进与发布写入，并返回
stage_schema_invalid。不得按字段数量或「碰巧同为四态」猜结构。

**判定**

版本表标识 ⇒ 节点齐全、唯一、类型与值域合法、无未归属同值域枚举字段
；否则拒绝并返回 stage_schema_invalid

**反例**

按字段数量或同值域枚举数量猜版本表结构；缺失/重复节点仍推进节点或发布。

#### R-VER-003　用例是否全部执行

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-36`
- 校验测试：`backend/tests/test_version_stage_025.py`

**规则**

用例是否全部执行 = ver.runs 中全部 state == done（rollup all）；空集为真。

**判定**

ver.runs 中全部 state == done（空集为真）

#### R-VER-004　版本用例三字段只管理测试进度

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-37`
- 校验测试：`backend/tests/test_version_stage_025.py`

**规则**

版本表的用例三字段只管理测试进度（总数/已完成数/是否完成），不展示通过率；
质量结论留在 run.result。但「测试验收」节点会读取执行结果（见测试验收规则）——
两者不矛盾：进度字段不掺质量，质量由节点闸门单独判定。

**判定**

版本用例字段只表达进度，不含通过率；质量结论在 run.result

#### R-VER-005　关联的已知bug 集合的含义

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-47`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`, `backend/tests/test_found_bug_empty_guard_155.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

版本表的「关联的已知bug」集合是「本版本需要清零的既有缺陷」。默认取发现于上一版本的
缺陷（bug.found_version 早于本版本），不强求来源；发现版本等于本版本的缺陷不进此集合，
它们由 ver.found 表达，避免同一缺陷被两个集合重复计入。判定只看集合内成员的 status。

**判定**

ver.bugs ⊆ {bug | found_version < target} ∧ ver.found = {bug | found_version == target}

#### R-VER-006　上一版本的判定

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-48`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`

**规则**

版本 vX 的「上一版本」= 版本号按 v<主>.<次>.<修> 语义序严格小于 vX 的最大版本；
不看发布时间、不看发布状态；无上一版本或版本号无法解析时集合为空。

**判定**

prev(vX) = max{v | key(v) < key(vX)}；无候选 ⇒ 空集

#### R-VER-007　版本待清缺陷两列由计算字段表达

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-49`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`

**规则**

版本表的待清缺陷两列由计算字段表达：旧契约 ver.bug_ratio = ratio(ver.bugs,
bug.status == closed) 与 ver.bug_clear = rollup(ver.bugs, bug.status, all == closed)；
board@8 双状态按缺陷测试状态判定：ver.bug_ratio = ratio(ver.bugs, bug.测试状态 == passed)
与 ver.bug_clear = rollup(ver.bugs, bug.测试状态, all == passed)。集合成员限本版需要清零
的既有缺陷；不单独存总数与未解决数，避免同一问题两个真相。两者都是展示字段，不直接参与
发布条件。

**判定**

旧契约 ver.bug_ratio = ratio(ver.bugs, bug.status == closed)
∧ ver.bug_clear = rollup(ver.bugs, bug.status, all == closed)；
board@8 同式改用 bug.测试状态 == passed

#### R-VER-008　交付范围与测试范围分离

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-52`
- 校验测试：`backend/tests/test_delivery_033.py`

**规则**

交付范围与测试范围分离。版本内的用例可以来自未挂在本版本的独立需求；
「独立需求管理」只记录本版新增/修改/补齐的交付工作，不因复测而追加。复测历史能力时
只纳入用例（ver.测试用例），不重复挂载需求。055 起复测仍须有一条测试专用需求界定版本范围。

**判定**

测试用例来源不要求挂在版本；独立需求管理只记录本版交付工作；复测须有测试专用需求

#### R-VER-009　版本两个关联字段各自只表达一件事

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-53`
- 校验测试：`backend/tests/test_delivery_033.py`

**规则**

版本的两个关联字段各自只表达一件事：独立需求管理与依赖需求管理记录本版交付工作；
测试用例记录本版要验证的能力集合。两者不得互相推导。

**判定**

交付工作字段 ⇏ 由测试用例推导；测试用例字段 ⇏ 由交付工作推导

#### R-VER-010　版本表缺陷分两列展示

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-71`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`

**规则**

版本表的缺陷在界面上分两列。新增bug = 发现版本等于本版的缺陷（ver.found），由系统按
缺陷的发现版本自动维护，不需要人工挂载；关联的已知bug = 人工挂载的待清集合（ver.bugs），
只收本版需要清零的既有缺陷，本版发现的缺陷不进这一列。发布条件只由六节点全部完成与
本版发现数为 0 决定；挂载缺陷是否全部关闭属测试验收旁证，不单独参与发布条件。
本版发现非空时⑥测试验收不得为 done，应转 failed + 发布状态 dropped 并写关闭理由/时间；
通用写、受管写、发布预检/发布与普通关闭不得绕过该处置；本版发现由系统维护，不得删空。
新契约字段存在但关系为空/无值/空数组且计数 0 时视为无发现正常版本，缺陷处置不得关版；
关系与计数不一致（关系非空计数空/0/负数/非整数，或关系空计数非 0/异常）视为数据异常，
关闭/处置/预检/发布统一拒绝并报告实际值，不得擅自清空。仅旧契约缺字段按旧兼容逻辑。

**判定**

ver.found 按发现版本自动维护；ver.bugs 为人工挂载待清集合；
发布条件不看挂载缺陷关闭数；本版发现非空 ⇒ ⑥≠done ∧ 发布/关闭入口统一拒绝绕过
；新契约空/0 ⇒ 无发现不误关版；关系/计数不一致 ⇒ 数据异常统一拒绝不清空
；旧契约缺字段 ⇒ 旧兼容

#### R-VER-011　本版发现的缺陷不得挂入待清集合

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 旧编号：`B5-72`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`

**规则**

写入期校验，把缺陷挂入版本表的待清集合（ver.bugs）时，逐条读该缺陷的发现版本；
发现版本等于目标版本的一律拒绝并返回 400，说明该缺陷已由本版发现表达。
这条防的是同一缺陷在两个集合里重复计入，导致已修复比与是否清空失真。

**判定**

挂入 ver.bugs ∧ bug.found_version == target ⇒ 拒绝并返回 400

**反例**

把本版发现的缺陷再人工挂入关联的已知bug。

#### R-VER-012　终态版本历史只读且不可物理删除

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_version_history_delete_126.py`

**规则**

dropped 与 released 版本属于终态历史，不可物理删除；通用 PATCH、批量写、
生命周期/范围/顺延等入口对终态版本统一拒绝写入且失败零写入；原范围、处理记录、
顺延账本、执行与验收证据必须完整保留，不因删除或改写产生悬空引用；planned
未关闭版本的既有删除/更新规则保持不变，旧契约项目同样适用。

**判定**

version.release_status ∈ {dropped, released} ⇒ 更新/删除/批量/生命周期写入拒绝
∧ 原范围/顺延账本/证据保留 ∧ 失败零写入

**反例**

已关闭 dropped 且持有顺延账本的版本仍被删除接口物理删除；终态版本被通用 PATCH
或批量写改写；批量写含终态版本时部分写入未整批回滚。

#### R-VER-013　版本 alive 状态、单活范围挂载与显式重挂载

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_version_alive_remount_133.py`

**规则**

board@8 版本表具有布尔 alive 字段，新建默认 true；⑥测试验收写入 done/failed 终态
同事务置 alive=false（不要求六节点全 done），版本 released/dropped 同为非 alive；
alive 由系统维护，不接受通用写直接改写。既有 board@8 项目幂等补齐并按终态回填
（不改写已有历史），旧契约项目不强行迁入。仅版本范围挂载（独立需求管理/依赖需求
管理/关联的已知bug）表示对象归属；同一需求/Bug 不能被新挂载到多个 alive 版本，
建版/范围追加/顺延/重挂载统一校验，历史重复挂载只读保留不自动清理。alive=false
的未通过对象只能在用户显式调用 version.remount 且目标为 planned/alive=true/
未封版/普通范围追加窗口时，按 132 原子账本/重算/代次/审计路径重挂载；无自动挂载。

**判定**

alive 默认 true ∧ ⑥ done/failed 同事务 alive=false ∧ 单活范围挂载冲突拒绝零写入
∧ 历史回填幂等保留历史 ∧ version.remount 显式/权限/窗口/幂等/原子 ∧ 无自动挂载

**反例**

同一需求同时新挂两个 alive 版本；历史重复挂载在迁移时被删除；⑥终态仍 alive=true；
未显式调用重挂载就自动把未通过对象挂到后续版本。

#### R-VER-014　原计划完整保留与有效交付范围统一门禁

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_carryover_delivery_gates_131.py`, `backend/tests/test_original_plan_progress_144.py`, `backend/tests/test_remount_reconfirm_source_history_160.py`

**规则**

源版本原计划始终保留完整项数与完成数（如需求 8 项开发 done/10，8/10），未完成对象不得伪造完成或
测试通过；仅持当前有效显式顺延/重挂载快照且未闭环的对象可从事源版本有效交付范围
排除。来源版本首次测试结论必须形成独立的首次结论快照（原计划完整成员、逐项首次
结论与历史完成率），后续重挂/重新确认只更新目标关系、当前有效交付范围及业务确认
快照/账本，不得覆盖、删除或改写首次结论快照，不得把来源历史完成率从 8/10 改为
9/10 或 10/10；首次结论快照与后续业务确认快照独立标识并存，原计划进度只读首次
结论快照，当前有效交付范围按有效账本/最新有效确认单独计算，目标版本按自身对象
状态独立计算，目标后续开发 doing/done 及缺陷测试 passed 不计入或回写来源首次结论。③开发、④开发
验收、⑤测试、⑥测试验收以及发布预检/发布/普通关闭统一使用该有效范围判定；无有效
账本或 125 快照过期时恢复原严格阻断，不放宽原发布/关闭必要条件、不自动改灯或自动
重挂载。目标版本完成未通过对象后，源版本历史计划、完成进度与证据保持不变；账本/
重算/代次/审计复用 132 原子事务。不新增第二套进度真源/业务表/必填字段/契约，
旧契约及历史缺快照字段项目保持既有字段/绑定/历史语义兼容，不静默迁移或推断通过。

**判定**

原计划分母不变 ∧ 完成数仅计真实完成 ∧ 首次结论快照不可变且独立于后续业务确认快照
∧ 原计划进度只读首次快照 ∧ 当前有效范围按有效账本单独计算 ∧ 重新确认只更新目标关系/
有效范围/账本 ∧ ③④⑤⑥/发布/关闭一致 ∧ 无有效账本或过期保持严格阻断 ∧ 目标完成后
源历史 8/10 不变 ∧ 无自动重挂载 ∧ 旧契约/历史兼容不伪造通过

**反例**

把顺延/未通过项伪造成完成或 10/10；目标改 doing/开发完成或重新确认后源版本变 9/10、
10/10；后续确认覆盖/删除首次结论快照；无有效账本却放行发布/关闭；目标完成后源版本
历史进度被改写；新增第二进度真源或静默迁移/补字段；未显式触发就自动重新挂载。

#### R-VER-015　顺延/重挂载目标窗口与普通范围追加统一

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_carryover_target_window_134.py`, `backend/tests/test_remount_reconfirm_source_history_160.py`

**规则**

普通范围追加、显式顺延（version.carry_over）与显式重挂载（version.remount）共用同一
目标窗口：目标版本必须 planned、alive=true、未封版、④开发验收≠done（允许
todo/doing/failed）、⑤测试与⑥测试验收均为 todo；不满足时统一拒绝并整批零写入，
不静默扩大范围、不退回已 done 的④或改写终态历史。合法接收有实际新增时复用普通追加
退灯规则把①/②/③/④置 todo（⑤⑥保持 todo），保留原用例清单、测试用例/run、测试
版本号与历史证据；无新增幂等不改灯。重新确认同一目标只追加业务确认快照/账本并更新
目标关系/当前有效交付范围，不修改来源首次结论快照，不绕过目标窗口/权限/冻结/测试
责任/有效范围门禁；并发重复确认原子串行只生效一次，失败整事务回滚零写入并保留脱敏
失败审计。旧契约保持原行为。

**判定**

target(planned ∧ alive=true ∧ 未封版 ∧ dev_accept∈{todo,doing,failed} ∧ test=test_accept=todo)
∧ 三入口统一判定/退灯 ∧ 失败零写入 ∧ 原清单/run/证据保留 ∧ 旧契约不变

**反例**

④done/已封版/测试阶段/已发布/已关闭/alive=false 目标仍接收顺延或重挂载；顺延成功
只写关系不退灯；三入口对同一目标状态判定不一致；失败留下部分关系/账本/灯位写入。

#### R-VER-016　空白项目完整业务闭环可复验与独立验收分离

- 状态：active ｜ 范围：new ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_business_flow_validation_135.py`

**规则**

从真正空白项目（临时 SQLite + 环回服务）通过初始化、双 Agent 接入、登记需求/缺陷、
建版、①②③④⑤⑥、追加用例自动退灯、失败返工、部分显式顺延/重挂载、发布预检、
下一版本承接与历史回看形成可重复自动化闭环；逐项输出已修复/未复现/待确认清单、
脱敏证据与可复跑报告。本地自动化回归与测试 Agent 独立验收按主体/凭据/入口/时间
分离，不以全量测试通过替代独立验收；失败即停保留现场，不改历史/不伪造状态，
不访问或修改协调端/生产/8091/155，不发布、不部署。

**判定**

空白项目闭环自动化可复跑且断言/证据齐全 ∧ 失败注入停下并保留现场 ∧
证据脱敏无 Key/口令 ∧ 本地回归与独立验收分开标注 ∧ 不触碰协调端/生产/不发布部署

**反例**

用预置项目/预置业务行代替空白初始化；失败跳过或删除证据；把本地全量测试结果
冒充测试 Agent 独立验收；自动化连接/修改生产或协调端；证据泄漏 Key/口令。

#### R-FND-155-001　新契约本版发现空值空数组计数零视为无发现

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

新契约（board@8）字段「本版发现」「本版发现数」存在但关系为空/无值/null/空数组且
计数为 0（或字段无值）时视为无发现正常版本；调用 bug-found/drop-for-bug 不得改变
⑥、发布状态、发布条件、alive 或写关闭理由/时间，不得报告已关版成功；应明确报告
无发现并零写入；其他门禁满足时发布预检正常通过。

**判定**

new_contract ∧ found empty ∧ count 0/none ⇒ found_bug_effect 无变更/明确无发现
∧ ⑥/发布状态/关闭字段/alive 不变 ∧ 预检可正常通过

**反例**

字段存在但空/计数 0 仍被转⑥failed+dropped；报告已关版成功；
发布条件被误改；预检被空值误拦。

#### R-FND-155-002　旧契约缺本版发现字段按旧兼容逻辑

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`, `backend/tests/test_bug_found_effect_094.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

旧契约 board@5/6/7 缺少「本版发现」或「本版发现数」字段时保留既有兼容逻辑：不把
缺字段误判为新契约空关系或数据异常，不误写新字段、不破坏历史数据；缺陷处置、关闭
与发布入口按既有绑定与 094/096/097 兼容语义处理，显式迁移后的新契约才按新规判定。

**判定**

legacy_missing_field ⇒ 不误判新契约异常/有效发现 ∧ 不补写新字段
∧ 094/096/097 兼容语义保持；migrated ⇒ 新规

**反例**

旧契约缺字段被报新契约数据异常；为旧项目补写发现字段；旧契约回归退化。

#### R-FND-155-003　有效本版发现按 DEP-25-BR 原子处置且幂等

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

本版发现关系非空且「本版发现数」为一致的正整数时，允许 bug-found/drop-for-bug
按 DEP-25-BR 原子转⑥failed、发布状态 dropped、写关闭理由/时间、发布条件 false、
alive false；保留其他五灯、范围、清单、run、测试版本号、缺陷关联、首次发现版本、
交付/发布/封存原件与历史；重复调用幂等，不覆盖已有历史关闭理由/时间。

**判定**

findings consistent ⇒ bug_found_effect 原子 failed+dropped+理由时间+gate false+alive false
∧ 历史事实保留 ∧ 重复调用 changed false 不覆盖关闭字段

**反例**

有效发现无法处置；处置清空范围/清单/run；重复处置覆盖关闭理由时间；
alive 或发布条件未更新。

#### R-FND-155-004　本版发现非空任意六灯状态普通关闭与批量关闭拒绝

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

版本本版发现关系非空时，无论⑥测试验收为 todo/doing/failed/done，普通单条关闭与
--close-drafts/批量关闭统一拒绝并零业务写入，不得因⑥已 failed 放宽；错误指出发现
缺陷编号与版本，发布状态、关闭字段与灯位保持原样；只有专门缺陷处置可关闭版本。

**判定**

findings ∧ (close ∨ close_drafts) ⇒ 拒绝 ∧ 零写入 ∧ 错误含版本与缺陷编号
∧ ⑥状态不构成放行条件

**反例**

⑥已 failed 时普通关闭成功；批量关闭部分版本被关闭；
普通关闭理由抢占专门处置关闭字段。

#### R-FND-155-005　本版发现非空发布预检与正式发布拒绝

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

本版发现关系非空时，发布预检与正式发布均拒绝且不改变发布状态、交付记录与发布时间；
不得以六灯历史 done、缺陷已关闭或⑥预写 failed 放行；错误明确报告发现缺陷编号。

**判定**

findings ⇒ release_preflight/release 均拒绝 ∧ 报告缺陷编号 ∧ 发布/交付/时间不变
∧ 六灯 done/缺陷关闭/⑥failed 不放行

**反例**

六灯 done 或缺陷 passed 后发布成功；预检放行但正式发布拒绝或反之；
拒绝时改变发布状态/交付。

#### R-FND-155-006　批量关闭写入前整批校验发现关系与计数

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

批量关闭多个版本时，写入前对全部候选版本校验本版发现关系与计数；任一版本发现非空
或数据异常则整批拒绝零写入，其他无发现版本也不得部分关闭；错误列出全部阻断版本与
发现编号/异常值；仅全部正常的批次按既有语义关闭。

**判定**

close_drafts ∧ any(findings ∨ anomaly) ⇒ 整批拒绝 ∧ 零写入
∧ 错误列阻断版本+缺陷编号/异常值；all(normal) ⇒ 既有语义关闭

**反例**

混合批次正常版本先被关闭；只报第一个阻断版本漏报其他；异常版本部分写理由/时间。

#### R-FND-155-007　发现非空且⑥failed 仅专门处置可转 dropped 并保留历史

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

本版发现关系非空且⑥已 failed、发布状态 planned 时，普通关闭仍拒绝且不写关闭字段；
专门 bug-found/drop-for-bug 允许原子转发布状态 dropped 并写正确关闭理由/时间；
后续恢复登记、追加证据、重复处置不复用普通关闭理由、不覆盖历史关闭字段、不重选
首次发现版本且保持幂等。

**判定**

findings ∧ ⑥=failed ∧ planned ⇒ ordinary close 拒绝 ∧ 零写入；
bug_found_effect ⇒ dropped+理由时间 ∧ 重复/追加证据不覆盖历史

**反例**

⑥failed 后普通关闭跳过专门处置；恢复登记沿用普通关闭理由；
重复处置改写关闭时间或首次发现版本。

#### R-FND-155-008　关系非空计数为空/零/负数/非整数为数据异常

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

本版发现关系非空但计数为 0、空值/null、负数、非整数、布尔或与关系数量不一致时，
普通关闭、批量关闭、缺陷处置、发布预检与正式发布均报数据异常拒绝，报告关系中的
缺陷编号与实际计数值，零写入且不清空关系、不改写计数、不执行关闭/处置。

**判定**

findings_ids ≠ [] ∧ invalid_or_mismatch(count) ⇒ 全入口数据异常拒绝
∧ 错误含缺陷编号+实际计数值 ∧ 关系/计数原样保留

**反例**

关系非空计数 0 时按无发现放行或按发现处置；异常时自动清空关系/改写计数；
错误只报总数不含缺陷编号和实际值。

#### R-FND-155-009　关系为空但计数非零或不可信冲突为数据异常

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

本版发现关系为空/无值但计数大于 0、负数、非整数或存在不可信类型冲突时，所有关闭、
缺陷处置、发布预检与正式发布入口均报数据异常拒绝并报告关系值与计数实际值；不得
当作正常无发现放行，也不得静默按 0 处理或清空改写字段。

**判定**

findings_ids=[] ∧ count ∉ {0, empty/none} ⇒ 全入口数据异常拒绝
∧ 报告双方值 ∧ 字段原样保留；count=0/none ⇒ 无发现

**反例**

关系空计数 1 被当作无发现发布；负数计数静默按 0；异常时改写计数字段。

#### R-FND-155-010　缺陷通过关闭后关系计数历史保留且不可绕过守卫

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`

**规则**

发现缺陷已测试通过/关闭后仍保留在本版本「本版发现」关系与计数历史事实中；删除/清空
关系、追加证据、改缺陷状态、改挂「关联的已知bug」、伪造计数或直接改库都不能绕过
关闭/预检/发布守卫；异常修复需可追溯，不擅自清空关系/计数。

**判定**

bug passed/closed ⇒ found relation/count preserved ∧ 清空/改挂/追加证据不绕过守卫
∧ 关闭/发布仍拒绝

**反例**

缺陷 passed 后自动移出本版发现使发布条件变真；改挂已知bug/追加证据绕过关闭发布；
置空关系或伪造计数后放行。

#### R-FND-155-011　规则文档技能与既有回归同步一致

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill, human
- 来源文件：`docs/rules/current/objects/version.yaml`
- 校验测试：`backend/tests/test_found_bug_empty_guard_155.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`, `backend/tests/test_audit_p0_097.py`

**规则**

DEP-25-BR、094/096/118/142/145/152 与旧契约既有回归保持不退化；规则源、
docs/RULES.md、实现、tf-register/tf-release/tf-test-check 等技能说明/帮助与测试
同步更新；全量 pytest、静态检查、契约/漂移/规则/技能字段与前端测试构建通过。

**判定**

既有回归全绿 ∧ 规则/文档/实现/技能说明一致 ∧ 全量/静态/前端检查通过

**反例**

规则文档仍写旧口径；技能帮助不识别数据异常/无发现；删弱既有回归；
全量或静态检查失败。

#### R-WORK-001　工作状态与领取有效期

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/objects/work.yaml`
- 旧编号：`P3-15`
- 校验测试：`backend/tests/test_work_071.py`

**规则**

工作状态为 ready / claimed / waiting_answer / blocked / done；读取不认领，
领取写入有效期，超时或旧代次提交立即失效。

**判定**

work.state ∈ {ready, claimed, waiting_answer, blocked, done}
；读取不认领；领取写有效期；超时/旧代次提交失效

## 流程规则

#### R-INIT-001　项目与版本分层及 Agent 设备归属

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/init.yaml`
- 旧编号：`P1`, `V-01`
- 校验测试：`backend/tests/test_init_070.py`

**规则**

旧契约受管试点项目层（project_inits）：每个 Agent 必须且只能归属一台存在的设备，不能悬空；
设备可以没有任何 Agent；项目可有多台设备、多个 Agent；开发 Agent 与测试 Agent 不必结对，
项目层不设置默认开发/验收对。board@8/protocol@5 身份模型项目由 identity/init 登记项目
Agent（角色与独立 Key），不要求旧 project_inits/设备/入口归属，不套用旧设备名册。
版本有且仅有一个开发 Agent 和一个测试 Agent，不允许一个版本由多个 Agent 开发或测试；
不同版本可共用同一个测试 Agent。

**判定**

legacy受管试点 ⇒ ∀agent ∈ project_inits.agents: agent.device_id ∈ project_inits.devices
；identity_model ⇒ identity Agent 仅需有效项目角色/Key（不要求设备）
∧ 一个版本仅一名开发、一名测试；项目层不设默认配对

**反例**

旧契约保存 agent-a 时省略 device_id；要求身份模型项目 Agent 绑定旧设备；
一个版本挂多个开发/测试 Agent。

#### R-INIT-002　受管试点创建阶段不要求项目默认对或联测

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/init.yaml`
- 旧编号：`P2`
- 校验测试：`backend/tests/test_init_070.py`

**规则**

新项目开启受管试点时，不再把项目默认开发/验收对、默认路径联测作为前提；
这些条件留给版本层。

**判定**

initialize(managed_pilot=true) ⇒ 不要求 defaults.dev/test ∧ 不要求 acknowledged drill

**反例**

空项目没有项目默认对和联测记录，开启受管试点被拒。

#### R-INIT-003　新项目 onboard 必须开启受管试点

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/init.yaml`
- 旧编号：`P3`
- 校验测试：`backend/tests/test_skill_tf_init_070.py`

**规则**

新项目通过 onboard 初始化团队后，项目必须处于受管试点模式。

**判定**

onboard(project) ⇒ managed_pilot=true

**反例**

onboard 创建项目后 managed_pilot=false。

#### R-INIT-004　新项目至少一个开发 Agent 和一个测试 Agent

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/init.yaml`
- 旧编号：`P4`, `V-02`
- 校验测试：`backend/tests/test_skill_tf_init_070.py`

**规则**

新项目团队必须同时具备开发角色和测试角色，至少各一个。旧契约 tf-init onboard 在空项目上
创建设备、Agent、入口和独立 Key，每个 Agent 绑定一台设备、创建即 managed_pilot=true，
创建阶段不要求项目默认开发/验收对、不执行联测、不创建版本。board@8/protocol@5 身份模型
项目由 tf-init init 一次登记开发/测试 Agent 与独立 Key（不建设备/入口、不要求旧联测/
managed_pilot），不创建版本。旧项目重新初始化按迁移规则处理。

**判定**

(legacy onboard ⇒ count(devAgents) ≥ 1 ∧ count(testAgents) ≥ 1 ∧ 每 Agent 绑定设备
∧ managed_pilot=true ∧ 不联测/不建版本) ∨ (identity init ⇒ 至少一开发一测试 Agent 与独立
Key ∧ 不建设备/入口 ∧ 不要求旧联测/managed_pilot ∧ 不建版本)

**反例**

名册只有开发 Agent 没有测试 Agent；onboard 自动执行联测或创建版本；身份模型 init
强制建设备/入口或要求旧 managed_pilot。

#### R-INIT-005　未联测 Agent 不得创建版本（旧契约受管试点；身份模型按 Key+角色）

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/init.yaml`
- 旧编号：`P5`, `T-02`
- 校验测试：`backend/tests/test_audit_p0_099.py`, `backend/tests/test_identity_scope_128.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

旧契约受管试点项目（board@5/6/7）：版本创建者必须是具有唯一有效受管入口、且已完成当前
有效 Agent 到平台连通性校验的开发 Agent；缺任一拒绝并保留既有错误语义，不放宽、不回退
无 Key/旧 X-Agent-Id。board@8/protocol@5 身份模型项目不要求旧 project_inits/managed_pilot/
设备/入口/联测，仅按有效 API Key 绑定的项目、active 开发 Agent 角色、版本窗口与范围规则
判定。两类契约创建者即该版本唯一开发责任；一个版本只能有一个开发 Agent 和一个测试 Agent；
测试 Agent 后续按规则默认绑定（唯一 active 测试 Agent）或显式选择。旧收发演练兼容已清退。

**判定**

(legacy受管试点 ∧ create_version(agent) ⇒ current_connectivity(agent) ∧ 唯一有效入口
∧ 开发角色) ∨ (identity_model ∧ Key项目匹配 ∧ active开发角色 ∧ 版本窗口/范围有效)
；创建者=唯一开发责任

**反例**

旧契约 Agent 没有连通性记录直接创建版本；用旧标签或另一 Agent 代发联测；
身份模型建版仍要求旧联测/入口，或因取消旧门槛而放行无 Key/测试 Agent 建版。

#### R-INIT-006　联测必须由 Agent 自己的项目 Key 发起

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/init.yaml`
- 旧编号：`P6`, `V-03`
- 校验测试：`backend/tests/test_agent_api.py`, `backend/tests/test_audit_p0_099.py`

**规则**

旧契约受管试点联测对象是 Agent 与 TF 平台的连通性，不要求 A/B 成对或直接交互；必须由
Agent 用自己的项目 Key 发起，管理员、其他 Agent 和旧 X-Agent-Id 均不能代发；平台不主动
连接 Agent；Agent 之间只通过平台交互；记录项目、Agent、Key、入口、设备和检查时间；
Key 吊销、入口停用、设备或凭据换绑后旧记录失效；未联测 Agent 不得创建版本，但不要求
项目全部 Agent 联测，不阻塞其他 Agent。board@8/protocol@5 身份模型项目的建版/测试选版
不以旧 project_inits 设备/入口/联测为前置，不读取旧记录作为阻断；身份 Agent 只按有效
Key+项目+角色/身份委派校验（如记录身份连通性检查也不得替代角色/Key/委派判定）。
旧 A→B→A 演练兼容按旧接口清退规则删除。

**判定**

legacy connectivity_check ⇒ key.auth_mode=key ∧ key.project_id=project
∧ key.subject_id ∈ project.agents ∧ entry.credential_ref=key.id
；Key 吊销/入口停用/换绑 ⇒ 旧记录失效；identity_model ⇒ 旧设备/入口/联测不作前置

**反例**

用另一 Agent 的 Key 或旧 X-Agent-Id 标签记录连通性校验；平台主动连接 Agent；
身份模型项目读取旧 project_inits/联测记录阻断建版或选版。

#### R-INIT-007　onboard 的执行边界、授权与中断恢复

- 状态：active ｜ 范围：new ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/init.yaml`
- 校验测试：`backend/tests/test_skill_tf_init_070.py`, `backend/tests/test_bugfix_1213.py`

**规则**

tf-init onboard 只对未受管的空项目执行；默认预览，核对设备 IP 和角色后使用管理口令授权
写入；创建设备、创建 Agent 和启用受管分步提交，中断后先回读已建项，避免重复创建；
完成后为每个 Agent 生成独立的启动提示。初始化不建业务表、不创建版本、不点灯。

**判定**

onboard ⇒ 空项目 ∧ 未受管 ∧ 默认预览 ∧ 管理口令授权写入
∧ 分步提交且中断先回读已建项 ∧ 每个 Agent 生成独立启动提示

**反例**

对已受管或非空项目执行 onboard；未授权直接写入；中断后重复创建；单份提示混用双 Key。

#### R-INIT-008　联测记录的写入、失败留痕与失效

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/init.yaml`
- 校验测试：`backend/tests/test_audit_p0_099.py`, `backend/tests/test_skill_tf_init_070.py`, `backend/tests/test_init_070.py`

**规则**

旧契约受管试点联测成功向 init_connectivity_checks 追加记录，至少包含项目、Agent、Key、
入口、设备与检查时间；联测失败在 write_audit 记录 action、target、result、error，不写
成功证明。入口停用、凭据吊销或换绑后原证明失效，修复绑定后需重新联测。board@8/protocol@5
身份模型项目不以旧 init_connectivity_checks 作为建版/选择测试责任的门槛；如记录身份
连通性检查，须由 Agent 自身有效 Key 发起并留痕，失败写脱敏审计且不写成功证明、不得替代
Key+角色+身份委派判定。参与开发的主体不能负责本版独立测试验收；同机运行也须核验凭据、
进程和数据隔离。

**判定**

legacy联测成功 ⇒ 追加 init_connectivity_checks（项目/Agent/Key/入口/设备/时间）
；失败 ⇒ write_audit 且无成功证明；停用/吊销/换绑 ⇒ 旧证明失效
；identity_model ⇒ 旧 init_connectivity_checks 不阻断建版/选版；如记录身份连通性
检查须自身Key+留痕，失败脱敏审计，不替代角色/Key/委派判定

**反例**

联测失败仍写成功证明；凭据吊销/换绑后沿用旧联测记录；身份模型项目要求旧联测记录才能
建版/选版，或允许其他 Agent/无 Key 代发身份连通性检查。

#### R-LIFE-001　范围调整退回第2灯且保留用例与状态

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 旧编号：`P28`
- 校验测试：`backend/tests/test_lifecycle_rollback_093.py`

**规则**

tf-lifecycle 的 unlink/split/drop 只对活动未封版版本退第2灯：重置测试设计、开发、
开发验收、测试、测试验收为 todo，版本需求设计保持 done；允许窗口为 planned、未封版、
测试/测试验收 todo、开发验收非 done；保留用例、用例清单、run、测试版本号、缺陷关联；
不回滚三类状态；cleanup 不退灯；已发布、已封版、测试已开始、开发验收 done 拒绝。

**判定**

unlink/split/drop(活动版本) ⇒ 灯2-6=todo ∧ 灯1=done
∧ 保留用例/清单/run/测试版本号/缺陷 ∧ 状态不回滚
；cleanup ⇏ 退灯；ineligible ⇒ 拒绝零写入

**反例**

退回第1灯；退灯时删用例/run/测试版本号；回滚验收 accepted/bug closed；
已封版或测试已开始仍退灯；cleanup 退灯。

#### R-LIFE-002　split 承接需求经 tf-register 预览确认并原子写入

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 旧编号：`P29`
- 校验测试：`backend/tests/test_skill_lifecycle_093.py`

**规则**

tf-lifecycle split 用 tf-register.build_plan 校验承接需求并生成确认单（含承接需求与
拆分记录）；--apply 必须带匹配的 --confirm；确认后由后端一次事务创建承接需求、写拆分
记录、活动版本退第2灯，失败整批回滚；split 不修改版本关联。

**判定**

split_apply ⇒ 确认单含承接需求+拆分记录 ∧ confirm 匹配
∧ 后端原子(split+rollback)；不匹配/缺 confirm ⇒ 零写入

**反例**

split 绕过 tf-register/确认单直接写；两段写入非原子；确认号不匹配仍写；
split 自动改版本关联。

#### R-DEL-153-001　当前或历史版本范围引用对象禁止物理删除

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`, `backend/tests/test_gate_integrity_064.py`, `backend/tests/test_bug_fields_057.py`

**规则**

独立需求、依赖需求或已知缺陷被任一版本（含 planned/sealed/released/dropped、六灯历史
done）的「独立需求管理」「依赖需求管理」「关联的已知bug」或「本版发现」引用时禁止
物理删除；单条删除、批量删除与生命周期入口在任何落库前统一拒绝，错误按对象类型与
编号说明原因且零业务写入。

**判定**

referenced(object, current_or_historical_version) ⇒ delete 拒绝 ∧ 零写入
∧ 错误含对象类型与编号；批量任一项被引用 ⇒ 整批回滚

**反例**

删除被引用对象后需求回读 404；版本范围悬空；未引用项先被批量部分删除；
仅拒绝当前版本引用而放过历史版本引用。

#### R-DEL-153-002　本版发现与首次发现/解决版本历史引用不可删除

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`, `backend/tests/test_gate_integrity_064.py`, `backend/tests/test_found_bug_empty_guard_155.py`

**规则**

缺陷被任一版本「本版发现」关系、缺陷发现版本号或解决版本号引用时，无论处置前、
处置后、缺陷测试 passed/closed 或版本状态如何，均禁止物理删除；不得静默脱钩或
使本版发现关系、⑥与发布条件由阻断变通过；关系与首次发现版本保留。

**判定**

bug referenced_by found/version_history ⇒ delete 拒绝 ∧ 本版发现关系保留
∧ ⑥/发布条件/发布状态不变；删缺陷不触发脱钩

**反例**

删除缺陷时自动移出本版发现使发布条件变真；缺陷关闭后解除保护；
登记失败后删除缺陷清空发现关系。

#### R-DEL-153-003　批量删除混合被引用对象整批前置校验零写入

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

批量删除包含被引用与未引用对象时，写入前统一校验所有删除目标；任一目标被引用则整批
拒绝/回滚，不得先删除未引用对象或留下半成品；全部未引用对象批量删除保持成功。

**判定**

batch_delete ∧ any(referenced) ⇒ 整批拒绝 ∧ 零写入；all(unreferenced) ⇒ 成功

**反例**

批量中未引用对象先被删除后被引用对象报错；正常项部分成功。

#### R-DEL-153-004　历史终态版本引用不因关闭发布或新版本未引用解除

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

对象仅被已 dropped、released、sealed 或六灯完成的旧版本引用、当前活动版本未引用时，
仍按当前或历史版本引用保护拒绝物理删除；历史引用、首次发现/解决版本与交付发布
封存事实不因版本关闭/发布/新版本未引用而解除。

**判定**

referenced_by historical_version ⇒ delete 拒绝 ∧ 历史关系/首次发现/交付发布事实不变

**反例**

历史 dropped/released/sealed 版本引用对象被删除；新版本未引用即解除旧引用保护。

#### R-DEL-153-005　存量悬空引用在阶段推进与阶段 gate 明确报编号阻断

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

版本范围字段（独立需求管理/依赖需求管理/关联的已知bug）或本版发现指向不存在对象的
存量悬空引用存在时，推进任一受影响阶段或调用阶段 gate 均拒绝并明确报出缺失对象的
类型与具体编号；不得静默按 0/0、空集合或已满足处理，灯位保持不变；正常无悬空版本
仍按既有规则推进。

**判定**

dangling_reference ∧ stage_advance/gate ⇒ 拒绝 ∧ 错误含缺失类型+编号
∧ 灯位不变；no_dangling ⇒ 既有判定不变

**反例**

悬空引用被计算字段忽略后阶段仍 done；错误只报总数不报缺失编号；
正常版本被误伤阻断。

#### R-DEL-153-006　存量悬空引用阻断发布预检与正式发布

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

版本存在范围对象缺失或本版发现指向缺失对象时，发布预检与正式发布均拒绝并列出全部
可识别悬空对象编号；不得因六灯历史 done、完成率 0/0、非零执行数量或历史版本形态
放行；发布状态、交付状态与封存原件保持不变。

**判定**

dangling_reference ⇒ release_preflight/release 均拒绝 ∧ 报全部可识别编号
∧ 发布/交付状态不变

**反例**

悬空版本因六灯 done 或 0/0 通过预检；正式发布成功改变状态；只报部分缺失编号。

#### R-DEL-153-007　无悬空正常版本不被误伤且只读/无关编辑不修复

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

范围对象全部存在且无悬空关系时，阶段推进、预检与发布保持既有正常判定；存量悬空存在
但尚未推进到受影响阶段时，只读查询与无关说明字段编辑不得自动清空、补造或修复关系，
后续阶段推进、预检与发布仍继续报原悬空编号。

**判定**

no_dangling ⇒ 不误伤；dangling ∧ read/edit_unrelated ⇒ 关系原样保留
∧ 后续 gate/release 仍报原编号

**反例**

正常版本被悬空门禁误拦；修改无关说明时自动删除悬空项或补造对象掩盖异常。

#### R-DEL-153-008　生命周期动作保留历史对象行且 cleanup 不得物理删除

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

被引用对象只能通过 unlink/drop 等受管生命周期动作处理：仅按既有语义解除当前有效关系
或标记 dropped，不物理删除对象行，保留首次发现版本、执行记录、验收事实、交付/发布与
顺延账本；cleanup 等受管动作不得借清理物理删除或绕过历史引用保护。

**判定**

unlink/drop/cleanup ⇒ 对象行保留 ∧ 历史关系/首次发现/交付发布/账本保留
∧ 后续物理删除仍被历史引用保护拒绝

**反例**

cleanup 直接删除对象行；drop 物理删除需求/缺陷；unlink 清空首次发现版本或历史证据。

#### R-DEL-153-009　未引用对象保持既有删除语义

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`, `backend/tests/test_bug_fields_057.py`

**规则**

未被任何当前或历史版本范围、本版发现、缺陷历史关系或账本引用的对象保持既有可删除
语义；删除引用保护不扩大到从未被引用的正常对象。

**判定**

never_referenced(object) ⇒ delete 保持既有成功语义

**反例**

未引用对象被新保护误拒绝；正常删除后重建路径被阻断。

#### R-DEL-153-010　旧契约历史项目引用保护与只读兼容

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`, `backend/tests/test_bug_fields_057.py`, `backend/tests/test_gate_integrity_064.py`

**规则**

旧契约 board@5/6/7 与显式迁移项目按既有绑定读取，不因缺新字段误套新契约双状态/发现
规则，不误写新字段或破坏历史事实；已引用对象仍受历史引用保护，未引用对象保持既有
删除语义；139/145/146/152/DEP-25-BR 与旧契约回归不退化。

**判定**

legacy_contract ⇒ 读取/删除兼容既有语义 ∧ 不补写新字段 ∧ 历史事实不变
∧ referenced 仍受保护 ∧ 既有回归全绿

**反例**

旧项目缺字段被误判数据异常；删除历史项目对象触发补写新契约字段；
为兼容放开被引用对象物理删除。

#### R-DEL-153-011　引用保护统一覆盖三类对象与历史状态回归

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_object_delete_scope_153.py`

**规则**

引用保护统一覆盖独立需求、依赖需求、已知缺陷；单条删除、批量删除、阶段推进、
发布预检、正式发布与生命周期入口使用同一引用/悬空判定；保留失败审计并脱敏，
不新增直接改库或伪造关系绕过的路径；既有 139/145/146/152/DEP-25-BR 回归同步通过。

**判定**

三类对象 × 全入口一致拒绝/保留 ∧ 失败审计脱敏 ∧ 全量/静态/前端回归通过

**反例**

只保护独立需求不保护依赖/缺陷；某入口漏判；失败审计泄漏 Key；
为测试直接改库绕过保护。

#### R-DUP-154-001　已验收/六灯 done 的较早持有版本不可作为 cleanup 目标

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

较早且已验收/六灯 done 的原始持有版本即使属于重复挂载方也不得作为 cleanup 目标；
清理请求拒绝且零业务写入，原计划挂载、完成率（如 8/10）、验收事实与发布预检阻断
结果保持不变；仅后续重复版本可被清理。

**判定**

target = earliest/accepted/closed holder ⇒ cleanup 拒绝 ∧ 零写入
∧ 原计划/完成率/预检结果不变 ∧ 后续重复版本可合法清理

**反例**

清理已验收版本使 8/10 变 8/8；预检由 400 变 200；验收事实被改写。

#### R-DUP-154-002　技能端与服务端统一保留最早持有版本

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

技能端与服务端使用同一最早持有/最早版本判定逻辑；保留版本原计划受保护，不因清理
范围更大、完成率更高或显式候选参数改变保留对象；只允许从后续重复版本清理重复挂载，
拒绝路径零写入。

**判定**

keep = min_semver(holders) 在技能端与服务端一致
∧ 显式候选/完成率/清理范围不得替换 keep ∧ 仅后续重复版本可清理

**反例**

以清理范围更大或显式候选选择后续版本为保留对象；技能与后端保留判定不一致。

#### R-DUP-154-003　多后续版本逐一或批量 cleanup 仅移除显式目标

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

多后续重复版本逐一或批量 cleanup 只移除显式目标版本上的重复挂载，最早版本原计划、
非目标版本范围、顺延账本与历史证据不变；回执包含目标版本、对象清单与影响范围；
批量任一目标只读/冲突/不存在时整批零写入无部分清理。

**判定**

targeted_cleanup ⇒ removed 仅落在显式目标 ∧ 非目标版本/账本/历史不变
∧ 批量任一异常 ⇒ 整批零写入

**反例**

清理误伤非目标版本；批量部分成功；顺延账本或历史证据被改。

#### R-DUP-154-004　已验收/已闭合原计划/sealed/released/dropped 版本 cleanup 只读边界

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

已验收/已闭合原计划及发布状态 sealed/released/dropped 版本即使为后续重复方也不得
作为 cleanup 目标；单条与批量请求按只读边界拒绝且零业务写入，保留其范围、原计划、
验收事实、交付/发布/封存原件与历史记录。

**判定**

target.readonly(accepted|closed|sealed|released|dropped) ⇒ cleanup 拒绝 ∧ 零写入
∧ 历史/交付/封存原件/发布记录完整不变

**反例**

后续重复的 sealed/released/dropped 版本被清理；交付/验收历史被改写。

#### R-DUP-154-005　cleanup 预览与 dry-run 报告完整且零写入零备份

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

cleanup 预览/--dry-run 报告保留版本及依据、拟清理目标版本、对象编号、原计划/范围
影响范围、拒绝项与歧义信息；预览全程零业务写入、零备份、零审计变化、零灯位变化，
不替代应用确认。

**判定**

preview/--dry-run ⇒ 报告 keep/basis/targets/objects/impact/rejections/ambiguity
∧ 业务行/范围/灯位/备份/审计/business_changes 不变

**反例**

预览写备份或审计；预览缺保留版本/依据；预览失败仍写灯位或业务行。

#### R-DUP-154-006　cleanup 应用先备份后审计再同事务清理且失败整批回滚

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

cleanup 应用在清理前固化受影响行/关系/原计划事实备份，并写入含保留版本、目标版本、
对象清单、操作号、操作者、原因、时间的变更审计，再按同一事务清理；备份/审计/清理
任一步失败整批回滚零写入，无半清理或孤儿备份，失败审计脱敏不泄露密钥。

**判定**

apply 成功 ⇒ backup 固化 ∧ audit 含完整字段 ∧ 清理成功
；任一故障注入 ⇒ 业务零写入 ∧ 无半清理/孤儿备份 ∧ 失败审计脱敏

**反例**

先清理后备份；审计缺操作号/原因/对象；失败留下半清理或孤儿备份；错误泄露 Key。

#### R-DUP-154-007　预览后状态或基线变化时旧预览旧确认冲突拒绝

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

应用时在同一事务内按当前状态重校验保留版本、目标只读边界、生命周期窗口、重复挂载
事实与预期基线/修订；预览后目标/保留版本被验收、封版、发布、范围变更、新增重复
挂载或修订变化时，旧预览/旧确认按冲突拒绝零写入并要求重新预览确认。

**判定**

current_state != preview_baseline ∨ state_changed ⇒ 409/拒绝 ∧ 零写入
∧ 重新预览确认后可合法应用

**反例**

旧确认沿用旧选择清理已变化版本；状态变化仍成功；部分写入。

#### R-DUP-154-008　最早持有或等价候选存在歧义时停止并报告交用户决策

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

多个候选无法唯一判定最早持有版本、多个等价候选、缺少可信历史持有依据或保留/目标
方向不明确时，cleanup 预览与执行均停止并报告候选版本与歧义原因；不得猜测保留版本、
不得部分清理或静默丢弃候选，原始关系保持只读可查。

**判定**

ambiguity(holders/order/history) ⇒ 预览/应用停止报告候选与原因 ∧ 零清理/备份/灯位写入
∧ 原始关系保留可查

**反例**

自动猜测保留版本；部分清理；静默丢失候选；改写原始关系。

#### R-DUP-154-009　已验收/已闭合原计划版本不可经普通写、批量写或 unlink/drop 旁路摘除

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

已验收/已闭合原计划版本不得经普通行写、批量写、unlink、drop 或非受管 cleanup 摘除
原计划需求；各入口统一按只读/范围写保护拒绝且零写入，原计划、完成率、预检结果、
灯位与历史不变，不得绕过受管 cleanup 的保留版本、预览、备份与审计边界。

**判定**

readonly_version ∧ (PATCH|batch|unlink|drop|unmanaged cleanup) ⇒ 拒绝 ∧ 零写入
∧ 原计划/完成率/预检/灯位/历史不变

**反例**

通过 drop 或普通 PATCH 摘除已验收版本需求；预检结果被改写；绕过备份/审计。

#### R-DUP-154-010　无重复挂载 cleanup 幂等且活动版本合法生命周期保持

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

不构成重复挂载或目标已无重复挂载时，受管 cleanup 预览与应用按幂等语义报告无变化，
不产生额外业务变更、审计噪声、备份或灯位变化；正常未验收活动版本的合法 unlink/drop/
cleanup 生命周期、窗口、退灯与账本语义保持。

**判定**

no_duplicate(target) ⇒ cleanup 无业务变更/无额外审计备份/无退灯
∧ 正常活动版本 unlink/drop/cleanup 行为保持

**反例**

无重复场景写备份/审计或退灯；引用保护误伤正常活动版本生命周期。

#### R-DUP-154-011　旧契约与迁移历史项目按显式绑定兼容 cleanup

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/lifecycle.yaml`
- 校验测试：`backend/tests/test_cleanup_original_plan_154.py`

**规则**

旧契约 board@5/6/7 或迁移历史项目按原有契约与显式迁移边界读写/cleanup，不误套
board@8 新字段与新清理规则、不静默改绑或改写历史原计划与验收事实；board@8 才启用
154 新清理边界，139/144/145/146/147/152/DEP-25-BR 既有回归语义保留。

**判定**

legacy_contract ⇒ 按既有绑定/旧语义兼容 cleanupy ∧ 不误套 board@8 字段/规则
∧ 既有回归全绿

**反例**

旧契约项目被套 board@8 cleanup 新规则；静默迁移/改绑；历史计划被改写。

#### R-MIG-001　旧项目字段迁移幂等且保留值

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/migration.yaml`
- 旧编号：`P19`
- 校验测试：`backend/tests/test_migration_case_fields_088.py`

**规则**

迁移单独执行，只处理指定项目：先预览、备份，再按事务写入；重复迁移不重复加字段或改行。
存量项目迁移旧来源规格→来源独立需求（合并桥接后移除），补来源依赖需求/来源bug/版本用例
清单；旧清单从 run 回填且不覆盖已有清单；支持 dry-run/apply/备份。case 来源：旧「来源规格」
改名为「来源独立需求」，保留字段 ID 和原值；新旧字段并存时只补空值，冲突保留新值并报告，
默认移除旧字段；补齐「来源依赖需求」「来源bug」。ver.用例清单：缺字段时补建；仅旧版清单
为空且有执行记录时，按原 ver.测试用例 的顺序取用例号、去重回填；无法确定有效用例时告警并
跳过；已有清单不覆盖，无记录保持空。ver 关闭记录：旧表补齐「关闭理由」「关闭时间」。

**判定**

migrate ⇒ 幂等 ∧ 保留旧来源值 ∧ 补依赖/bug/用例清单字段
∧ 移除来源规格桥接(默认) ∧ 已有用例清单不被覆盖

**反例**

重复迁移重复加字段/改桥接值；run 回填覆盖已有用例清单；丢失旧来源值。

#### R-MIG-002　项目契约迁移冻结窗口与迁移账本

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/migration.yaml`
- 旧编号：`B6-12`, `P3-22`
- 校验测试：`backend/tests/test_migration_board4.py`

**规则**

项目契约迁移按项目记录 project_migrations；开始后进入 frozen 窗口，服务端在冻结窗口拒绝
该项目的受管写和管理配置写，返回 migration_frozen。应用成功才改绑并解除冻结；失败必须中止
迁移、保留失败账本；迁移预检、备份路径、预检快照、应用和回退结果及操作时间写入项目迁移
账本。迁移后产生新写入的项目不能回退（migration_new_writes）。

**判定**

migration ⇒ frozen 窗口 ⇒ 项目受管写/管理配置写拒绝（migration_frozen）
∧ 成功才改绑并解冻 ∧ 失败中止并保留账本 ∧ 预检/备份/应用/回退结果入账本

**反例**

迁移中仍允许写入；迁移失败却改绑契约；账本缺失备份路径或预检快照。

#### R-MIG-003　迁移后回退限制

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/migration.yaml`
- 旧编号：`B6-13`
- 校验测试：`backend/tests/test_migration_board4.py`

**规则**

新契约项目（board@6 及后续版本）的每次成功写入累加 project_contracts.write_epoch。迁移后可回退的前提是
epoch 未变化；有新写入时拒绝回退（migration_new_writes），只能停写、对账后向前修复。
回退保留迁移账本，不抹去历史备份。

**判定**

回退 ⇒ write_epoch 未变化；有新写入 ⇒ 拒绝回退，停写对账向前修复
∧ 保留账本与历史备份

**反例**

迁移后有新写入仍直接回退旧库；回退抹去迁移账本或备份。

#### R-MIG-006　v1.20.2 历史 bug 来源迁移映射

- 状态：active ｜ 范围：new ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/migration.yaml`
- 旧编号：`V-13`
- 校验测试：`backend/tests/test_migration_case_fields_088.py`

**规则**

v1.20.2 来源迁移映射：历史 bug 来源迁移为 ms_case→test；历史 test-check 产生的
「执行结果未通过/变更回归未通过」review→test；其余 prod/review→manual；manual 不变；
迁移脚本 backend/scripts/migrate_bug_fields_082.py 幂等、经 HTTP 执行；部署新契约后运行。
执行状态见遗留问题 O-016。

**判定**

ms_case→test；历史 test-check 的 review→test；其余 prod/review→manual；manual 不变

#### R-MIG-007　旧项目迁移前的兼容门禁

- 状态：active ｜ 范围：legacy ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/migration.yaml`
- 校验测试：`backend/tests/test_migration_case_fields_088.py`

**规则**

项目缺少「用例清单」字段时，tf-test-plan 停止并提示迁移，tf-dev-check 对旧项目跳过清单
闭合校验；已有字段但清单为空时，仍按第四灯闭合规则校验。旧项目缺关闭字段列时，当前关闭
脚本可能仅写 dropped，无法完整记录关闭依据。

**判定**

缺 ver.用例清单 ⇒ tf-test-plan 停止提示迁移 ∧ tf-dev-check 跳过闭合校验
；有字段但空清单 ⇒ 仍校验闭合

**反例**

缺用例清单仍推进第二灯；旧项目有清单字段但空清单却跳过闭合校验。

#### R-PLAN-001　版本范围追加只允许在测试阶段前

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`P11`, `T-05`
- 校验测试：`backend/tests/test_version_scope_append_084.py`

**规则**

已有版本只在发布状态 planned、开发验收未通过、测试/测试验收均为 todo 且未封版时可以追加
需求/历史 bug；开发验收 failed 允许重置。由本版开发责任人操作；不允许追加或新增项不合规时，
原范围和灯位不变；全部已挂接时只重验第一灯，不重置后续灯位。创建版本后、tf-dev-check
通过之前可以增加需求/bug；加入后退回第一灯，并由同一次 tf-dev-plan 调用重推第一灯，
第二灯起重新跑；已有用例保留（未到测试域，没有执行记录）。加 bug 只把已登记的、发现版本
为历史版本的 bug 挂到当前版本的「关联的已知bug」，不新建 bug、不改其发现版本/来源/状态；
需求的新增也先经 tf-register 登记确认。

**判定**

append_scope(version) ⇒ planned ∧ dev_accept∈{todo,doing,failed}
∧ test=todo ∧ test_accept=todo ∧ 未封版 ∧ 本版开发责任人

**反例**

版本已进入测试阶段、开发验收 done、已封版或已发布仍追加需求/bug。

#### R-PLAN-002　追加有新增时退回第一灯并保留用例

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`P12`
- 校验测试：`backend/tests/test_version_scope_append_084.py`

**规则**

追加产生实际新增需求/bug 时，版本需求设计、测试设计、开发、开发验收重置为 todo，
测试用例与 run 记录保留；同一次 tf-dev-plan 调用重推第一灯，第二灯起重新跑。
三类范围关联与四灯在同一事务更新，保留 ver.用例清单、ver.测试用例和已有 run，
不改 bug 字段。只在用例库建用例或给缺陷补关联不退灯。

**判定**

append_scope(added≠∅) ⇒ 前四灯=todo ∧ 用例/清单/run 不清空
∧ 同次 tf-dev-plan 重推第一灯；无新增 ⇒ 不重置后续灯位

**反例**

追加后不退回第一灯，或清空已有用例/run 记录；只在用例库补用例却退灯。

#### R-PLAN-003　追加 bug 只允许历史未闭环缺陷（双状态/旧契约自适应）

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`P13`
- 校验测试：`backend/tests/test_version_scope_append_084.py`, `backend/tests/test_historical_bug_dual_state_129.py`

**规则**

追加到版本的 bug 必须已登记、至少有一个发现版本且所有发现版本严格早于目标版本，
且缺陷尚未闭环；不修改 bug 任何字段，发现版本仍保留首次登记时的版本。旧契约缺陷按旧
「状态」字段只允许 open/fixing；board@8 双状态按「开发状态」「测试状态」判定：开发状态
rejected/dropped（不修复/放弃）或测试状态 passed/有效 na（测试已关闭）不可挂，开发状态
done 仅表示开发已解决、测试未关闭时仍可按历史缺陷挂修复版；无效 na 拒绝。

**判定**

append_bug ⇒ found_version 存在 ∧ found_version < target
∧ (旧契约 bug.status ∈ {open,fixing}；board@8 测试未关闭 ∧ 开发未放弃/不修复)
∧ bug 字段不变

**反例**

把发现版本为目标/未来版本或测试已关闭/已放弃的 bug 挂到当前版本；
把 board@8 开发已解决但测试未关闭的缺陷误当已关闭拒绝。

#### R-PLAN-004　tf-dev-plan 旧契约兼容 2/4 灯编排（身份模型①后停止）

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`P21`
- 校验测试：`backend/tests/test_skill_tf_dev_plan_083.py`

**规则**

默认完成①后停止。旧契约项目兼容：tf-dev-plan --to 2 在第1灯成功后内部调用 tf-test-plan；
--to 4 依次内部调用 tf-test-plan→tf-dev-implement→tf-dev-check，同一开发主体/Key；失败即停。
身份模型项目（board@8/protocol@5）①后停止，不自动跨角色调用 tf-test-plan/tf-dev-implement/
tf-dev-check：②由测试 Agent 执行（②⑤⑥同测试主体），③④由开发 Agent 执行。
--dry-run 不调用；--no-stage 拒绝且不能与 --to 2 或 --to 4 同用。空版本没有交付范围不能连跑；
已完成的后续灯跳过；④业务验收失败按失败回退规则退回③；--to 4 可将单测命令传给③，
将构建回执、制品摘要和封版参数传给④；⑤⑥由测试 Agent 独立执行。

**判定**

dev_plan(has_list/append)成功 ∧ --to=2 ⇒ 内部 tf_test_plan
；--to=4 ⇒ 再加 tf_dev_implement+tf_dev_check；失败即停；no_stage+to>1 ⇒ 拒绝
；空版本不能连跑；已完成的灯跳过；dry-run 不调用

**反例**

--to 4 跳过某灯；身份模型项目用开发 Key 跨角色执行②或 --to 2/4 不停；失败后继续后续灯位；
--dry-run 仍调用后续技能；空版本 --to 2。

#### R-PLAN-005　等待确认即停、确认单绑定行基线、同批同目标不重复、混合版逐项证据预检

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`P36`
- 校验测试：`backend/tests/test_audit_p0_101.py`

**规则**

tf-dev-plan 新需求预览等待用户确认时明确 awaiting_confirmation 并立即结束，--to 2/4 不得
执行内部技能或改灯位/清单；--new-requirement 只接受需求类型，bug 输入拒绝并提示
--bug/tf-register。tf-register 对 in_place 需求与追加 bug 把预览时目标行原值摘要写入确认单，
目标行变化或确认号不匹配时旧确认失效、保留中间值；同一批多次更新同一目标在预览预检拒绝
并零写入。tf-dev-plan 对所有含缺陷的版本逐条查复现证据；tf-dev-implement 在写三类状态前
统一收集缺陷/变更缺项（单测 fail、na 无剩余事项依据、剩余事项未清、变更未 passed/缺回归
证据）并零写失败；有依据的 na 保留理由关闭；④旧约 verifying 例外仅限旧契约。

**判定**

dev_plan 预览等待 ⇒ awaiting_confirmation ∧ 不执行 --to 内部技能
；new_requirement.type=bug ⇒ 拒绝；register.update 基线变化 ⇒ 拒绝 ∧ 中间值保留
；同批同目标重复 ⇒ 预览拒绝零写入；混合版缺缺陷证据 ⇒ ①拒绝

**反例**

预览后 --to 2 继续推进②；--new-requirement 塞 bug；旧确认覆盖已改条款；
同批追加同 bug 丢 A；混合版跳过缺陷证据；项目级测试成功覆盖 bug fail 清剩余事项。

#### R-PLAN-006　版本范围必须由需求或缺陷界定

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`B5-54`
- 校验测试：`backend/tests/test_version_stage_025.py`

**规则**

055：版本范围必须由需求（独立需求或变更单）或缺陷界定，执行记录（ver.runs）不单独构成范围。
只为复测而建的版本同样要先建一条测试专用需求并挂到版本，通过需求把用例纳进来。
推进第1节点时校验，四项关联里只有需求、变更单、缺陷三项有效。

**判定**

plan.done ⇒ 范围由独立需求/依赖需求/历史缺陷界定；ver.runs 不单独构成范围

**反例**

只建版本和 run 不挂任何需求或缺陷就推进第1节点。

#### R-PLAN-007　版本只能由 tf-dev-plan 创建与版本号/空版本规则

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/plan.yaml`
- 旧编号：`T-01`, `T-03`, `T-04`, `V-07`
- 校验测试：`backend/tests/test_version_create_083.py`, `backend/tests/test_skill_tf_dev_plan_083.py`

**规则**

版本只能由 tf-dev-plan 创建；tf-init 只负责项目，不再提供 version/project/drill 等旧版本/
旧配置入口；tf-init version 及相关旧成对委派入口删除。版本号由用户给出，未指定时由 Agent
向用户提问，不自动编号。允许创建空版本：tf-dev-plan（版本）只创建版本并返回；空版本到
tf-test-plan 报错、不能向后推进；tf-dev-plan（版本，需求/bug 列表）创建版本、挂接并推进
第一灯；空版本只创建不点灯，无范围不能进入测试设计。新需求先经 tf-register 登记确认，
未确认或登记失败不建版、不改已有版本；已登记需求和历史缺陷按编号挂接。新 Bug 先登记再挂版，
例如在发现版登记后该版⑥转红/发布状态 dropped，再挂到后续版本，发现版本不变。

**判定**

create_version 仅 tf-dev-plan；版本号缺失先询问；空版本允许创建但不点灯
；空版本到 tf-test-plan 拒绝；新需求先 tf-register 确认；新 bug 先登记再挂版

**反例**

tf-init 创建版本或自动编号；空版本被推进测试设计；未确认登记失败仍建版。

#### R-PLAN-008　建版资格、开发责任与建版事务

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/plan.yaml`
- 校验测试：`backend/tests/test_version_create_083.py`, `backend/tests/test_rules_v2_process_cases_106.py`, `backend/tests/test_identity_scope_128.py`, `backend/tests/test_identity_111_113.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

建版资格按项目契约绑定分支判定，开发责任与建版事务统一：
board@8/protocol@5 身份模型项目：仅按有效 API Key 绑定的项目、active 开发 Agent 角色、
版本窗口与范围规则判定；不读取/不要求旧 project_inits、managed_pilot、设备、入口或联测。
版本委派写 dev_agent=建版开发 Agent、dev_entry=None；唯一 active 测试 Agent 默认绑定
test_agent=该 Agent、test_entry=None、source=creator、status=effective；存在多个 active
测试 Agent 时 test_agent 暂空、status=dev_ready，由测试 Agent 后续显式 --select 建立唯一责任。
旧契约 board@5/6/7 受管试点项目：保留既有校验——项目已启用受管试点、创建者有唯一有效受管
入口、已完成当前有效联测且为开发 Agent；缺任一拒绝并保持既有错误语义，不放宽、不回退无
Key/旧 X-Agent-Id 放行；version_delegations 写 dev_agent/dev_entry、source=creator、
status=dev_ready，test_agent/test_entry 暂空。
两类分支均读 ver.版本号、indep./dep./bug 编号与发现版本号，不得重复分配需求或把本版发现
缺陷挂入关联的已知bug；建版写 ver 版本号、发布状态=planned、六灯 todo，并按类型写独立需求
管理、依赖需求管理、关联的已知bug。建版成功后在同一事务内按有效委派幂等生成初始开发工作
W-first-<project>-<version>（已存在不重复创建）。建版事务失败时版本行、责任、范围与初始
工作整体回滚，不留孤儿记录；此前已成功登记的需求仍可用原编号挂接。

**判定**

create_version ⇒ (identity_model ∧ Key项目匹配 ∧ active dev角色 ∧ 版本窗口/范围有效
∧ dev_entry=None ∧ 唯一active测试Agent默认effective/多测试Agent待选dev_ready)
∨ (legacy受管试点 ∧ dev角色 ∧ 唯一有效入口 ∧ 当前有效联测 ∧ version委派dev_ready)
∧ ver写planned+六灯todo ∧ 范围关系同事务 ∧ 有效委派幂等生成W-first
∧ 失败整体回滚；不得重复分配需求/挂入本版发现缺陷

**反例**

身份模型建版仍要求旧 project_inits/联测/入口；旧契约缺 managed_pilot/入口/联测被放行；
测试 Agent 建版；建版失败留下版本/责任/孤儿工作；把本版发现缺陷挂入关联的已知bug。

#### R-REG-001　需求登记不挂版本

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 旧编号：`P7`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

tf-register 只登记独立需求或依赖需求本身；目标版本归属留给开发过程，登记动作不改版本关系。

**判定**

register_requirement ⇒ 不接收版本字段 ∧ 不写 ver

**反例**

登记新需求时给 version 字段或把需求挂到版本。

#### R-REG-002　登记前先出确认单，确认后写入

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/register.yaml`
- 旧编号：`P8`, `V-06`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

用户直接登记或其他 Skill 发起登记时由 tf-register 统一出单，用户确认后写入；独立需求、
依赖需求和缺陷可混在同一批，只出一张确认单。确认单列出登记内容，新 Bug 还要列出发现版本、
选择依据和对版本的影响；用例不另行确认。任何登记写入都必须基于用户确认过的确认单；
用户修改输入或看板状态变化后旧确认单/确认号失效，必须重新预览。不得无确认号写入，
写入必须 --apply --confirm <id>；提交前重新核对确认号；编号、必填项或关联有误时整批
不写；一批一次确认、一次写入，任一项失败不得写入任何项（原子性）。重复 bug 指定已有
bug 编号时只追加证据/关联，不新建行，不改标题、来源、严重度、状态和首次发现版本。
用例关联和版本处置在登记提交后分别执行；版本处置回执与版本行基线绑定，预览后版本
状态变化（如已被他人处置/确认单影响过期）旧确认号失效。

**判定**

registration_write ⇒ confirmation_id == build_plan(items).confirmation_id
∧ 同批同事务 ∧ 失败整批零写入；用例关联/版本处置登记后分别执行

**反例**

不带预览确认号直接 --apply 写入；旧确认号覆盖已改条款；同批同目标重复写入；
确认单展示用例或新增 new_cases 输入。

#### R-REG-003　bug 登记字段完整且来源只有两值

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 旧编号：`P9`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`

**规则**

新登记 bug 必须填标题、状态 open、严重度、来源、发现版本、证据；来源只能是测试发现 test
或手工登记 manual。可填关联规格和负责人；省略编号时按发现版本生成，编号不得重复。
登记不填 bug.解决版本号，也不写修复版的 ver.关联的已知bug。新建缺陷后系统按发现版本
重算 ver.本版发现、本版发现数、发布条件；只要发现版本「本版发现」因此变为非空，确认单
展示 version_effect，确认后由版本处置把该版本⑥测试验收转 failed、发布状态 dropped 并
写关闭理由/关闭时间，发布条件为 false（与登记前⑥状态无关）。

**判定**

bug.create ⇒ title≠'' ∧ status=open ∧ severity∈枚举 ∧ source∈{test,manual}
∧ found_version存在 ∧ evidence≠''；编号不重复；重算本版发现与发布条件；
本版发现非空 ⇒ version_effect 非空 ∧ 版本处置⑥failed/dropped/关闭理由时间

**反例**

bug 缺证据，或来源写成 review；登记时填写解决版本号。

#### R-REG-004　重复 bug 只追加证据

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 旧编号：`P10`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`, `backend/tests/test_bugfix_v12342_skill_closure.py`

**规则**

指定已有 bug 编号时只追加证据和可选关联，不新建行，不改标题、来源、严重度、状态和首次
发现版本。必须提供原编号和追加证据，可合并关联规格；原编号不存在时拒绝，不转为新建。
追加已有 Bug 的证据或关联不新增缺陷、不重选发现版本、不触发版本转红或废弃。
追加预览/apply 回执通过 next_steps/steps 给出后续收口指引：缺陷测试结论（测试主体按失败/
通过复测结果经 tf-test-check 受管入口登记原缺陷测试状态 failed/passed）、版本测试验收
结论/必要版本处置（tf-test-check 写⑥failed/done、本版发现非空时经受管 tf-release
--drop-for-bug）、责任角色（test）与条件/恢复入口，并区分当前主体能否完成；追加动作
本身仍只合并证据/可选关联，不自动改缺陷测试状态或版本结论；后续步骤未完成不得宣称整体
收口完成。

**判定**

append_bug(existing) ⇒ 不创建新行 ∧ found_version 保持不变 ∧ 不自动改测试状态/版本结论；
回执 next_steps/steps 含测试主体后续收口（缺陷测试结论+版本测试验收/处置+条件/恢复入口）；
原编号不存在拒绝

**反例**

用已有 bug 编号创建新行，或顺手改掉首次发现版本；追加回执无后续收口指引、宣称已整体
收口或自动改写测试状态/版本结论。

#### R-REG-005　bug 登记内部调用用例能力，不直接写 bug.关联用例

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 旧编号：`P17`
- 校验测试：`backend/tests/test_skill_tf_register_086.py`

**规则**

tf-register 的 bug 登记/追加不直接写 bug.关联用例；已有 cases 由内部调用
tf-bug-link-case 写入；manual 来源 bug 按 tf-create-case 创建来源 bug 验证用例后再经
tf-bug-link-case 关联；test 来源 bug 只复用已有用例、不创建；确认单不展示用例、
不新增 new_cases 输入；不写目标版本。传入规格或已有用例时核对 indep.编号或 case.用例号；
用例不列入确认单，登记脚本写入并回读后调用 tf-bug-link-case 关联已有用例。

**判定**

register_bug ⇒ 不直接写 bug.关联用例 ∧ 已有用例→bug_link_case
∧ manual→create_case(source=bug)+bug_link_case ∧ test→只 bug_link_case ∧ 确认单无 cases

**反例**

tf-register 直接拼写关联用例，或 test bug 创建新用例，或确认单展示用例。

#### R-REG-006　bug 默认发现版本选择与确认展示

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/register.yaml`
- 校验测试：`backend/tests/test_skill_register_bug_default_094.py`

**规则**

新建 Bug 未指定发现版本时，取最新已完成版本：前五灯 done、最后一灯 done 或 failed，
按版本号语义序取最大，不按发布状态过滤（已发布、已废弃也可入选）；无候选时暂停登记，
要求用 --found-version 指定。显式 --found-version 优先，但版本不存在就停止，不改用默认值；
tf-test-check 发现 bug 时先把⑥写为 failed，再显式传入当前被测版本。确认单展示
found_version、found_version_source（explicit/default_latest_completed）与 version_effect；
确认号绑定上述内容，发现版本或预计影响变化时旧确认号失效。

**判定**

found_version 缺省 ⇒ 最新已完成版本（前五灯 done ∧ 最后一灯 done/failed，版本号最大）
；显式指定不存在 ⇒ 停止；无候选 ⇒ 拒绝；确认单展示来源与版本影响

**反例**

默认发现版本按发布状态过滤；显式指定不存在却回退默认；确认单不展示来源与版本影响。

#### R-REG-007　登记域与分类

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 旧编号：`T-10`, `V-05`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`

**规则**

tf-register 是所有需求与 bug 登记的唯一入口；需求分为独立需求、依赖需求，bug 独立于
需求分类树；用户可说明类别，Agent 也要能判断意外（bug）、新点子（独立需求）、现有
状况的改进或补丁（依赖需求）。所有登记（用户直接、dev-plan、lifecycle、test-check 调用）
都走 tf-register；tf-register 只做登记（缺陷行/证据/关联用例），不做 bug 修复、不判断测试
通过与否、不改原缺陷测试状态；缺陷测试状态由 tf-test-check 按失败/通过结果登记并梳理
失败缺陷（来源为既有缺陷时登记原缺陷 failed 并复用、不关闭、不新建；通过登记 passed；
来源悬空拒绝；仅无来源新失败才交 tf-register 确认登记新缺陷，BUG-v1.23.39-02）；
需求登记不挂版本；bug 必填字段
与来源见 bug 登记规则；发现版本记录实际发现它的版本，目标修复版本不由 tf-register 决定。
dev-plan、lifecycle split、test-check 通过 tf-register 子函数调用，同一需求只审一次；
lifecycle 只有 split 涉及新增承接需求；test-check 调用时来源为 test；split 保留原子性，
承接需求登记与拆分记录作为一张确认单。

**判定**

所有登记 ⇒ tf-register 统一入口；分类为独立需求/依赖需求/bug；发现版本≠修复版本

**反例**

绕过 tf-register 直接写需求或 bug；同一需求重复审；lifecycle 非 split 新建承接需求。

#### R-REG-008　注册独立需求与原地修订

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`

**规则**

tf-register 根据已有规格区分新需求、条款修订和依赖变更，三种处理共用确认流程，登记时
都不挂版本。查重及分类读取 indep 的编号、条款、开发/验收状态并结合原规格判断是否覆盖。
新增写编号、条款，可填规格目录；旧契约验收状态=pending，board@8 项目写开发状态=pending；
BUG-v1.23.39-01 起需求对象不再设测试状态（不写需求测试状态/不适用裁决，历史值只读），
八个 speckit-*状态初始化为 todo。
原地修订只更新可修订的 indep.条款，不新建交付、不改已验收记录、不重开已放弃需求。

**判定**

独立需求新增 ⇒ (旧契约 acceptance=pending；board@8 开发状态=pending ∧ 不写测试状态)
∧ 8 个 speckit 状态=todo ∧ 不挂版本
；原地修订 ⇒ 只改 indep.条款 ∧ 不新建交付 ∧ 不改已验收记录 ∧ 不重开 dropped

**反例**

原地修订新建交付或重开 dropped 需求；新增独立需求时挂入版本；board@8 新行写旧状态字段
或写入需求测试状态；开发 Agent 越权写非 pending 测试状态。

#### R-REG-009　注册依赖需求

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/register.yaml`
- 校验测试：`backend/tests/test_skill_tf_register_082.py`

**规则**

改动涉及一份或多份已验收规格时登记一条依赖需求，逐份说明改动。读取 indep 编号与开发/
验收状态，每个目标均须为已完成（旧契约 accepted；board@8 开发状态=done）；目标缺失或
尚未验收时停止登记并列出问题规格；读 dep.编号查重。新增写 dep 的编号、条款、关联的独立
规格需求、影响面、受影响条款；旧契约回归状态=todo，board@8 写开发状态=pending，
不写需求测试状态（BUG-v1.23.39-01）。原 indep 的验收结论/开发状态和交付范围不变；挂入版本时再校验交付
先后关系。

**判定**

每个符合的 indep（旧契约 acceptance == accepted；board@8 开发状态 == done）；
缺目标/未验收 ⇒ 停止并列出；新行状态（旧契约回归状态=todo；board@8 开发状态=pending、不写测试状态）；
保留原 indep 验收结论/开发状态与交付范围

**反例**

为 pending 规格登记依赖需求；登记时改原 indep 验收结论或交付范围。

#### R-REG-010　创建用例的字段、编号与预检

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/register.yaml`
- 校验测试：`backend/tests/test_skill_tf_case_085.py`

**规则**

Agent 读规格用户故事、验收场景或缺陷复现说明设计可执行步骤和可观察预期。创建用例不要求
来源已挂版、不检查版本灯位。按来源读 indep/dep/bug 编号，核对已有 case.用例号与三个
来源字段；写用例号、用例名、前置条件、操作步骤、预期结果、优先级，三个来源只填一个。
用例名、操作步骤、预期结果必填；前置条件可空，优先级默认 P1；省略用例号时生成
来源号-Cnn，更新同编号同来源时沿用原号。来源缺失、来源不唯一、同号来源冲突或批内重号
时预检失败、整批不写。不修改 spec.md，不写版本清单/测试用例/run，不推进六灯。

**判定**

来源唯一且存在；必填字段齐全；省略用例号 ⇒ 来源号-Cnn；同号冲突/批内重号 ⇒ 零写入
；不修改 spec.md / ver.用例清单 / ver.测试用例 / run

**反例**

来源缺失或同号来源冲突仍写入；批内重号部分写入；创建用例时推进六灯。

#### R-REL-001　发布、关闭过程稿与自动清理

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`P27`
- 校验测试：`backend/tests/test_release_close_092.py`, `backend/tests/test_found_bug_empty_guard_155.py`

**规则**

tf-release 默认预览，--apply 才写入；发布、关闭过程稿、因新 Bug 废弃发现版本三种操作互斥。
发布条件为六节点全部 done 且本版发现数为 0（已关闭缺陷也计入发现数）。新发布目标须为
planned；发布前核对三处版本号与目标一致、已跟踪文件无未提交改动。--apply 打 git tag、
推送到 origin、创建 GitHub Release、写发布状态=released 与发布时间并回读；不构建软件包/
镜像、不部署，不代关缺陷、不补写解决版本号。发布成功自动关闭版本号严格低于 X、仍为
planned 且未封版的过程稿；重放已发布版本只补做清理，不重复创建标签或 Release。
关闭只写发布状态=dropped、关闭理由、关闭时间，保留版本行、六灯、需求与缺陷关联、
两份用例清单和全部证据，不生成 Git 标签或 Release。单版关闭只接受 planned 未封版；
已发布或已封版拒绝，重复关闭已关闭版本不改记录。--close-drafts --before X 只关闭
版本号低于 X 的过程稿（不含 X）； --close-drafts 不带 --before 时不限版本号，包含
符合条件的未来计划；批量关闭不能与 --version 同用。--close/--close-drafts 需 --apply 和 --reason。
本版发现关系非空时，无论⑥为 todo/doing/failed/done，普通关闭与批量关闭均拒绝且零写入，
不得因⑥已 failed 放宽；关系/计数不一致视为数据异常拒绝并报告；批量关闭写入前整批校验，
任一版本阻断则整批零写入；仅专门缺陷处置可按 DEP-25-BR 关闭版本。

**判定**

release_apply ⇒ gate ∧ 版本号一致 ∧ 干净树 ∧ tag+push ∧ GitHub Release
∧ released+发布时间 ∧ 自动关闭更低 planned 未封版过程稿
；close ⇒ planned ∧ 未封版 ∧ dropped+理由+时间；released/已封版拒绝
；close-drafts ⇒ --before 排除 X / 无 --before 含未来计划；不与 --version 同用
；本版发现非空/关系计数异常 ⇒ close/close-drafts 拒绝零写入（不因⑥failed 放宽）
；批量任一阻断 ⇒ 整批零写入

**反例**

发布仍构建镜像/软件包或部署；关闭已发布/已封版版本；关闭无理由/时间；
重复关闭改写记录；重放已发布版本重复创建标签/Release；不清理更低过程稿。
本版发现非空且⑥failed 时普通关闭成功；批量关闭部分版本被关闭；关系计数异常被静默按空放行。

#### R-REL-002　发布写 released 必须经发布领域命令

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`P31`
- 校验测试：`backend/tests/test_release_guard_115.py`, `backend/tests/test_audit_p0_097.py`, `backend/tests/test_object_delete_scope_153.py`, `backend/tests/test_found_bug_empty_guard_155.py`

**规则**

新契约项目（board@6 及后续版本）的发布状态=released 只能由后端发布领域命令
POST /api/agent/projects/{p}/versions/{v}/release 写入；tf-release --apply 校验门禁/
版本号/干净树并打 tag、推送、创建 GitHub Release 后调用该命令；发布命令/封版发布必须按
computed_values 有效值（override 优先）并同时检查本版发现关系，本版发现数非 0 或关系非空
则拒绝；查询 deliveries/by-version 的 HTTP200 裸交付对象即视为已封版，404 为未封版；
通用行写仍不得置 released，released→planned 仍禁止。
新契约字段存在但关系空/无值且计数 0 时视为无发现正常版本；关系/计数不一致视为数据异常
拒绝并报告实际值；旧契约缺字段按兼容逻辑。版本范围/本版发现存在悬空引用时拒绝并列出
缺失对象类型与编号，不因六灯 done/0/0 放行。

**判定**

tf_release_apply ⇒ git tag+push+GitHub Release ∧ POST version/release(领域命令)
∧ 六灯 done ∧ 有效发现数=0 ∧ 本版发现空 ⇒ released
；sealed 探查=HTTP200 交付对象；generic write released ⇒ 拒绝
；悬空引用/发现关系非空/关系计数异常 ⇒ release 拒绝并报具体编号与值
；新契约空/0 ⇒ 正常判定；旧契约缺字段 ⇒ 兼容

**反例**

tf-release 用通用 PATCH 写 released 被拒/绕过发布命令；只读 row_records 导致发现数校验失效；
把 200 裸交付当 failed 导致封版跳过；released 改回 planned。
悬空范围对象被静默按 0/0 放行发布；关系非空计数 0 被当作无发现发布；
新契约空本版发现被误关版；旧契约缺字段被误判新契约异常。

#### R-REL-003　交付资格统一与发现数 fail-closed

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`P35`, `B5-69`
- 校验测试：`backend/tests/test_audit_p0_097.py`, `backend/tests/test_audit_p1_104.py`, `backend/tests/test_manifest_lifecycle_152.py`, `backend/tests/test_object_delete_scope_153.py`, `backend/tests/test_found_bug_empty_guard_155.py`

**规则**

封版交付资格由同一只读函数判定并被⑥、交付发布、版本发布共用：检查历史否决、未解除阻塞、
全部失败尝试（含无 case_id 独立反例与⑥后新失败）、必测覆盖与有效通过证据、封版清单摘要、
归档原件摘要；封版版本经版本发布命令同时写版本与交付 released。发现数字段缺失、无有效
计算值、非整数、负值或发现关系非空一律拒绝发布；tf-release 在标签/GitHub Release 前调用
后端只读预检，记账后刷新回读状态/时间，不一致或未知时不关闭过程稿。⑤⑥在用例清单非空时
逐条核对当前版本.用例清单每个成员有执行记录覆盖（前缀/用例号/用例关联一致、无重复错链），
执行状态 done 且结果 pass 或有效放行；历史多余执行记录仅保留可查，不补当前缺项，也不因
数量相等放行；④核对清单（缺失/重复/引用不存在拒绝，有范围且无 run 时不能为空），④闭合后
普通追加永久冻结（普通退回④不解除历史冻结），仅授权测试命令 version.test_runs.materialize
可按闭合设计清单追加 run 并窄放行更新版本.测试用例，授权 manifest/adjust 仅用于未封版/
未发布版本且使⑤⑥及原⑥验收结论失效并写原因/预期修订；已封版/已发布默认拒绝调整，已发布
冻结含用例清单；封版 manifest 优先取
设计清单用例与最低验收项。版本 gate = and(stage_done == true, found_count == 0)；
spec_done/change_done/bug_clear 仅展示，不直接参与 gate。
新契约空/无值/计数 0 视为无发现可正常预检；关系/计数不一致为数据异常拒绝并报告双方值；
存量范围/本版发现悬空引用拒绝并列出全部缺失对象编号；旧契约缺字段按兼容及 096/097 口径。

**判定**

⑥/交付发布/版本发布 ⇒ 同一 delivery_eligibility_problems
；封版版本发布 ⇒ version+delivery 同事务 released
；缺/无效 found_count 或关系非空 ⇒ release 拒绝
；tf-release 预检后 tag+Release+回读一致才清理；⑤⑥/发布按当前清单逐成员有效执行覆盖；
历史多余 run 保留不补缺；④后用例清单永久冻结，仅授权调整且⑤⑥失效重验
；悬空引用/发现关系非空/关系计数异常 ⇒ 预检与发布拒绝报具体编号/值，状态不变
；新契约空/0 ⇒ 不误拦；旧契约缺字段 ⇒ 兼容

**反例**

独立反例失败仍⑥done；⑥后失败仍发布；两个发布入口分叉；缺发现数字段发布；
设计清单 2 例只执行 1 例仍⑤done；设计1例执行1例但成员不同仍通过；历史多余 run 替代
当前清单缺项；④后或普通退回④后仍改清单；封版按 run 而非设计清单。
悬空版本六灯 done 仍发布；关系非空计数 0 被当无发现；新契约空本版发现被缺陷处置关版。

#### R-REL-004　发布状态写入边界

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`B6-05`, `P3-17`, `P3-24`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

新契约项目的发布状态只有 released 由发布领域命令在事务中写入；planned 初始化与 dropped
放弃继续走现有版本管理入口。通用 PATCH、建行和其他写入口不得直接置 released，不得改
封版原件、清单摘要或已记录结论；已发布版本不得经通用写降级或改写发布状态。

**判定**

released 只能由发布领域命令写；通用写 released/改写封版/降级 ⇒ 拒绝
；planned 初始化与 dropped 放弃走现有版本管理入口

#### R-REL-005　发布前重算当前资格并核验原件

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`B6-06`, `P3-18`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

发布前按当前证据重新计算发布条件；过去通过或当前条件为假时必须拒绝；发布的是同一封存
原件，发布后回读实际目标。/release 在同一事务中重算当前资格、验证目标与原件、记录发布
授权和实际部署事实并回读；目标漂移或资格不足时拒绝；不得换包、移动基线或退回同版本。

**判定**

发布前重算当前条件；当前为假拒绝；同一封存原件；发布后回读实际目标
；目标漂移/资格不足拒绝；不得换包/移动基线/退回同版本

#### R-REL-006　正式版本发布事实不可逆

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`B6-07`, `P3-26`
- 校验测试：`backend/tests/test_release_close_092.py`

**规则**

同一正式版本的封版原件、范围、构建结果和已发布事实不得替换、退回或抹去；变更另立版本。
历史验收结论按当时规则保留；当前资格按当前证据复算；已发布版本只能追加发布、回滚、风险
和后续事实，不能重新构建、换包或改历史决定。每个正式版本最多封版一次；Git 标签与
GitHub Release 不能证明已完成原件核验。

**判定**

正式版本封版原件/范围/构建结果/已发布事实不可替换/退回/抹去
；历史结论保留、当前资格复算；已发布版本不能重新构建/换包/改历史决定

#### R-REL-007　允许版本长期停留 planned 或决定不发布

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`B5-70`
- 校验测试：`backend/tests/test_release_status_041.py`

**规则**

允许版本长期停留 planned 或不发布；不发布用 release_status=dropped 表达，
不用「六节点未齐」表达「不做了」。本版发现缺陷时本版不发布是常规路径，缺陷移交下一个版本；
本版发现非空时⑥测试验收不得为 done，应转为 failed 并随发布状态 dropped 处置。

**判定**

不发布 ⇒ release_status=dropped，不以六灯未齐代替；本版发现非空 ⇒ ⑥=failed ∧ dropped

#### R-REL-008　新 bug 触发发现版本转红与废弃

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 旧编号：`P30`, `T-07`, `V-11`
- 校验测试：`backend/tests/test_bug_found_effect_094.py`, `backend/tests/test_skill_register_bug_default_094.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

只要发现版本的「本版发现」因新 bug 登记变为非空，无论登记时⑥测试验收处于
done/todo/doing/failed，⑥都不得为 done：必须转为 failed、发布状态改为 dropped，并写
关闭理由和关闭时间，发布条件变为否；已封版或已发布版本同样适用，planned 和 released
可转 dropped，已发布版本禁止改回 planned。已 dropped 但⑥仍为 done 时只补⑥failed 与
缺失关闭字段，已存在关闭理由/时间不重复改写；重复处置与同批多个新 bug 指向同一版本只
处置一次且幂等。追加已有 Bug 的证据或关联不新增缺陷、不重选版本、不触发转红/废弃。
tf-register 内部调用 tf-release --version V --drop-for-bug --reason "理由" --apply；
后端 bug-found 动作在同一事务复核本版发现非空并成套写入⑥failed/发布状态dropped/
关闭理由/关闭时间（缺字段安全跳过）；⑥测试验收 done 门禁与发布/关闭入口统一拒绝绕过，
通用写不得把本版发现非空版本置⑥done、不得通过普通关闭绕过缺陷处置、不得删空本版发现
或把本版发现 bug 挂入关联的已知bug。处置保留①～⑤、交付范围、两份清单、实测结果、
测试版本号、缺陷关联、发布时间、交付记录和封存原件；不打标签、不部署、不清理其他版本。

**判定**

register_new_bug 使 found_version.本版发现非空 ⇒ ⑥=failed ∧ 发布状态=dropped
∧ 关闭理由/时间 ∧ 发布条件否（无论登记前⑥为 done/todo/doing/failed）；已 dropped
但⑥done ⇒ 仅补⑥failed/缺失关闭字段并幂等；追加已有 bug ⇒ 不重选版本/不触发；同批同版只
处置一次；released→planned 禁止；本版发现非空 ⇒ ⑥done 与发布/普通关闭绕过统一拒绝

**反例**

默认发现版本过滤 released；⑥done 登记 bug 后仍绿；⑥未 done 登记后仍可置 done；
封版/已发布版本不转红不废弃；通用写/普通关闭绕过缺陷处置；删空本版发现或把本版发现
bug 挂入关联已知bug；重复处置改写关闭时间/历史；released 改回 planned；回滚其他节点/范围/用例。

#### R-REL-009　发布标签/GitHub Release 幂等、重放与失败对账

- 状态：active ｜ 范围：universal ｜ 执行方：skill, human
- 来源文件：`docs/rules/current/process/release.yaml`
- 校验测试：`backend/tests/test_release_close_092.py`, `backend/tests/test_rules_v2_process_cases_106.py`

**规则**

发布产物仅为 Git 标签和 GitHub Release，不构建软件包或镜像、不部署。tf-release --version X
--apply 确保同名 Git 标签指向 HEAD，推送到 origin，再创建 GitHub Release；同名标签指向
不同提交时停止。Git、GitHub 和看板分步写入；中途失败或中断时先核对已有标签、Release 和
看板状态，只补未完成步骤，不重复创建。重放已发布版本只补做清理，不重复创建标签或 Release。

**判定**

tag 同名同提交 ⇒ 继续；同名不同提交 ⇒ 停止
；重放已发布 ⇒ 仅补清理；中断 ⇒ 先核对已有 tag/Release/看板状态，只补未完成步骤

**反例**

同名标签指向不同提交仍继续；重放已发布版本重复创建标签/Release；
中断后不核对直接重跑；发布构建软件包/镜像或部署。

#### R-REL-010　bug 登记与版本处置的分步失败恢复

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/release.yaml`
- 校验测试：`backend/tests/test_skill_register_bug_default_094.py`, `backend/tests/test_bugfix_1213.py`

**规则**

登记批次、用例关联和版本处置分步提交。中途失败时，先查 Bug 编号、关联用例、
version_effects 回执及版本当前状态，只补未完成的步骤；后续操作失败不会撤销已经登记的 Bug。

**判定**

分步提交；失败 ⇒ 回读 Bug/关联用例/version_effects/版本状态，只补未完成步骤
；后续失败不撤销已登记 Bug

**反例**

版本处置失败后重新登记新 Bug，或撤销已登记 Bug 与用例关联。

#### R-STAGE-001　阶段置 done 须有证据

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`S1`, `B5-20`
- 校验测试：`backend/tests/test_stage_evidence_038.py`

**规则**

阶段状态从非 done 变为 done 时，阶段证据必须有对应阶段的非空行；
只校验状态发生变化的那一刻，历史已 done 的行不因缺证据而被改写。

**判定**

merged.stage[k] == done ∧ previous.stage[k] ≠ done ⇒ evidence[k] ≠ ''

**反例**

speckit-plan 状态从 todo 改为 done，阶段证据里没有 plan= 开头的行。

#### R-STAGE-002　复用产物的来源版本必须有效

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`S2`, `B5-23`
- 校验测试：`backend/tests/test_stage_evidence_038.py`

**规则**

复用既有产物时，证据必须写明来源路径与版本，且来源版本必须等于当前宪法版本；
来源版本被取代时的重新确认结论只能写入证据行，不构成版本要求豁免。

**判定**

evidence[k].startswith('reused:') ⇒ @<version> == 宪法版本

**反例**

宪法版本已升到 v2，证据仍写 reused:.specify/memory/constitution.md@v1。

#### R-STAGE-003　版本用例清单显式承载，第四灯通过即闭合

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`P18`
- 校验测试：`backend/tests/test_skill_test_plan_087.py`, `backend/tests/test_case_append_rollback_130.py`

**规则**

版本表以用例清单(→case)记录设计阶段用例、测试用例(→run)记录测试实施；tf-test-plan 内部
调用 tf-create-case 并只写用例清单，不建 run；第四灯开发验收=done 后拒绝追加，四灯前追加
保持第二灯 done、第三/四灯退回 todo。board@8 身份项目由服务端依据清单实际集合变化在同一
事务自动派生退回开发/开发验收为 todo，测试 Agent 不能直接提交开发灯字段，技能不提交该
字段；重复/无变化重放不退灯，④冻结/封版后拒绝且保留原清单与执行证据；旧契约保持原兼容
路径。tf-dev-check 第四灯发布测试版本并闭合校验：每份独立
已知bug全部关联用例入清单；清单有效（每个编号在 case 存在）；BUG-v1.23.39-01 起需求对象
不再设测试状态、测试设计按需选例，不再强制每份独立规格来源用例入清单（无已知缺陷允许
按需/空清单闭合，需求来源用例不自动全量纳入）；④通过即闭合清单，闭合与封版分开判断，未选测试 Agent
的版本可有测试版本号且未封版；选版/测试实施/测试验收不触发封版。仅创建用例或缺陷关联
不退灯；无新用例号不退灯；④已通过后 tf-test-plan 拒绝新增清单和灯位不变。

**判定**

test_plan ⇒ 写 ver.用例清单 ∧ 不写 run/测试用例 ∧ (dev_accept=done ⇒ 不新增 case)
∧ (dev_accept≠done ∧ 新增 ⇒ 测试设计保持 done ∧ 开发/开发验收=todo)
∧ board@8 退灯由服务端按实际清单变化派生 ∧ 测试 Agent 直接改开发灯 403
∧ ④闭合时清单引用用例存在 ∧ 已知bug关联用例全覆盖（不强制规格来源用例全量入清单）

**反例**

第四灯绿后继续向版本追加用例；测试设计阶段直接创建 run；版本无显式用例清单；
④已通过后追加新用例仍成功。

#### R-STAGE-004　三类状态由开发实施写，开发验收只校验并发布测试包

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`P20`, `T-08`, `V-08`
- 校验测试：`backend/tests/test_audit_p0_097.py`

**规则**

tf-dev-implement 开发收口写三类对象的开发侧状态：旧契约独立需求验收状态=accepted、
依赖需求回归状态=passed、已知bug状态=closed+解决版本号=本版并清空剩余事项（有单测
结果字段写 pass）；board@8 双状态项目写三表开发状态=done（解决版本号/剩余事项/单测
结果规则不变），不写缺陷测试状态（测试状态由测试 Agent 独立验证写入）。
tf-dev-check 只校验三类对象开发侧状态不再代写，仍负责发布测试版本并校验/闭合版本
用例清单；发布链路不再代关 bug。只处理部分规格时 --spec 仅写已处理规格开发侧状态，
不改版本级依赖和缺陷、不推进③；--dry-run 和 --plan-only 不写三类状态。

**判定**

dev_implement 收口 ⇒ (旧契约 验收=accepted ∧ 回归=passed ∧ bug=closed+fixed_version=version
；board@8 indep/dep/bug 开发状态=done ∧ bug 测试状态不由开发改写) ∧ fixed_version=version
；dev_check ⇒ 只校验开发侧状态/发布测试版本/闭合清单 ∧ 不写三类状态；release ↛ 关 bug

**反例**

dev-check 代写验收状态或开发状态；发布链路关闭 bug；dev-implement 不写三类开发侧状态；
board@8 开发收口写 bug 测试状态=passed/closed；--spec 部分处理却改版本级依赖/缺陷或推进③。

#### R-STAGE-005　开发验收业务失败退回开发且不回滚三类状态

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`P22`
- 校验测试：`backend/tests/test_dev_check_049.py`

**规则**

tf-dev-check 业务校验不通过时写开发验收=failed，后端联动开发=doing；dry-run/no-stage/
已done/非planned/封版预检失败不写 failed；不回滚三类对象的开发侧状态（旧契约独立需求
验收状态/依赖需求回归状态/已知bug状态；board@8 开发状态）与缺陷测试状态；
--to 4 失败即停。第四灯业务失败适用于尚未通过④的 planned 版本；③ 置 done 且写前④为
failed 时④置 todo，可重新推进验收；调用方显式提交目标字段时不覆盖；已 released 版本不回改。

**判定**

dev_check 业务失败 ∧ planned ∧ ¬done ∧ ¬dry_run ∧ ¬no_stage ∧ ¬seal_preflight失败
⇒ dev_accept=failed ∧ dev=doing；三类开发侧状态与缺陷测试状态不变

**反例**

dev-check 失败只报错不写 failed；把验收/回归/bug 开发侧状态或缺陷测试状态一起回滚；
封版预检失败也写 failed；预览或 --no-stage 写 failed。

#### R-STAGE-006　六灯门禁与空清单限制、发布缺字段 fail-closed

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`P32`, `B5-67`
- 校验测试：`backend/tests/test_audit_p0_097.py`

**规则**

开发节点置 done 时本版已挂缺陷与变更单的开发侧状态必须全部完成（旧契约 bug.status=closed、
dep.regress=passed，不接受 fixing/verifying/doing；board@8 双状态按 bug.开发状态=done、
dep.开发状态=done 判定，不要求缺陷测试状态闭环）；测试/测试验收置 done 时，若本版独立需求
管理或关联的已知 bug 非空且无 run 执行记录则拒绝，仅无独立规格且无已知缺陷（如纯变更/
回归）允许空清单；未封版版本⑥按 run 判据、已封版版本校验必测用户旅程；tf-release 缺本版
发现数字段直接拒绝发布，不退化只看六节点。防人工把六节点改成全 done 绕过自动判定：test
置 done 要求 case_done 为真；test_accept 置 done 要求 case_done 为真；dev_accept 置 done
要求 spec_done/change_done/bug_clear 都为真（按当前收紧口径）。

**判定**

dev.done ⇒ (旧契约 bug 全部 closed ∧ dep 全部 passed；board@8 bug/dep 开发状态全部 done)
∧ ¬要求缺陷测试状态闭环
；test/test_accept.done ∧ 空 run ∧ (有规格∨有已知bug) ⇒ 拒绝
；缺 found_count ⇒ release 拒绝；未封版⑥ ⇒ 不要求 journey；封版⑥ ⇒ journey 门禁

**反例**

fixing/verifying/doing 或 board@8 开发状态未 done 时③点绿；把缺陷测试状态未 passed
误当④不通过；有规格或已知bug但空清单把⑤⑥点绿；缺本版发现数字段仍发布；
未封版版本被误要求 journey 或封版版本跳过 journey。

#### R-STAGE-007　版本号比较与历史缺陷校验；①②范围与覆盖门禁

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`P38`
- 校验测试：`backend/tests/test_audit_p1_104.py`, `backend/tests/test_historical_bug_dual_state_129.py`

**规则**

版本创建、追加、默认发现版、关闭与发布共用同一版本号定义（支持 v主.次.修、四段与后缀，
按数字段元组比较）；创建/追加共用历史缺陷校验（存在、旧契约 open/fixing 或 board@8 双状态
未测试关闭/未开发放弃、发现版本非空且存在且严格早于目标），失败零写入、重复追加幂等。
①②当前范围/覆盖服务端门禁：①当前三类范围
非空且本版缺陷有复现证据；②重查范围非空并核对独立需求来源用例/已知缺陷关联用例纳入
清单；退灯/拆分/追加后按当前范围重判，纯变更非空允许空清单，无变化重放不触发；
旧 X-Agent-Id 兼容和缺清单旧契约保持旧行为。

**判定**

version_key 支持三段/四段/后缀；create/append ⇒ 历史缺陷校验通过
；plan.done ⇒ range≠∅ ∧ 缺陷复现证据；test_design.done ⇒ range≠∅
∧ spec covered ∧ bug cases⊆manifest；legacy 保持旧行为

**反例**

未来/同版/关闭/未知发现版可挂；1.10.0 误判小于 1.9.0；空版本/退灯空范围直接推进①②；
缺来源/缺陷用例仍完成②。

#### R-STAGE-008　每个阶段的产物与验证方式

- 状态：active ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-19`
- 校验测试：`backend/tests/test_stage_evidence_038.py`

**规则**

constitution→项目宪法（复用记来源版本）；specify→spec.md（结构下限）；plan→plan.md
（回链场景号）；task→tasks.md（回链计划项或场景号）；implement→代码与单测（单测通过）；
clarify→spec 的 Clarifications 小节；analyze→一致性检查结论；checklist→检查清单。
没有产物的阶段取 na 并写明理由，不得置 done。

**判定**

阶段 done ⇒ 对应产物存在并通过验证；无产物只能 na 并写明理由

**反例**

specify 无 spec.md 却置 done；plan 文档缺失却置 done。

#### R-STAGE-009　历史阶段无法证明不得推断

- 状态：active ｜ 范围：universal ｜ 执行方：human, skill
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-21`
- 校验测试：`backend/tests/test_stage_evidence_038.py`

**规则**

历史记录中阶段为空、或已 done 但无证据行，一律呈现为「无法证明」；不得批量补写为 done，
也不得据此推断已完成或未完成。

**判定**

阶段空或无证据行 ⇒ 呈现无法证明；不得批量补写 done

#### R-STAGE-010　事后补做阶段须记录补做时间与操作者

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-22`
- 校验测试：`backend/tests/test_stage_evidence_038.py`

**规则**

事后补做某阶段时必须记录补做时间与操作者，与当时完成区分（写在阶段证据的该行内，
格式 <阶段>=<产物>（补做 <时间> <操作者>））。

**判定**

补做证据包含「补做 <时间> <操作者>」

#### R-STAGE-011　六节点串行推进

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-63`
- 校验测试：`backend/tests/test_version_stage_025.py`

**规则**

六节点串行推进：ver.stage.plan → test_design → dev → dev_accept → test → test_accept。
后一节点不得早于前一节点到达 done（写入期校验）；前一节点处于 failed 时，后一节点不得推进。
六灯取值 todo/doing/done/failed。

**判定**

后一节点 done ⇒ 前一节点 done；前一节点 failed ⇒ 后一节点不得推进

**反例**

第一灯未完成就把第二灯置 done；前一灯 failed 仍推进下一灯。

#### R-STAGE-012　节点 failed 后必须返工

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-64`
- 校验测试：`backend/tests/test_version_stage_025.py`

**规则**

节点置 failed 后必须返工并改回 doing 再重新推进；不提供「跳过」取值。除开发验收回退外，
失败影响哪个下游节点由人判断，契约不自动回退其他节点。

**判定**

failed ⇒ 必须经 doing 才能再次 done；无跳过取值

**反例**

failed 节点直接改 done 或提供跳过状态。

#### R-STAGE-013　开发验收失败自动回退开发

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-65`
- 校验测试：`backend/tests/test_dev_check_049.py`

**规则**

048：开发验收失败自动回退到开发，一次写入完成联动。第4节点置 failed 且写前第3节点为 done
时，第3节点同时置 doing；回退态「第3节点=doing + 第4节点=failed」合法，不受串行跳级限制。
第3节点置 done 且写前第4节点为 failed 时，第4节点置 todo，可重新推进验收。
调用方显式提交目标字段时不覆盖，已 released 版本不回改。

**判定**

④ failed ∧ 写前③ done ⇒ ③ doing；③ done ∧ 写前④ failed ⇒ ④ todo
；显式目标字段不覆盖；released 不回改

**反例**

④ 失败后仍保持③ done；已发布版本因回退被改写。

#### R-STAGE-014　开发验收审查 speckit 流程完备

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-66`
- 校验测试：`backend/tests/test_dev_check_049.py`

**规则**

049：开发验收审查 speckit 流程完备，不再只认 implement=done。每份规格八个阶段
（constitution/specify/clarify/analyze/checklist/plan/task/implement）状态须为 done 或 na，
其中 implement 必须 done；规格目录下 spec.md、plan.md、tasks.md 须存在且非空；tasks.md
未勾选任务为 0；结构满足 039 下限。开发验收不执行任何测试命令，单测证据由开发节点采集。
任一不满足返回 400，并逐项指明缺哪个阶段、哪个文件、几条未勾选。

**判定**

八阶段 done/na ∧ implement=done ∧ spec/plan/tasks 存在非空 ∧ 未勾选=0
∧ 结构下限满足

**反例**

只检查 implement=done 就通过开发验收；tasks.md 仍有未勾选任务。

#### R-STAGE-015　六灯全部完成闸门字段

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`B5-68`
- 校验测试：`backend/tests/test_version_stage_025.py`

**规则**

ver.stage_done = 六节点全部 done 之与（闸门字段）。

**判定**

ver.stage_done == and(all stage == done)

#### R-STAGE-016　环境阻塞不算产品失败

- 状态：active ｜ 范围：new ｜ 执行方：engine, human
- 来源文件：`docs/rules/current/process/stages.yaml`
- 旧编号：`P3-19`
- 校验测试：`backend/tests/test_test_accept_036.py`

**规则**

环境阻塞不算产品失败，也不能让对应必验项通过。

**判定**

environment_blocked ⇒ ¬product_failure ∧ 必验项不通过

#### R-STAGE-017　第一灯进入条件、规格与缺陷证据检查

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 校验测试：`backend/tests/test_skill_tf_dev_plan_083.py`, `backend/tests/test_rules_v2_process_cases_106.py`

**规则**

新版本带清单、已有版本重验、已有版本追加后都走第一灯。没有交付工作时不点灯；规格、
变更对象或缺陷复现证据不合格时，保留已挂范围并列出缺项；已有版本不带清单执行
tf-dev-plan 时直接重验第一灯。核对 ver 三类范围关联、dep 条款与关联规格、bug 证据；
读 indep 规格目录/场景数/宪法版本与 spec.md，核对至少 2 个用户故事、5 个场景、
6 条功能需求、3 个边界情况；写 indep 阶段证据与四个 speckit 阶段状态后写
ver.版本需求设计，不改需求验收状态。

**判定**

① 完成 ⇒ 至少一项需求或缺陷 ∧ 规格结构合格 ∧ 缺陷有复现证据
；无交付工作不点灯；不合格保留范围列缺项；只写阶段证据/①②字段不改验收状态

**反例**

空版本点灯；规格或缺陷证据缺失仍完成①；第一灯改写需求验收状态。

#### R-STAGE-018　第二灯用例清单选取与合并

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/stages.yaml`
- 校验测试：`backend/tests/test_skill_test_plan_087.py`, `backend/tests/test_rules_v2_process_cases_106.py`

**规则**

第一灯完成后，身份模型项目由测试 Agent（②⑤⑥同测试主体）在 tf-test-plan 内按 tf-create-case
说明补齐场景用例，再选取已有用例写入 ver.用例清单；旧契约按原入口兼容。原 --spec 从规格直接派生入口已移除。BUG-v1.23.39-01：需求对象不再设测试状态，测试设计不再因需求状态（含历史 pending/doing/failed/na/passed）把该需求全部来源用例自动全量纳入每版清单，也不再强制每份独立规格至少一条来源用例入清单；只纳入本次变更/回归所需用例。选取方式可合并：本版已知缺陷的全部关联用例（缺失或引用无效
停止，不取本版发现）、--link-case 指定已有用例（本次变更/回归所需，可复测不在本版交付
范围的需求，不改归属和来源）、--reuse-from 源版用例清单（源版空清单可从旧版测试用例执行编号取用例号，只复用
用例不带结果和证据；--case 可筛选清单内用例）。保留原清单、按用例号去重、只追加不摘除、
无关用例不自动纳入。第二灯写 ver.用例清单和灯位，不写 run 或 ver.测试用例；场景覆盖由
Agent 负责，仅有数量检查不能证明全覆盖；版本仅有需求且未显式选例时允许清单为空/不新增并推进②，
不因需求历史测试状态自动补入全部来源用例。

**判定**

选取合并后按用例号去重追加；不自动全量纳入需求来源用例；不强制规格来源用例入清单；
已知缺陷关联用例全部纳入；不写 run/ver.测试用例；不因需求历史测试状态阻断②或全量重测

**反例**

自动纳入需求全部来源用例/无关用例；因需求历史 failed 每版全量重测；合并覆盖或摘除原
清单；第二灯创建 run；强制规格来源用例入清单导致无法按需选例；用数量达标代替场景覆盖。

#### R-TEST-001　测试 Agent 选版建立唯一测试责任

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/test.yaml`
- 旧编号：`P23`, `T-11`, `V-04`
- 校验测试：`backend/tests/test_write_path_090.py`

**规则**

先选版，后实测。受管版本由测试 Agent 使用自己的项目凭据、在 TF_ENV=test 下执行。
旧契约 board@5/6/7 受管试点：tf-test-implement --select 由测试 Agent 选版——版本 planned、
未封版、①～④均为 done、⑤⑥均为 todo；测试 Agent 已联测、有唯一有效入口，且未负责或参与
本版开发；在 version_delegations 追加修订，保留开发责任，写 test_agent、test_entry、
source=test_select、status=effective；同一 Agent 和入口重复选版复用原委派，拒绝换人覆盖。
board@8/protocol@5 身份模型项目：仅按有效 API Key 绑定的项目、active 测试 Agent 角色、
版本 planned/未封版与①～④推进窗口、身份项目 Agent/能力与版本委派判定；不读取旧
project_inits/设备/入口/联测作为阻断。唯一 active 测试 Agent 在建版时默认绑定
test_agent=该 Agent、test_entry=None、status=effective；存在多个 active 测试 Agent 时
建版不随便绑定（test_agent/test_entry 暂空、status=dev_ready），须由测试 Agent 显式
--select 建立唯一测试责任；同一测试 Agent 重复选版幂等复用原委派（不重复写委派/审计、
不退灯），责任人变更按既有窗口/测试设计完成后的重置规则执行。两类契约选版均不改灯位、
测试版本号、两份清单，不建 run，且测试 Agent 未负责或参与本版开发。

**判定**

select_test_agent ⇒ (legacy受管试点 ∧ caller.role=test ∧ connectivity ∧ 仅有效入口
∧ 无既有 test_agent/换人拒绝) ∨ (identity_model ∧ Key项目匹配 ∧ active test角色
∧ 版本窗口/委派有效 ∧ 旧拓扑/联测不阻断；唯一active测试Agent建版默认effective，
多测试Agent须显式select建立唯一责任；同Agent幂等)
∧ version.planned ∧ ①～④done ∧ ⑤⑥todo ∧ 未封版 ∧ 测试Agent未参与本版开发
；只写委派；不改灯位/测试版本号/清单、不建run

**反例**

开发 Agent 选版或参与开发后自测；选版时改节点、建 run 或改测试版本号；
旧契约换人覆盖测试责任；身份模型项目要求旧联测/入口阻断选版，或为多测试Agent
随便默认绑定测试责任；唯一测试Agent重复select重复写委派/审计或退灯。

#### R-TEST-002　测试实施从闭合用例清单生成 run 并记录实测

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/test.yaml`
- 旧编号：`P24`
- 校验测试：`backend/tests/test_write_path_090.py`

**规则**

受管版本测试实施前由已选测试 Agent 调用 test-runs 从闭合版本.用例清单补齐 run
（<版本>--<用例>，state=todo，result 留空，用例号与关联指向同一条 case），追加
ver.测试用例；幂等，不派生 case、不改设计清单；未选测试 Agent 或⑥非 todo 拒绝。
仅本版已选测试 Agent 可执行；已有记录复用，清单外旧记录报告并保留；用例不存在或关联
不一致时停止；旧未受管项目沿用原执行清单。记录实测写 run.执行状态=done、执行结果、
证据、执行时间、执行人和备注；--case 指定用例或 --all-pending 处理待执行项；
pass 必须有证据；全部执行完成后写 ver.测试=done；测试实施不封版。

**判定**

执行 ⇒ 已选测试 Agent ∧ ⑥=todo ∧ run 从 ver.用例清单补齐且幂等
∧ 不改清单/不派生 case ∧ 用例缺失或关联不一致停止
；记录实测 pass 必须有证据；全部 done ⇒ ver.测试=done

**反例**

未选测试 Agent 就生成 run/执行；测试阶段从 spec 派生 case；重复生成重复 run；
清单外旧记录被删除；pass 无证据。

#### R-TEST-003　测试验收只看测试；失败先写 failed，失败 run 经确认登记

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/test.yaml`
- 旧编号：`P25`, `B5-62`, `T-09`, `V-09`
- 校验测试：`backend/tests/test_test_accept_036.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`, `backend/tests/test_bugfix_v12339_progress_env.py`, `backend/tests/test_bugfix_v12342_skill_closure.py`

**规则**

tf-test-check 只按 ver、run、case 判断 run 测试结果与缺陷候选，不把依赖需求/缺陷旁证作为
run 通过/放行或变更回归的证据，不自动登记变更回归 bug；另按 R-ACCEPT-007 以只读有效范围
视图检查 board@8 有效范围内**缺陷**测试状态是否全部 passed 或有效 na（dry-run 与 apply 判据
一致；范围外/有效顺延/重挂载豁免不误报；不把对象状态当作 run 通过/放行/必测旅程的替代
旁证）。BUG-v1.23.39-01：独立需求/依赖需求不再设测试状态，不进入⑥/发布对象测试闭环门禁；
需求历史测试状态 pending/doing/failed/na/passed 不影响验收；测试结论只落在用例/缺陷。
BUG-v1.23.39-02：tf-register 只做登记（缺陷行/证据/关联用例），不判断测试通过与否、不改
原缺陷测试状态；tf-test-check 按失败/通过结果登记缺陷测试状态并梳理失败缺陷：失败用例
来源为既有缺陷（用例.来源bug）时，不关闭该缺陷、把该缺陷测试状态登记为 failed 并复用
继续验证，不生成新缺陷候选；验证通过则登记该缺陷测试状态 passed；状态写入幂等（已是
目标状态/重放不重复写/不重复审计）；来源缺陷缺失/悬空时定位用例与缺失编号后拒绝零写入，
不静默按无来源新失败生成候选、不篡改来源；多失败混合时按来源分流并去重，仅无来源缺陷的
新失败才生成缺陷候选经确认后交 tf-register 登记新缺陷。版本进度只读接口
GET /api/projects/{project}/versions/{version}/progress 读取失败
（HTTP 404/401/403/5xx、超时、连接异常、非 JSON、缺少必要字段或响应格式异常）属于环境/
接口读取错误，不是对象测试状态未闭环，也不是验收失败结论：dry-run 与 apply 均保持零灯位/
业务写入（不写 ver.测试验收=failed/done），返回失败/未知三态语义（不静默成功），并输出
接口路径/HTTP 状态、协调端 health/version 与 OpenAPI 检查、升级到包含该只读路由的当前
构建或切换兼容协调端的可定位诊断；不输出 API Key/管理口令等凭据、不自动升级协调端。
仅当 progress 正常返回 board@8 且有效范围缺陷测试状态未闭环（或其它业务判据不通过）时才
进入不通过写 failed 流程；旧契约 mode=legacy 不误套双状态对象闭环。通过条件为所有 run
执行状态=done 且每条 pass 或有效放行、有效范围内缺陷测试状态闭环；执行状态≠done 视为
未通过且不生成缺陷候选；done 且结果 fail/blocked/skip 且未有效放行视为未通过，每条 run
按来源分流（来源缺陷登记原缺陷 failed 并复用；无来源才生成新缺陷候选，同用例去重）；
有效放行要求 run.放行标记=waived 且批准人与理由均非空。必测用户旅程
仍须独立实测通过，放行和空清单均不能代替。全部满足且本版发现为空时写 ver.测试验收=done；
本版发现非空时⑥不得为 done，须由缺陷登记处置转为 failed + 发布状态 dropped 并写关闭
理由/时间，测试验收尝试置 done 一律拒绝；业务不通过先写 ver.测试验收=failed，⑤保持 done；
只有待执行项时没有缺陷候选；--dry-run 或 --no-stage 不写验收灯位。测试验收不封版、不发布。
BUG-v1.23.42-01：旧契约 mode=legacy 不把未执行对象闭环显示为“闭环/全部 passed”，也不按
定向 run 全 pass 乐观批量写缺陷 passed 或计划⑥done；旧契约有缺陷测试状态字段时按本版挂载
缺陷现有测试状态核对（passed/有效 na 才闭环；pending/doing/failed 阻断并保持原值；不得写入
passed 覆盖既有 failed），无测试状态字段时明确标注未校验而非闭环通过；旧契约真正闭环
（挂载缺陷 passed/有效 na）且 run 通过仍可写⑥done，不误加 board@8 字段。
BUG-v1.23.42-04：board@8 有效范围缺陷测试状态映射按 用例.来源bug ∪ bug.关联用例（结合版本
挂载/有效范围）并集去重：任一关联 run 失败未有效放行优先写 failed，全部 pass 才写 passed；
bug.关联用例 悬空拒绝零写入并定位缺陷与缺失用例；范围外/有效顺延/重挂载豁免对象不误报、
不写入；仅无关联失败生成新缺陷候选；旧契约不套用 bug.关联用例 新映射。
BUG-v1.23.42-02：提供受管失败结论入口 --failure-reason/--failure-evidence/--defect-result
BUG=passed|failed（测试主体；dry-run 生成确认号，apply 可带 --confirm 校验基线；幂等重放、
旧确认/基线变化失效零写入）：闭合清单 run 全 pass 且既有门禁满足但清单外探索/复测失败时
写⑥failed 并按逐缺陷结论写缺陷测试状态 failed/passed；不放宽 run/放行/封版旅程/本版发现/
权限门禁，不通过通用行写绕过。BUG-v1.23.42-03：tf-register 追加已有缺陷证据回执给出后续
收口指引，由测试主体经受管入口收口缺陷结论与版本验收；追加本身不自动改测试状态/版本结论。

**判定**

test_check ⇒ 读 ver/run/case/bug + 有效范围缺陷测试状态（不读对象作run旁证）；
失败用例来源缺陷 ⇒ 原缺陷测试状态=failed ∧ 不新建缺陷/不关闭原缺陷 ∧ 复用继续验证；
通过用例来源缺陷 ⇒ 原缺陷测试状态=passed；来源悬空 ⇒ 拒绝零写入并定位用例+缺失编号；
无来源新失败 ⇒ 仅确认后经tf-register登记；重放幂等不重复写/审计；
board@8 测试状态映射 ⇒ 来源bug ∪ bug.关联用例（有效范围去重）∧ 失败优先 ∧ 悬空拒绝零写入
∧ 范围外/豁免不误报 ∧ 旧契约不套新映射；
旧契约 legacy ⇒ 不假绿/不乐观写 passed/done ∧ 有测试状态字段按挂载缺陷现有状态核对
∧ 无字段明确标注未校验 ∧ 真实闭环仍可 done；
受管失败结论 ⇒ 测试主体 ∧ 原因/证据/逐缺陷结论齐备 ∧ 既有 run/放行/旅程/发现门禁不放宽
∧ 确认基线/幂等/失败审计 ∧ 写⑥failed 与逐缺陷 failed/passed ∧ 不通用行绕过；
progress 读取失败 ⇒ 环境/接口错误 ∧ 不归类对象未闭环 ∧ dry-run/apply 零灯位写入且不写
ver.测试验收=failed/done ∧ 失败/未知语义 ∧ 诊断含接口/HTTP、协调端 health/version/OpenAPI、
升级或切换兼容协调端提示 ∧ 无凭据泄露；
通过 ⇔ run 全 done ∧ 每条 pass/有效放行 ∧ board@8有效范围内缺陷测试状态全passed/有效na
∧ 必测旅程独立实测通过 ∧ 本版发现为空；本版发现非空 ⇒ ⑥不得 done；
业务不通过 ⇒ 先写 failed ∧ 未确认不写 bug

**反例**

test-check 自动写 bug/登记变更回归 bug/把缺陷或依赖状态当作run通过或放行旁证；
progress 404/401/403/5xx/超时/连接异常/非JSON/缺字段被归类为对象测试状态未闭环；
progress 读取失败仍写⑥failed 或静默成功/未给协调端 health/version/OpenAPI 升级或切换提示；
输出凭据或自动升级协调端；
dry-run 不预检对象测试状态而 apply 才失败；范围外或有效顺延/重挂载豁免对象被误报；
正常 board@8 未闭环/非法na对象未列出或 apply 未按既有不通过口径写 failed；
旧契约 mode=legacy 被误套对象闭环、假绿显示“全部 passed/闭环”或按定向 run 全 pass 乐观写
缺陷 passed/⑥done；旧契约已 failed 被覆盖为 passed；
board@8 关联用例复用且来源bug为空时未按 bug.关联用例 回写缺陷状态、关联用例悬空被当无关联、
有失败关联 run 仍写 passed 或生成重复缺陷候选；旧契约被误套 bug.关联用例 新映射；
受管失败结论入口缺原因/证据/逐缺陷结论仍写、非测试主体可调用、放宽 run/放行/旅程/发现门禁、
旧确认/基线变化仍写、重放重复写/审计、经通用行 PATCH 绕过；
需求历史测试状态被当作⑥闭环门禁；失败用例来源为缺陷仍新建重复缺陷/不登记原缺陷
测试状态/关闭原缺陷；来源悬空被静默当无来源新失败生成候选或改写来源；重放重复写
状态/重复审计；多失败混合重复候选或来源 bug 失败混入新缺陷候选；
本版发现非空仍写到⑥done；未确认就写 bug；把待执行 run 当 bug 候选；放行缺少批准人或理由。

#### R-TEST-004　tf-test-implement --to 2 两灯编排

- 状态：active ｜ 范围：universal ｜ 执行方：skill
- 来源文件：`docs/rules/current/process/test.yaml`
- 旧编号：`P26`
- 校验测试：`backend/tests/test_write_path_090.py`

**规则**

默认 --to 1 只做测试实施；--to 2（别名 --execute-until 2）在第5灯 done 后内部调用
tf-test-check 完成测试验收，使用同一测试身份；测试验收失败时停止并返回失败用例 bug
确认信息（不写 bug）；仍有待执行项或只预览时不调用验收；测试灯未 done 不调用测试验收；
dry-run 不调用；--select 单独执行，不能与执行参数或 --to 2 同用。

**判定**

test_implement(--to=2) ∧ 测试灯 done ⇒ 内部 tf_test_check
；失败 ⇒ 停并带 bug_confirmation；有待执行项/预览 ⇒ 不调用
；--select 不与 --to 2 同用

**反例**

测试实施未 done 仍推进测试验收；两灯失败自动登记 bug；dry-run 调用测试验收；
--select 与 --to 2 同用。

#### R-TEST-005　测试验收以本条执行记录结果为准

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/process/test.yaml`
- 旧编号：`B5-59`
- 校验测试：`backend/tests/test_test_accept_036.py`

**规则**

测试验收以本版本每条执行记录的执行结果为准：只有 pass 算通过；fail/blocked/skip 一律
视为未通过，必须有放行标记才能推进测试验收。缺陷关闭状态只作旁证，不得替代执行结果。

**判定**

run.result == pass ⇒ 通过；fail/blocked/skip ⇒ 未通过，需有效放行

**反例**

用缺陷 closed 或开发结论替代 run 执行结果。

#### R-TEST-006　失败用例缺陷的确认与登记

- 状态：active ｜ 范围：universal ｜ 执行方：skill, engine
- 来源文件：`docs/rules/current/process/test.yaml`
- 校验测试：`backend/tests/test_skill_test_plan_087.py`, `backend/tests/test_skill_register_bug_default_094.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`

**规则**

BUG-v1.23.39-02：仅无来源缺陷（用例.来源bug 为空）的失败用例才进入新缺陷确认登记；
tf-test-check 预览这些失败用例时返回 bug_confirmation 和 bug_confirmation_id；标题含版本和
用例，证据取 run 的执行结果、备注、证据；严重度默认 major，可用 --severity 指定；同用例
多个失败 run 去重为一条候选。
用户确认后执行 tf-test-check --version V --confirm <id>，重新生成确认单，确认号不匹配
时不写缺陷，按新单重新确认。登记时 tf-register 写 bug.来源=test、发现版本号=当前被测
版本、状态=open；复用原用例，tf-bug-link-case 追加 bug.关联用例，不改用例来源。
来源为既有缺陷的失败用例不进入确认/新缺陷候选：由 tf-test-check 登记原缺陷测试状态
failed、不关闭该缺陷并复用继续验证；来源缺陷缺失/悬空时拒绝零写入并定位用例+缺失编号。
⑥已先写为 failed 时仍按 DEP-25-BR 处置：tf-register 的 version_effect 不为 null，
登记成功后该版本发布状态转 dropped、⑥保持 failed，并补写关闭理由/关闭时间；
若⑥原本 done/todo/doing 则转 failed 后再 dropped。重复登记/重放保持幂等，不覆盖
首次失败 run/历史证据；先核对 bugs_registered 与实际关联，避免因验收仍失败而重复登记；
缺陷计入本版发现，修复由后续版本承接。

**判定**

预览 ⇒ bug_confirmation_id；确认号不匹配 ⇒ 不写；登记 ⇒ source=test
∧ found_version=当前被测版本 ∧ status=open ∧ 复用原用例不改来源
∧ version_effect≠null（本版发现字段存在）∧ 登记后⑥failed ∧ 发布状态dropped
∧ 关闭理由/时间写入 ∧ 回读 bugs_registered 避免重复

**反例**

未确认或确认号不匹配写入缺陷；⑥failed 后登记 bug 仍保持 planned 或 version_effect=null；
重复处置改写关闭时间/失败历史；不核对 bugs_registered 因验收仍失败重复登记；
来源为既有缺陷的失败用例仍生成新缺陷候选/新建重复缺陷/关闭原缺陷；来源悬空被当无来源
新失败生成候选；多失败混合重复候选。

## 平台规则

#### R-CB-001　每个项目有且只有一套持久契约绑定

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/contract-binding.yaml`
- 旧编号：`B6-01`
- 校验测试：`backend/tests/test_migration_board4.py`

**规则**

每个项目有且只有一套持久契约绑定；新身份模型项目使用 board@8/protocol@5；旧契约项目保持原有绑定，已有项目保持既有绑定：
board@5/protocol@2 或 board@6/protocol@3。

**判定**

每个项目唯一绑定契约；新身份模型项目使用 board@8/protocol@5；旧契约项目保持原有绑定；已有项目保持 board@5/protocol@2 或 board@6/protocol@3

**反例**

同一项目同时绑定两套契约，或新项目默认走旧契约。

#### R-CB-002　未迁移项目保持旧契约行为

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/contract-binding.yaml`
- 旧编号：`B6-02`
- 校验测试：`backend/tests/test_migration_board4.py`

**规则**

未迁移项目继续按 board@5/protocol@2 读、写、验收和发布；
新约不得改变其既有行为。

**判定**

未迁移项目 ⇒ 旧路径/旧语义不变；新约不改其读写验收发布行为

**反例**

新契约上线后旧项目的读写、验收或发布行为发生变化。

#### R-CB-003　同一项目同一交付不得混用新旧资格

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/contract-binding.yaml`
- 旧编号：`B6-03`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

同一项目、同一交付不能同时依据新旧两套规则取得发布资格。

**判定**

∀ project, delivery: ¬(old_eligibility ∧ new_eligibility)

**反例**

同一交付既按旧契约验收通过又按新契约获得发布资格。

#### R-CB-004　协议按项目选择

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/contract-binding.yaml`
- 旧编号：`P3-01`
- 校验测试：`backend/tests/test_migration_board4.py`

**规则**

协议按项目选择：新身份模型项目使用 board@8/protocol@5；旧契约项目保持原有绑定（路由前缀沿用 /api/agent/v3）；
未迁移项目继续 protocol@2，已有 board@6 项目继续 protocol@3，旧路径和旧语义不变。

**判定**

新身份模型项目 ⇒ board@8/protocol@5；旧契约项目保持原协议：protocol@2、protocol@3 或 protocol@4

**反例**

新项目或未迁移项目按请求自行选择/降级协议。

#### R-CB-005　既有受管配置沿用旧路径

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/contract-binding.yaml`
- 旧编号：`P3-20`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

070 项目/版本初始化、演练和 078 项目配置在本轮沿用既有受管路径，
仍受项目契约绑定和密钥范围约束；078 管理配置例外不作为业务数据写入口。

**判定**

070/078 沿用既有受管路径 ∧ 受契约绑定与密钥范围约束
∧ 管理配置例外不得写业务数据

**反例**

借 078 管理配置接口写入业务表行或版本事实。

#### R-CONV-001　每张表只有一个完成判据字段

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/conventions.yaml`
- 旧编号：`B5-32`
- 校验测试：`backend/tests/test_board_consistency_083.py`

**规则**

每张表只有一个完成判据字段；不另设「状态」字段，避免同一问题两个真相。

**判定**

每表恰好一个 completion criterion；不存在平行状态字段

#### R-CONV-002　空集就绪含义

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/conventions.yaml`
- 旧编号：`B5-33`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`

**规则**

未关联任何行时「就绪」为真，含义是「本版无此类工作」，不是「已验证」。

**判定**

count == 0 ⇒ ready == true，语义为无此类工作而非已验证

#### R-CONV-003　空集计算落库取值

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/conventions.yaml`
- 旧编号：`B5-34`
- 校验测试：`backend/tests/test_field_defaults_v163.py`

**规则**

空集落库取值：count 为空集落库数字 0（整数）；sum 为空集落库 0.0（浮点，带 decimals
的 sum 按浮点舍入后落库），不要按整数 0 比对；percent 为空集落 null（不是 0）；
rollup 为空集 all/none 为真、any 为假。

**判定**

count([])=0(int)；sum([])=0.0(float)；percent([])=null；rollup([],all/none)=true，any=false

**反例**

percent 空集写成 0；sum 空集按整数 0 比对。

#### R-CONV-004　契约只存总数与就绪

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/conventions.yaml`
- 旧编号：`B5-35`
- 校验测试：`backend/tests/test_known_bugs_scope_068.py`

**规则**

契约只存「总数」与「就绪」；需要分子时再加一个 count 字段（判定已单字段化，可算）。

**判定**

比例字段只由总数与就绪表达；需要分子时附加 count 字段

#### R-SCHEMA-001　board@8 三表统一开发状态/测试状态字段

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_contract_046.py`

**规则**

board@8/protocol@5 的缺陷表具有「开发状态」与「测试状态」双状态；独立需求、依赖需求
具有「开发状态」，BUG-v1.23.39-01 起需求对象不再设测试状态（历史「测试状态」与不适用
裁决字段只保留历史读取/旧契约兼容，禁止写入变更）。旧字段（验收状态/回归状态/状态）不再
作为新契约写入真源，旧契约项目保持旧字段只读兼容。

**判定**

board@8 三表存在 开发状态 ∧ 缺陷表存在测试状态真源 ∧ 需求测试状态只读历史、写入拒绝
∧ 新契约写路径不写旧状态字段

**反例**

board@8 仍写入验收状态/回归状态/状态，或旧项目被静默切换成新字段；需求行测试状态
仍可被写入变更或作为门禁。

#### R-SCHEMA-002　双状态枚举与 na 当轮裁决字段

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_na_adjudication_round_role_142.py`

**规则**

开发状态使用 pending/doing/done/rejected/dropped，缺陷测试状态使用 pending/doing/passed/
failed/na，默认均 pending。缺陷测试状态置 na 必须由测试 Agent 提供当轮有效的「测试不适用
理由」「测试裁决人」「测试证据」，历史证据或开发证据不得替代；离开 na 后再次进入须重新裁决。
需求对象（独立需求/依赖需求）不适用测试状态与 na 裁决；既有历史值只读保留，不参与门禁。

**判定**

开发状态 ∈ {pending, doing, done, rejected, dropped}
∧ 缺陷测试状态 ∈ {pending, doing, passed, failed, na}
∧ 缺陷测试状态=na ⇒ 当轮三字段非空 ∧ 仅测试 Agent 可写
∧ 需求对象测试状态/na 字段新写入被拒绝

**反例**

使用旧枚举值写入 board@8 状态；na 缺理由/裁决人/证据或复用历史裁决；需求对象被写入
测试状态/不适用裁决或据此阻断验收。

#### R-SCHEMA-003　模板/契约/字段漂移一致

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_contract_046.py`

**规则**

board@8 契约、模板生成与字段漂移检查对三表双状态字段、枚举和默认值保持一致；
check_contracts/check_contract_drift 校验通过，不得残留旧状态字段作为新契约真源。

**判定**

board@8 契约字段 = template_board8 字段 ∧ 枚举/默认值一致 ∧ 漂移检查通过

**反例**

契约与模板字段名或枚举不一致仍通过检查。

#### R-SCHEMA-004　双状态字段进度口径与四类完成率统一

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_known_bugs_scope_068.py`, `backend/tests/test_original_plan_progress_144.py`, `backend/tests/test_progress_rates_dep26.py`

**规则**

board@8 版本表待清缺陷/发现关系的 status_field 指向缺陷测试状态；BUG-v1.23.39-01 起
需求对象（独立需求/依赖需求）不再设测试状态，测试结论只落在用例/缺陷：
- 需求完成/开发完成率 = 原计划需求成员中开发状态 done 数 / 原计划总数（不读取需求历史
  测试状态；原计划分母不因顺延/重挂载缩减，来源版本使用首次结论快照）；
- 缺陷测试通过率/已知缺陷待清与已修复 = 缺陷测试状态 passed（有效 na 仅适用于缺陷对象，
  按现行裁决单列，不冒充 passed）/ 缺陷总数；待清/已修复不误套需求口径、不读取旧字段；
- 有效交付范围完成率单独按当前有效范围成员计算：需求按开发状态 done，缺陷按测试 passed；
- 测试未开始/空计划安全显示 0/0 或未开始态，不除零/NaN；需求进度不因历史测试状态
  pending/doing/failed/na/passed 变化。

**判定**

需求完成只看开发状态 done（不读需求测试状态）；缺陷待清/发现/测试通过按缺陷测试状态
passed/有效 na；有效 na 单列不计 passed；计算字段/进度接口/前端展示同源且不引用需求
测试状态或旧状态字段

**反例**

board@8 计算或关联仍按旧 `状态` 字段判定；进度/完成率/版本计算字段仍读取需求测试状态
或据此显示需求未通过；需求历史 failed 导致显示未完成或阻断⑥；缺陷 passed 被需求口径
误套；有效 na 冒充 passed；历史/旧契约数据被静默改写。

#### R-SCHEMA-005　旧项目保持旧字段只读兼容

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_legacy_identity_init_143.py`

**规则**

未显式迁移到 board@8 的旧契约项目继续使用旧字段（验收状态/回归状态/状态）与旧枚举，
读写、验收和发布行为保持兼容；新契约写入路径不得对未迁移旧项目静默改绑或补写双状态。

**判定**

旧契约绑定 ⇒ 继续按旧字段读写 ∧ 行为不变；identity/init 对已有旧数据项目拒绝静默改绑

**反例**

旧项目被强制切到开发状态/测试状态；旧项目接口因缺新字段报错或静默改绑。

#### R-SCHEMA-006　显式迁移的确定性状态映射

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_migration_rollback_identity_147.py`

**规则**

旧项目显式迁移到 board@8 时按确定性映射写双状态：旧验收/回归完成状态转开发状态=done、
测试状态=na 并记录历史未记录测试状态的理由；旧 bug closed 转开发 done、测试 passed；
verifying 等映射为开发 done、测试 pending；未知或缺失映射拒绝，不猜测、不伪造历史测试通过。

**判定**

迁移映射完整覆盖旧枚举 ∧ 未知值/缺失目标 ⇒ 预检拒绝零写入 ∧ 保留旧值账本

**反例**

旧验收直接伪造测试 passed；未知枚举默认置 pending 并继续迁移。

#### R-SCHEMA-007　迁移账本与回退代次保护

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_migration_rollback_identity_147.py`, `backend/tests/test_dual_state_117_118.py`

**规则**

迁移应用原子化并写入迁移账本；无新写入且迁移身份有效时可按账本回退，已有新写入
（write_epoch 变化）或迁移身份不匹配时拒绝回退；回退保留账本与全部历史材料。

**判定**

迁移失败零写入；回退要求 write_epoch 未变化且迁移身份匹配；已新写入 ⇒ 拒绝回退

**反例**

迁移失败留下半迁移数据；有新写入仍回退旧库或覆盖账本。

#### R-SCHEMA-008　双状态对象缺失/未知映射 fail-closed

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_migration_rollback_identity_147.py`

**规则**

双状态字段/枚举缺失、目标关系悬空或映射不明确时拒绝写入/迁移并列出问题，不猜测默认值，
不把旧状态未完成对象误判为完成。

**判定**

缺字段/非法枚举/未知映射 ⇒ 拒绝并列出 ∧ 零写入

**反例**

缺映射仍迁移成功；非法状态被默认为 pending/done。

#### R-ACCEPT-001　开发 Agent 只写开发状态

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_identity_111_113.py`

**规则**

board@8 独立需求/依赖需求/缺陷的「开发状态」仅开发 Agent 可写（pending/doing/done/
rejected/dropped）；开发 Agent 写缺陷测试状态、把缺陷置测试 passed/closed 或改写测试裁决
字段被拒绝且零写入并留脱敏审计；需求对象测试状态/裁决字段的新写入对所有角色一律拒绝
（历史只读，BUG-v1.23.39-01）。

**判定**

caller.role=dev ∧ 写 开发状态 ⇒ 允许；写缺陷测试状态/关闭 ⇒ 403 零写入；
写需求测试状态/裁决 ⇒ 拒绝零写入（400）

**反例**

开发 Agent 直接把缺陷测试状态置 passed/closed；开发 Agent 越权改写测试裁决字段；
需求对象仍接受新测试状态写入。

#### R-ACCEPT-002　测试 Agent 只写测试状态

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_identity_111_113.py`

**规则**

board@8 缺陷表的「测试状态」及测试不适用裁决字段仅测试 Agent 可写（pending/doing/passed/
failed/na）；测试 Agent 写开发状态被拒绝且零写入；多测试责任场景仅当前版本测试责任主体可写。
独立需求/依赖需求不再设测试状态，任何角色（含测试 Agent）写其测试状态/不适用裁决均被拒绝
且零业务写入；历史值只读保留。

**判定**

caller.role=test ∧ 写缺陷测试状态/na 字段 ⇒ 允许；写开发状态 ⇒ 403 零写入；
写需求测试状态/裁决 ⇒ 拒绝零写入；非当前测试责任主体 ⇒ 403

**反例**

测试 Agent 改开发状态或非责任测试 Agent 改写测试状态；需求对象仍接受测试状态写入。

#### R-ACCEPT-003　bug 开发解决与测试通过分离

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_skill_dual_state_121.py`

**规则**

bug 开发状态=done（已解决）不等同关闭；测试 Agent 验证通过写测试状态=passed 才视为闭环；
测试 failed 退回开发后可重新 doing/done，历史状态与证据保留可追溯；旧契约 bug 仍以旧
`状态=closed` 兼容。

**判定**

board@8 bug 闭环 ⇔ 测试状态=passed（开发 done 仅为解决）；重开/回流保留历史

**反例**

开发 done 即视为关闭；测试 failed 后开发无法回流或历史被覆盖。

#### R-ACCEPT-004　双状态写入鉴权与审计

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_identity_111_113.py`, `backend/tests/test_dual_state_117_118.py`

**规则**

未授权、跨项目、已吊销 Key、旧 X-Agent-Id 回退或角色不匹配写双状态一律拒绝，返回明确
失败并保持业务数据零改变，失败审计脱敏可查，不泄露凭据。

**判定**

鉴权失败/跨项目/吊销/旧回退 ⇒ 拒绝 ∧ 零写入 ∧ 脱敏审计

**反例**

无 Key 或跨项目 Key 改写双状态；失败后状态已部分变更。

#### R-ACCEPT-005　③开发门禁按开发状态判定

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_skill_dual_state_121.py`

**规则**

本版独立需求/依赖需求/已知缺陷的开发状态未达到完成（非 done/rejected/dropped 或未满足
开发侧证据）时③开发不得收口；全部开发侧完成/有效不修复后允许，不因缺陷测试状态 pending/
doing/failed 误阻断开发节点。

**判定**

③done ⇒ 本版对象开发状态均完成/合法不修复（旧契约按旧完成判据）

**反例**

开发状态 pending/doing 时③done；因缺陷测试状态未 passed 拒绝③。

#### R-ACCEPT-006　④开发验收不要求测试状态闭环

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_skill_dual_state_121.py`

**规则**

④开发验收按开发侧状态校验：测试状态仍为 pending/doing/failed/na 不误拒④，也不得因此
要求开发把对象置为测试通过；④不代写缺陷测试状态/测试验收。

**判定**

④通过 ⇔ 开发侧状态/证据满足 ∧ 不检查测试状态闭环 ∧ 不写测试状态

**反例**

④要求缺陷测试状态=passed 才通过；④代写测试状态/测试验收。

#### R-ACCEPT-007　⑤按执行完成、⑥与发布按测试通过闭环

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_skill_dual_state_121.py`, `backend/tests/test_found_bug_version_disposal_dep25.py`, `backend/tests/test_acceptance_gates_dep27.py`, `backend/tests/test_bugfix_v12339_progress_env.py`, `backend/tests/test_bugfix_v12342_skill_closure.py`

**规则**

board@8 项目按阶段区分测试口径（与 145-AR FR-003 一致）：⑤开始不要求有效范围内对象
测试状态全部 passed、不要求测试结论闭环或⑥已完成；要求测试责任有效、①至④就绪、有效
范围与顺延/重挂载记录有效。⑤完成只要求闭合版本.用例清单每条用例有对应 run 且全部
run.执行状态=done（pass/fail/blocked/skip 均算已执行并留证），不要求全部 pass 或对象
测试状态全部 passed。⑥测试验收与发布预检/正式发布才要求当前清单每条 run 全部 done
且 pass 或带有效放行（放行标记=waived 且批准人、理由非空，结果变化后重核）、必测用户
旅程独立实测通过、本版发现为空，并按有效范围内**缺陷**测试状态闭环（存在 pending/doing/
failed 且无有效顺延豁免，或 na 缺当轮不适用理由/裁决人/测试证据时拒绝并列出缺陷；全部
passed 或有效 na 允许；有效 na 仅作不适用闭环，不冒充 passed，不替代必测旅程或 run
通过结论）。BUG-v1.23.39-01：独立需求/依赖需求不再设测试状态，不进入⑥/发布对象测试闭
环门禁；其历史测试状态 pending/doing/failed/na/passed 不影响⑥；测试结论只落在用例/缺陷。
技能与引擎使用同一判据：tf-test-check 在 dry-run 与 apply 均以只读有效范围
视图预检缺陷测试状态闭环，未闭环/非法 na 时列出缺陷、不返回成功、不写⑥done；对象状态
不得当作 run 通过/有效放行/必测旅程的替代旁证。版本进度只读接口 /progress 读取失败
（HTTP 404/401/403/5xx、超时、连接异常、非 JSON、缺必要字段或响应格式异常）属于环境/
接口读取错误，与对象测试状态未闭环/验收失败严格区分：dry-run/apply 均零灯位/业务写入
（不写 ver.测试验收=failed/done），返回失败/未知语义并输出接口路径/HTTP 状态、协调端
health/version 与 OpenAPI 检查、升级到含该只读路由当前构建或切换兼容协调端的提示，
不输出凭据、不自动升级协调端；旧契约 mode=legacy 不误套双状态对象闭环。本版发现非空时
⑥不得 done，按 DEP-25-BR 处置为 failed+dropped。

BUG-v1.23.39-02 职责边界：tf-register 只做登记（缺陷行/证据/关联用例），不判断测试
通过与否、不改原缺陷测试状态；tf-test-check 按失败/通过结果登记缺陷测试状态并梳理失败
缺陷：失败用例来源为既有缺陷（用例.来源bug）时，不关闭该缺陷、把该缺陷测试状态登记为
failed 并复用继续验证，不生成新缺陷候选；验证通过则登记该缺陷测试状态 passed；状态写入
幂等（已是目标状态/replay 不重复写/不重复审计）；来源缺陷缺失/悬空时定位用例与缺失编号
后拒绝零写入、不静默按无来源新失败生成候选、不篡改来源；多失败混合时按来源分流并去重，
仅无来源缺陷的新失败才生成 defect 候选经确认后交 tf-register 登记新缺陷。
BUG-v1.23.42-01/02/04：旧契约 mode=legacy 不把未执行对象闭环显示为闭环/全部 passed，不按
定向 run 全 pass 乐观写缺陷 passed 或计划⑥done；有缺陷测试状态字段时按挂载缺陷现有状态
核对（passed/有效 na 才闭环，pending/doing/failed 阻断且不覆盖），无字段明确标注未校验；
旧契约真实闭环仍可 done 且不误加 board@8 字段，旧契约不套用 bug.关联用例 新映射。
board@8 有效范围缺陷测试状态按 用例.来源bug ∪ bug.关联用例 并集去重映射：任一关联 run
失败未有效放行优先 failed，全部 pass 才 passed；关联用例悬空拒绝零写入并定位；范围外/
有效顺延/重挂载豁免不误报不写入；仅无关联失败生成新缺陷候选。tf-test-check 提供测试主体
受管失败结论入口（--failure-reason/--failure-evidence/--defect-result；dry-run 生成确认号，
apply 可带 --confirm 校验基线，幂等重放/旧确认失效零写入），在清单 run 全 pass 且既有门禁
满足但清单外探索失败时写⑥failed 与逐缺陷 failed/passed，不放宽 run/放行/封版旅程/本版发现
门禁，不通过通用行写绕过；tf-register 追加已有缺陷证据回执给出后续收口指引，不自动改状态。

**判定**

⑤开始 ⇒ 有效测试责任 ∧ ①-④就绪 ∧ 有效范围/顺延有效（不要求对象测试全 passed/⑥done）；
⑤完成 ⇒ 闭合清单每条有 run ∧ run 全 done（含 fail/blocked/skip）；
⑥/发布 ⇒ 当前清单 run 全 done ∧ (pass ∨ 有效放行三字段齐备) ∧ 必测旅程独立通过 ∧
本版发现为空 ∧ 有效范围内缺陷 passed ∨ 有效 na 三字段齐备（需求对象不设测试状态、
不参与闭环）；本版发现非空 ⇒ ⑥≠done
；tf-test-check dry-run/apply 同判据只读预检缺陷闭环，未闭环/非法na列出缺陷且不写done
；来源 bug 的失败用例 ⇒ 原缺陷测试状态=failed ∧ 不新建缺陷/不关闭原缺陷；来源 bug 的
通过用例 ⇒ 原缺陷测试状态=passed；来源悬空 ⇒ 拒绝零写入并定位用例+缺失编号；无来源
新失败 ⇒ 仅确认后经 tf-register 登记新缺陷；重放幂等不重复写/审计
；board@8 缺陷测试状态映射 ⇒ 来源bug ∪ bug.关联用例（有效范围去重）∧ 失败优先 ∧ 悬空拒绝
∧ 范围外/豁免不误报 ∧ 旧契约不套新映射；
旧契约 legacy ⇒ 不假绿/不乐观写 passed/done ∧ 有测试状态字段按挂载缺陷现有状态核对
∧ 无字段明确标注未校验 ∧ 真实闭环仍可 done；旧契约不误套 board@8 字段
；受管失败结论 ⇒ 测试主体 ∧ 原因/证据/逐缺陷结论齐备 ∧ run/放行/封版旅程/发现门禁不放宽
∧ 确认基线/幂等/旧确认失效零写入 ∧ 写⑥failed 与逐缺陷 failed/passed ∧ 不通用行绕过
；progress 读取失败 ⇒ 环境/接口错误，零灯位写入（不写⑥failed/done）、失败/未知语义、
诊断含接口/HTTP/health/version/OpenAPI/升级或切换兼容协调端提示、无凭据/不自动升级

**反例**

⑤开始因需求历史测试状态或缺陷对象测试状态 pending/doing/failed 或⑥未 done 提前拒绝；
⑥因需求历史 pending/doing/failed 拒绝验收或需求测试状态被当作闭环门禁；⑤完成要求全部 run pass
或对象测试状态全 passed；⑥/发布存在未通过 run 无有效放行、放行缺批准人/理由或结果改变
未重核、必测旅程未独立通过仍 done；把无理由 na 当 passed/替代旅程或 run；本版发现非空
仍写⑥done；tf-test-check dry-run与apply对对象测试状态闭环判定不一致或对象状态替代run证据；
/progress 404/401/403/5xx/超时/连接异常/非JSON/缺字段被归为对象未闭环并写⑥failed，或缺
health/version/OpenAPI/升级/切换兼容协调端诊断、输出凭据、自动升级协调端；旧契约
mode=legacy 被误套双状态对象闭环、假绿显示全部 passed/闭环或按定向 run 全 pass 乐观写
缺陷 passed/⑥done 或覆盖既有 failed；board@8 关联用例复用且来源bug为空未按 bug.关联用例
回写、关联悬空被当无关联、有失败关联 run 仍写 passed 或重复候选；非测试主体调用受管失败
结论或放宽门禁/旧确认仍写/通用行绕过；失败用例来源为缺陷仍新建重复缺陷/不登记原缺陷测试
状态/关闭原缺陷；来源缺陷缺失被当归无来源新失败生成缺陷或改写来源；重放重复写状态/
重复审计；多失败混合重复候选或来源 bug 失败混入新缺陷候选。

#### R-ACCEPT-008　旧契约双状态门禁隔离

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_dual_state_117_118.py`, `backend/tests/test_skill_dual_state_121.py`, `backend/tests/test_bugfix_v12342_skill_closure.py`

**规则**

旧契约项目（board@5/6/7）仍按旧验收状态/回归状态/状态判定与流转，不被误套 board@8 双
状态门禁；新契约项目旧字段写入被拒绝，不把新旧两套字段混用。旧契约 mode=legacy 不伪装
board@8 对象闭环，有缺陷测试状态字段时按挂载缺陷现有状态核对（pending/doing/failed
阻断、不乐观写 passed），不套用 bug.关联用例 新映射；无该字段时明确标注未校验。

**判定**

旧契约 ⇒ 旧状态行为保持兼容且不假绿/不乐观写 passed/不套 bug.关联用例 映射；
board@8 ⇒ 只认开发状态/测试状态真源

**反例**

旧项目被要求新建开发状态/测试状态；旧契约 legacy 被显示为 board@8 闭环通过或乐观写
passed；board@8 通过旧字段绕过权限与门禁。

#### R-SKILL-121-001　开发三技能按契约自适应字段

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`

**规则**

tf-dev-plan/tf-dev-implement/tf-dev-check 按项目表实际字段自适应：board@8 读写开发状态
（done/dropped 等），不要求旧验收状态/回归状态；旧 board@7 项目保持旧字段与旧值行为。

**判定**

按表字段选择 开发状态 vs 旧字段；board@8 不访问旧字段 ∧ 旧契约不要求新字段

**反例**

board@8 技能硬编码旧字段报错；旧契约被强制写入开发状态。

#### R-SKILL-121-002　开发实施在 board@8 只写开发侧字段

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`

**规则**

board@8 bug 双状态行上运行 tf-dev-implement 收口时只写开发状态=done、解决版本号、剩余
事项、单测结果等开发侧字段，不写测试状态 passed/closed；旧契约 bug 仍按旧收口路径兼容。

**判定**

board@8 dev_implement 收口 ⇒ 仅写开发状态/开发字段 ∧ 不触碰测试状态；旧契约保持旧路径

**反例**

开发技能在 board@8 写测试状态=passed 或状态=closed。

#### R-SKILL-121-003　开发验收技能按开发状态判据

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`

**规则**

board@8 项目运行 tf-dev-check 时按对象开发状态判据通过/拒绝，不要求缺陷测试状态闭环；
旧契约项目继续校验旧验收/回归/状态。

**判定**

board@8 dev_check ⇒ 仅检查开发状态完成 ∧ 不要求测试通过；旧契约按旧字段

**反例**

④因测试状态 pending 拒绝；④代写测试状态或要求测试通过。

#### R-SKILL-121-004　生命周期技能 board@8 状态自适应

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`

**规则**

board@8 独立需求执行 tf-lifecycle 的 unlink/drop/split/cleanup 时使用开发状态与双状态
识别，不访问旧字段，保留用例清单/执行证据/顺延记录，活动版本按规则退②。

**判定**

board@8 lifecycle ⇒ 写开发状态 ∧ 不写旧字段 ∧ 保留清单/证据/顺延 ∧ 活动版本退②

**反例**

board@8 lifecycle 因旧字段缺失失败或改写冻结清单/历史证据。

#### R-SKILL-121-005　登记技能 board@8 双状态初始化

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`

**规则**

board@8 项目运行 tf-register 登记需求/变更/缺陷时按双状态字段初始化与校验（新行开发状态
=pending、测试状态=pending），不写旧字段、不越权写非 pending 测试状态；旧契约保持兼容。

**判定**

board@8 新行 ⇒ 开发状态=pending ∧ 测试状态=pending ∧ 不写旧字段；旧契约按旧字段

**反例**

board@8 登记仍写验收状态/状态字段；登记时直接写测试 passed/closed。

#### R-SKILL-121-006　board@8 技能端到端链路回归

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`, `backend/tests/test_bugfix_1228.py`

**规则**

board@8 双状态临时项目上通过技能子进程结束开发/检查链路时可正确读写双状态字段、
不触碰旧字段、不越权写测试状态，结果可回读；技能 help/文档角色与校验保持同步。

**判定**

board@8 技能 e2e 成功读写开发状态/测试状态 ∧ 无权角色被拒 ∧ 输出回读一致

**反例**

技能在 board@8 成功但写错字段/越权；help 与角色校验不一致。

#### R-SKILL-121-007　生命周期技能端到端与退灯边界

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`

**规则**

board@8 已建立测试责任与清单后，通过 tf-lifecycle 技能执行 unlink/drop 等动作时保留
用例清单/执行证据/顺延记录，活动版本正确退回②且不破坏冻结范围；拒绝路径零写入。

**判定**

board@8 lifecycle e2e ⇒ 活动版本退② ∧ 清单/证据/顺延保留 ∧ 拒绝路径零写入

**反例**

技能绕过退灯或删除清单/证据/顺延记录。

#### R-SKILL-121-008　旧契约技能回归保持兼容

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_skill_dual_state_121.py`, `backend/tests/test_skill_register_bug_default_094.py`

**规则**

旧契约项目（board@5/6/7）继续按旧字段/旧状态值运行既有技能回归，不因 board@8 双状态
适配而回归；技能公共层字段选择确定性不混用新旧字段。

**判定**

旧契约技能回归通过 ∧ 同时含新旧字段时优先新字段且不写旧字段

**反例**

旧契约测试因新字段缺失报错；迁移中间态字段选择随机或双写。

#### R-SKILL-121-009　技能双状态字段静态检查与全量回归

- 状态：active ｜ 范围：new ｜ 执行方：skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_bugfix_1228.py`, `backend/tests/test_skill_dual_state_121.py`

**规则**

check_skill_fields.py --strict 校验技能文档/代码引用的字段与契约一致；技能旧硬编码
字段点完成自适应扫描，相关回归、ruff 与全量后端测试通过。

**判定**

check_skill_fields --strict 通过 ∧ 技能回归与全量测试通过

**反例**

技能文档引用不存在的旧字段仍通过静态检查；board@8 链路因硬编码旧字段失败。

#### R-RSP-158-001　重挂后仅目标当前有效测试责任人可写对象状态且来源甲不可推进目标灯位

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

对象重挂至目标版本且目标由测试 Agent 乙建立有效测试责任后，仅乙可按 142-AR 证据/
轮次规则写入对象测试状态或有效 na 并留痕，目标版本完成率按事实更新；来源甲仍不能
推进目标版本灯位，来源历史委派与验收事实只读保留。

**判定**

mount=target ∧ effective_test_agent=乙 ⇒ 乙写成功留痕/目标完成率更新
∧ 来源甲写拒绝 ∧ 甲不能推进目标灯位 ∧ 来源历史只读保留

**反例**

来源甲写目标对象状态改变完成率；目标乙无法写；来源历史被改写。

#### R-RSP-158-002　来源历史测试责任人写当前目标对象状态与裁决统一拒绝零写入

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

对象当前有效挂载版本为目标版本时，来源版本历史测试责任人甲即使曾负责来源版本、
来源测试验收 failed 且历史委派仍存在，尝试写对象测试状态、不适用裁决或相关测试结论
字段均拒绝且零写入；错误说明当前有效挂载版本与有效责任人，目标对象状态、完成率与
来源历史事实不变。

**判定**

mount=target ∧ caller=source_historical_agent ⇒ PATCH/batch 写 test/na 均拒绝
∧ 零写入 ∧ 错误含当前有效挂载版本与有效责任人 ∧ 目标/来源事实不变

**反例**

来源甲借历史委派写目标对象测试状态或 na；错误不说明当前挂载/责任人；目标完成率被改。

#### R-RSP-158-003　目标版本未建立有效测试责任时拒绝所有测试状态写入不回退来源

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

目标版本未选择测试 Agent、测试委派为空/未生效或无最新有效委派时，来源甲、目标侧
任意测试 Agent、开发或其他身份写对象测试状态/不适用裁决全部拒绝零写入，不得回退
使用来源版本 Agent、项目默认或其他历史委派；目标完成率与历史不变。

**判定**

mount=target ∧ no_effective_test_delegation(target)
⇒ 任意身份写 test/na 均拒绝 ∧ 零写入 ∧ 不回退 source/default ∧ 完成率/历史不变

**反例**

目标无有效委派却允许来源甲或目标任意测试 Agent 写入；回退默认责任；改写完成率。

#### R-RSP-158-004　目标测试责任人变更后仅最新有效责任人可写且历史委派与裁决保留

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

目标版本测试责任人由乙变更为丙且丙的有效委派最新生效后，仅丙可写对象测试状态/
不适用裁决并留痕；乙按历史责任人只读拒绝零写入；乙/丙版本委派历史、来源版本
责任记录与对象历史裁决均保留可追溯，不因旧缓存或旧关系放行。

**判定**

latest_effective_delegation(target)=丙 ⇒ 丙写成功 ∧ 乙写拒绝零写入
∧ 委派修订历史/来源责任/对象历史裁决保留

**反例**

乙旧委派继续可写；丙不能写；历史委派或对象历史裁决被覆盖。

#### R-RSP-158-005　重挂前按来源有效责任人判定重挂后改按目标有效挂载判定

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

对象尚未重挂且当前有效挂载为来源版本时，来源最新有效测试责任人甲可按 142-AR 规则
写对象测试状态/有效 na 并留痕；有效重挂至目标版本并建立目标乙有效委派后，同一
操作改按目标当前有效挂载与乙判定，甲写入拒绝零写入，重挂前后历史与账本保留。

**判定**

pre_remount ⇒ source_effective_agent=甲 可写（含有效 na）
；post_remount(mount=target,agent=乙) ⇒ 甲写拒绝 ∧ 乙写成功 ∧ 历史/账本保留

**反例**

重挂后仍由来源甲写；重挂前误用目标责任；账本或历史被清。

#### R-RSP-158-006　独立需求依赖需求已知缺陷三类对象统一当前挂载与唯一责任判定

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

独立需求、依赖需求、已知缺陷三类未完成对象重挂至目标版本后统一执行当前有效挂载与
目标唯一有效测试责任人判定；目标责任人乙按证据写测试状态/裁决成功留痕并正确更新
目标完成率，非责任人/无效身份一律拒绝零写入，不因对象类型、缺陷状态或来源六灯放宽。

**判定**

kind ∈ {indep,dep,bug} × remounted_to_target ⇒ 同一 mount/responsibility 判定
∧ 乙写成功/完成率更新 ∧ 非责任人拒绝零写入 ∧ 来源历史保留

**反例**

仅独立需求校验；缺陷/依赖可被历史责任写；完成率未按事实更新或被他方改写。

#### R-RSP-158-007　来源验收 failed 或对象关闭/na 后重挂历史责任人不能改写目标结论

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

来源版本测试验收 failed 或对象已关闭/na 后重挂至目标版本时，来源历史责任人甲通过
普通行写、批量写、重挂/重新确认/补录等入口均不能写目标对象测试状态或使目标完成率
从 0/1 变 1/1；拒绝零写入，来源验收事实、重挂账本与目标当前状态互不篡改，首次/
当前挂载历史可追溯。

**判定**

source_accept=failed ∨ object_closed/na_then_remount ⇒ 甲全入口写拒绝零写入
∧ 目标完成率不被改写 ∧ 来源验收/账本/当前状态/挂载历史不变

**反例**

甲借重挂/重新确认/批写使目标 0/1→1/1；来源验收或账本被篡改；挂载历史丢失。

#### R-RSP-158-008　当前有效挂载无法唯一确定时拒绝写入报告歧义与候选

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

对象当前有效挂载版本无法唯一确定（缺少有效重挂/顺延账本、多个候选挂载冲突、
活动账本与范围挂载不一致或历史关系不完整）时，写对象测试状态/不适用裁决停止并
拒绝报告歧义与候选版本，不猜测有效挂载、不回退任一历史版本责任、零业务写入，
只读查询仍可查看原始关系与失败审计脱敏。

**判定**

ambiguous_effective_mount ⇒ 任意身份 PATCH/batch/受管写 test/na 拒绝 ∧ 零写入
∧ 错误含歧义原因与候选版本 ∧ 原始关系保留可查 ∧ 审计脱敏

**反例**

猜留任一挂载版本；回退来源责任；补造/清空关系；错误泄露密钥。

#### R-RSP-158-009　跨版本责任下有效 na 三字段与轮次规则保持且不冒充 passed

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

跨越重挂后仍保持 142-AR 有效 na 规则：目标当前有效责任人乙提交当轮三字段齐备的
有效 na 仅作不适用闭环且不冒充 passed、不替代必测旅程或 run 通过；缺字段/空值/
空白或离开 na 后复用历史轮次均拒绝且不当作 passed/有效闭环；历史裁决可追溯保留。

**判定**

current_effective_agent=乙 ∧ na_round_valid(三字段当轮齐备) ⇒ 有效 na 不冒充 passed
∧ 缺字段/空值/历史复用拒绝 ∧ 不视作 passed 或有效闭环 ∧ 历史保留

**反例**

有效 na 被当 passed 或替代 run；缺字段/历史轮次仍通过；旧裁决被覆盖。

#### R-RSP-158-010　开发或非当前责任人经普通批量受管入口写对象状态统一拒绝且灯位/run不代写

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

开发 Agent 或非当前有效测试责任人通过普通 PATCH、批量写、受管测试状态或验收入口
写对象测试状态/裁决统一拒绝零写入并保留脱敏失败审计；⑤/⑥推进与失败 run 不自动
写对象 passed/关闭，run 与历史事实不变；仅当前有效责任人乙合法写入成功。

**判定**

caller ∈ {dev, 非当前有效测试责任人} ∧ 任意写入入口 ⇒ 拒绝 ∧ 零写入 ∧ 脱敏失败审计
∧ ⑤/⑥/失败 run 不自动改对象状态/run 事实 ∧ 乙合法可写

**反例**

开发或历史责任经批量/受管入口写测试状态成功；失败审计泄露 Key；
推进灯位或失败 run 自动把对象置 passed/closed。

#### R-RSP-158-011　旧契约与未迁移项目保持既有测试责任语义不误套 board@8 判定

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_remount_test_responsibility_158.py`

**规则**

旧契约 board@5/6/7 或未迁移项目按显式绑定保持既有测试责任/状态字段兼容语义，
不误套 board@8 当前有效挂载新字段/新判定、不静默改绑或破坏历史对象/版本/验收记录；
board@8 项目仍执行当前挂载唯一责任判定，131/133/134/142/145/148/152/DEP-25-BR/
DEP-27-BR 既有回归保留。

**判定**

legacy_contract ⇒ 既有测试责任/状态字段读写与验收兼容 ∧ 不套 board@8 新判定/不改绑
∧ board@8 新判定生效 ∧ 既有回归全绿

**反例**

旧契约缺字段被误套当前挂载判定；静默迁移；历史记录被破坏；既有回归退化。

#### R-SCHEMA-009　项目概览统计按 board@8 双状态与旧契约判据字段自适应

- 状态：active ｜ 范围：universal ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/dual-state.yaml`
- 校验测试：`backend/tests/test_overview_069.py`, `backend/tests/test_bugfix_v12343_overview_board8.py`

**规则**

项目概览八项统计与四个需求计数弹窗同源，不得新增第二套口径或状态字段；board@8
双状态项目独立需求/依赖需求按「开发状态」统计（done 已处理；pending/doing/rejected
未处理；dropped 不计），缺陷未解决按「测试状态」统计（passed/na 闭环不计；
pending/doing/failed 计入，开发状态 done 但测试未闭环仍算未解决）；同一表同时存在
双状态字段与旧字段时只认双状态，旧字段值不参与统计。旧契约 board@5/6/7 继续按
「验收状态」/「回归状态」/「状态」及旧枚举（accepted/pending/rejected、
passed/todo/doing/failed、非 closed），行为不变。弹窗桶与计数共用判据字段/枚举，
条数与计数一致；缺表或缺判据字段按 0/空集降级且不报错，未知项目/桶 404。

**判定**

board@8 表存在「开发状态」∧ 需求计数与桶使用开发状态；
缺陷表存在「测试状态」∧ 未解决只按测试状态闭环值判定（读 测试状态，不读旧 状态）；
仅旧字段表按「验收状态」/「回归状态」/「状态」旧枚举；弹窗 status_field/行集合与计数同源；
冲突字段优先双状态 ∧ 缺字段降级 0 ∧ 只读零写入

**反例**

board@8 表因缺少旧「验收状态」/「回归状态」/「状态」字段把 5 项计数全部返回 0；
缺陷按开发状态或旧状态误判未解决；弹窗与计数使用两套字段/枚举导致条数不一致；
旧契约项目被误套双状态字段或双状态项目读取冲突旧字段值。

#### R-ID-001　项目配置仅管理口令；Agent Key 显式 scope 且不能改项目名册

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/identity.yaml`
- 旧编号：`P34`
- 校验测试：`backend/tests/test_audit_p0_099.py`

**规则**

项目配置（名册/设备/入口/隔离/受管开关）写入仅接受管理口令/管理会话：/init/project 只认
有效 X-Admin-Token，内部管理路由以 admin 身份调用 save_project_init；任意 Agent API Key
（含 scope 含 init 或 scope=None）一律 403 且零写入；未配置管理口令 fail-closed 503、
错误口令 401；create_agent 签发 Agent Key 显式 scope=[init,work,delivery]，不再产生
scope=None 新 Key；配置写权限不由 Agent scope 授予；tf-init onboard 保存配置使用管理口令。

**判定**

POST /init/project ⇒ 有效 X-Admin-Token ∧ caller.auth_mode=admin
；AgentKey ⇒ 403 零写入；create_agent.key.scope≠None ∧ ⊇{init,work,delivery}
；onboard.save ⇒ admin_token；无/错管理口令 fail-closed

**反例**

Agent Key 改名册/隔离；scope=None 或 scope=init 越权写配置；create_agent 签发 scope=None；
onboard 拿 Agent Key 保存配置；无/错管理口令放行。

#### R-ID-002　配置拒绝审计、隔离声明与凭据保护、受管 run 角色与批写归属

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/identity.yaml`
- 旧编号：`P37`
- 校验测试：`backend/tests/test_audit_p0_102.py`

**规则**

R08：/init/project 拒绝路径（Agent Key 403/AdminDisabled 503/AdminError 401）写脱敏失败审计；
成功路径做冻结检查与写入代次；管理写 isolation 只接受 entry_id/credential/process/data/basis
声明字段，拒绝 unknown 与 verified 结论，independent_proven 只由联测/实测计算；defaults 非空
拒绝且管理写不覆盖既有分工；tf-init onboard 报告/stdout/错误/审计不含 API Key 明文，明文只写
0600 一次性凭据文件，报告仅主体/凭据引用/文件路径。R09：受管项目 run 写入（非 internal）
仅本版最新有效测试责任 Agent 且版本测试验收=todo 可写，撤权/重派/退灯/开发贡献冲突按最新
事实判定；节点 failed 迁移与 doing/done 同等角色校验；批写先统一核对目标表同项目且与凭据
项目一致，跨项目整批零写入；新契约项目（board@6/board@7）动作 scope 矩阵补 version.* 需 init/work/delivery 之一。

**判定**

/init/project 拒绝 ⇒ 1 条脱敏 write_audit；isolation 管理写 ⇒ 白名单∧非 verified
；onboard 明文 ⇏ stdout/report/audit ∧ 0600 文件
；受管 run 写 ⇒ 最新 effective test_agent=subject ∧ ⑥=todo ∧ 非 internal
；节点 failed ⇒ 角色校验；batch ⇒ 同项目∧匹配 key 项目
；version.* ⇒ scope∈{init,work,delivery}

**反例**

配置 403 无审计；管理口令写 verified 隔离结论/independent_proven；onboard 报告打印 API Key；
开发 Key 改 run/置⑥failed；批写跨项目；无 scope Key 调用 version 动作。

#### R-ID-003　受管写必须使用绑定项目的有效 API Key

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/identity.yaml`
- 旧编号：`B6-04`, `P3-03`, `P3-21`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

新契约项目（board@6 及后续版本）的受管写必须使用绑定该项目的有效 API Key；旧 X-Agent-Id 回退、无 Key、
未绑定项目或跨项目的 Key 必须被拒绝；旧客户端、未绑定项目或跨项目密钥不能写新契约受管
对象，拒绝发生在写业务数据之前，失败审计仍保留。通用表/字段/行写、项目删除与初始化要求
scope 含 init（scope 为空表示不受限）；work/delivery 等领域命令沿用其既有范围；
拒绝不得改变业务数据，失败审计可查；项目创建是建立契约的入口，创建后立即受此约束。

**判定**

受管写 ⇒ 有效 API Key ∧ 绑定该项目 ∧ 动作 scope 满足
；旧 X-Agent-Id 回退/无 Key/未绑定/跨项目 ⇒ 拒绝且业务不变，留失败审计

**反例**

用旧 X-Agent-Id 标签或无 Key 写新契约项目；跨项目 Key 写受管对象；
项目创建后不立即受契约约束。

#### R-ID-004　人侧业务数据只读，管理配置例外不扩展为业务写入口

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/identity.yaml`
- 旧编号：`B6-14`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

人侧业务数据继续只读；078 的项目级配置管理例外不扩展为业务数据写入口。

**判定**

人侧业务表写 ⇒ 拒绝；管理配置例外仅限项目配置，不写业务表行

**反例**

借 078 项目配置管理接口写入版本、需求、缺陷或测试业务行。

#### R-ID-005　受管对象只能经受管命令写

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/identity.yaml`
- 旧编号：`P3-23`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

新契约项目的受管对象只能经受管命令写；通用 /api/agent/tables/** 行写、字段/表修改、
导入、删除必须检查契约与对象归属，命中受管对象返回 old_write_rejected/forbidden，
业务不变。

**判定**

通用表/字段/行写、导入、删除命中受管对象 ⇒ old_write_rejected/forbidden ∧ 业务不变

**反例**

用通用行写接口直接改版本、受管工作或交付对象。

#### R-ID-006　A/B 职责隔离

- 状态：active ｜ 范围：universal ｜ 执行方：human, skill, engine
- 来源文件：`docs/rules/current/platform/identity.yaml`
- 旧编号：`V-14`
- 校验测试：`backend/tests/test_skill_tf_init_070.py`

**规则**

开发域 A 不代填实测、不签测试验收、不生成 B 的证据；测试域 B 从成品真实入口独立验收；
开发 Agent 与测试 Agent 只通过平台交互，不做 A↔B 配对；同一次交付的开发主体不得
验收该版本。

**判定**

开发主体 ≠ 本版验收主体；A 不生成 B 证据、不签验收；B 从成品入口独立实测

**反例**

开发 Agent 代填实测结果、签测试验收或生成测试证据；同主体换会话/换 Key 验收本版。

#### R-SCOPE-128-001　身份模型建版/范围追加仅按 Key+项目+角色+版本窗口与身份委派判定

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

全新 board@8/protocol@5 身份模型项目（无 project_inits、设备、入口或联测记录）的建版与
版本范围追加仅按有效 API Key 绑定的项目、active 开发 Agent 角色、版本窗口与范围规则
校验；不读取/不要求旧 project_inits、managed_pilot、设备、入口或联测记录，缺旧拓扑不阻断。

**判定**

identity_model ∧ create_version/append_scope ⇒ valid_key(project) ∧ active dev角色
∧ 版本窗口/范围有效；不要求 legacy.project_inits/managed_pilot/device/entry/connectivity

**反例**

全新身份项目无 project_inits 被旧 managed_pilot/P5 联测拦截；要求身份项目建设备/入口。

#### R-SCOPE-128-002　显式迁移身份项目旧 project_inits/旧委派只读保留且不阻断新契约动作

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

旧契约项目显式迁移到 board@8/protocol@5 后保留旧 project_inits、旧委派/联测与迁移账本
只读用于追溯；即使旧 managed_pilot=true、旧入口为空、旧委派 incomplete 或缺少旧联测，
也不得阻断新契约建版、范围追加、测试选版/清单/执行与阶段推进；旧拓扑数据不被改写。

**判定**

migrated_to_board8 ⇒ legacy.project_inits/旧委派只读保留 ∧
create_version/append_scope/test域动作不读取旧 project_inits/入口/联测作为阻断

**反例**

迁移身份项目因旧 managed_pilot/缺少旧入口/联测或旧委派 incomplete 被拒绝建版/选版；
迁移动作删除或改写旧 project_inits 历史记录。

#### R-SCOPE-128-003　身份模型测试域按身份 Agent/委派与能力校验且不读旧拓扑阻断

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_identity_111_113.py`, `backend/tests/test_select_preview_safety_148.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

身份模型项目选版、用例清单维护、测试执行与测试验收校验使用身份模型项目 Agent/版本委派
与能力视图；不读取旧 project_inits 的设备/入口/联测状态作为阻断。测试域仍须校验有效
API Key、active 测试 Agent 角色、版本窗口/有效委派与既有测试责任规则；能力/身份失败
fail-closed，返回可定位错误并零写入，不静默回退旧路径。

**判定**

board@8 测试域动作 ⇒ identity Agent+Key+角色+版本窗口/委派/能力校验
∧ 不读取旧 project_inits/设备/入口/联测阻断 ∧ 失败零写入可定位

**反例**

身份项目测试选版/清单/执行/验收被旧 project_inits 或旧联测拦截；
测试域绕过角色/Key/委派校验。

#### R-SCOPE-128-004　未迁移旧契约保持既有受管试点/设备/入口/联测/P5 严格校验

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

未迁移旧契约项目（board@5/board@6/board@7）的建版、范围追加、测试选版/测试域命令保持
既有 managed_pilot、唯一有效入口、设备/入口/联测与 P5 校验及错误语义；缺 managed_pilot、
有效入口或联测时拒绝且零写入；不得因身份模型新逻辑放宽旧契约，不得回退无 Key/
旧 X-Agent-Id 放行，也不得静默改绑到 board@8。

**判定**

legacy_contract ⇒ 既有 project_inits/managed_pilot/入口/联测/P5 校验与错误语义不变
∧ 缺项拒绝零写入 ∧ 不因 identity 分支放宽 ∧ 不静默迁移

**反例**

旧契约缺 managed_pilot/入口/联测仍建版/选版成功；旧契约被套用身份模型 Key+角色放行；
迁移/初始化静默改绑。

#### R-SCOPE-128-005　身份模型鉴权 fail-closed 且零写入无旧标签回退

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_identity_111_113.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

身份模型项目的受管动作（建版、范围追加、测试选版/测试域/阶段写入）必须使用绑定该项目
的有效 API Key：缺失/无效/已吊销/跨项目 Key 返回 401/403，角色不符（如测试 Agent 建版
或追加范围、开发 Agent 执行测试域）返回 403；拒绝时零业务写入并保留脱敏失败审计；
不接受旧 X-Agent-Id 回退或默认委派回退，不因取消旧拓扑要求而放宽鉴权。

**判定**

identity受管动作 ⇒ Key存在∧有效∧项目匹配∧角色匹配 ∧ 拒绝401/403零写入+脱敏审计
∧ 无 X-Agent-Id/默认委派回退

**反例**

无 Key/旧标签调用身份动作成功；测试 Key 建版/追加范围成功；跨项目/吊销 Key 写入；
拒绝后产生半成品或泄露 Key。

#### R-SCOPE-128-006　身份模型 capabilities/就绪/契约绑定视图准确且旧状态不误报阻断

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_identity_111_113.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

身份模型项目的 capabilities/只读就绪/身份视图必须如实返回当前契约 board@8/protocol@5、
protocol@5、identity_model/受管状态与调用者角色/能力；全新与迁移身份项目一致，迁移遗留
旧 project_inits/旧委派 incomplete 不误报为新契约动作阻塞；错误响应能定位契约、角色、
版本窗口或权限原因。对旧契约或其他契约绑定保持显式检查与 contract_mismatch 拒绝，
不静默改绑或套用新契约校验。

**判定**

identity view/capabilities ⇒ contract=board@8/protocol@5 ∧ protocol=protocol@5
∧ identity_model=true ∧ managed/角色字段真实 ∧ 旧状态不阻断新动作 ∧ 错误可定位
；契约不符 ⇒ contract_mismatch 拒绝且零写入/不静默改绑

**反例**

capabilities 仍显示旧协议/旧状态或 managed=false；迁移项目旧 incomplete 阻塞新动作；
错误信息无法定位原因；绑定不符仍套用身份校验或静默迁移。

#### R-SCOPE-128-007　身份模型版本委派 dev_entry=None、唯一测试 Agent 默认 effective、多测试须显式选版

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_111_113.py`, `backend/tests/test_identity_scope_128.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

身份模型项目建版后 version_delegations 的开发责任绑定建版开发 Agent，dev_entry=None；
项目仅有一个 active 测试 Agent 时默认绑定 test_agent=该 Agent、test_entry=None、
source=creator、status=effective，无需测试 Agent 先 --select 即可开始②；存在多个 active
测试 Agent 时建版不得随便默认绑定，test_agent/test_entry 暂空、status=dev_ready，须由
测试 Agent 显式 --select 建立唯一测试责任；重复同 Agent 选版幂等不重复写委派/审计/退灯。
全新与显式迁移身份项目委派规则一致，旧契约按原委派/选版规则保持。

**判定**

identity create_version ⇒ dev_entry=None ∧ (唯一active测试 ⇒ test_agent=唯一测试∧
test_entry=None∧effective) ∨ (多active测试 ⇒ test_agent空∧dev_ready待显式select)
∧ 同Agent重复select幂等 ∧ 迁移项目一致；旧契约按既有规则

**反例**

身份项目 dev_entry/test_entry 写旧入口；唯一测试 Agent 未被默认绑定或需先 select 才能②；
多测试 Agent 随便默认绑定；重复 select 重复写委派/审计/退灯；迁移与全新项目规则不一致。

#### R-SCOPE-128-008　旧契约/其他绑定显式检查 contract_mismatch 不静默改绑或套新契约定性

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/scope.yaml`
- 校验测试：`backend/tests/test_identity_scope_128.py`, `backend/tests/test_tf_skill_rule_consistency_171.py`

**规则**

项目契约绑定唯一且持久；未迁移旧契约或其他绑定调用身份模型专属路径或迁移入口时，
必须保持显式绑定检查并返回 contract_mismatch 拒绝语义，零写入、不静默改绑、不套用新
契约校验；已迁移项目按新绑定处理但保留旧拓扑/旧委派/迁移账本只读历史。

**判定**

binding(project) ≠ identity且调用身份专属/迁移入口 ⇒ contract_mismatch拒绝∧零写入
∧ 不改绑不套新校验；绑定身份项目按新契约且旧历史只读保留

**反例**

旧契约项目调用身份路径被静默改绑 board@8；绑定不符仍套用身份校验；
已迁移项目丢失旧历史。

#### R-TRACE-28-001　核实 R-BUG-011 规则语义到测试函数与实际断言的真实覆盖清单

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

逐条审计 R-BUG-011 规则/检查/反例与候选测试函数/断言，区分真实覆盖、部分覆盖、未覆盖与无关测试并给断言依据，不凭文件名/路径/注释字符串判定；核实只读可复核。

**判定**

规则语义→测试文件/函数/断言核实清单 ∧ 真实/部分/未覆盖/无关分类与依据 ∧ 不只凭路径

**反例**

依据文件名/注释宣称覆盖；无断言清单；核实过程中改写规则/测试

#### R-TRACE-28-002　R-BUG-011 追踪映射仅登记真实覆盖测试文件与函数节点

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

补齐 R-BUG-011 高风险规则追踪映射，status/matched_nodes/evidence_level 与真实覆盖、规则源及审计矩阵一致；仅登记实际覆盖测试文件和测试函数节点，不包含无关路径/虚假节点/仅路径凑数，其他 59 条不批量改写。

**判定**

R-BUG-011 mapped ∧ matched_nodes 仅真实覆盖函数 ∧ 映射/矩阵/规则源一致 ∧ 无无关路径/虚假节点

**反例**

缺失映射；填无关路径/虚假节点；批量改写其他映射

#### R-TRACE-28-003　追踪检查通过且统计变化可解释不凑数

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

运行 rule_traceability.py --check 通过且 R-BUG-011 不再缺失；高风险总数/covered/path_only/gaps 变化与真实映射一致可解释；规则/契约静态检查与相关测试通过；不通过改规则总数/优先级/高风险域规避。

**判定**

trace_check rc=0 ∧ R-BUG-011 present ∧ 统计变化可解释 ∧ 静态/相关测试通过 ∧ 未改规则定义规避

**反例**

检查失败；统计与映射不符；改高风险域/删除规则规避

#### R-TRACE-28-004　关键语义仅有文件关联无断言时只补真实断言或标注不足不虚报覆盖

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

若核实发现 R-BUG-011 关键语义只有文件关联无实际断言，只补充最小针对性真实回归断言或如实标注覆盖不足/缺口；不把无断言路径冒充 covered、不虚增 evidence_level、不删弱既有断言或改变业务语义；映射节点只记录真实覆盖函数。

**判定**

关键语义无断言 ⇒ 最小真实断言或如实标覆盖不足 ∧ 不虚报 covered/证据等级 ∧ 不删弱/不改语义

**反例**

无断言文件冒充 covered；虚增证据等级；删弱既有断言

#### R-TRACE-28-005　评估59条path_only映射质量成因分类统计代表样例与判断依据

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

读取全部 59 条 path_only 高风险条目及测试文件，按成因分类（真实覆盖缺显式规则号、部分/宽泛覆盖、路径关联弱/映射可能过期等）统计并给代表样例与判断依据，区分不同质量差异，不简单以路径存在等同已覆盖。

**判定**

59 条评估齐全 ∧ 分类统计+代表样例+判断依据 ∧ 区分真实覆盖/部分/弱关联 ∧ 不路径等同覆盖

**反例**

漏条目；无统计/代表样例；一刀切视为覆盖或未覆盖

#### R-TRACE-28-006　给出另立规则覆盖质量提升专项结论及分类治理建议并限定本轮不逐一改写

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

在 spec/证据中给出是否另立规则覆盖质量提升专项的明确结论，及范围、优先级、分类处理方式、验收与复核口径；明确本需求只处理 R-BUG-011、不逐一改写 59 条 path_only、不批量补锚点/直接升级 covered，不改变规则语义。

**判定**

评估结论含是否另立 ∧ 治理建议覆盖范围/优先级/处理策略/验收复核 ∧ 明确仅处理 R-BUG-011/不逐一改写 59

**反例**

无明确结论/建议不可执行；本轮批量改写 59 条映射；改变规则语义

#### R-TRACE-28-007　修复R-BUG-011后其余59条path_only条目保持原样不批量改写/伪造节点

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

修复 R-BUG-011 映射后，除目标规则及脚本生成元数据/汇总统计外，其余 59 条 path_only 条目的规则编号、状态、tests/test_nodes/matched_nodes/gap 保持原样，不批量补路径、改写状态、伪造测试节点或升级 covered；无规则定义规避，diff 可审查。

**判定**

diff 仅目标规则+生成元数据/统计 ∧ 其余 59 条 path_only 原样 ∧ 无批量补路径/伪造节点/升级 covered ∧ 生成可复现

**反例**

批量补路径/升级 covered/伪造节点；无关改写或改规则定义规避

#### R-TRACE-28-008　R-BUG-011规则源追踪矩阵生成文档与测试锚点一致且静态检查通过

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

R-BUG-011 在规则源（规则/检查/反例/测试引用/设计来源）、追踪映射（status/tests/test_nodes/matched_nodes/evidence_level/gap）、审计矩阵条目、docs/RULES.md 与测试锚点一致，未虚增证据等级/改规则语义；check_rules、rule_traceability --check、契约/漂移/技能字段/规则文档检查全通过。

**判定**

R-BUG-011 源/映射/矩阵/RULES/锚点一致 ∧ check_rules/rule_traceability/契约/漂移/技能字段/规则文档检查 rc=0

**反例**

证据等级或条目不一致；虚增证据等级；改规则语义规避；静态检查失败

#### R-TRACE-28-009　R-BUG-011相关及DEP-25/155/094/096/097/098/100等全量回归通过且断言不删弱

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

R-BUG-011 相关测试及 DEP-25/155/094/096/097/098/100 等专项/全量回归通过；既有断言未删除/跳过/删弱，规则业务语义不因追踪映射修复改变；修复限于追踪映射/引用/锚点/证据，日志脱敏可重复，区分开发自动化与独立设计。

**判定**

相关/全量回归通过 ∧ 既有断言未删弱 ∧ 无业务行为/规则语义变更 ∧ 日志脱敏 ∧ 不冒充独立设计

**反例**

测试失败/删弱/跳过；追踪修复扩大为实现改动；日志泄露凭据

#### R-TRACE-28-010　旧契约历史数据与108-AR语义兼容且不新增字段契约或静默迁移

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/traceability.yaml`
- 校验测试：`backend/tests/test_rule_traceability_dep28.py`

**规则**

旧契约 board@5/6/7、未迁移历史项目与历史缺陷处置数据保持绑定/旧字段/历史事实兼容，不新增字段/表/契约、不静默迁移/补写/改写历史；旧契约缺字段按既有兼容不误套 R-BUG-011 新契约语义；新契约行为与追踪准确；108-AR 语义不变。

**判定**

旧契约/历史数据兼容且历史不变 ∧ 无新增字段/契约/静默迁移 ∧ 旧新契约语义区分 ∧ 108-AR 不变

**反例**

新增字段/契约；静默迁移/改写历史；旧契约误套新语义或破坏 108-AR

#### R-WRITE-001　受管写幂等标识与预期修订

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`B6-10`, `P3-11`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

受管写带稳定 operation_id、请求指纹和适用时的 expected_revision；同项目同主体同 operation_id：
同指纹返回原回执且不重复写业务变化，异指纹返回 operation_conflict，过期修订返回
revision_conflict。同号同内容返回原回执，同号不同内容或修订过期则拒绝。

**判定**

受管写 ⇒ 稳定 operation_id ∧ 请求指纹 ∧ 预期修订（适用时）
；同号同指纹 ⇒ 原回执且不重复写；同号异指纹 ⇒ operation_conflict；过期修订 ⇒ revision_conflict

**反例**

同操作号改内容重复提交被当新写；过期 expected_revision 仍写入；重试产生重复业务变更。

#### R-WRITE-002　写服务事务、业务变更与审计同口径

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`B6-11`, `P3-10`
- 校验测试：`backend/tests/test_release_guard_115.py`

**规则**

受管领域命令与原通用写共用写服务的事务、业务变更和审计口径；失败审计同样落盘。
错误不得把失败说成成功；失败的发布、验收或资格重算不得留下部分成功事实；
同事务回执与审计要么都写入，要么都不写入。成功写入与审计一同提交，失败回滚并留失败审计；
凭据不进入日志和报告。

**判定**

受管命令/通用写 ⇒ 同一事务 ∧ business_changes ∧ write_audit
；失败 ⇒ 回滚 ∧ 留脱敏失败审计；同事务回执与审计同成败

**反例**

领域命令绕过写服务不留审计；失败发布留下部分成功事实；凭据写入日志或失败审计。

#### R-WRITE-003　受管写解析调用者契约与权限

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-02`
- 校验测试：`backend/tests/test_contract_046.py`

**规则**

每个受管写命令解析调用者的项目绑定、密钥、职责和当前契约；请求不能自行指定或降级契约。

**判定**

受管写 ⇒ 由服务端解析 project binding/key/subject/contract；请求不得指定或降级契约

**反例**

请求体/请求头指定契约或降级到旧契约仍被接受。

#### R-WRITE-004　协议能力入口

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-04`
- 校验测试：`backend/tests/test_contract_046.py`

**规则**

GET /api/agent/v3/projects/{project_id}/capabilities 是协议入口，返回当前契约、协议、
契约修订/摘要、项目模式、可用动作和错误码版本；未知契约不得按旧版处理。

**判定**

capabilities 返回 contract/protocol/revision/digest/project_mode/actions/error_code_version
；未知契约 ⇒ 拒绝，不按旧版处理

**反例**

未知契约按旧版协议放行；capabilities 缺契约修订或错误码版本。

#### R-WRITE-005　受管命令统一外层信封

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-05`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

所有受管命令使用同一外层信封：result 为 success/failed/unknown，并带 data、error、
error_code、operation_id。

**判定**

所有受管命令响应含 result ∈ {success,failed,unknown} ∧ data ∧ error
∧ error_code ∧ operation_id

**反例**

受管命令返回非信封响应或缺少 operation_id/error_code。

#### R-WRITE-006　三态结果语义

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-06`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

success 表示事务已提交、仍需回读验证业务事实；failed 表示明确拒绝或业务规则不成立；
unknown 表示结果不确定。

**判定**

success ⇒ 事务已提交 ∧ 需回读；failed ⇒ 明确拒绝/规则不成立；unknown ⇒ 结果不确定

**反例**

事务未提交返回 success；未收到回执却返回 failed 或 success。

#### R-WRITE-007　未知结果归类、查原操作与有限重试

- 状态：active ｜ 范围：new ｜ 执行方：engine, skill
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-07`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

超时、连接失败、存储不可用和未收到回执的 5xx 统一归为 unknown；客户端先按同一授权
查原操作，再决定是否用同一 operation_id 有限重试。

**判定**

超时/连接失败/存储不可用/无回执5xx ⇒ unknown
；客户端先查原操作，再以同一 operation_id 有限重试

**反例**

超时直接换新 operation_id 盲重试；未查原操作即判失败。

#### R-WRITE-008　协议错误码集合

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-08`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

错误码使用协议约定集合：auth_required、forbidden、contract_mismatch、old_write_rejected、
invalid_request、not_found、revision_conflict、operation_conflict、release_ineligible、
release_immutable、stage_schema_invalid、migration_frozen、migration_new_writes、
storage_unavailable；新错误码先更新协议。

**判定**

error_code ∈ 约定集合；新增错误码先更新协议

**反例**

返回集合之外的临时错误码且未更新协议。

#### R-WRITE-009　HTTP 状态与业务判定解耦

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-09`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

HTTP 状态只表达类别；业务处理只能依赖 result、error_code、data，不得依赖 detail 或
错误文本；读写都使用稳定信封。

**判定**

业务判定只看 result/error_code/data，不依赖 detail/错误文本；读写均为稳定信封

**反例**

客户端按 error 文本或 HTTP 状态细分业务分支。

#### R-WRITE-010　状态推进的原子性

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-12`
- 校验测试：`backend/tests/test_bugfix_103.py`

**规则**

领取、交付、发布、验收必须原子推进自身状态和关联对象，不得靠客户端分步拼出通过；
跨表联动由服务端保证一致。

**判定**

领取/交付/发布/验收 ⇒ 服务端原子推进自身状态与关联对象

**反例**

客户端分步写多表拼出通过；中途失败留下半完成状态。

#### R-WRITE-011　只追加事实不得被重跑覆盖

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-13`
- 校验测试：`backend/tests/test_bugfix_103.py`

**规则**

证据、尝试、回执、事件等只追加事实不得被重跑覆盖；后一次尝试不得抹去前一次失败。

**判定**

证据/尝试/回执/事件只追加；重跑不覆盖历史失败

**反例**

重跑 pass 覆盖此前失败尝试或删除失败证据。

#### R-WRITE-012　操作查询接口无副作用

- 状态：active ｜ 范围：new ｜ 执行方：engine
- 来源文件：`docs/rules/current/platform/write-protocol.yaml`
- 旧编号：`P3-14`
- 校验测试：`backend/tests/test_run_protocol_020.py`

**规则**

操作查询 GET /api/agent/v3/projects/{project_id}/operations/{operation_id} 必须无副作用，
并且可恢复原操作回执。

**判定**

operation query ⇒ 无副作用 ∧ 恢复原操作回执

**反例**

操作查询重复执行业务写或返回空回执无法对账。

## 待生效规则

#### R-MIG-004　旧接口清退

- 状态：pending ｜ 范围：universal ｜ 执行方：engine, skill
- 来源文件：`docs/rules/pending/migration.yaml`
- 旧编号：`T-06`, `V-10`

**规则**

删除旧的非受管接口及兼容路径：旧的 tf-init project/version/drill、旧 X-Agent-Id 回退、
managed_pilot=false 绕过、通用写接口直接创建版本、旧默认开发/验收对、旧演练证明；
tf-init 只保留项目创建 onboard 和 Agent 连通性 connect（connect 只允许受管项目）；
不保留旧项目旧数据兼容。v1.20.3 开发完成后各项目重新跑 tf-init，数据迁移另行讨论。

**判定**

旧入口/旧回退/旧演练兼容/通用写建版本 ⇒ 拒绝；tf-init 只保留 onboard/connect

**反例**

保留旧 project/version/drill 或 X-Agent-Id 回退；managed_pilot=false 绕过受管。

#### R-MIG-005　旧项目迁移窗口与旧数据迁移边界

- 状态：pending ｜ 范围：universal ｜ 执行方：human, skill
- 来源文件：`docs/rules/pending/migration.yaml`
- 旧编号：`T-12`, `V-12`

**规则**

v1.20.3 开发完成后迁移到新版本规范，每个项目重新跑 tf-init；不保留旧项目、旧数据的运行期
兼容；旧项目、旧数据的迁移方案、窗口和保留范围后续单独讨论；迁移前的旧项目不属于新标准
覆盖范围，也不得据此扩展旧接口。

**判定**

迁移完成前旧项目按旧契约读取；新项目不得扩展旧接口；旧数据迁移方案单独讨论

## 已废止规则

- `R-DEP-001` 取消的规格从版本关联摘除或删行（旧编号：B5-31）：废止：不物理删行；误挂用 unlink，延期保留原计划，整体取消用 drop（2026-12-20 废止，替代：R-LIFE-001）
