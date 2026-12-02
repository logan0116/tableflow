# 待办清单（2026-12-02 严格 review 产出）

来源：本轮对代码、契约、模板、8 个项目库、9 个技能、文档的全面审查。共 63 项，其中 57 项可执行、6 项需要先定口径。

进度（2026-12-02）：批次1 已完成并发布 v1.5.2；批次2a 的 B1–B12 已完成并发布 v1.5.3；批次2b 的 C1–C6 已完成并发布 v1.5.4，C7/C8/C9 未做；批次3 的 D1–D12 已完成并分别随 v1.5.5、v1.5.6 发布，D13（性能优化）另立需求；批次4 的 E1–E8 已完成；批次5 的 F1–F7 已完成；C9 已实测。G1–G6 全部定案；G5 的落地实现为 v1.5.7（发现版本不可变）。剩余 C8（公共模块收敛，暂缓）、D13（性能优化）、E9（删字段前导出旧值）。

## 批次总览

| 批次 | 主题 | 事项 | 完成判据 | 状态 |
|---|---|---|---|---|
| 1 | 发布链闭环 | A1–A7 | 从 v1.5.2 tag 重建可运行，镜像带 git SHA | 已完成（v1.5.2） |
| 2a | 单一真相：契约与模板 | B1–B12 | 契约/模板/实现三方比对通过并进 CI | 已完成（v1.5.3） |
| 2b | 单一真相：技能口径 | C1–C6、C9 | 技能按现行口径输出结论 | C1–C6 已完成（v1.5.4），C7 随 E6 完成，C9 已实测，C8 暂缓 |
| 3 | 一致性保护 | D1–D13 | 删缺陷/改字段名/直接改本版发现都不能让闸门变绿 | D1–D12 已完成（v1.5.5 + v1.5.6），D13 另立 |
| 4 | 数据补偿 | E1–E9、D6 | 8 个项目无悬空、无丢失、闸门可解释 | E1–E8 已完成（v1.5.7 数据补偿） |
| 5 | 文档与流程 | F1–F7 | 文档与代码一致，发布规程可执行 | 已完成 |
| — | 需先定口径 | G1–G6 | 用户决定后才能动 E4、E5、E6 | 待定 |

## A 发布链（批次 1）已完成，随 v1.5.2 发布

- [x] A1 提交`frontend/src/version-grouping.ts`的 2 列组修复 ｜ 验收：`git status`干净，tag 树含`definition.fields.map` ｜ 完成：提交`4d3b309`，`git show v1.5.2:frontend/src/version-grouping.ts`第 126 行为`definition.fields.map`
- [x] A2 补`versionGroups`单测：2 列组、3 列组、缺字段、项目自有字段混入 ｜ 验收：测试能复现旧解构的 TypeError ｜ 完成：5 条测试全过，见`frontend/tests/version-grouping.test.ts`；旧写法在「只有两列组」用例下会抛 TypeError
- [x] A3 引入前端测试入口并接入`npm test` ｜ 验收：`npm test`可跑 ｜ 完成：用 Node 内置`node --test`，未引入 vitest（避免新增依赖与锁文件变更），`npm test` 5 pass
- [x] A4 三处版本号同步到 1.5.2（`backend/pyproject.toml`、`frontend/package.json`、`backend/src/tableflow/__init__.py`） ｜ 验收：三处一致 ｜ 完成：三处均为 1.5.2
- [x] A5 打`v1.5.2`tag ｜ 验收：tag 指向干净提交 ｜ 完成：`v1.5.2` → `4d3b309`
- [x] A6`deploy/deploy.sh`部署前检查脏工作区，构建时注入 git SHA 并在健康接口返回 ｜ 验收：脏工作区被拒；`/api/health`能读出 SHA ｜ 完成：脏工作树实测被拒并列出未提交文件；health 返回`version`与`commit`
- [x] A7 部署 155 并验证 ｜ 验收：镜像 tag=1.5.2，页面版本表两列正常，容器内 SHA 与 tag 一致 ｜ 完成：镜像`tableflow:1.5.2`，health `commit=4d3b309c1ff5615457221715aec3625784118d7c`，页面两列正常，快照存`docs/assets/v1.5.2-version-table.png`

## B 契约与建表模板（批次 2a）已完成，随 v1.5.3 发布

