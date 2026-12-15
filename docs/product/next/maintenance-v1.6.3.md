# v1.6.3 维护版修复方案（已实施，六灯完成）

**状态：已实施（2026-12-15 六灯完成）；本版发现 BUG-99/100 已修复关闭，发布条件复算为否。** 本稿定义"修什么、改在哪、怎么验"；测试执行与验收按现行流程另行处理。

对应复现题（docs/product/next/handoff.md#maintenance）：

> 新模板从零纳入场景。另用修复版，已知缺陷要求 X，同时复用旧版本的 Y。
> 第一遍就必须成立：已知和复用清单并集含 X、Y；第二次没有重复；模板默认值和已部署老模板都能使用。

## 0. 范围与已定决策

| 决策 | 结论 |
|---|---|
| 本版修哪些 | 三个缺陷都修：① 并集覆盖；② 新模板「放行标记」必填无默认值；③ 只读技能回执把 mode 报成 apply（BUG-98） |
| ② 怎么修 | 服务端实现字段默认值（兑现 board@5 已声明的 `run.waived default: none`） |
| ① 改在哪一层 | 本地修（tf_test_plan.py）+ 共享运行时（9 份 `_tf_common.py`）加写后刷新 |
| ③ 改在哪一层 | 共享运行时 `Report` + 只读技能入口；只改回执语义，不改读写能力 |
| 默认值生效范围 | **缺失即补**：新建行与更新存量行都补；键存在但为空**不补**，仍按必填报错 |
| 方案交付 | 本文件，供 A 实施、B 独立验收引用 |

**不在本版范围**

- 服务端**不**新增"执行清单必须包含缺陷关联用例"的写入期校验——那是契约语义变更，归新约（board@6 一侧）。现行服务端只拦外来执行记录（backend/src/tableflow/run_protocol.py:200），不拦丢项。
- 不触碰 155 生产（今天冻结在 1.6.2）。
- A 不代填实测、不代签测试验收。

---

## 1. 缺陷一：复用路径整字段覆盖，缺陷用例 X 被冲掉

### 1.1 根因

1. `main()` 在 skills/tf-test-plan/scripts/tf_test_plan.py:321 只取一次 `ver` 表快照。
2. `Client.table()`（skills/tf-test-plan/scripts/_tf_common.py:239）首次取表后一直复用缓存；`write_verified()`（同文件 :302）只回读**单行**，**不刷新表快照**。`Table.refresh()`（:392）只替换缓存对象，救不了调用方已持有的引用。
3. `_include_bug_cases` 先把缺陷用例 X 的执行记录写进 `ver.测试用例`（它读的是 tf_test_plan.py:299 的旧值）。
4. 紧接着 `_reuse_cases` 用**同一个旧快照**算并集（tf_test_plan.py:193）并整字段 PATCH；服务端 PATCH 是整字段替换 → X 被 Y 覆盖。
5. 派生路径（tf_test_plan.py:567）用的是 `refresh=True`，是对的——所以只有"修复版 + `--reuse-from`"这一形状会中招，正是复现题那一半。

### 1.2 已观测行为（内存复现，未连看板）

用真实技能入口 + 忠实读语义的假服务端跑两遍：

- 第一遍：`result=success`、第二灯 `done`，但 `ver.测试用例` **只有 Y**。
- 第二遍：才补成 X ∪ Y。

与 handoff 记录一致。**复现要点（回归测试必须照做）**：假服务端每次读都要**深拷贝**返回；PATCH 是整字段替换；重复建 run 行的报错文案含「已存在」（服务端原文见 backend/src/tableflow/write_service.py:1378）。第一次内存复现因为没深拷贝、缓存被穿透更新，缺陷被完全掩盖。

### 1.3 修复

**A. 共享运行时（skills/tf-*/scripts/_tf_common.py，9 份）**

