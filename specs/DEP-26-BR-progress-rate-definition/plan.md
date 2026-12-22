# 实现计划：DEP-26-BR

- **需求**：DEP-26-BR
- **规格**：`specs/DEP-26-BR-progress-rate-definition/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 四类完成率/通过率指标口径分离且准确（P0）

- 覆盖场景：DEP-US1-AS1、DEP-US1-AS2、DEP-US1-AS3、DEP-US1-AS4
- 实现要点：四类指标口径分离与计算实现：calculation._progress_completed 仅真实 test passed 计入、取消开发 done 兜底，来源版本取首次重挂快照；progress.version_progress/project_progress 读取既有业务行/字段/账本输出开发完成率、测试通过率、原计划完成率、有效交付范围完成率与计数；路由 /api/projects/.../progress 及版本详情展示，不新增业务字段/表/第二数据源
- 影响面：calculation.py / progress.py / app.py / frontend VersionModal.tsx / rules & docs / skills
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_progress_rates_dep26.py` 与业务读取/管理接口断言；全量/静态/前端检查。

### US2 有效 na、测试未开始与各测试状态的显示/判定语义（P0）

- 覆盖场景：DEP-US2-AS1、DEP-US2-AS2、DEP-US2-AS3、DEP-US2-AS4
- 实现要点：有效 na、测试未开始/混合状态与空计划/已知缺陷：progress._build_scope_metrics 单列有效/无效/历史映射 na 且不计通过/完成；按测试阶段/真实结论判断未开始并显示未开始/0；failed 保留分母、pending/doing 不补算；空计划 0/0 安全；已知缺陷/run 指标保持既有口径
- 影响面：calculation.py / progress.py / app.py / frontend VersionModal.tsx / rules & docs / skills
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_progress_rates_dep26.py` 与业务读取/管理接口断言；全量/静态/前端检查。

### US3 跨版本重挂历史快照、规则/规格/实现/技能/测试统一与兼容（P1）

- 覆盖场景：DEP-US3-AS1、DEP-US3-AS2、DEP-US3-AS3、DEP-US3-AS4
- 实现要点：跨版本首次快照、旧契约兼容、规则/规格/技能/测试统一：calculation._active_carry_progress_snapshot 取首次快照；旧契约只读兼容；修订 R-SCHEMA-004、board@8 契约说明、144-AR 规格、tf-lifecycle/tf-dev-plan 技能与测试；保留 144/131/132/147/117/142 与门禁回归，不修改 v1.23.29 用例/第二灯清单
- 影响面：calculation.py / progress.py / app.py / frontend VersionModal.tsx / rules & docs / skills
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_progress_rates_dep26.py` 与业务读取/管理接口断言；全量/静态/前端检查。

## 验证

- 单测范围：`backend/tests/test_progress_rates_dep26.py`、相关既有回归（见 tasks.md）及后端全量 pytest。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`npx tsc --noEmit && npm test -- --run && npm run build`；ruff 与契约/漂移/技能字段/规则/规则文档检查。
- 结论：实现与自动化回归通过；证据区分开发自动化与后续测试 Agent 独立验收。
