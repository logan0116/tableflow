# 实现计划：技能合并为单一包

- **需求**：054-AR
- **规格**：`specs/054-skill-consolidation/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 一条安装即得到全部命令（P1）

- 覆盖场景：054-US1-AS1、054-US1-AS2、054-US1-AS3
- 实现要点：新建 `skills/tableflow/`，九个主脚本与一份 `_tf_common.py` 放进 `scripts/`；删除原九个技能目录与已弃用的 `tableflow-board`。脚本仍按原文件名调用，`--help` 全部可用。
- 影响面：`skills/` 目录结构；`backend/tests` 里引用旧路径的十一处与 e2e 的 `run_skill` 定位。
- 验证方式：`test_skills_041` 的 `ACTIVE=("tableflow",)` 与九个 `--help`。

### US2 共享代码只存一份（P1）

- 覆盖场景：054-US2-AS1、054-US2-AS2、054-US2-AS3
- 实现要点：九份 md5 相同的 `_tf_common.py` 收敛为 `skills/tableflow/scripts/_tf_common.py` 一份；目录层级 `skills/tableflow/scripts/` 仍是三级，`resolve_repo_root` 的 `parents[3]` 继续指向仓库根。
- 影响面：公共模块只剩一份，后续改一处即全部生效。
- 验证方式：`test_package_has_single_common_module`（rglob 计数为1）。

### US3 触发词与命令行为不变（P1）

- 覆盖场景：054-US3-AS1、054-US3-AS2、054-US3-AS3
- 实现要点：`SKILL.md` 采用「索引 + 分册」：主文件列九个命令与通用约定，原九个 `SKILL.md` 原样落到 `references/<短名>.md`；描述里保留全部关键触发词。脚本参数、输出与退出码不变。
- 影响面：`skills/tableflow/SKILL.md`、`references/` 九份。
- 验证方式：`tf-dev-plan --dry-run`、`tf-release-status` 实跑，输出结构与合并前一致。

## 验证

- 单测范围：`test_skills_041`（合并断言与缓存断言）、十一处路径改写、e2e `run_skill` 定位。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：490 通过
