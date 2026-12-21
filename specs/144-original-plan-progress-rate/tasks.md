# 任务清单：原计划完成率与重挂载解耦及 135 验证修复

- **需求**：144-AR
- **规格**：`specs/144-original-plan-progress-rate/spec.md`
- **计划**：`specs/144-original-plan-progress-rate/plan.md`

- [x] T001 原计划分母始终保留成员，原计划完成率按真实测试结论/passed 与开发兜底计算，failed/na 不计入；源版本使用顺延/重挂载账本来源快照保持目标完成后历史 8/10（覆盖场景：144-US1-AS1、144-US1-AS2）｜证据：data/template_board8.py、backend/src/tableflow/calculation.py、backend/tests/test_original_plan_progress_144.py
- [x] T002 区分开发完成、测试通过、原计划完成率与有效交付范围；覆盖独立需求/依赖需求/缺陷及迁移项目（迁移同步 progress 口径并重算、身份恢复重算），保留发布/关闭/顺延账本门禁（覆盖场景：144-US1-AS3、144-US2-AS1）｜证据：data/template_board8.py、backend/src/tableflow/calculation.py、backend/src/tableflow/project_migration.py、backend/src/tableflow/identity.py、backend/tests/test_original_plan_progress_144.py、backend/tests/test_carryover_delivery_gates_131.py、backend/tests/test_carryover_unlink_invalidation_141.py
- [x] T003 修复 135 自动化脚本：真实受管接口逐项写入回读 10 项测试结论（8 passed/2 failed），四阶段逐项断言源原计划 10 项/8/10、开发完成/测试通过/有效范围及目标自身状态，并支持状态/完成率错误注入失败定位（覆盖场景：144-US2-AS2、144-US2-AS3）｜证据：release/_ops-8090-tableflow2-v1239/validate_business_flow_135.py、backend/tests/test_business_flow_validation_135.py
- [x] T004 运行相关回归、后端全量、前端测试构建与静态契约检查（覆盖场景：144-US2-AS3）｜证据：backend/.venv/bin/python -m pytest -q（952 passed）；135 成功 113/113、失败注入 48/49、状态/完成率注入失败定位；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过
