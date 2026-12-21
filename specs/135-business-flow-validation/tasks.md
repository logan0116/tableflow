# 任务清单：空白项目完整业务闭环验证与最终交付报告

- **需求**：135-AR
- **规格**：`specs/135-business-flow-validation/spec.md`
- **计划**：`specs/135-business-flow-validation/plan.md`

- [x] T001 实现真正空白项目闭环自动化：初始化/双Agent独立接入/登记10需求/建版/①②③④⑤⑥/④前追加用例退灯（覆盖场景：135-US1-AS1、135-US1-AS2）｜证据：release/_ops-8090-tableflow2-v1238/validate_business_flow_135.py、release/_ops-8090-tableflow2-v1238/flow-evidence/evidence.json
- [x] T002 覆盖测试失败返工、缺陷登记、显式 remount 承接、源8/10与目标2/2历史回看、发布预检不实际发布（覆盖场景：135-US1-AS3）｜证据：release/_ops-8090-tableflow2-v1238/flow-evidence/evidence.json（89/89 步骤通过）
- [x] T003 实现失败即停/现场保留/失败注入验证与证据脱敏扫描，形成已修复/未复现/待确认清单（覆盖场景：135-US1-AS4、135-US2-AS3）｜证据：release/_ops-8090-tableflow2-v1238/flow-failure-evidence/evidence.json（48/49，失败步骤 测试阶段 materialize run）、backend/tests/test_business_flow_validation_135.py 2 passed
- [x] T004 输出可复验最终交付报告，分离本地自动化回归与测试 Agent 独立验收，明确未验证项与环境边界（覆盖场景：135-US2-AS1、135-US2-AS2、135-US2-AS4）｜证据：release/_ops-8090-tableflow2-v1238/flow-validation-report.md、backend/tests/test_business_flow_validation_135.py
- [x] T005 同步 134/135 规则/技能说明并跑通相关回归、全量测试、静态契约检查与前端检查｜证据：backend/.venv/bin/python -m pytest -q 全量通过（924 passed）；前端 npm test 36 passed + build 通过；ruff/契约/漂移/规则/技能字段检查通过
- [x] T006 修复 BUG-v1.23.8-01：成功与失败注入链路全部步骤补齐 name/ok/expected/actual/detail 五字段真实值，报告声明/计数/脚本与证据 SHA256/源码指纹与 evidence 对齐；保留 v1.23.8 历史失败证据｜证据：release/_ops-8090-tableflow2-v1239/validate_business_flow_135.py；flow-evidence/evidence.json（89/89，五字段 89/89）；flow-failure-evidence/evidence.json（48/49，五字段 49/49）；flow-validation-report.md；backend/tests/test_business_flow_validation_135.py 断言通过
- [x] T007 修复 BUG-v1.23.8-02：已修复/未复现/待确认三类清单补齐复现步骤/根因/影响面/修复前后证据/回归结果、尝试步骤/尝试结果/限制/证据、待确认事项/影响面/当前状态/未验证说明/复验方式等结构化字段，报告与 evidence 逐项对齐且不伪造历史/不删失败证据｜证据：release/_ops-8090-tableflow2-v1239/flow-evidence/evidence.json；flow-validation-report.md；backend/tests/test_business_flow_validation_135.py；134/133 回归 15 passed；全量 924 passed
