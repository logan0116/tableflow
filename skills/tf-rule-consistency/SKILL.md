---
name: tf-rule-consistency
description: "面向 web 服务项目的内置规则一致性校验 skill：读取仓库现行内置规则源、契约/字段定义、技能文档/脚本与实现/测试映射，输出结构化一致性报告；默认只读、零业务写入，区分确定性违规、人工复核建议与环境阻塞；支持可选只读 SQLite 项目/契约绑定核对与并发修改检测。触发词：tf-rule-consistency、规则一致性、内置规则校验、web 服务项目规则检查、规则一致性skill。"
---

# tf-rule-consistency：web 服务项目内置规则一致性校验

在**只读**前提下核对 web 服务项目的内置规则是否与契约/字段、技能文档/脚本及实现/测试映射保持一致，并输出可定位、可复核的 JSON 报告。

## 何时用

- 新版本或整改后复查内置规则源（`docs/rules/current/**.yaml`）与契约字段、技能文档/脚本、测试映射是否一致。
- 需要定位缺失的契约/字段引用、技能文档/脚本未覆盖、实现/测试映射缺口或过期文件/规则引用。
- 需要在测试/评审/交付证据中留下可重复的只读检查结果。

## 何时不用

- 修改规则源、契约、技能文档或业务数据（本技能不写任何文件/数据库）。
- 运行测试、推进版本六灯、登记/发布/关闭版本 → 分别使用对应 `tf-*` 技能。

## 只读边界

- **本技能没有任何写入/自动修复参数**；默认只输出报告与修复建议，不修改规则源、契约/字段、技能文档/脚本、实现/测试文件、业务数据、版本灯位/清单/发布状态或历史证据。
- 不读取/不输出 API Key、管理口令、X-Admin-Token；不连接协调端、不执行迁移/恢复/清单调整。
- 可选 `--db` 以 SQLite `mode=ro&immutable=1` 只读打开，仅用于解析项目契约绑定与项目表字段；不写入数据库或 sidecar 文件。
- 需要修复时，请人工确认后在仓库修改对应文件，再重新运行本 skill 校验。

## 输入布局

`--target <工作区>`（默认当前目录）下约定：

| 路径 | 用途 | 必需 |
|---|---|---|
| `docs/rules/current/**/*.yaml|yml` | 内置规则源（规则列表；至少 1 条 active 规则） | 是 |
| `docs/rules/contracts/board@*.yaml` | 契约与字段定义（`tables.*.fields[].name`） | 是 |
| `docs/rules/contracts/protocol@*.md` | 协议文件（存在时校验规则中 `protocol@N` 引用） | 否 |
| `skills/*/SKILL.md`、`skills/*/scripts/*.py` | 技能文档/脚本引用 | 是 |
| `backend/src` 或 `frontend/src` 或 `src` | 实现代码目录（至少存在一个且含源码文件） | 是（默认三选一） |

规则条目沿用现行规则源字段：`id`、`title`、`status`、`scope`、`enforced_by`、`statement`、`check`、`counterexample`、`aliases`、`tests`、`design_refs`。可选的参考/夹具引用键：`contract_refs`（契约名列表）、`field_refs`（字段名列表）、`skill_refs`（技能名或路径列表）；未提供时按正文自动识别。

## 命令

```bash
# 默认只读校验当前工作区（输出 JSON 到 stdout）
python3 skills/tf-rule-consistency/scripts/tf_rule_consistency.py \
  --target /path/to/web-project

# 同时只读核对临时 SQLite 中的项目契约绑定与表字段
python3 skills/tf-rule-consistency/scripts/tf_rule_consistency.py \
  --target /path/to/web-project \
  --db /path/to/tableflow.db --project PROJECT_ID
```

可用参数（以 `--help` 为准）：

- `--target PATH`（别名 `--workspace`）：待检查的 web 服务项目工作区，默认当前目录。
- `--db PATH`：可选只读 SQLite 数据库路径；也可由 `TABLEFLOW_DB` 环境变量提供。
- `--project ID`：可选项目 id；提供时须能只读读取项目契约绑定，也可由 `TF_PROJECT` 提供。
- `--rules-dir` / `--contracts-dir` / `--skills-dir` / `--impl-dir`：可选覆盖默认相对目录；`--impl-dir` 可重复。

**退出码**：`0`=校验完成且无确定性失败/环境阻塞/并发修改（允许存在人工复核建议）；`1`=存在确定性失败、规则源/契约源错误、环境阻塞或并发修改；`2`=命令行用法错误（argparse）。

