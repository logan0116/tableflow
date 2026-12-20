---
name: tf-bug-link-case
description: "场景5：把已有用例关联到bug的关联用例字段。只追加 bug.关联用例；支持一次多个case、重复幂等、一个case可关联多个bug；不创建case、不改case来源字段、不改bug其他字段；测试阶段也可用；不走确认单。触发词：tf-bug-link-case、bug关联用例、挂载已有用例、缺陷关联用例。"
---

# tf-bug-link-case：把已有用例关联到 bug

这个技能只负责“bug 相关用例的关联”这一阶段：把**已存在**的用例追加到`bug.关联用例`。

- 不创建用例；
- 不修改用例的来源字段（`来源独立需求`/`来源依赖需求`/`来源bug`）；
- 不修改 bug 的其他字段（标题、状态、严重度、来源、发现版本、证据等）；
- 不建 run、不写版本关系；
- 支持一次关联多个用例；一个用例可以被多个 bug 关联；重复关联幂等；
- 第四灯已绿、进入测试阶段之后仍可使用（因为它不新增用例）。

## 何时用

- 用户自建bug：`tf-create-case`已经把验证用例写入`case.来源bug`，现在补齐`bug.关联用例`（双向写入只在这种场景发生）。
- test-check发现的bug：复用已有规格用例，只需把已有用例追加到`bug.关联用例`；用例原来源字段保持不变。
- 一个bug需要挂多条已有用例，或同一用例要复用到多个bug。

## 何时不用

- 还没有用例、需要新建 → `tf-create-case`。
- 要把用例纳入版本/建run → 后续`tf-test-plan`（1.20.8）。
- 登记bug → `tf-register`。

## 命令

```bash
export TF_BASE=http://localhost:8090
export TF_PROJECT=tableflow2
export TF_API_KEY=...

# 预览
python3 scripts/tf_bug_link_case.py --bug BUG-v1.20.4-01 \
  --case 083-US1-AS1 --case 083-US1-AS2 --dry-run

# 写入
python3 scripts/tf_bug_link_case.py --bug BUG-v1.20.4-01 \
  --case 083-US1-AS1 --case 083-US1-AS2 --apply
```

- `--bug`：缺陷编号，必须是已存在bug行；
- `--case`：已有用例编号，可重复，至少一个；
- 重复/已关联的case会去重；不产生重复项；
- 一个case关联多个bug：分别对每个bug执行本技能即可（关系由`bug.关联用例`承载）；
- 本技能只 PATCH bug行的`关联用例`，不写case表；
- 无确认单；`--dry-run`只读预览。

回执为 JSON（`result`/`mode`/`checks`/`writes`/`readback`/`counts`），退出码 0=success、1=failed、2=unknown。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
