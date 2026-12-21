# 任务清单：后端 wheel 模板资源打包与安装交付核对

- **需求**：150-AR
- **规格**：`specs/150-wheel-template-resources/spec.md`
- **计划**：`specs/150-wheel-template-resources/plan.md`

- [x] T001 逐项核对 README/Dockerfile/pyproject.toml/uv.lock/CI/发布规程/历史交付并形成可追溯结论，明确源码与 Docker 为正式支持、wheel 独立安装产品支持范围保留待确认（含依据/影响/未验证/复验）（覆盖场景：150-US1-AS1、150-US1-AS2）｜证据：specs/150-wheel-template-resources/delivery-review.md、backend/tests/test_wheel_package_150.py
- [x] T002 新增包内模板资源 template_board5.py/template_board8.py 完整依赖链，data 模板改兼容转发；bootstrap 使用 importlib.resources + 包导入可靠加载，不依赖源码树 data/ 路径（覆盖场景：150-US2-AS1）｜证据：backend/src/tableflow/templates/、backend/src/tableflow/bootstrap.py、data/template_board5.py、data/template_board8.py
- [x] T003 离线构建 wheel 并验证包含模板资源；源码树外临时 site-packages（非仓库 cwd/无 data/无源码 PYTHONPATH）启动空库 identity/init 返回 ready=true board@8/protocol@5、六表创建、开发 Key 创建首版成功且日志脱敏（覆盖场景：150-US2-AS2）｜证据：backend/tests/test_wheel_package_150.py
- [x] T004 保持源码运行/Docker 交付正常：源码初始化/漂移/全量回归通过，Dockerfile 静态核对一致，并实际执行 docker build、容器启动健康、空项目 identity/init 六表与首版创建冒烟通过；wheel 独立安装仍保留待确认不冒充正式支持（覆盖场景：150-US1-AS3、150-US2-AS3）｜证据：backend/tests/test_wheel_package_150.py、specs/150-wheel-template-resources/delivery-review.md、Docker 实测记录
- [x] T005 运行 150 回归、后端全量、ruff、契约/漂移/规则/技能字段检查与前端测试构建，无删减校验/伪造通过/历史改写，日志证据脱敏且未污染仓库（覆盖场景：150-US1-AS3、150-US2-AS3）｜证据：backend/.venv/bin/python -m pytest -q（970 passed）；ruff/契约/漂移/规则/技能字段检查通过；前端 41 passed + build 通过
