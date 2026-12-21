# 实现计划：过期顺延识别与重新顺延

- **需求**：125-AR
- **规格**：`specs/125-carryover-staleness/spec.md`
- **基线修订**：首次

## 实现项

### US1 顺延记录识别不同轮次业务状态变化（P1）

- 覆盖场景：125-US1-AS1、125-US1-AS2、125-US1-AS3、125-US1-AS4
- 实现要点：`version_carryovers` 新增 `source_state_revision` 保存开发/测试状态变更记录最新标识（业务状态轮次快照）；`carry_flow.object_state_revision` 与 `valid_carryover_source` 要求当前轮次、状态、原因与目标版本有效且仍挂载对象全部匹配；轮次变化后旧记录失效，显式重新顺延建立新快照记录并保留旧记录历史（标记 stale），旧记录不可复用。
- 影响面：`backend/src/tableflow/db.py`、`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/dual_state.py`。
- 验证方式：`backend/tests/test_carryover_staleness_125.py`、`backend/tests/test_carryover_closure_119_120.py`、全量测试。

### US2 重复/多次顺延与目标失效一致处理（P1）

- 覆盖场景：125-US2-AS1、125-US2-AS2、125-US2-AS3、125-US2-AS4
- 实现要点：有效相同顺延请求幂等返回已有记录且不重复写目标挂载/账本；过期请求不静默复用旧记录，建立新快照并保留历史；发布预检、正式发布领域命令、⑥测试验收与版本关闭门禁统一复用有效顺延判定；目标版本关闭/发布/封版或摘除挂载即失效；旧库缺轮次快照记录保守判无效。
- 影响面：`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/version_release.py`、`backend/src/tableflow/write_service.py`（现有门禁调用链）。
- 验证方式：`backend/tests/test_carryover_staleness_125.py`、`backend/tests/test_carryover_closure_119_120.py`。

## 验证

- 单测范围：`backend/tests/test_carryover_staleness_125.py`、`backend/tests/test_carryover_closure_119_120.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
