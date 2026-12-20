# 任务清单：开发/测试双验收状态流转与门禁

- **需求**：118-AR
- **规格**：`specs/118-dual-acceptance-gates/spec.md`
- **计划**：`specs/118-dual-acceptance-gates/plan.md`

- [x] T001 实现 US1 开发/测试双状态权限与流转（覆盖场景：118-US1-AS1、118-US1-AS2、118-US1-AS3、118-US1-AS4）｜证据：backend/src/tableflow/dual_state.py、backend/src/tableflow/identity.py
- [x] T002 实现 US2 六灯与发布门禁适配（覆盖场景：118-US2-AS1、118-US2-AS2、118-US2-AS3、118-US2-AS4）｜证据：backend/src/tableflow/dual_state.py、backend/src/tableflow/version_release.py
- [x] T003 补齐双状态权限/门禁/发布回归测试｜证据：backend/tests/test_dual_state_117_118.py 4 passed
- [x] T004 更新契约/协议说明并验证旧契约兼容｜证据：docs/rules/contracts/board@8.yaml、docs/rules/contracts/protocol@5.md、全量 853 passed
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（853 passed）
