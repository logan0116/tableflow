# 任务清单：135 自动化可移植与证据自足

- **需求**：149-AR
- **规格**：`specs/149-flow-validation-portable/spec.md`
- **计划**：`specs/149-flow-validation-portable/plan.md`

- [x] T001 将 135 完整业务闭环验证程序迁入可入库正式源码目录并移除 release 忽略目录/历史 evidence 依赖；同步测试入口与文档引用，历史 release 原件保留只读（覆盖场景：149-US1-AS1）｜证据：backend/scripts/validate_business_flow_135.py、backend/tests/test_business_flow_validation_135.py、backend/tests/test_flow_validation_portable_149.py
- [x] T002 现场生成全部数据/SQLite/环回服务/失败现场/evidence/checklists/报告，支持可配置 --out/--report，缺失失败证据报告明确说明不崩溃；检查清单只引用本次现场生成或可入库正式文件且五字段完整脱敏（覆盖场景：149-US1-AS2）｜证据：backend/scripts/validate_business_flow_135.py、backend/tests/test_flow_validation_portable_149.py
- [x] T003 新增独立历史交付证据只读核验入口：存在时不改写原件核验摘要/字段，缺失时明确 skipped 不阻断核心回归，不一致如实报告（覆盖场景：149-US1-AS3）｜证据：backend/scripts/verify_historical_delivery_evidence.py、backend/tests/test_historical_delivery_evidence_149.py
- [x] T004 干净源码副本（无 release/历史材料）成功流程 exit 0 与失败注入 exit 1/48-49 步/failed-blank.db/server.log 全部通过，无历史材料依赖（覆盖场景：149-US2-AS1）｜证据：backend/tests/test_flow_validation_portable_149.py
- [x] T005 保留并验证真实受管 HTTP 逐项 10 对象测试结论（8 passed/2 failed）、四阶段对象状态/完成率（原计划 10 项 8/10、开发完成 10/10、测试通过 8/10、有效范围 10-9-8-8、目标状态）断言及状态/完成率错误注入失败定位（覆盖场景：149-US2-AS2）｜证据：backend/scripts/validate_business_flow_135.py、backend/tests/test_flow_validation_portable_149.py、backend/tests/test_business_flow_validation_135.py
- [x] T006 运行 135/149 回归、后端全量、ruff、契约/漂移/规则/技能字段检查与前端测试构建，确认无删减校验、无历史改写（覆盖场景：149-US2-AS3）｜证据：backend/.venv/bin/python -m pytest -q（970 passed）；ruff/契约/漂移/规则/技能字段检查通过；前端 41 passed + build 通过
