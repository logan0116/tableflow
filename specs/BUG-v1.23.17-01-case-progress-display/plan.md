# 缺陷修复计划：二灯完成后版本“用例”列正确计数

- **缺陷编号**：`BUG-v1.23.17-01`
- **修复版本**：`v1.23.19`（纯缺陷修复版，不挂独立需求）
- **规格**：`specs/BUG-v1.23.17-01-case-progress-display/spec.md`
- **生成时间**：2026-12-21
- **基线修订**：首次

## 修复策略

- **根因确认**：`ver.用例总数`/`completed`/`用例是否完成` 按契约统计执行记录 `ver.测试用例`（run），二灯 `tf-test-plan` 按 087/116 只写设计清单 `ver.用例清单` 不生成 run，因此二灯 done 且清单 N 条时接口/界面仍显示 `0/0`。后端 run 口径字段是真实执行事实，不放宽或伪造数据/门禁。
- **展示修复**：前端新增纯展示模块 `frontend/src/case-progress.ts`，以 `ver.用例清单` 条数作为“已设计 N 条”，以现有 run 派生字段 `用例总数`/`已完成用例数` 作为执行进度：
  - 二灯 done/清单 N>0 且无 run：显示 `已设计 N 条 · 已执行 0 条`，不再显示 `0/0`；
  - 有 run：显示 `已设计 N 条 · 已执行 M/N`（清单缺失时显示 `已执行 M/N`），完成/总数与 `run.state=done` 一致，`用例是否完成` 仍取后端原值；
  - 空清单/空 run：保持既有 `0/0` 空集语义；旧契约/迁移缺 `用例清单` 字段时安全退化；
  - 统一接入 `VersionManagement.tsx`（版本管理“用例”列）、`VersionModal.tsx`（版本详情测试用例）与 `DataTable.tsx`（通用版本表 ver-case 分组）。
- **边界保持**：不改后端业务数据、计算规则、契约/模板/迁移、API、权限、⑤⑥/发布/关闭/缺陷/顺延门禁；不补写 run、不伪造 done；历史版本仅通过只读字段 + 前端展示修复，无需重写数据；后端仅新增字段口径/门禁/只读/历史兼容回归测试，不改变既有行为。
- **证据**：后端 `backend/tests/test_case_progress_bug_12317.py`；前端 `frontend/tests/case-progress.test.ts`、`frontend/tests/case-progress.test.ts` 源文件结构断言；全量/静态/前端测试构建结果见 `tasks.md` 与本版本回执。

## 验证

- 单测范围：`backend/tests/test_case_progress_bug_12317.py`、`frontend/tests/case-progress.test.ts`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`；ruff/契约/漂移/规则/技能字段检查
- 结论：通过（后端全量 972 passed；前端 45 passed + build）
