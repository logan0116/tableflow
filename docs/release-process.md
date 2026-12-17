# 发布规程

一个版本只有在「代码提交、Git 标签、GitHub Release、看板状态」指向同一件东西时才算发布。发布不构建软件包/镜像，也不执行部署。

## 发布前的必要条件

1. 六节点全部完成（版本需求设计、测试设计、开发、开发验收、测试、测试验收）
2. 本版发现数为 0（读取计算字段有效值，同时检查「本版发现」关系）
3. 看板「发布条件」计算字段为「是」
4. 三处版本号一致：`backend/pyproject.toml`、`frontend/package.json`、`backend/src/tableflow/__init__.py`
5. 全量测试通过，工作树干净

第 1、2 条由计算字段复算，第 3 条是它的展示值。缺「本版发现数」字段的版本/项目直接拒绝发布，不再退化只看六节点；请先迁移补齐该字段。

## 发布动作

`tf-release` 把「只读判定 → git tag → 推送 → GitHub Release → 发布领域命令写 released」收成一个入口，不构建软件包/镜像、不执行部署、不人工改写看板：

```bash
python3 skills/tf-release/scripts/tf_release.py --version vX.Y.Z           # 只读核验
python3 skills/tf-release/scripts/tf_release.py --version vX.Y.Z --apply   # 发布，不部署
```

- 默认只读复算发布条件并输出报告；
- `--apply` 核对版本号/干净树后打 `git tag`、推送、创建 GitHub Release，再调用后端发布领域命令 `POST /api/agent/projects/{p}/versions/{v}/release` 写 `发布状态=released` 与`发布时间`；
- board@6 项目不接受通用行写直接置 `released`；`released→planned` 仍禁止；
- 发布成功自动关闭版本号更低、其它 `planned` 未封版过程稿；`--close`/`--close-drafts` 走关闭动作并写关闭理由/时间；
- 发布不部署。部署/环境升级由独立运维流程执行，不属于 `tf-release` 的发布动作。

## 常见故障

**缺少「本版发现数」字段**：发布被拒绝；先执行迁移补齐字段并重算，再发布。

**看板发布状态写失败**：确认调用的是后端发布领域命令且已通过六节点/发现数/版本号/干净树校验；不要用通用行写绕过。

**标签指向的源码跑不起来**：说明修复没有进主干。这种情况必须补提交并重新打标签，不能靠工作树绕过。

## 数据补偿与一次性运维

不改变系统行为的数据修正（补字段、统一编号、清理历史）不建版本行，也不占六节点。它们以独立提交落地，在待办清单里记录，迁移脚本留在 `backend/scripts/` 可重放。
