# 规则体系迁移计划

**状态**：进行中 · 2026-12-20  
**目标**：把分散的规则收敛为“每条规则只有一个真源”，并逐步迁移；每一步单独提交、可验证、可回滚。

## 原则

1. 任一时刻，同一条规则只能有一份权威正文；其他位置只引用规则编号。
2. 小步迁移：一次只处理一个域，每个提交都能独立通过校验。
3. 契约与协议也进入 `docs/`：对象定义放 `objects/`，流程定义放 `process/`，平台与传输规则放 `platform/`；旧契约快照归档为兼容材料。
4. 迁移期间旧 `docs/RULES.md` 仍是现行依据；一个域迁出后，同一提交里删除旧段，不保留双份。

## 目标结构

```text
docs/rules/
  README.md              # 编写规范、字段说明、校验命令
  current/
    objects/             # 对象定义：字段、状态、关系、对象级不变量
    process/             # 流程定义：六灯、登记、生命周期、测试、发布、迁移
    platform/            # 身份、写协议、三态、幂等、审计、公共约定
  pending/               # 已确认待生效规则，实现后迁入 current 或删除
  deprecated.yaml        # 废止记录：原因、替代编号、日期
  legacy/                # 旧协议/旧契约冻结材料，只读，注明退出条件

docs/RULES.md            # 自动生成的人类可读总集，不手改
docs/README.md           # 唯一文档入口
docs/proposals/          # 迁移计划、未定改造与待确认事项
docs/decisions/          # 已确认决定（轻量 ADR，只追加）
docs/archive/            # 冻结历史（迁移完成后收齐）

specs/                   # 单次需求规格与验收记录；不再承载现行契约真源
backend/scripts/check_rules.py   # 规则目录校验
```

### 来源映射

| 现有内容 | 迁移目标 |
|---|---|
| `docs/RULES.md` §3、§8、§9 中可执行规则 | 按对象/流程/平台拆入 `current/`，重复项合并 |
| `docs/rules/contracts/board@5.yaml` | 字段/状态/关系到 `objects/`；六灯/发布等流程到 `process/`；公共约定到 `platform/` |
| `docs/rules/contracts/board@6.yaml` | 增量按内容并入 `objects/`、`process/`、`platform/`，不保留整份副本 |
| `specs/012-protocol/protocol@3.md` | 规范规则已拆入 `platform/`、`process/`、`objects/`；接口说明已迁入 `docs/rules/contracts/protocol@3.md` |
| `specs/012-protocol/spec.md`（protocol@2） | 规则已冻结到 `legacy/protocol@2.yaml`；接口定义迁入 `docs/rules/contracts/protocol@2.md`，历史规格归档 `docs/archive/protocol@2-spec.md` |
| `docs/RULES_v2.md`、`docs/RULES_unified_review.md` | 已备份并清理；评审结论进 `proposals/` 或 `archive/` |
| `skills/*/SKILL.md` | 只保留操作步骤，改为引用规则编号 |
| `docs/version-policy.md`、`docs/release-process.md` | 内容迁入 `process/`，原文件改为入口或删除 |

## 阶段与进度

| 阶段 | 内容 | 状态 |
|---|---|---|
| P0 基线冻结 | 备份并清理 `docs/`，提交基线 `118163b` | 完成 |
| P1 骨架与校验 | 建 `docs/rules/` 结构、编写规范、`check_rules.py`、CI 接入 | 完成 |
| P2 盘点与去重映射 | 抽取全部规则编号，产出 `docs/proposals/rules-id-map.yaml`，确认主编号/别名/目标文件 | 完成（用户已确认合并与编号决策） |
| P3 双试点 | `process/lifecycle.yaml` 与 `objects/bug.yaml` 跑通全链路（YAML、生成文档、引用、测试） | 完成 |
| P4 分域迁移 | 对象 → 流程 → 平台 → 协议，每个域一个提交，同步移除旧段与重复文件 | 完成（201/201，含 legacy 冻结与废止条目） |
| P5 统一引用 | 更新 `AGENTS.md`、`README.md`、`CONTRIBUTING.md`、技能、测试引用；处理 `/api/rules` 与 `rules.py` 兼容路径 | 完成 |
| P6 收尾 | `docs/RULES.md` 完全生成；旧材料归档；旧契约退出条件登记 | 完成（契约/协议定义迁入 docs/rules/contracts，历史快照归档 docs/archive/） |

## 过渡期规则

- `docs/RULES.md` 仍是被引用路径；域迁移时旧段与新 YAML 在同一提交中一删一增。
- 未迁移的旧段保留原文，不再新增规则；新规则只进 `docs/rules/`。
- 每个迁移提交后运行：
  - `python3 backend/scripts/check_rules.py`
  - `python3 backend/scripts/check_contracts.py`
  - `python3 backend/scripts/check_contract_drift.py`
  - `python3 backend/scripts/check_skill_fields.py --strict`
  - 与改动域相关的 pytest

## 备份

清理前 `docs/` 完整备份：`release/_backups/docs-20261220-161913.tar.gz`（工作区本地、不入库）。  
基线提交：`118163b chore: 保存规则迁移前文档清理基线`。
