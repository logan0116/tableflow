# 实现计划：空白项目完整业务闭环验证与最终交付报告

- **需求**：135-AR
- **规格**：`specs/135-business-flow-validation/spec.md`
- **基线修订**：首次

## 实现项

### US1 空白项目全业务闭环可自动复验（P1）

- 覆盖场景：135-US1-AS1、135-US1-AS2、135-US1-AS3、135-US1-AS4
- 实现要点：在 `134-AR` 代码落地并回归后新增 `release/_ops-8090-tableflow2-v1238/validate_business_flow_135.py`：以临时空白 SQLite + 本机环回 uvicorn 启动成品服务，走正式 identity init 创建六张业务表/双 Agent/独立 Key/就绪检查；开发/测试 Agent 各自 Key 接入并验证角色隔离；登记 10 条需求、创建用例、建版并推进①②③④⑤⑥；④前测试追加用例触发服务端自动退③④；⑤执行 9 pass/2 fail、⑥failed 保留失败历史并登记 BUG-FLOW-01；显式 `version.remount` 承接 REQ-09/REQ-10 到 v1.1.0，回读源计划 10 项/完成率 8/10、目标返工完成后源历史仍 8/10、目标 2/2、缺陷首次发现/解决版本保留；发布预检检查且不实际发布。脚本支持 `--inject-fail-step` 做失败即停、保留失败现场与证据，输出 `evidence.json`（脱敏）并扫描敏感凭据。
- 影响面：`release/_ops-8090-tableflow2-v1238/validate_business_flow_135.py`、`backend/tests/test_business_flow_validation_135.py`。
- 验证方式：执行 135 脚本成功链路（89/89）与失败注入链路（48/49 停在注入步骤）、`backend/tests/test_business_flow_validation_135.py`、全量测试。

### US2 报告可复验、角色证据分离且边界受控（P1）

- 覆盖场景：135-US2-AS1、135-US2-AS2、135-US2-AS3、135-US2-AS4
- 实现要点：生成最终交付报告 `release/_ops-8090-tableflow2-v1238/flow-validation-report.md`，记录环境/源码指纹/脚本与证据摘要、复跑与失败注入命令、逐步骤断言位置、已修复/未复现/待确认清单、已知限制与未验证项；本地自动化回归与测试 Agent 独立验收按主体/入口/状态分开，明确独立验收“未验证/待测试 Agent 验收”；不访问协调端/生产/8091/155，不发布、不部署、不直写业务库，证据与日志不含 Key/口令。
- 影响面：`release/_ops-8090-tableflow2-v1238/flow-validation-report.md`、`flow-evidence/evidence.json`、`flow-failure-evidence/evidence.json`、规则/技能说明。
- 验证方式：`backend/tests/test_business_flow_validation_135.py`、证据脱敏扫描、规则/契约/漂移检查与全量测试。

## 验证

- 单测范围：`backend/tests/test_business_flow_validation_135.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

## v1.23.9 修复项（BUG-v1.23.8-01 / BUG-v1.23.8-02）

- 覆盖缺陷：`BUG-v1.23.8-01`（135-AR-C05 逐步骤省略 expected/actual）、`BUG-v1.23.8-02`（135-AR-C07 三类发现清单缺结构化字段）。
- 实现要点：新增 `release/_ops-8090-tableflow2-v1239/validate_business_flow_135.py` 修复版脚本；`Flow.step/expect` 强制输出 `name/ok/expected/actual/detail` 五字段并为所有步骤显式提供期望/实际值；新增 `step_fields` 完整性自检；三类发现清单（fixed/not_reproduced/pending_confirmation）改为结构化字段并逐项提供复现步骤/根因/影响面/修复前后证据/回归结果、尝试步骤/尝试结果/限制/证据、待确认事项/影响面/当前状态/未验证说明/复验方式；报告由 evidence 数据与失败链路证据自动生成，逐步骤表、声明、计数、脚本/证据 SHA256、源码指纹与 evidence 对齐；保留 v1.23.8 脚本/报告/证据与历史失败记录不删除、不改写。
- 验证方式：成功链路 89/89 五字段完整、失败注入 48/49 五字段完整且失败现场保留、按报告命令干净临时环境复跑；`backend/tests/test_business_flow_validation_135.py` 断言通过；全量回归与静态检查通过。
