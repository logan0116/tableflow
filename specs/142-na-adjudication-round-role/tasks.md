# 任务清单：测试状态 na 当轮裁决有效性与角色归属

- **需求**：142-AR
- **规格**：`specs/142-na-adjudication-round-role/spec.md`
- **计划**：`specs/142-na-adjudication-round-role/plan.md`

- [x] T001 实现 na 裁决当轮状态跟踪与写入校验：首次进入必须当轮三字段，离开 na 上一轮失效，重新进入仅状态/旧字段拒绝，新当轮三字段成功；保留历史字段与业务变更（覆盖场景：142-US1-AS1、142-US1-AS2、142-US1-AS3）｜证据：backend/src/tableflow/db.py、backend/src/tableflow/dual_state.py、backend/src/tableflow/write_service.py、backend/tests/test_na_adjudication_round_role_142.py
- [x] T002 校验裁决三字段仅测试角色可写，开发 Agent 仅改裁决字段/测试状态一律 403 零写入；测试 Agent 校验当前测试责任（兼容无责任记录的历史/迁移项目）（覆盖场景：142-US2-AS1、142-US2-AS2）｜证据：backend/src/tableflow/dual_state.py、backend/src/tableflow/identity.py、backend/tests/test_na_adjudication_round_role_142.py、backend/tests/test_na_adjudication_124.py
- [x] T003 ⑥/发布预检/正式发布/普通关闭统一按当轮有效 na 判定；覆盖三类对象、迁移 na 兼容、passed/failed 正常流转与历史证据保留（覆盖场景：142-US2-AS3）｜证据：backend/tests/test_na_adjudication_round_role_142.py、backend/tests/test_na_adjudication_124.py
- [x] T004 完成相关回归、后端全量、前端测试构建与静态契约检查｜证据：backend/.venv/bin/python -m pytest -q（936 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过
