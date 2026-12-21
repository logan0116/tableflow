# Implementation Plan: DEP-25-BR 本版发现非空版本处置

- **规格**：`specs/DEP-25-BR-found-bug-disposal/spec.md`
- **关联规格**：`094-AR` / `specs/094-bug-default-version/spec.md`（DEP-25-BR 增补）
- **版本**：`v1.23.21`（范围仅 `DEP-25-BR`）

## 设计

1. 后端 `version_bug_flow.bug_found_effect`：先取得写锁再读版本行；若版本「本版发现」非空（旧契约缺字段回退 094 仅⑥done）统一成套写 `测试验收=failed`、`发布状态=dropped`、缺失`关闭理由`/`关闭时间`、`alive=false`，同事务回滚/重算；已有理由/时间不覆盖，重复幂等。允许 planned/sealed/released/dropped，保留其余事实；禁止 released→planned。
2. 后端 `version_stage.validate_row_write`：新增本版发现非空门禁：提交/结果试图置⑥done 一律 409；本版发现非空普通关闭未先⑥failed 一律 409；`write_service` 传入 submitted 字段。
3. 发布门禁 `version_release`：预检/发布在 released/planned 阶段均先检查 `found_bug_problem`，发现非空拒绝发布。
4. 技能同步：tf-register 对新 bug 按本版发现字段展示 version_effect、按版本聚合单次调用 drop、确认号绑定版本基线；tf-release `--drop-for-bug` 预览/说明新口径，普通关闭/close-drafts 预检拒绝本版发现非空且⑥未 failed 的版本；tf-test-check 成功路径检查本版发现非空拒绝⑥done，失败登记仍由 tf-register 处置并保留失败 run 历史。
5. 兼容与权限：旧契约缺本版发现/关闭字段安全跳过；计算重算跳过缺源字段的存量计算字段；`version.bug_found.effect` 允许测试/开发 Agent 执行（测试发现 bug 由测试 Agent 登记后需触发版本处置）。
6. 规则/契约/文档：更新 release/test/register/version/bug 规则源、board@8 契约说明、094 规格增补、三技能 SKILL.md 与 docs/RULES.md；同步安装技能并校验 MANIFEST。
7. 回归：新增 `backend/tests/test_found_bug_version_disposal_dep25.py` 覆盖后端/技能核心路径，按新口径更新受影响的既有 094/维护回归断言（不删弱），运行相关回归、后端全量、ruff、静态检查与前端测试构建。

## 涉及文件

- 后端：`version_bug_flow.py`、`version_stage.py`、`version_release.py`、`write_service.py`、`identity.py`、`calculation.py`
- 技能：`skills/tf-register`、`skills/tf-release`、`skills/tf-test-check`（脚本 + SKILL.md）
- 规则/契约/规格：`docs/rules/current/process/{release,test,register}.yaml`、`docs/rules/current/objects/{version,bug}.yaml`、`docs/rules/contracts/board@8.yaml`、`docs/RULES.md`、`specs/094-bug-default-version/spec.md`、`specs/DEP-25-BR-found-bug-disposal/*`
- 测试：新增 `backend/tests/test_found_bug_version_disposal_dep25.py`；更新 `test_skill_register_bug_default_094.py`、`test_maintenance_v165.py` 受影响断言
