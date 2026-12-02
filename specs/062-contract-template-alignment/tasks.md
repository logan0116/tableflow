# 任务清单：契约与建表模板对齐

- **需求**：062-AR
- **规格**：`specs/062-contract-template-alignment/spec.md`
- **计划**：`specs/062-contract-template-alignment/plan.md`
- **生成时间**：2026-12-02
- **生成者**：lead

- [x] T001 改契约发布条件规则为六节点与发现数两条，并统一全文表述（覆盖场景：062-US1-AS1）｜证据：board@5.yaml 的 ver.gate.rule = and(ver.stage_done == true, ver.found_count == 0)，与 rules.release_gate 一致；bug_columns 与 bug_severity_record 已同步为同一口径
- [x] T002 删 MS用例号，发现/解决版本改关联并带存在性约束（覆盖场景：062-US1-AS2）｜证据：grep 确认无 bug.ms_case；bug.found_version 与 bug.fixed_version 均为 type: relation、target: ver、constraints.relation_must_exist: true
- [x] T003 补六个字段定义与系统维护声明、补第 4 条关联边（覆盖场景：062-US1-AS3）｜证据：contract 补 ver.found/ver.found_count/ver.test_version/bug.cases/bug.unit_result/run.mode；ver.found 标 system_maintained: true；relation_direction 写明四条边
- [x] T004 修重复 YAML 键并更新契约元数据与迁移登记（覆盖场景：062-US3-AS1）｜证据：check_contracts.py 默认校验 board@5 输出「无重复键」退出 0；meta.revision 改 6、revised 2026-12-02；四条旧迁移改已执行并新增 bug-fields-057/ver-found-057/run-mode-059
- [x] T005 建表模板同步字段与发布条件（覆盖场景：062-US2-AS1、062-US2-AS2）｜证据：check_contract_drift.py 输出「契约与模板字段一致」；模板字段数 ver 29、indep 20、dep 15、case 8、run 13、bug 13，与存量库完全相同；发布条件 conditions = [stage_done==true, found_count==0]
- [x] T006 用模板建临时库验证缺陷两列渲染（覆盖场景：062-US2-AS3）｜证据：pytest test_template_seeds_a_working_board 通过（模板建库后字段与闸门齐全）；前端 npm test 覆盖两列组分组，模板含 -v-found/-v-found-count 即触发该分组
- [x] T007 契约检查默认覆盖 board@5 并纳入持续集成（覆盖场景：062-US3-AS2）｜证据：check_contracts.py 默认输出三个契约均 OK；.github/workflows/ci.yml 后端 job 增加「契约结构与漂移」步骤，前端 job 增加「前端单测」
- [x] T008 新增契约、模板、库三方比对命令（覆盖场景：062-US3-AS3）｜证据：backend/scripts/check_contract_drift.py；带 --db 实测检出 7 个项目缺 run.验证方式（模板有、库缺）并退出 1，项目自有字段「版本类型」只提示不失败
- [x] T009 更新旧口径断言并补模板与漂移测试（覆盖场景：062-US2-AS1、062-US3-AS3）｜证据：test_template_dep05 改 board@5 基准与字段数；test_contract_046 断言改 relation；新增 test_contract_drift_062.py 三个用例；全量 pytest 520 passed
