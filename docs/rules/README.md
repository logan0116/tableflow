# TableFlow 规则目录

本目录是对象、流程与平台规则的唯一真源。人类可读总集 `docs/RULES.md` 由本目录生成，不手工维护。

## 目录约定

| 路径 | 内容 |
|---|---|
| `current/objects/` | 对象定义：表、字段、状态、关系、对象级不变量 |
| `current/process/` | 流程定义：项目初始化、登记、建版、六灯、生命周期、测试、发布、迁移 |
| `current/platform/` | 跨对象的平台规则：身份凭据、写协议、三态、幂等、审计、公共约定 |
| `pending/` | 已确认但尚未实现的规则；实现后迁入 `current/` 或删除 |
| `deprecated.yaml` | 已废止规则记录 |
| `contracts/` | 契约机器定义（表/字段/状态/关系/模板口径）与 `protocol@5.md`（身份模型新项目）、`protocol@4.md`（旧契约兼容接口参考）、`protocol@3.md`、`protocol@2.md` 接口参考；规则正文统一在 `current/` |
| `legacy/` | 旧协议/旧契约冻结材料，只读；`protocol@2.yaml` 保存旧协议规则，迁移过渡期 `unmigrated-sections.md` 全部迁移后删除 |

每条规则只归属一个文件；跨域只能引用规则编号。契约（board）和协议（protocol）的规范内容也按对象/流程/平台拆入本目录，不再在 `specs/` 保留另一份正文。

## 规则记录格式

`current/**/*.yaml` 与 `pending/**/*.yaml` 文件顶层是规则列表：

```yaml
- id: R-REL-008
  title: 新 bug 触发发现版本转红与废弃
  status: active            # current 下必须为 active；pending 下必须为 pending
  scope: universal          # universal | new | legacy
  enforced_by: [skill, engine]   # engine | skill | human
  statement: |
    规则正文。
  check: |
    可选：判定式或检查方式。
  counterexample: |
    可选：反例。
  aliases: [T-07]           # 可选：历史编号/重复编号
  tests:                    # 可选：校验测试，相对仓库根路径
    - backend/tests/test_register.py
  retire_when: ""           # scope=legacy 时必填，说明退出条件
  design_refs: []           # 可选：设计文档来源引用（如 RULES_v2.md@commit#章节）
```

字段约束：

- `id` 全局唯一，格式 `^[A-Za-z0-9][A-Za-z0-9._-]*$`。全部规则统一使用新编号 `R-<域>-<三位序号>`；旧编号统一放入 `aliases`，新旧对照见 [rules-id-map.yaml](../proposals/rules-id-map.yaml)。
- `title`、`statement` 必填且非空。
- `scope`：`universal`（新旧通用）、`new`（仅新契约）、`legacy`（仅旧契约，须写 `retire_when`）。
- `enforced_by` 只能取 `engine`、`skill`、`human`，可为多项。
- `aliases`、`tests`、`design_refs` 为字符串列表；`design_refs` 用于追溯未被旧规则编号覆盖的设计来源。`tests` 中路径须指向仓库中存在的文件。
- 同一编号或别名全局只能出现一次，别名不得与其他规则主编号冲突。

`deprecated.yaml` 文件顶层是废止记录列表：

```yaml
- id: B5-31
  title: 取消的规格从版本关联摘除或删行
  reason: 由生命周期规则取代
  replaced_by: P28
  deprecated_at: "2026-12-20"
  aliases: []
```

## 校验

```bash
python3 backend/scripts/check_rules.py
```

校验内容：YAML 结构、字段与取值范围、目录与状态一致、主编号/别名全局唯一、测试文件存在。CI 会一并执行。
存在 `docs/proposals/rules-id-map.yaml` 时，还会校验：新编号已登记映射表、aliases 与 old_ids 一致、过渡旧段中的旧编号未与新规则别名重复、映射表旧编号没有丢失；`old_ids` 为空的设计新增规则必须带 `design_refs`。

## 生成规则总集

`docs/RULES.md` 由规则目录自动生成，不手改：

```bash
python3 backend/scripts/build_rules_doc.py           # 生成
python3 backend/scripts/build_rules_doc.py --check   # 检查是否最新（CI 执行）
```

迁移过渡期，尚未迁移的旧规则段落保存在 `docs/rules/legacy/unmigrated-sections.md`，
生成时附在总集末尾；每迁移一个域就从该文件移除对应段落。

## 域迁移完成标准

1. 该域全部新编号已写入 `current/` 对应文件，旧编号写入 `aliases`，字段完整。
2. 该域全部 `old_ids` 已从过渡旧段移除（含跨 §3/§4/§6/§9 的合并编号），`check_rules.py` 无重复、无遗漏。
3. 合并规则逐条对照旧文，正文未丢失约束；`status`、`scope`、`enforced_by`、`tests` 已按实现复核。
4. 已重新生成 `docs/RULES.md`，`build_rules_doc.py --check` 与相关测试通过。
