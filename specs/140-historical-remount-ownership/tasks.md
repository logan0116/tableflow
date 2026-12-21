# 任务清单：建版/范围追加统一历史对象重挂载归属与账本

- **需求**：140-AR
- **规格**：`specs/140-historical-remount-ownership/spec.md`
- **计划**：`specs/140-historical-remount-ownership/plan.md`

- [x] T001 实现历史范围成员扫描与普通建版/范围追加守卫：未通过对象拒绝普通入口并提示显式重挂载/顺延，已完成对象拒绝重复挂载/重复计入交付（覆盖场景：140-US1-AS1、140-US1-AS2、140-US1-AS3）｜证据：backend/src/tableflow/version_alive.py、backend/src/tableflow/version_create.py、backend/src/tableflow/version_scope.py、backend/tests/test_historical_remount_ownership_140.py
- [x] T002 显式 remount/carry-over 三类对象完整账本、目标退灯/重算/代次/审计、幂等及源 8/10 历史保持（覆盖场景：140-US1-AS2）｜证据：backend/tests/test_historical_remount_ownership_140.py；既有 carry_over 131/132/133/134 回归通过
- [x] T003 保留全新对象首次挂载、历史缺陷首次发现关系正常修复版关联、混合非法请求零写入（覆盖场景：140-US2-AS1、140-US2-AS2）｜证据：backend/tests/test_historical_remount_ownership_140.py、backend/tests/test_carryover_target_window_134.py
- [x] T004 按新口径修正 133/128 冲突旧断言并完成相关回归、全量、静态检查（覆盖场景：140-US2-AS3）｜证据：backend/tests/test_version_alive_remount_133.py、backend/tests/test_identity_scope_128.py、backend/.venv/bin/python -m pytest -q（930 passed）；ruff/契约/漂移/规则/技能字段检查通过
