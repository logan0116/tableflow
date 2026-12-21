# 任务清单：tf-test-plan --select --dry-run 失败语义与零副作用

- **需求**：148-AR
- **规格**：`specs/148-test-plan-select-preview-safety/spec.md`
- **计划**：`specs/148-test-plan-select-preview-safety/plan.md`

- [x] T001 严格校验能力查询失败/未知/畸形/缺字段/managed=false/角色不符/缺凭据/无效或撤销 Key，不得包装 success/errors=[]；同条件正式选版一致失败（覆盖场景：148-US1-AS1、148-US1-AS2、148-US1-AS3）｜证据：skills/tf-test-plan/scripts/tf_test_plan.py、backend/tests/test_select_preview_safety_148.py
- [x] T002 新增只读能力查询路径（X-Preview-ReadOnly 跳过联测/commit），dry-run 首次/重复及 --apply --dry-run/--dry-run --apply 组合全程零委派/修订/联测/灯位/清单/写审计/代次副作用（覆盖场景：148-US2-AS1、148-US2-AS2）｜证据：skills/tf-test-plan/scripts/_tf_common.py、backend/src/tableflow/app.py、skills/tf-test-plan/scripts/tf_test_plan.py、backend/tests/test_select_preview_safety_148.py
- [x] T003 保留正式 --select --apply 委派建立/审计/正常联测行为与非法参数失败零写入；同步 13 个技能副本及已安装技能目录并校验 MANIFEST 摘要（覆盖场景：148-US2-AS3）｜证据：skills/tf-test-plan/SKILL.md、scripts/install-skills.sh 同步结果、MANIFEST_OK、backend/tests/test_select_preview_safety_148.py
- [x] T004 运行 148/146 专项、123/122/115/116/127/130 等相关回归、后端全量、前端测试构建与静态契约检查｜证据：backend/.venv/bin/python -m pytest -q（960 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过