- 采用**脏标记 + 就地重载**，不要"每次写后整表重取"：
  - `Table` 增加 `_dirty` 与就地 `reload()`（对同一对象重新 GET 再 `_load()`），保证 `main()` 里已持有的 `ver` 引用也会变新。
  - `Client.write()` 成功后把该表标记为脏；`Table` 的读入口（`value` / `relation` / `row_exists` / `rows`）在脏时先重载。
  - 不每次写后立刻重取的理由：tableflow 项目 run 表 777 行、case 表同量级，一次纳入几十上百条 run 会变成 N 次整表 GET，流量与耗时代价不可接受。
  - `rows` 目前是普通属性且被直接遍历（tf_test_plan.py 步骤 3），改成属性或统一走方法，9 份同步改。
- 9 份副本统一：`tf-dev-check` 那份的 `parse_tasks` 多返回 `checked_lines`（被 skills/tf-dev-check/scripts/tf_dev_check.py:135 使用）。统一时把 `checked_lines` 并入全部 9 份（对其他技能只是多一个键、无行为变化）。
- 补一条"9 份 `_tf_common.py` sha256 一致"的测试：现在 backend 里没有任何校验副本一致性的测试或脚本，漂移才会长期存在。
- 连带：release/_b-kit/skills/tf-*/scripts/_tf_common.py 与其 `MANIFEST.sha256` 会失效，**118 装机前必须重新生成**。

**B. 本地（skills/tf-test-plan/scripts/tf_test_plan.py）**

- 刷新点放在 `main()`，**不**放进两个 helper 内部：调用 `_include_bug_cases` 前、进入 `_reuse_cases` 前各 `ver = client.table("ver", refresh=True)`。
  - 放 main 的原因：backend/tests/test_bug_case_link_052.py 的 `StubClient.table(name)` 不接受 `refresh` 关键字、`StubVer` 没有 `refresh()`；放 main 可保持这些桩测试不动。
- 两个 helper 增加返回值（本次纳入的 run id 列表），签名不变（桩测试忽略返回值）。
- **点灯前硬断言**：写完并集后、`advance_node` 之前，刷新读回版本行，要求 `缺陷用例 run ∪ 复用/派生 run ⊆ ver.测试用例` 且清单无重复；不满足直接 `SkillFailure`（第二灯不亮、报告 failed）。缺陷纳入 / 复用 / 派生三条路径都要过这个断言。
- 顺带把派生路径的 `merged = current + missing_links` 改为去重排序、比较用集合，避免因服务端返回顺序不同而做无谓 PATCH。

**C. 回归测试**

- 走现成 e2e 夹具（backend/tests/test_skill_e2e_083.py 的 `skill_board` + 真 uvicorn + 子进程跑技能），新增：
  - 第一遍：并集含 X、Y，第二灯亮；
  - 第二遍：`created_cases` / `created_runs` 均为 0，清单无重复。
- 夹具读表深拷贝这条要写进测试注释（见 1.2）。
- backend/tests/test_bug_case_link_052.py 保持通过（不改签名）。

---

## 2. 缺陷二：新模板把「放行标记」标成必填且无默认值

### 2.1 证据链（静态完整，尚未实跑）

| 环节 | 事实 |
|---|---|
| 模板 | data/template_board5.py:352 的 `r-waived` 是 `{"items": WAIVER_STATE, "constraints": {"required": True}}`，无 default |
| 契约 | specs/019-test-contract/board@5.yaml 已声明 `run.waived` `default: none`——实现它是兑现现行契约，不是改语义 |
| 服务端 | backend/src/tableflow/write_service.py:979 `_validate_row_constraints`：必填且空（`_is_empty` 在 :376，判 `None/""/[]`）→ 400「字段「放行标记」必填」；`backend/src` 内**没有任何字段默认值机制**（`"default"` 只出现在 FastAPI 参数里） |
| 技能 | 三条建 run 行的路径都只写 执行编号 / 用例号 / 用例 / 执行状态，不写该字段 |
| 已部署项目 | 只读查 117 协调端 tableflow：该字段 options 是纯列表、无 constraints（由 backend/scripts/migrate_board5.py 加的）；777 条执行记录全部为空 → 今天能用 |
| 为什么没被发现 | backend/scripts/check_board.py 只比字段名/顺序/类型/枚举取值/关系目标与 display_field、status_field、计算字段闸门与规则，**不比** `constraints` 与 `default`；契约漂移测试也只比字段名 |

