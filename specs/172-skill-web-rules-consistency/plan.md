# 实现计划：web 服务项目内置规则一致性校验 skill

- **需求**：172-AR
- **规格**：`specs/172-skill-web-rules-consistency/spec.md`
- **生成时间**：2026-12-25
- **基线修订**：首次
- **生成者**：开发 Agent（按 tf-dev-implement 规格回链）

## 实现项

### US1 执行 web 服务项目内置规则一致性校验（P0）

- **场景覆盖**：172-US1-AS1、172-US1-AS2、172-US1-AS3
- **实现要点**：
  - 新增自包含只读脚本 `skills/tf-rule-consistency/scripts/tf_rule_consistency.py`，读取 `docs/rules/current/**.yaml`、`docs/rules/contracts/board@*.yaml`（及可选 protocol 文件）、`skills/`、实现目录与规则 `tests`/`design_refs` 映射，不引入第二套规则定义文件。
  - 逐条检查契约/字段引用、技能文档/脚本引用、实现/测试映射、过期文件/规则引用；缺失、重复、格式损坏、不可读分别给出规则编号、路径/行号、证据与建议。
  - 默认只读、无任何写入/自动修复 CLI 参数；报告结构化 JSON，含目标项目/工作区、规则与检查项计数、passed/failed/warned、items 及 deterministic_errors/manual_review_suggestions 分列，退出码 0/1/2 与 fs 零写入。
- **影响面**：`skills/tf-rule-consistency/`、`scripts/install-skills.sh`、`README.md`、`backend/tests/test_rule_consistency_172.py`、`backend/tests/test_installer_056.py`。
- **验证方式**：临时工作区夹具及仓库基线只读试跑；新增 C01–C03、C07–C09 自动化测试。

### US2 以可复核结果支持修复与回归（P1）

- **场景覆盖**：172-US2-AS1、172-US2-AS2、172-US2-AS3
- **实现要点**：
  - 报告中确定性失败与人工复核建议分类互斥（`classification`、`deterministic_errors`、`manual_review_suggestions`）；相同输入重复运行输出稳定、无重复条目。
  - 支持可选 `--db`/`--project` 以 SQLite `mode=ro&immutable=1` 只读读取项目契约绑定/表字段，按 `board@8/protocol@5` 身份模型项目与 `board@5/6/7` 旧契约项目分别筛选适用规则与字段范围，不迁移/不改绑/不改历史行。
  - 修复单个确定性缺口后重跑，已修复项从 failed/warned 消失且其它建议/证据保留；读取前后计算输入指纹，检测到并发修改时明确失败并定位变化路径，不冒充稳定通过；无修复授权入口，不写工作区/数据库。
- **影响面**：`skills/tf-rule-consistency/SKILL.md`（只读/退出码/报告字段/无修复参数及 120-AR 收口口径）、报告结构与 DB 只读路径。
- **验证方式**：C04/C05/C06/C10 回归；仓库与已安装副本 `~/.dsh/skills`/`.dsh/skills` 哈希及 `MANIFEST.sha256` 校验。

## 验证

- **单测范围**：`backend/tests/test_rule_consistency_172.py`、`backend/tests/test_installer_056.py`、后端全量回归、静态规则/契约/技能字段检查、前端既有检查。
- **验证命令**：
  - `backend/.venv/bin/python -m pytest -q`
  - `backend/.venv/bin/python scripts/check_skill_fields.py --strict`
  - `backend/.venv/bin/python scripts/check_rules.py`
  - `python3 skills/tf-rule-consistency/scripts/tf_rule_consistency.py --target .`
- **结论**：待回归完成后把结果与只读证据路径 `release/_ops-8090-tableflow2-v1.23.42/` 写入 tasks.md 与看板证据字段。
