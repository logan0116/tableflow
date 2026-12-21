# 任务清单：已闭合版本普通行写范围保护

- **需求**：139-AR
- **规格**：`specs/139-version-scope-write-guard/spec.md`
- **计划**：`specs/139-version-scope-write-guard/plan.md`

- [x] T001 将普通行写范围保护改为任意范围字段变化均拒绝（新增/删除/清空/替换/重排），无变化幂等不误报，批量写复用并整批回滚（覆盖场景：139-US1-AS1、139-US1-AS2、139-US2-AS1）｜证据：backend/src/tableflow/write_service.py；backend/tests/test_scope_write_guard_139.py
- [x] T002 保留受管领域命令合法路径，新增受管 cleanup 入口并更新 tf-lifecycle，仅允许摘除跨版本重复挂载且不退灯（覆盖场景：139-US1-AS3、139-US2-AS3）｜证据：backend/src/tableflow/lifecycle_flow.py、backend/src/tableflow/app.py、skills/tf-lifecycle/scripts/tf_lifecycle.py、backend/tests/test_scope_write_guard_139.py
- [x] T003 验证拒绝后范围/灯位/清单/run/完成率/发布预检/write_epoch/业务变更/审计不变，失败审计脱敏并覆盖三类范围字段（覆盖场景：139-US2-AS1、139-US2-AS2）｜证据：backend/tests/test_scope_write_guard_139.py（3 passed，含单行/批量/三类对象/合法命令/cleanup）
- [x] T004 运行相关回归、后端全量、前端测试构建与静态契约检查（覆盖场景：139-US2-AS3）｜证据：backend/.venv/bin/python -m pytest -q（930 passed）；相关 084/119/125/131/132/133/134/清理技能回归通过；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过
