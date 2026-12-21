# 任务清单：版本 alive 状态与单活版本挂载约束

- **需求**：133-AR
- **规格**：`specs/133-multi-active-version-ownership/spec.md`
- **计划**：`specs/133-multi-active-version-ownership/plan.md`

- [x] T001 增加 board@8 alive 布尔字段与运行时类型支持，建版默认 true 且系统维护不可直改（覆盖场景：133-US1-AS1、133-US1-AS2）｜证据：data/template_board8.py、docs/rules/contracts/board@8.yaml、backend/src/tableflow/write_service.py、backend/src/tableflow/version_alive.py
- [x] T002 实现⑥终态/released/dropped 同事务 alive=false 与既有项目幂等补齐/回填/迁移回退（覆盖场景：133-US1-AS2、133-US1-AS3、133-US1-AS4）｜证据：backend/src/tableflow/write_service.py、backend/src/tableflow/bootstrap.py、backend/src/tableflow/project_migration.py、backend/tests/test_version_alive_remount_133.py
- [x] T003 实现单活范围挂载冲突校验、历史重复挂载保留与建版/追加/顺延拒绝零写入（覆盖场景：133-US2-AS1、133-US2-AS4）｜证据：backend/src/tableflow/version_alive.py、backend/src/tableflow/version_create.py、backend/src/tableflow/version_scope.py、backend/src/tableflow/carry_flow.py
- [x] T004 实现显式 version.remount 入口、权限/源目标窗口/幂等/无自动挂载与 132 原子事务复用（覆盖场景：133-US2-AS2、133-US2-AS3）｜证据：backend/src/tableflow/carry_flow.py、backend/src/tableflow/app.py、backend/src/tableflow/identity.py、backend/src/tableflow/contract_binding.py
- [x] T005 补齐 alive/回填/单活/remount 回归，同步规则与技能文档并跑通全量检查｜证据：backend/tests/test_version_alive_remount_133.py 5 passed；backend/.venv/bin/python -m pytest -q 全量通过（913 passed）；ruff/契约/漂移/规则/技能字段检查通过
- [x] T006 修复 BUG-v1.23.6-01（v1.23.7 修复版）：顺延入口单活冲突校验不再排除源版本，跨 alive 版本顺延同一对象 409 零写入；补回归并跑通全量｜证据：backend/src/tableflow/carry_flow.py；backend/tests/test_version_alive_remount_133.py 新增 test_133_cross_alive_carryover_is_rejected_zero_write；backend/.venv/bin/python -m pytest -q 全量通过（917 passed）；ruff/契约/漂移/规则/技能字段检查通过
- [x] T007 按 v1.23.7 第二灯 14 条新清单（133-AR-C01~C08 + BUG-v1.23.6-01-C01~C06）复核并补齐本地回归证据：三类对象跨 alive 拒绝、源 alive=false 合法顺延幂等、目标 alive=false/非 planned 拒绝、历史重复冲突全列出、非范围引用/同版幂等/已闭环边界｜证据：backend/tests/test_version_alive_remount_133.py 8 passed（含 test_133_bug_v1236_01_all_types_and_target_terminal_rejections、test_133_bug_v1236_01_duplicate_versions_non_scope_and_closed_carryover）；backend/.venv/bin/python -m pytest -q 全量通过（917 passed）；ruff/契约/漂移/规则/技能字段检查通过