结论：从模板新建的项目"从零纳入"会在建 run 行时被 400 拦住；已部署老项目不受影响——正是判据里"模板默认值和已部署老模板都能使用"那一条。

**已实测（2026-12-15）**：用 `data/template_board5.py` 生成的临时项目调用写接口，只填技能实际会写的执行编号/用例号/用例/执行状态，返回 400「字段「放行标记」必填」；同一请求补上 `放行标记=none` 即 200。复现脚本与输出在 `release/_a-v163/repro_bug97.py`、`repro_bug97.out`。静态证据链同时成立。

### 2.2 修复

**A. 模板**

- data/template_board5.py:352 给 `r-waived` 的 options 加 `"default": "none"`。
- 门禁不受影响：`_validate_options`（write_service.py:529）不白名单化，未知键原样保留（`_validate_constraints_spec` 明确"未知键忽略"），所以 `default` 不会被丢。

**B. 服务端（backend/src/tableflow/write_service.py）**

- **配置期校验**（`_validate_options`，:529）新增对 `default` 的校验：
  - enum：必须在 `items` 的 value 内；
  - number：满足 `constraints.min/max`；
  - datetime：合法 ISO（与 `_validate_scalar_type` 口径一致）；
  - text：字符串；
  - relation：**拒绝** default（避免指向不存在的行）；
  - computed：**拒绝**（计算字段不能直接写入）；
  - system_maintained 字段（如 `ver.found`）：**拒绝**；
  - 建议（可选）：拒绝给 `run.result` 声明 default——它必须为空，声明默认值会破坏 `run_state_result_consistency`。
- **运行期补齐**：在 `create_row`（:1319）与 `update_row`（:1404）合并出整行之后、`_validate_row_constraints`（:979）之前：
  - 字段声明了 `default` 且**整行里该键缺失** → 补默认值（新建行与更新存量行都补，存量行自愈）；
  - 键**存在但为空** → 不补，保持"显式漏填仍然报必填"，错误不被静默吞掉。
- **审计**：补进去的值要随本次写入进 `business_changes` / `write_audit`（在生成写差异之前补）。
- **种子路径必须一起改**：backend/src/tableflow/seed.py:236 是直接 `INSERT INTO row_records`，绕过写入服务、不会套默认值。模板种子出来的行会缺值；虽然"缺失即补"能让它们在下次更新时自愈，但建议 seed 插入时同样套默认值，保持一致。
- **存量零影响**：全库 983 个字段（10 个项目）**没有任何一个**带 `default` 键，机制是纯增量。

**C. 门禁扩展（待定）**

- 建议给 backend/scripts/check_board.py 增加"契约 ↔ 模板 ↔ 线上 `default` 一致性"检查，先做成**报告项、不阻断**（做成阻断会让现有 10 个项目因缺 default 全部报错）。是否改为阻断项待定。

---

## 3. 缺陷三：只读技能回执把 mode 报成 apply

### 3.1 根因

- 9 份 `_tf_common.py:449`（以 tf-dev-plan 副本为准）的 `Report` 用 `args.dry_run` 推导 `mode`：没传 `--dry-run` 就是 `apply`。
- 只读技能 `tf-release-status` 的正常用法不传 `--dry-run`（SKILL.md 的用法就是直接运行），报告里的 `mode` 因此恒为 `apply`；实际全程只发 GET、零写入。
- 这会让 B 的只读回执看起来像写了看板，验收证据的语义失真；不改变写入能力。

### 3.2 观测

- 2026-12-15 实跑 `tf-release-status --version v1.6.2`：`mode=apply`、`result=success`；加 `--dry-run` 才为 `dry-run`。输出在 `release/_a-v163/mode-apply.out`、`mode-dryrun.out`。

### 3.3 修复

- 共享运行时给只读技能显式声明只读；`Report` 按声明输出，不再由“是否传 `--dry-run`”反推。只读技能固定输出 `dry-run`，仍保留 024-AR 的 `dry-run | apply` 两个取值，不扩契约。
- 补一条只读技能回执断言：正常用法下 `mode` 不是 `apply`，且写审计增量 0。

---

## 4. 实施顺序