- [x] B1`board@5.yaml`的`ver.gate.rule`改为`and(ver.stage_done == true, ver.found_count == 0)` ｜ 验收：与`rules.release_gate`一致 ｜ 完成：规则已改，`bugs_severity_record`与`bug_columns`同步为同一口径
- [x] B2`board@5.yaml`删除`bug.ms_case`字段定义 ｜ 验收：grep 无`ms_case`字段 ｜ 完成：已删除，全文件无`ms_case`字段定义
- [x] B3`board@5.yaml`的发现/解决版本由`text`改`relation`（带`relation_must_exist`） ｜ 验收：字段定义与库一致 ｜ 完成：两条均为`type: relation`、`target: ver`、`constraints.relation_must_exist: true`
- [x] B4`board@5.yaml`补字段定义：关联用例、单测结果、验证方式、测试版本号、本版发现、本版发现数 ｜ 验收：字段数与库一致（bug 13、ver 29、run 12/13） ｜ 完成：六个字段已定义，模板字段数 ver 29、bug 13、run 13
- [x] B5`board@5.yaml`的`relation_direction`补第 4 条 bug↔ver 边，注明「本版发现由系统维护、不得人工改」 ｜ 验收：与`write_service.py`白名单一致 ｜ 完成：四条边写明，`ver.found`标`system_maintained: true`
- [x] B6`board@5.yaml`统一`bug_columns`与 057 FR-008 的口径（补六节点条件） ｜ 验收：全文只有一种发布条件表述 ｜ 完成：`bug_columns`、`bug_severity_record`、`release_gate`三处口径一致
- [x] B7 修复`board@5.yaml`重复 YAML 键（`run.waiver_reason`两个`note`） ｜ 验收：`check_contracts.py --contracts board@5.yaml`退出 0 ｜ 完成：重复`note`已删，检查输出「无重复键」退出 0
- [x] B8 更新`board@5.yaml`的 migration 登记状态与`meta.revised` ｜ 验收：状态与库事实一致 ｜ 完成：四条旧迁移改已执行，新增`bug-fields-057`、`ver-found-057`、`run-mode-059`；`revision`改 6
- [x] B9`data/template_board5.py`同步 057/060/059 字段与闸门 ｜ 验收：seed 重建后字段与闸门同存量库 ｜ 完成：模板与库字段完全一致，发布条件含发现数为 0
- [x] B10 改掉`backend/tests/test_template_dep05.py`里锁定旧口径的断言（26 字段、闸门只有 stage_done） ｜ 验收：断言按新契约 ｜ 完成：字段数改 29/20/15/8/13/13，闸门断言改两条，测试基准改 board@5
- [x] B11`check_contracts.py`默认纳入 board@5，CI 增加契约检查 ｜ 验收：契约漂移时 CI 红 ｜ 完成：默认输出三个契约 OK；`ci.yml` 后端加「契约结构与漂移」，前端加「前端单测」
- [x] B12 新增三方比对命令：契约字段 ↔ 模板字段 ↔ 实际库字段 ｜ 验收：能列出差异并非零退出 ｜ 完成：`backend/scripts/check_contract_drift.py`；带`--db`实测检出 7 处「模板有、库缺」，退出 1

## C 技能（批次 2）

- [x] C1`tf-release-status`读取本版发现数，verdict 按`and(六节点, 本版发现数==0)` ｜ 验收：发现缺陷的版本输出「不可发布」 ｜ 完成：实测 v1.5.3 输出可发布，v0.9.0 输出不可发布并给出 33 条
- [x] C2`tf-test-check`写「发现版本号」改为字符串数组 ｜ 验收：迁移后的库登记缺陷不再 400 ｜ 完成：按字段类型分支，relation 写数组、text 写文本
- [x] C3`tf-test-check`的 SKILL.md 与脚本对齐：只有用例阻断、写作用域含缺陷 ｜ 验收：文档描述与代码分支一致 ｜ 完成：判定表把缺陷与变更单标旁证，写作用域改「版本管理 + 缺陷」，删除只读表述
- [x] C4`tf-test-check`报告里输出本版发现数与发布条件复算 ｜ 验收：输出含两项 ｜ 完成：gate 报告新增 found_count、recomputed_release_gate 与「done 不等于可发布」说明
- [x] C5`tf-test-plan`的提示词改「关联用例」，字段缺失时报警而非静默跳过 ｜ 验收：缺字段时非零退出 ｜ 完成：提示与失败消息改「关联用例」，字段缺失 raise SkillFailure，测试改为 test_field_missing_fails
- [x] C6`tf-dev-check`的 SKILL.md 补齐脚本实际判据（依赖需求、缺陷清零、任务证据） ｜ 验收：文档与代码一致 ｜ 完成：新增判据清单七项与读表范围
- [x] C7 版本号正则与现有项目兼容方案 ｜ 待 G3 决策后实施 ｜ 完成：G3 取 A，九个技能的规则放宽到「v 加至少三段数字，允许四段与短横后缀」，配合 E6 改 id
- [ ] C8 九个技能里重复的`_tf_common.py`收敛方案 ｜ 待定，风险项，可暂缓
- [x] C9 用`scripts/install-skills.sh`实测安装九个技能 ｜ 验收：装完九个目录、无`__pycache__` ｜ 完成：9 目录、9 个 SKILL.md、0 缓存，重复安装目录数不变