## 校验项与分级

对每条适用 active 规则产生可定位检查项（`items`），状态为 `passed` / `failed` / `warned`：

1. **`contract_field`（契约/字段引用）**
   - 确定性失败：规则显式 `field_refs`/`contract_refs` 指向不存在字段/契约；规则标题/规则条款/检查说明中的反引号中文字段名不在当前范围允许字段内；`board@N`/`protocol@N` 引用缺少对应契约/协议文件；`scope=new` 只允许 board@8 字段，`scope=legacy` 允许旧契约字段（未指定项目绑定时），`universal` 允许全部契约字段；提供 `--db --project` 时 `new` 规则按 board@8 + 项目字段、旧契约项目按旧契约/项目字段筛选和判定。
   - 人工复核建议（`warned` + `classification=manual_review`）：规则正文/显式引用未定位到契约或字段引用。
2. **`skill_reference`（技能文档/脚本引用）**
   - `enforced_by` 含 `skill` 时，规则编号或别名须见于至少一个技能 SKILL.md/脚本；定位到则 `passed`，未定位到则 `warned` + `manual_review`（建议人工复核技能覆盖）。
   - 显式 `skill_refs` 指向不存在技能/路径时确定性失败。
3. **`test_mapping`（实现/测试映射）**
   - 确定性失败：规则 `tests` 为空（`missing_test_mapping`）或引用的测试文件不存在/不可读/语法错误/`::节点` 不存在（`stale_reference`）。
   - `tests` 文件存在且至少一处出现规则编号/别名 → `passed`；文件存在但未定位到规则编号/别名 → `warned` + `manual_review`。
4. **`reference_path`（路径与规则引用）**
   - 确定性失败：`design_refs` 中非历史归档（不含 `@`）的路径、规则正文中反引号/裸写的仓库文件路径不存在；规则正文/技能文档引用未知规则编号（规则族前缀支持，如 `R-SKILL-121` 可解析 `R-SKILL-121-001`）；技能文档/脚本出现无法解析的旧规则引用。
   - 其余为 `passed`。
5. **规则源/契约源/环境**
   - 规则源缺失、不可读、YAML 损坏、缺必填字段或规则编号重复（`rule_source_invalid` / `environment_blocked`）：整次校验失败、不输出部分通过汇总，`errors` 给出路径/行号/原因；重复编号同时给出全部定义位置。
   - 契约/技能/实现目录或文件缺失/不可读：`environment_blocked`（与规则不一致结论分开），报告列出每个缺失路径与原因。
   - 读取期间输入文件指纹变化：`concurrent_modification` 失败项（明确提示并发修改），结果不冒充稳定通过。

## 报告结构（stdout JSON）

```json
{
  "skill": "tf-rule-consistency",
  "mode": "read_only",
  "result": "success",
  "target": {"project": "p", "workspace": "/abs/path", "contract_binding": "board@8/protocol@5"},
  "rules_total": 1,
  "checks_total": 4,
  "passed": 3,
  "failed": 0,
  "warned": 1,
  "summary": {"rules_total": 1, "checks_total": 4, "passed": 3, "failed": 0, "warned": 1,
              "deterministic_errors": 0, "manual_review_suggestions": 1},
  "items": [
    {"rule_id": "R-ACCEPT-007", "check": "contract_field", "category": "contract_field",
     "status": "passed", "classification": "deterministic", "severity": "info",
     "source_path": "docs/rules/current/example.yaml", "line": 1,
     "locator": "docs/rules/current/example.yaml:1", "evidence": "字段引用=发布状态",
     "message": "...", "suggestion": "保持现状"}
  ],
  "deterministic_errors": [],
  "manual_review_suggestions": [],
  "errors": []
}
```

- 所有 `items` 按规则编号/检查项/定位稳定排序；相同输入重复执行报告与退出码一致。
- `deterministic_errors` 分列全部 `failed` 的确定性项；`manual_review_suggestions` 分列全部 `warned` 的人工复核建议项，两者互斥。
- 每个 item 均包含 `rule_id`、`check`、`category`、`status`、`classification`、`source_path`、`line`、`locator`、`evidence`、`message`、`suggestion`。

## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态（需求对象测试状态已停用只读，仅缺陷使用测试状态）。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移；本技能按项目实际绑定只读检查，不迁移/不改绑/不改历史。
