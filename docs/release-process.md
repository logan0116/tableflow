# 发布规程

一个版本只有在「代码提交、镜像、看板状态」三者指向同一件东西时才算发布。任何一环对不上，发布记录就失去意义。

## 发布前的必要条件

1. 六节点全部完成（版本需求设计、测试设计、开发、开发验收、测试、测试验收）
2. 本版发现数为 0
3. 看板「发布条件」计算字段为「是」
4. 三处版本号一致：`backend/pyproject.toml`、`frontend/package.json`、`backend/src/tableflow/__init__.py`
5. 全量测试通过，工作树干净

第 1、2 条由计算字段复算，第 3 条是它的展示值。缺字段的老项目会退化为只看六节点，此时先补字段再发布。

## 发布动作

`tf-release` 已把「只读判定 → tag → 本地镜像 → 看板置 released」收成一个入口，不执行部署：

```bash
python3 skills/tf-release/scripts/tf_release.py --version vX.Y.Z           # 只读核验
python3 skills/tf-release/scripts/tf_release.py --version vX.Y.Z --apply   # 发布，不部署
```

下面的部署步骤仍需按发布责任单独执行。

```bash
# 1. 确认工作树干净
git status --porcelain --untracked-files=no

# 2. 打标签
git tag vX.Y.Z  # 也可用 tf-release --apply 自动完成 tag、镜像与看板状态

# 3. 部署（脚本会拒绝脏工作树，并把提交号注入镜像）
bash deploy/deploy.sh --env test

# 4. 核对三者一致
ssh root@192.168.1.155 'docker inspect tableflow --format "{{.Config.Image}}"; curl -s http://127.0.0.1:8090/api/health'
git rev-parse HEAD
git describe --tags --abbrev=0
```

健康接口返回的 `version` 与 `commit` 必须分别等于标签与标签指向的提交。镜像标签必须等于版本号。

5. 在看板上把发布状态置为已发布，填发布时间

## 常见故障

**镜像重建却报旧版本号**：三处版本号漏改，健康接口读的是代码里的常量。补改后重新提交，删掉旧标签重打，再部署一次。

**健康接口的提交号与标签不一致**：部署用了工作树而非标签内容。脚本已能拦住脏工作树，但 `--allow-dirty` 会跳过检查，只用于本地调试。

**标签指向的源码跑不起来**：说明修复没有进主干。这种情况必须补提交并重新打标签，不能靠工作树绕过。

## 数据补偿与一次性运维

不改变系统行为的数据修正（补字段、统一编号、清理历史）不建版本行，也不占六节点。它们以独立提交落地，在待办清单里记录，迁移脚本留在 `backend/scripts/` 可重放。