## D 后端一致性（批次 3）

- [x] D1 给「本版发现」加系统维护标记，写入接口拒绝直接改 ｜ 验收：PATCH 该字段返回 400 ｜ 完成：SYSTEM_MAINTAINED_FIELDS，测试返回 400「系统维护」
- [x] D2 删除缺陷时级联清理所有版本行的本版发现，或禁止删除 ｜ 验收：删缺陷后版本行无悬空 id ｜ 完成：_detach_bug_from_versions，测试验证引用被移除
- [x] D3 删除/重建版本行时处理缺陷侧悬空引用 ｜ 验收：重建后本版发现正确 ｜ 完成：仍被缺陷引用时拒绝删除并指名缺陷
- [x] D4 字段改名/删除时校验语义占用（发现版本号、本版发现、证据等） ｜ 验收：改名被拒或联动迁移 ｜ 完成：SEMANTIC_FIELDS，改名与删除各返回 400，各有一条测试
- [x] D5`count`对悬空引用给出告警，不再静默按 0 计 ｜ 验收：悬空时接口或界面有提示 ｜ 完成：_compute_relation_kind 在 dangling 大于 0 时写 warning，caplog 测试断言含「悬空」
- [x] D6`write_seed`/导入结束后自动重建本版发现集合 ｜ 验收：seed 后聚合与缺陷侧一致 ｜ 完成：_rebuild_found_bugs 在 write_seed 提交前调用，测试验证 v-found 由空变 [BUG-01]
- [x] D7 058 归属校验覆盖更新期 ｜ 验收：清空归属后无法纳入执行清单 ｜ 完成：update_row 对用例表调用校验，清空来源规格返回 400
- [x] D8 058 的`link_bug`不再因有来源规格而提前返回 ｜ 验收：两侧关联都建立 ｜ 完成：校验不再提前返回，测试断言缺陷侧包含新用例
- [x] D9 059 要求`pass`必须有证据（空证据拒绝） ｜ 验收：无证据 pass 返回 400 ｜ 完成：evidence_integrity 空证据分支检查执行结果
- [x] D10`发现版本号`强制单值 ｜ 验收：传两个版本被拒 ｜ 完成：SINGLE_VALUE_RELATIONS，多值返回 400
- [x] D11 gate 依赖链上的字段禁止 override、禁止改 source ｜ 验收：两步配置写被拒 ｜ 完成：_gate_closure 计算依赖闭包，覆盖写入返回 400「发布条件的输入」
- [x] D12 补测试（本批已补 8 条写入保护用例，其余分支留 v1.5.6） ｜ 完成：v1.5.5 八条 + v1.5.6 六条，覆盖拒绝与放行两侧：gate 真假、删缺陷、直接 PATCH 版本发现、字段改名、seed 后聚合、无证据 pass、link_bug、更新期归属 ｜ 验收：新增测试覆盖上述分支
- [ ] D13 同步副作用优化（一条缺陷触发 3 次重算、6 条变更记录） ｜ 验收：重算次数下降，变更记录可区分人工与系统 ｜ 性能优化，非缺陷，另立需求

## E 数据补偿（批次 4）

