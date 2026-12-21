# 实现计划：tf-test-plan --select --dry-run 失败语义与零副作用

- **需求**：148-AR
- **规格**：`specs/148-test-plan-select-preview-safety/spec.md`
- **基线修订**：首次

## 实现项

### US1 预览严格保留能力/身份/角色失败与未知语义（P0）

- 覆盖场景：148-US1-AS1、148-US1-AS2、148-US1-AS3
- 实现要点：`skills/tf-test-plan/scripts/tf_test_plan.py` 新增 `_validate_select_capabilities`：能力查询状态非 success（缺凭据/401/403/无效/撤销 Key → failed；5xx/超时/连接异常 → unknown）直接抛出对应 state 的 SkillFailure 并带原因，不再跳过角色校验；校验响应信封/data 字段类型、`managed=true`、必须存在字符串 `caller_role` 且为 `test`；`managed=false`/契约不支持/角色不符/缺 caller_role 明确失败，畸形/缺字段/类型异常返回 unknown/failed；`--select --dry-run` 与正式选版使用同一能力/角色校验，同条件一致失败且零半成品。固定非法参数组合（`--select` 搭配 `--link-case/--reuse-from/--case/--no-stage`）提前失败。新增预览能力校验使身份项目普通 `--dry-run` 也保留身份/角色失败语义（旧契约不误伤）。
- 影响面：`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-test-plan/scripts/_tf_common.py`（及 13 个技能副本同步）。
- 验证方式：`backend/tests/test_select_preview_safety_148.py`、123/115/116 回归。

### US2 预览零业务副作用与正式选版/联测保留（P0）

- 覆盖场景：148-US2-AS1、148-US2-AS2、148-US2-AS3
- 实现要点：`_tf_common.Client` 增加 `preview_read_only` 标志，预览请求携带 `X-Preview-ReadOnly: 1`；`backend/src/tableflow/app.py` 能力查询路由对该标记跳过 `identity.record_successful_call`（不写联测/不 commit）；`_preview_capabilities` 包裹只读校验；dry-run 路径完全不发 POST 委派/审计/灯位/清单/代次，`--apply --dry-run` 与 `--dry-run --apply` 以 dry-run 优先且零副作用；正式 `--select --apply` 仍在只读校验通过后执行正常能力查询（保留正常联测行为）并 POST 建立委派与审计；角色不符/缺凭据/能力失败/未知在正式选版同样零半成品。
- 影响面：`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-test-plan/scripts/_tf_common.py`（同步全部技能副本与 `~/.dsh/skills` 安装）、`backend/src/tableflow/app.py`、`skills/tf-test-plan/SKILL.md`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 960 passed）、技能同步与 MANIFEST 校验、ruff/契约/漂移/规则/技能字段检查、前端测试构建。

## 验证

- 单测范围：`backend/tests/test_select_preview_safety_148.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过
