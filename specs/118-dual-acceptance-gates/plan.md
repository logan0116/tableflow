# 实现计划：开发/测试双验收状态流转与门禁

- **需求**：118-AR
- **规格**：`specs/118-dual-acceptance-gates/spec.md`
- **基线修订**：首次

## 实现项

### US1 开发/测试双状态权限与流转（P1）

- 覆盖场景：118-US1-AS1、118-US1-AS2、118-US1-AS3、118-US1-AS4
- 实现要点：`dual_state.validate_row_write` 在身份模型对象表上按角色限制开发/测试状态写入；测试 `na` 必须带理由/证据；bug 开发解决与测试关闭分离；越权请求由服务端 403 拒绝且零写入。
- 影响面：`dual_state.py`、`identity.py`、行写校验链路。
- 验证方式：`backend/tests/test_dual_state_117_118.py`。

### US2 六灯与发布门禁适配（P1）

- 覆盖场景：118-US2-AS1、118-US2-AS2、118-US2-AS3、118-US2-AS4
- 实现要点：③开发按对象开发状态校验；④开发验收不因测试未完成误拒；⑥测试验收与发布预检校验对象测试状态闭环（passed/带理由 na）；旧契约保持兼容。
- 影响面：`identity.py`、`version_release.py`、`dual_state.py`。
- 验证方式：双状态门禁/发布预检回归与全量测试。

## 验证

- 单测范围：`backend/tests/test_dual_state_117_118.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