- [x] E1 回补 jishu_cloud 缺陷的发现版本描述（来源`business_changes`） ｜ 验收：缺陷有可读描述 ｜ 完成：15 条写入「剩余事项」，格式「原始发现版本描述：…」
- [x] E2 清理 8 个项目版本表字段`order`，保证组内连续 ｜ 验收：bug 修复组与新增 bug 组各自连续 ｜ 完成：34 个字段重排，目标顺序为 Bug管理→Bug已修复→Bug是否清空→本版发现→本版发现数
- [x] E3 给 7 个项目补`run.验证方式`字段 ｜ 验收：8 个项目 run 表字段一致 ｜ 完成：7 个字段已建，check_contract_drift 与库比对通过
- [x] E4 处理 21 个已发布但发布条件=否的版本 ｜ 待 G1 决策 ｜ 完成：G1 定为接受现状，不补数据不改门禁
- [x] E5 处理 45 个测试验收=done 但无执行记录的版本 ｜ 待 G2 决策 ｜ 完成：G2 取做法二，45 个版本在变更说明标注「历史版本：board@4 之前，无执行记录」
- [x] E6 统一 4 个项目的版本号格式（20 个版本） ｜ 待 G3 决策 ｜ 完成：G3 取 A，17 个版本改 id、24 条执行记录改前缀、10 处缺陷引用改指；技能规则放宽到允许四段与后缀
- [x] E7 补 3 个 released 但发布时间为空的版本 ｜ 验收：已发布版本都有时间 ｜ 完成：cnc v4.0.2、fd v7.0.0、imkg v0.1.0 已补日期
- [x] E8 调整备份文件属主与权限 ｜ 验收：`ls -l`属主正确 ｜ 完成：/srv/tableflow/deploy/data 全部改为 10001:10001
- [ ] E9 删除字段前先导出旧值 ｜ 并入 D4 的迁移规程 ｜ D4 的语义字段保护已实现；导出旧值未做

## F 文档与流程（批次 5）

- [x] F1`README.md`技能数量 10 改 9，两行描述按 049/052 口径重写 ｜ 验收：与`skills/`目录一致 ｜ 完成：改为 9 个，删掉不在目录里的 tableflow-board，tf-dev-check 与 tf-test-check 描述按现行判据重写gai
- [x] F2`CHANGELOG.md`补 1.1.3 未发布说明 ｜ 验收：版本序列无断点 ｜ 完成：新增「1.1.3 未发布」条目并指向复核文档
- [x] F3`specs/048-060`的 Status 由 Draft 改 Accepted ｜ 验收：13 份一致 ｜ 完成：扩展到 048–065 共 18 份，全部改为 Accepted
- [x] F4 更新`docs/verify-v080-recheck.md`：S5 结论统一、B5/B7/S5 改为已修并链测试 ｜ 验收：文档内部无矛盾 ｜ 完成：已修改为 10 条，B5/B7/S5 链到 test_legacy_bugs_057 的三条实测，保留观察改为无待办
- [x] F5 给`specs/057/058`的 tasks 补「｜证据：」 ｜ 验收：重跑开发验收不失败 ｜ 完成：两份任务清单逐条补证据
- [x] F6 写发布规程：tag + 部署 + 看板发布状态三者一致才算发布 ｜ 验收：规程可照做 ｜ 完成：docs/release-process.md，含必要条件、五步动作、三类常见故障
- [x] F7 写版本划分规则：一个版本只做一件事 ｜ 验收：下一版按此划分 ｜ 完成：docs/version-policy.md，含切分三问与正反例

## G 需先定口径

- [x] G1 21 个已发布但门禁=否的版本：接受现状（历史快照），还是给已发布版本冻结发布条件值？ ｜ 决定：接受现状，不补数据不改门禁
- [x] G2 45 个无证据版本：补证据、标历史豁免、还是降级为非已发布？ ｜ 决定：做法二，45 个版本在变更说明标注历史版本
- [x] G3 版本号规范：统一到`vX.Y.Z`，还是让技能兼容`X.Y.Z`/日期前缀/后缀？ ｜ 决定：选 A，17 个版本改 id，技能规则放宽到至少三段、允许四段与纯数字后缀
- [x] G4 im_kg_desktop 与 screenpilot 整项目无用例无执行：算历史包袱，还是需要补测？ ｜ 决定：标记早期版本，imkg 9 个与 screenpilot 3 个已带历史标注
- [x] G5 「本版发现」是否允许人工调整（业务上是否会出现系统聚合不想要的情况）？ ｜ 决定：不开人工摘除的口；缺陷的发现版本一律不可改，落地为 v1.5.7
- [x] G6 是否把`semantic_key`落库（能根治改名失联，工作量较大）？ ｜ 决定：字段名不允许修改，不落 semantic_key
