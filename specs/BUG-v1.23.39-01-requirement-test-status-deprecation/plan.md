# 缺陷修复计划：BUG-v1.23.39-01

- **缺陷**：`BUG-v1.23.39-01`（发现版本 `v1.23.39`，修复版本 `v1.23.40`，来源 `test`，严重度 `major`）
- **规格**：`specs/BUG-v1.23.39-01-requirement-test-status-deprecation/spec.md`
- **根因**：
  1. 双状态模型把需求与缺陷统一套用“开发状态+测试状态”，⑥/发布对象测试闭环、计算字段、
     进度与 carry/remount 快照均由需求测试状态驱动，需求历史 failed 因而阻断验收并触发
     全量重测。
  2. `tf-test-plan` 自动按需求来源纳入全部来源用例；服务端测试设计/开发验收校验还强制
     每份规格来源用例覆盖；`tf-dev-check` 闭合校验同样依赖该规则。
  3. 进度/前端按测试状态计算需求完成率与有效 na，缺缺陷 na 指标展示；模板升级语义样例
     仍以需求测试 passed 作为完成样本。
- **修复**：
  - `backend/src/tableflow/dual_state.py`：`validate_row_write` 拒绝需求测试状态/na 字段
    新写入（创建显式非默认/na 拒绝，历史保留）；`version_objects` 需求测试语义归一为
    None；`_test_problems` 只校验缺陷；新增 `object_closed` 需求按开发 done 闭环、缺陷
    按开发 done+测试 passed/na 闭环；`version_stage` 测试设计不再强制每份规格来源用例。
  - `backend/src/tableflow/progress.py` / `calculation.py` / `carry_history.py` /
    `templates/template_board8.py`：需求完成/原计划/有效范围按开发状态 done 与首次结论
    快照计算；缺陷测试通过率与有效 na 单列；模板计算字段改开发状态；`version_objects`
    不读需求历史测试状态；`version_alive`/`carry_flow` 历史完成与闭环判定按对象类型。
  - `skills/tf-test-plan/scripts/tf_test_plan.py`、`risk_coverage.py`、`skills/tf-dev-check/scripts/tf_dev_check.py`：
    删除需求来源自动全量纳入逻辑、取消每份规格来源用例强制校验/确定性错误；保留显式
    `--link-case`、`--reuse-from`、已知缺陷关联用例与写合并/冻结门禁。
  - `skills/tf-register/scripts/tf_register.py`：新建承接需求不再写测试状态。
  - 契约/规则/文档/前端：`docs/rules/contracts/board@8.yaml`、`protocol@5.md`、
    `docs/rules/current/**` 相关 R-SCHEMA/R-ACCEPT/R-TEST/R-STAGE/R-REG/R-BUG/R-CASE/
    R-VER 条目同步；重新生成 `docs/RULES.md`；`docs/template-semantic-upgrade.md`、
    `docs/product/test-case-design-phase2-method.md`、README/AGENTS 与技能 SKILL/
    docstring/参考文档同步；`VersionModal.tsx` 展示需求开发完成率、缺陷测试通过率、
    原计划/有效范围完成率、缺陷有效 na 与需求测试状态停用说明，并补进度区对比度样式。
  - 回归：新增 `backend/tests/test_bugfix_v12340_requirement_state_and_bug_flow.py`
    （含真实 `tf-test-plan` CLI 端到端 C04 场景）；按新语义更新既有 85 项相关回归，
    不删弱断言；更新 135 可重复业务闭环脚本/135/149 测试；更新前端进度展示测试。
- **历史/边界**：不改写 `v1.23.39`/更早历史记录、灯位、run/清单/证据；不发布、不部署、
  不 commit/tag/push；不修改 `v1.23.41` 的缺陷实现/规格/灯位；保留工作树并发改动。
- **验证**：
  - `backend/.venv/bin/ruff check .`、后端全量 pytest、契约/规则/漂移/技能字段/文档构建
    检查；
  - `frontend`：`npx tsc --noEmit`、`npm test`、`npm run build`；`scripts/contrast_check.py`；
  - 真实浏览器证据：临时 SQLite + 环回 uvicorn + Vite + Playwright 桌面/窄屏截图与
    `.progress-facts` 计算样式对比度断言（无横向溢出/零写入/无错误响应）；
  - 135/149 干净副本成功链路与失败注入证据；回读 6 项验收用例与规则/技能一致性。
