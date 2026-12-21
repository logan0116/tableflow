---
name: tf-release
description: "核验并发布 tableflow 版本（board@8/protocol@5 与旧契约兼容）：默认只读按发布条件 = and(六节点全部 done, 本版发现数 == 0，且本版发现关系为空) 复算；--apply 打 git tag、推送并创建 GitHub Release、更新看板发布状态，不构建软件包/镜像、不部署。支持 --close / --close-drafts 关闭 planned 未封版版本为 dropped（写关闭理由/时间；本版发现非空且⑥非failed拒绝绕过），以及 --drop-for-bug 将本版发现非空版本处置为⑥failed+dropped+关闭理由/时间（保留历史/交付/发布事实）；发布成功时自动关闭版本号更低的中间过程稿。触发词：tf-release、发布、关闭版本、清空过程稿、dropped、drop-for-bug、git tag、GitHub Release、发布条件、gate。"
---

# tf-release：这个版本能不能发，怎么发，过程稿怎么清？

默认只读；显式 `--apply` 才执行写入。发布不构建软件包/镜像、不部署任何主机；发布产物是 **git tag + GitHub Release + 看板发布状态**。

- 角色：系统工程
- 判定字段：`ver.stage.*`（六节点）、`ver.本版发现`、`ver.本版发现数`、`ver.发布条件`
- 口径来源：`docs/RULES.md` 现行规则（R-REL-001/002/003/007/008/009/010、R-BUG-011）与对应契约

## 发布

`发布条件 = and(六节点全部 done, 本版发现数 == 0)`，且 `ver.本版发现` 关系为空；缺发现数字段或关系非空不得发布。

`--apply` 前置与动作：
1. 发布条件成立、三处版本号一致（pyproject/package.json/`__init__.py`）、工作树干净；
2. 确保本地 git tag `vX.Y.Z` 指向 HEAD、推送到 `origin`；
3. 通过 `gh release create --verify-tag` 创建 GitHub Release（已存在则跳过）；
4. 写`发布状态=released`、`发布时间`；
5. 自动把**版本号低于本版、其它`planned`且未封版**的中间版本置为`dropped`（写关闭理由/时间），清空过程稿；版本号更高的未来计划不动。

不构建 Docker 镜像/软件包、不调用部署脚本、不改六灯。

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow2 TF_AGENT=agent-dev
python3 scripts/tf_release.py --version v1.20.13                # 只读核验
python3 scripts/tf_release.py --version v1.20.13 --apply        # 发布 + 自动清空更低过程稿
python3 scripts/tf_release.py --version v1.20.13 --apply --notes "Release notes"
```

## 关闭版本（清空过程稿）

- 关闭 = `发布状态=dropped`，写`关闭理由`/`关闭时间`；不删除版本、不改六灯/范围/用例/run/证据；
- 入口：
  ```bash
  # 关闭单个版本（默认预览，--apply 才写）
  python3 scripts/tf_release.py --version v1.20.10 --close --reason "过程稿收敛" --apply

  # 批量关闭过程稿（可加 --before v1.20.13 只关更低版本；不加则关全部 planned 未封版）
  python3 scripts/tf_release.py --close-drafts --reason "过程稿收敛" --before v1.20.13 --apply
  ```
- 只允许`planned`且未封版（无 sealed 交付）版本；`released`不可关闭；已封版不可关闭；`dropped`重复关闭幂等；
- **DEP-25-BR**：本版发现非空且⑥不是 `failed` 的版本，普通 `--close`/`--close-drafts` 一律拒绝（整批先预检、不半关闭），不得绕过缺陷处置；⑥已 `failed` 的版本可正常关闭，或使用 `--drop-for-bug`；
- `--close`/`--close-drafts` 必填 `--reason`；`--close` 必须 `--version`；`--close-drafts` 用 `--before` 限定范围，不与 `--version` 同用；
- 关闭不构建镜像/软件包、不打 tag、不创建 GitHub Release。

## bug 发现版本处置（094 + DEP-25-BR，`--drop-for-bug`）

供`tf-register`登记新bug时内部调用：
```bash
python3 scripts/tf_release.py --version v1.20.13 --drop-for-bug --reason "发现缺陷 BUG-..." --apply
```
- 后端 `bug-found` 在同一事务复核版本「本版发现」：非空时无论⑥当前为 `todo`/`doing`/`failed`/`done`，都置⑥`测试验收=failed`、`发布状态=dropped`、补写`关闭理由`/`关闭时间`、`alive=false`；发布条件为 false；
- 已 `dropped` 但⑥仍 `done` 时只补⑥`failed` 与缺失关闭字段；已存在关闭理由/时间不重复改写，重复处置幂等；
- 允许 `planned`、封版 `sealed`、`released`、`dropped` 版本执行（封版/已发布也改状态；`released→planned`仍禁止）；只改上述字段，保留其余六节点/范围/用例/run/测试版本号/缺陷关联/发布时间与交付记录；
- 旧契约缺「本版发现」字段时保留 094 兼容：仅⑥=`done` 触发，非 done 幂等无变化；缺关闭字段安全跳过；
- 默认只读预览，`--apply`才写；与 `--close`/`--close-drafts`/发布动作互斥；普通关闭不得绕过本版发现非空版本，⑥未 `failed` 的发现版应使用 `--drop-for-bug`。

## 输出

报告给出 `verdict`/`reason`/`gate`、`drafts_closed`/`drafts_skipped`、`checks`、`writes` 与 git tag/GitHub Release 检查结果；每条判定带复算口径。

## 不做

- 不构建软件包/镜像、不部署、不推镜像仓库。
- 不推进六灯、不改节点、不改范围/用例/run。
- 不删除版本行；`dropped` 与 `released` 版本均不可物理删除且历史只读；不关闭`released`或已封版版本。
- 不判断某条用例该不该失败——那是 `tf-test-check` 的事。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 133-AR：⑥终态/released/dropped 版本 `alive=false`；单活范围挂载约束与历史回填兼容；未通过对象仅显式 `version.remount` 重挂载。
- 131-AR：发布预检/发布/普通关闭统一按有效范围判定，只有当前有效显式顺延/重挂载账本可排除未通过项；无有效账本或 125 过期仍严格阻断，不放宽门禁、不伪造完成或改写历史。
