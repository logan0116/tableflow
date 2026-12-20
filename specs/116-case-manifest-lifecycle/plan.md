# 实现计划：②测试责任、用例库与版本用例清单生命周期门禁

- **需求**：116-AR
- **规格**：`specs/116-case-manifest-lifecycle/spec.md`
- **基线修订**：首次

## 实现项

### US1 版本测试责任与用例/清单所有权（P1）

- 覆盖场景：116-US1-AS1、116-US1-AS2、116-US1-AS3、116-US1-AS4
- 实现要点：身份模型项目允许项目多测试 Agent；单测试 Agent 建版默认绑定 `test_agent`，多测试 Agent 留空并要求测试 Agent 通过 `version.test_agent.select` 显式选版；服务端按测试责任/角色校验②⑤⑥、用例库与清单写入；换测试 Agent 时②退回并保留证据。
- 影响面：`identity.py`、`version_create.py`、`version_test.py`、`write_service.py`。
- 验证方式：`backend/tests/test_orchestration_manifest_115_116.py`。

### US2 清单生命周期、闭合冻结与退回保留（P1）

- 覆盖场景：116-US2-AS1、116-US2-AS2、116-US2-AS3、116-US2-AS4、116-US2-AS5
- 实现要点：②写测试设计=done；开发只读清单/用例，测试 Agent 维护；④ dev_accept=done 后写服务冻结清单拒绝追加；范围退回/⑤漏测保持历史与拒绝规则。
- 影响面：`identity.py`、`version_test.py`、`write_service.py`、既有版本阶段契约。
- 验证方式：API/服务端回归与全量测试。

## 验证

- 单测范围：`backend/tests/test_orchestration_manifest_115_116.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
