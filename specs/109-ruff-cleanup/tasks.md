# 任务清单：清理后端全仓库 ruff 存量告警

- **需求**：109-AR
- **规格**：`specs/109-ruff-cleanup/spec.md`
- **计划**：`specs/109-ruff-cleanup/plan.md`

- [x] T001 实现 US1 后端 ruff 告警清零（覆盖场景：109-US1-AS1、109-US1-AS2、109-US1-AS3、109-US1-AS4）｜证据：cd backend && .venv/bin/ruff check . -> All checks passed
- [x] T002 实现 US2 清理不改变业务行为并保持质量门禁通过（覆盖场景：109-US2-AS1、109-US2-AS2、109-US2-AS3）｜证据：全量测试 825 passed；五类检查全部通过
- [x] T003 记录清理前后基线｜证据：清理前 Found 80 errors，清理后 0 errors
- [x] T004 更新文档与契约引用（如涉及）｜证据：specs/109-ruff-cleanup/plan.md
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q：825 passed
