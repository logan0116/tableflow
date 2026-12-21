# 实现计划：135 自动化可移植与证据自足

- **需求**：149-AR
- **规格**：`specs/149-flow-validation-portable/spec.md`
- **基线修订**：首次

## 实现项

### US1 可入库验证程序与现场生成自足证据（P0）

- 覆盖场景：149-US1-AS1、149-US1-AS2、149-US1-AS3
- 实现要点：将 135 完整业务闭环验证程序迁入可入库正式源码目录 `backend/scripts/validate_business_flow_135.py`（不位于 `.gitignore` 的 `release/`），保留原历史 release 脚本/报告/证据原件只读不删改；程序从自身路径定位仓库 `backend/src` 与 `data`，不依赖 release 忽略目录/历史 evidence、无硬编码本机绝对路径；全部业务数据、临时 SQLite、环回 uvicorn、失败现场 `failed-blank.db/server.log`、`evidence.json`、checklists 与 Markdown 报告均由本次运行在可配置临时目录现场生成；默认未传 `--out` 时使用临时目录避免污染历史；`--report` 可配置，缺失失败证据时报告明确说明不崩溃。
- 迁入/同步文件：`backend/scripts/validate_business_flow_135.py`、`backend/tests/test_business_flow_validation_135.py`（入口路径同步为新路径）、`backend/tests/test_flow_validation_portable_149.py`、`specs/149-flow-validation-portable/plan.md`、`tasks.md`。
- 验证方式：`backend/tests/test_flow_validation_portable_149.py`、`backend/tests/test_business_flow_validation_135.py`。

### US2 历史证据独立只读核验、干净副本门槛与对象状态/完成率断言（P0）

- 覆盖场景：149-US2-AS1、149-US2-AS2、149-US2-AS3
- 实现要点：新增独立历史交付证据核验入口 `backend/scripts/verify_historical_delivery_evidence.py`：只读扫描历史报告/`evidence.json`/`checks.json`，校验存在性、字段与 SHA256 摘要并如实报告 `ok/mismatch/skipped`，原文件与摘要不改写；无历史材料时返回 `skipped` 退出码 0 不阻断核心回归；新增 `backend/tests/test_historical_delivery_evidence_149.py` 覆盖只读保留原件、缺失跳过、内容不一致报告。135 验证程序保留并通过真实受管 HTTP 接口逐项写入回读 10 个对象真实测试结论（8 passed/2 failed）及四阶段原计划/开发完成/测试通过/有效交付范围/目标版本自身状态断言，状态错误注入（`--inject-wrong-status`）与完成率错误注入（`--inject-wrong-ratio`）可失败定位，无旁路改库；检查清单 fixed/not_reproduced/pending_confirmation 结构化字段完整且仅引用本次现场生成或可入库正式文件；干净源码副本测试仅复制 Git tracked/untracked nonignored 文件、无 `release/` 目录，验证成功流程 exit 0、失败注入流程 exit 1（48/49、失败现场保留）及干净副本历史核验跳过。
- 验证方式：`backend/tests/test_flow_validation_portable_149.py`、`backend/tests/test_historical_delivery_evidence_149.py`、`backend/tests/test_business_flow_validation_135.py`、后端全量/静态/前端检查。

## 验证

- 单测范围：`backend/tests/test_flow_validation_portable_149.py`、`backend/tests/test_historical_delivery_evidence_149.py`、`backend/tests/test_business_flow_validation_135.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（后端全量 970 passed）
