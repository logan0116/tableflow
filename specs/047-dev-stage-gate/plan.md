# 实现计划：开发节点闸门覆盖依赖与缺陷

- **需求**：047-AR
- **规格**：`specs/047-dev-stage-gate/spec.md`
- **基线修订**：首次

## 实现项

### US1 缺陷未进入修复时开发不得收口（P1）

- 覆盖场景：047-US1-AS1、047-US1-AS2、047-US1-AS3
- 实现要点：`version_stage.py` 的 `_unsatisfied` 增加集合判据（`expected` 支持 `frozenset`，值不在集合内才算不满足）；`NODE_REQUIREMENTS` 新增 `dev` 键，判据 `("bug", frozenset({"fixing","verifying","closed"}))`，空集放行。
- 影响面：节点闸门引擎；`dev` 节点从「不校验」变为「校验」。
- 验证方式：新增 `test_dev_requires_bug_leave_open`——open 时 400、改 fixing 后放行。

### US2 变更单未合入时开发不得收口（P1）

- 覆盖场景：047-US2-AS1、047-US2-AS2、047-US2-AS3
- 实现要点：`dev` 判据再加 `("dep", frozenset({"doing","passed"}))`；`todo` 与 `failed` 都拦（failed 要返工，不算合入）。
- 影响面：与 US1 同一处引擎改动；契约两版 `version_stage_gate_consistency` 同步。
- 验证方式：新增 `test_dev_requires_change_leave_todo`——todo/failed 各 400，doing 放行。

## 边界与取舍

- 放行集合只到「已开始」：缺陷 `fixing` 即可，变更单 `doing` 即可；清零与回归通过留给开发验收（v1.0.1 的 dev_accept 闸门）。
- 修复版（无独立需求）继续走 `_close_fix_version`，不叠加本判据，避免两套口径。
- 已 `released` 版本的历史节点不回改：校验只在「写入并到达 done」那一刻生效。

## 契约与技能同步

- 契约 `board@4.yaml` / `board@5.yaml`：`version_stage_gate_consistency` 增加 dev 一行；`decisions` 追加 3 条（dev 闸门、dev_accept 闸门、缺陷解决版本号）；`revision_note` 与 `revised` 更新。
- `tf-dev-implement`：推进前预检本版缺陷与变更单，报告输出「本版缺陷已进入修复 / 本版变更单已合入」。

## 验证方式

```bash
cd backend && .venv/bin/python -m pytest -q          # 456 passed
cd frontend && npm run build
```
