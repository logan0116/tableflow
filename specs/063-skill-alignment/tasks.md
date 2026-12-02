# 任务清单：技能与现行口径对齐

- **需求**：063-AR
- **规格**：`specs/063-skill-alignment/spec.md`
- **计划**：`specs/063-skill-alignment/plan.md`
- **生成时间**：2026-12-02
- **生成者**：lead

- [x] T001 发布判定读本版发现数并按其复算结论（覆盖场景：063-US1-AS1、063-US1-AS2）｜证据：tf-release-status 实测 v1.5.3 输出「可发布，六节点全部 done 且本版发现数为 0」，v0.9.0 输出「不可发布，本版发现 33 条缺陷：按 057 口径本版不发布」
- [x] T002 发现数字段缺失或为空时给出明确警示（覆盖场景：063-US1-AS3）｜证据：tf_release_status.py 中 found_raw is None 分支写 check「本版发现数可读」为 False 并提示「按未迁移处理，发布条件退化为仅六节点」
- [x] T003 发布技能说明与输出示例同步到新口径（覆盖场景：063-US1-AS1）｜证据：SKILL.md 的 description、判定字段、口径段、输出示例均改为 and(六节点全部 done, 本版发现数 == 0)，grep 无旧公式
- [x] T004 测试验收登记缺陷按发现版本字段类型写数组或文本（覆盖场景：063-US2-AS1、063-US2-AS2）｜证据：tf_test_check.py 读字段 type，relation 写 [version]、text 写 version；后端 write_service.py 要求 relation 为字符串数组
- [x] T005 测试验收报告输出本版发现数与发布条件复算（覆盖场景：063-US2-AS3）｜证据：gate 报告新增 found_count、recomputed_release_gate 与「测试验收 done 不等于可发布」说明
- [x] T006 测试验收说明改为只用例阻断、写作用域含缺陷（覆盖场景：063-US3-AS1）｜证据：SKILL.md 判定表把缺陷与变更单标为旁证，写作用域改为「版本管理 + 缺陷」，删除「技能只读」
- [x] T007 测试设计提示改「关联用例」，字段缺失报错（覆盖场景：063-US3-AS2）｜证据：tf_test_plan.py 失败提示改为「请先给缺陷补『关联用例』」，字段缺失 raise SkillFailure 而非静默 return
- [x] T008 开发验收说明补判据清单与读表范围（覆盖场景：063-US3-AS3）｜证据：SKILL.md 新增判据清单七项（八阶段、三份产物、任务证据、结构下限、依赖需求、缺陷状态、测试版本号），表作用域补读依赖需求与缺陷
- [x] T009 实测发布判定两向结论并提交（覆盖场景：063-US1-AS1、063-US1-AS2）｜证据：v1.5.3 与 v0.9.0 两次实测输出见 T001；代码提交随 v1.5.4 发布
