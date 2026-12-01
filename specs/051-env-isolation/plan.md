# 实现计划：开发与测试环境硬件隔离

- **需求**：051-AR
- **规格**：`specs/051-env-isolation/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 部署脚本按目标环境部署（P1）

- 覆盖场景：051-US1-AS1、051-US1-AS2、051-US1-AS3
- 实现要点：`deploy/deploy.sh` 增加 `--env dev|test` 与 `--env=…` 两种写法；环境到主机的映射只从 `deploy/.env` 的 `DEV_HOST`/`TEST_HOST` 读取，缺配置用 `${VAR:?}` 报错并指名缺哪个；既不给 `--env` 也没有显式 `HOST` 时直接退出，绝不猜默认主机；`DEV_HOST` 与 `TEST_HOST` 相同则告警。
- 影响面：`deploy/deploy.sh`、`deploy/.env`（不入库）。
- 验证方式：单测在无 `.env` 的临时目录跑脚本，断言无环境参数报错、未知环境报错、缺 `TEST_HOST` 报错；`bash -n` 语法检查。

### US2 测试执行记录只在测试环境产生（P1）

- 覆盖场景：051-US2-AS1、051-US2-AS2、051-US2-AS3
- 实现要点：`tf-test-implement` 增加 `require_test_env`：`TF_ENV=dev` 时以 `SkillFailure` 拒绝写入；`TF_ENV=test` 放行并记检查项；未声明时放行但提示建议声明（兼容既有调用）。同一版本同一用例仍复用同一条 `run` 行。
- 影响面：`skills/tf-test-implement/scripts/tf_test_implement.py`、`SKILL.md`。
- 验证方式：单测覆盖 dev 拒绝、test 放行、未声明放行三种分支。

### US3 环境边界可核验（P2）

- 覆盖场景：051-US3-AS1、051-US3-AS2
- 实现要点：部署脚本在执行前输出「目标环境 + 主机」，结束时输出「环境/主机/地址」；执行记录的 `执行人` 与 `证据` 保留环境信息。
- 影响面：`deploy/deploy.sh` 的输出行。
- 验证方式：部署输出核对（人工）。

## 验证

- 单测范围：`backend/tests/test_env_isolation_051.py` 共 11 例（脚本 4 例 + 环境守卫 3 例 + 版本号 4 例），另 050 的 4 例在同文件。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：485 通过
