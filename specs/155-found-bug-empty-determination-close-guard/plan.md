# 实现计划：本版发现非空判定、无发现防误关版与关闭/发布守卫

- **需求**：155-AR
- **规格**：`specs/155-found-bug-empty-determination-close-guard/spec.md`
- **生成时间**：2026-12-21
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 区分旧契约缺字段、正常无发现与有效本版发现（P0）

- 覆盖场景：155-US1-AS1、155-US1-AS2、155-US1-AS3
- 实现要点：在 `version_stage.py` 新增 `classify_found_bugs`/`_found_bug_count_raw`/`_normalize_found_count` 统一判定：旧契约缺少「本版发现」字段走 legacy 兼容；新契约字段存在但关系为空/无值/空数组且计数 0（或计数无值）视为 none；关系非空且计数一致正整数为 findings；其余交叉冲突为 anomaly 并生成包含缺陷编号与实际计数值的问题文本。`version_bug_flow.bug_found_effect`、`found_bug_problem`、`_check_found_bug_disposal` 与规则/技能统一复用该口径；无发现调用 `bug-found` 明确报告无发现、零写入不关版；旧契约保留 094 兼容；有效发现按 DEP-25-BR 原子转⑥failed、发布状态 dropped、关闭理由/时间、alive=false、发布条件 false，幂等保留历史关闭字段与其余五灯/范围/清单/run/测试版本号/缺陷关联/交付/发布/封存事实，允许 planned/sealed/released/dropped。
- 影响面：`backend/src/tableflow/version_stage.py`、`version_bug_flow.py`、`skills/tf-release/scripts/tf_release.py`、`skills/tf-test-check/scripts/tf_test_check.py`。
- 验证方式：`backend/tests/test_found_bug_empty_guard_155.py` 覆盖新契约空值/计数0、真实发现处置幂等与旧契约兼容；DEP25/094/096/097 回归。

### US2 本版发现非空时关闭与发布统一拒绝（P0）

- 覆盖场景：155-US2-AS1、155-US2-AS2、155-US2-AS3、155-US2-AS4
- 实现要点：`_check_found_bug_disposal` 在 findings 时对任何⑥状态的普通关闭（发布状态转 dropped）统一拒绝且零写入，不因⑥已 failed 放宽；`tf-release` 的 `--close`/`--close-drafts` 使用同一分类：写入前整批收集所有候选版本阻断，任一发现非空或异常即整批零写入，错误列出阻断版本与缺陷编号/异常值；发布预检与正式发布经 `found_bug_problem`/`_check_common` 拒绝 findings 并报告缺陷编号，不改变发布状态/交付/时间；只有专门 `--drop-for-bug`/bug-found 可处置有效发现；旧契约缺字段保留旧兼容。
- 影响面：`version_stage.py`、`version_release.py`、`delivery_flow.py`、`skills/tf-release/scripts/tf_release.py` 及 `SKILL.md`。
- 验证方式：`backend/tests/test_found_bug_empty_guard_155.py` 覆盖⑥ todo/doing/failed/done 普通关闭、发布预检/正式发布、专门处置与批量关闭整批预检（stub）用例。

### US3 关系与计数不一致视为数据异常并不擅自清空（P0）

- 覆盖场景：155-US3-AS1、155-US3-AS2、155-US3-AS3
- 实现要点：anomaly 分类覆盖关系非空计数 0/null/负数/非整数/布尔/不一致，以及关系为空但计数非 0/负数/异常类型；普通关闭、批量关闭、缺陷处置、发布预检、正式发布均拒绝并报告关系缺陷编号与双方实际值，零写入不清空关系/不改写计数；缺陷测试 passed/closed 后关系与计数历史保留，清空关系/改挂已知bug/追加证据/删除缺陷均不能绕过（结合 153 删除保护与挂载校验）；同步规则源、`docs/RULES.md`、技能说明/帮助与旧契约回归。
- 影响面：`version_stage.py` 分类器、`version_bug_flow.py`、`version_release.py`、`tf-release`/`tf-register`/`tf-test-check` 文档与脚本、规则文档。
- 验证方式：`backend/tests/test_found_bug_empty_guard_155.py` 参数化覆盖关系非空异常计数、关系空异常计数、缺陷关闭后绕过尝试；技能静态/端到端与全量回归。

## 验证

- 单测范围：`backend/tests/test_found_bug_empty_guard_155.py` 及 DEP-25-BR/094/096/097/118/142/145/152 既有回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`、ruff、契约/漂移/规则/技能字段检查与前端测试构建。
- 结论：实现与专项回归通过；全量后端、静态检查及前端测试构建结果记录于 `release/_ops-8090-tableflow2-v12324/verify-summary.md`。
