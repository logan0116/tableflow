# 任务清单：二灯完成后版本“用例”列正确计数

- **缺陷编号**：`BUG-v1.23.17-01`
- **修复版本**：`v1.23.19`
- **规格**：`specs/BUG-v1.23.17-01-case-progress-display/spec.md`
- **计划**：`specs/BUG-v1.23.17-01-case-progress-display/plan.md`

- [x] T001 复核根因并保持后端 run 派生字段/契约/计算/API/权限/门禁不变，确认二灯只写用例清单不生成 run（覆盖：BUG-v1.23.17-01-C01、C04）｜证据：backend/tests/test_case_progress_bug_12317.py、specs/BUG-v1.23.17-01-case-progress-display/spec.md
- [x] T002 前端新增设计清单/执行进度分离展示逻辑并接入版本管理“用例”列、版本详情、通用版本表：清单 N 无 run 显示“已设计 N 条 · 已执行 0 条”不显示 0/0；有 run 显示“已设计 N 条 · 已执行 M/N”；空清单/空 run 保持 0/0；旧契约缺字段兼容（覆盖：BUG-v1.23.17-01-C01、C02、C03、C05）｜证据：frontend/src/case-progress.ts、frontend/src/components/VersionManagement.tsx、frontend/src/components/VersionModal.tsx、frontend/src/components/DataTable.tsx、frontend/tests/case-progress.test.ts
- [x] T003 新增后端字段口径/门禁/只读历史回归：二灯清单 N 无 run 字段仍按 run 空集 0/0/true 且只读无写/审计/代次变化；materialize 后部分/全部 run done 字段 M/N 正确、用例是否完成随 actual done 变化；无 run/部分 run 推进⑤被既有门禁拒绝，不自动补写 run、不伪造 done 或放宽⑤⑥/发布/关闭门禁（覆盖：BUG-v1.23.17-01-C02、C03、C04、C05）｜证据：backend/tests/test_case_progress_bug_12317.py
- [x] T004 运行相关 097/116/130/131/143/146 等既有回归、后端全量、ruff、契约/漂移/规则/技能字段检查与前端测试构建，核对 BUG-v1.23.17-01 关联用例包含 C01~C06 且来源一致，证据脱敏无删弱断言（覆盖：BUG-v1.23.17-01-C05、C06）｜证据：backend/.venv/bin/python -m pytest -q（972 passed）；前端 45 passed + build；ruff/契约/漂移/规则/技能字段检查通过；看板关联用例回读
