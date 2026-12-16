---
name: tf-release
description: "核验并发布 tableflow board@5 某版本：默认只读按发布条件 = and(六节点全部 done, 本版发现数 == 0) 复算；--apply 时核对版本号/干净工作树、打 git tag、构建本地镜像并更新看板发布状态，不部署。取代 tf-release-status。触发词：tf-release、发布、能不能发、发布就绪、发布条件、版本状态、差什么、gate。"
---

# tf-release：这个版本能不能发，以及怎么发布？

默认只读；显式 `--apply` 才执行发布动作。发布不部署任何主机。

- 角色：系统工程
- 判定字段：`ver.stage.*`（六节点）、`ver.本版发现数`、`ver.发布条件`
- 口径来源：board@5 `rules.release_gate`

## 口径

`发布条件 = and(六节点全部 done, 本版发现数 == 0)`。

057 起本版发现缺陷就不发布：缺陷移交后续版本处理，这是常规路径，不是异常。

三个布尔（独立需求是否完成 / 依赖需求是否完成 / Bug 是否清空）自 board@4 起**降为展示字段**，只列出来对照，不参与判定——这是本技能取代 `tf-status` 的根本原因：旧技能按三布尔算，会给出错误结论。

## 用法

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow TF_AGENT=agent-tf-role
# 只读核验
python3 scripts/tf_release.py --version v1.16.0

# 真正发布（不部署）
python3 scripts/tf_release.py --version v1.16.0 --apply
```

`--apply` 的前置与动作：发布条件成立、三处版本号一致、工作树干净；打 `vX.Y.Z`
标签、构建本地 `tableflow:X.Y.Z` 镜像、把看板发布状态置为 `released` 并写发布日期。
不调用 `deploy`，不修改任何主机或镜像仓库。版本号和三处常量未对齐时直接失败，需先
提交版本号变更。

`released` / `dropped` 也能报——`dropped` 会直接给「已终止」并说明红灯与证据保留。

## 输出

```jsonc
{
  "result": "success",
  "verdict": "不可发布",
  "reason": "六节点未齐：开发=todo、开发验收=todo、测试=todo、测试验收=todo",
  "facts": {"交付范围": "独立需求 10 条、依赖需求 0 条",
            "测试范围": "用例 121 条，其中结果 pass 0 条"},
  "checks": [{"name": "六节点全部完成", "ok": false, "detail": "..."},
             {"name": "看板发布条件与复算一致", "ok": true,
              "detail": "看板=False，复算=False（口径：发布条件 = and(六节点全部 done, 本版发现数 == 0)）"},
             {"name": "本版发现数可读", "ok": true, "detail": "本版发现数=0"}]
}
```

每条判定都带复算口径与数据来源。

## 不做

- 默认不写任何字段；只有 `--apply` 写看板发布状态，不推进六灯、不改节点。
- 不部署，不调用发布主机、不发生镜像仓库推送。
- 不判断某条用例该不该失败——那是 `tf-test-check` 的事。
