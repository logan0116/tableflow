# 任务清单：顺延/重挂载记录在目标解除挂载后永久失效

- **需求**：141-AR
- **规格**：`specs/141-carryover-unlink-invalidation/spec.md`
- **计划**：`specs/141-carryover-unlink-invalidation/plan.md`

- [x] T001 目标版本经受管范围移除（unlink/cleanup/受管移除）时持久将对应 active carry-over/remount 账本标记 stale 并保留历史字段（覆盖场景：141-US1-AS1、141-US2-AS1）｜证据：backend/src/tableflow/write_service.py、backend/tests/test_carryover_unlink_invalidation_141.py
- [x] T002 顺延有效性判定识别目标解除与记录失效，不凭当前状态/当前挂载自动复活旧记录；重新挂回通过显式 carry-over/remount 生成新 active 记录并保留旧 stale 记录（覆盖场景：141-US1-AS2、141-US1-AS3、141-US2-AS3）｜证据：backend/src/tableflow/carry_flow.py、backend/tests/test_carryover_unlink_invalidation_141.py
- [x] T003 ⑥测试验收/发布预检/正式发布/普通关闭统一按有效账本判定，stale 一致拒绝；有效重复请求幂等不重复写账本/代次（覆盖场景：141-US2-AS1、141-US2-AS2）｜证据：backend/tests/test_carryover_unlink_invalidation_141.py、backend/tests/test_carryover_closure_119_120.py、132/133/134 回归
- [x] T004 完成相关回归、后端全量、前端测试构建与静态契约检查（覆盖场景：141-US2-AS3）｜证据：backend/.venv/bin/python -m pytest -q（936 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过