1. **复现留证**：三个缺陷的修复前观测已留证（见第 7 节）；实施时保留可重放的测试。
2. **服务端默认值**：配置期校验 + 运行期补齐 + 审计 + seed + 模板 `default: none`，配单测。
3. **共享运行时**：脏标记 + 就地重载 + 9 份统一（含 `checked_lines`）+ 只读技能 mode 回执修正 + 副本一致性测试。
4. **tf_test_plan.py 本地修**：main 刷新点、helper 返回值、点灯前并集断言、派生路径去重排序。
5. **回归测试**：e2e 两条（第一遍并集 / 第二遍零新建无重复）+ 模板种子库一条（建 run 行不再 400）+ 只读技能 mode 一条。
6. **全技能回归**：test_skill_e2e_083 / test_skill_e2e_090 / test_skills_041 / test_installer_056 等。
7. **B 独立验收**：按复现题第一遍判据跑（新模板从零纳入、修复版 X ∪ Y、第二遍无重复、老模板可用）。
8. **B kit**：重新生成 release/_b-kit 的 9 份 `_tf_common.py` 与 `MANIFEST.sha256`（118 装机前）。

## 5. 验收判据

| 项 | 第一遍就必须成立 |
|---|---|
| 新模板从零纳入 | 成功、第二灯亮、清单含全部派生用例 |
| 修复版（已知缺陷 X + 复用 Y） | 并集含 X、Y；第二遍零新建、无重复 |
| 模板默认值 | 模板项目建 run 行不再 400 |
| 已部署老模板 | 行为不变（放行标记非必填、777 行空值照旧可用） |
| 只读技能回执 | 不传 `--dry-run` 也不出现 `mode=apply`；写审计零增量 |

## 6. 风险

- 共享运行时改动波及 9 个技能与 B kit；必须跑全技能回归，并在 118 装机前刷新 kit。
- 默认值机制只对"声明了 `default` 的字段"生效，且显式空值不补——避免把"客户端漏填"变成"静默填值"。
- 服务端默认值是新的写入路径能力：配置期校验必须严格（尤其 computed / system_maintained / relation 一律拒绝），否则错误默认值会在建行时才暴露。
- 只读 mode 修正只改回执语义，不改变技能实际读写边界，不扩 mode 枚举。
- 155 今天冻结在 1.6.2，本版不触碰；随 2.0 整体换库带过去。

## 7. 证据状态

- 缺陷一 BUG-96：已复现（2026-12-15，e2e 夹具 + 真实 uvicorn 重跑：第一遍 `success`、测试设计 `done`、清单只有 Y；第二遍才补 X；输出 `release/_a-v163/repro_bug96.out`）。
- 缺陷二 BUG-97：已实跑（模板种子临时库：不填放行标记 400、补 `none` 200；输出 `release/_a-v163/repro_bug97.out`），静态证据链同样成立。
- 缺陷三 BUG-98：已实跑（`tf-release-status` 正常用法 `mode=apply`；`--dry-run` 才 `dry-run`；输出 `release/_a-v163/mode-apply.out`）。
- 2026-12-15 已登记 BUG-96/97/98 并建 v1.6.3 版本行，同日实施修复并通过第 3、4 灯（见第 8 节）；尚未做 B 验收。

## 8. 实施后验证（2026-12-15）

- 代码提交：`891eae6`（`fix(v1.6.3): 字段默认值机制与共享运行时刷新，修复BUG-96/97/98`）。
- 全量单测：`backend/.venv/bin/python -m pytest -q` → 582 passed；`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`、`ruff check backend` 均通过。
- 新增回归：`backend/tests/test_field_defaults_v163.py`（BUG-97 模板/默认值/seed/配置校验与 check_board 报告项）、`backend/tests/test_v163_maintenance.py`（BUG-96 并集与幂等、BUG-98 只读 mode、9 份副本一致）。
- 看板：v1.6.3 第 1–4 灯 done；BUG-96/97/98 已 closed、单测结果 pass、解决版本号 v1.6.3；测试版本号 v1.6.3test。
- 待办：打包与 8091 换镜像、`release/_b-kit` 9 份 `_tf_common.py` 与 `MANIFEST.sha256` 重建、B 的第 5/6 灯与独立验收。
