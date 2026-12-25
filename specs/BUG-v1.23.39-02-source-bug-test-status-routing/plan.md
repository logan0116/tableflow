# 缺陷修复计划：BUG-v1.23.39-02

- **缺陷**：`BUG-v1.23.39-02`（发现版本 `v1.23.39`，修复版本 `v1.23.40`，来源 `test`，严重度 `major`）
- **规格**：`specs/BUG-v1.23.39-02-source-bug-test-status-routing/spec.md`
- **根因**：`skills/tf-test-check/scripts/tf_test_check.py` 原有失败用例处理只遍历失败 run 生成
  bug 候选，未读取用例 `来源bug` 并分流；未在预检/apply 阶段登记既有缺陷测试状态；来源
  悬空未与无来源新失败区分；职责边界文档仍写“失败用例 bug 经 tf-register 登记”而未说明
  原缺陷测试状态登记归属。
- **修复**：
  - `skills/tf-test-check/scripts/tf_test_check.py`：新增 `--operation-id`、来源缺陷解析
    （`_case_source_bugs`）、失败/通过来源缺陷目标状态计算（含 `failed` 优先/通过登记
    `passed`、同用例/run 去重）、状态写入（已是目标状态跳过、零审计重放）与操作号幂等；
    `_object_closure_check` 支持 `bug_status_overrides` 并在校验前消费来源缺陷结果；
    来源缺陷缺失/异常直接 `SkillFailure` 定位用例与缺失编号、零写入；仅无来源失败生成
    bug 候选并调用既有 `tf-register` 确认流程；apply 先登记缺陷测试状态，再走⑥/候选/
    成功推进流程，保证⑥可基于新状态判定且失败 run/证据不变。
  - `skills/tf-test-plan/scripts/tf_test_plan.py` / `tf-dev-check` 与规则源配合修复
    BUG-v1.23.39-01 时，确保来源缺陷用例在清单/⑥/发布闭环与状态登记后正确通过。
  - `skills/tf-register/scripts/tf_register.py` 仅登记需求/缺陷，不写需求测试状态；技能
    SKILL 补充职责边界与来源分流说明。
  - 规则/文档：更新 `docs/rules/current/platform/dual-state.yaml` R-ACCEPT/R-ACCEPT-007、
    `process/register.yaml`、`process/test.yaml`、`objects/bug.yaml`、`objects/case.yaml`、
    契约/协议与 `docs/RULES.md`；同步 `tf-test-check`/`tf-register`/`tf-test-implement`/
    `tf-dev-check`/README/AGENTS。
  - 回归：`backend/tests/test_bugfix_v12340_requirement_state_and_bug_flow.py` 真实 uvicorn+
    `tf-test-check` CLI 覆盖来源缺陷 fail/pass、悬空拒绝、混合去重与重放幂等；既有相关
    回归按新语义更新，不删弱。
- **历史/边界**：不改写 v1.23.39/更早历史、灯位、run/清单/证据；不修改 ①灯/用例库/缺陷
  关联/发布状态；不发布/部署/提交；保留工作树并发改动。
- **验证**：后端 ruff/全量 pytest、静态/规则/契约/技能字段/文档构建；前端 tsc/test/build、
  对比度；135/149 干净副本；真实浏览器 UI 证据；安装副本哈希校验与看板③④回读。
