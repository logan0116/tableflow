#!/usr/bin/env bash
# 把 tableflow 的十五个技能安装到指定技能目录。
#
# 用法：
#   bash scripts/install-skills.sh <目标技能目录>              # 装全部十五个
#   bash scripts/install-skills.sh <目标技能目录> tf-dev-plan  # 只装指定技能
#
# 例：
#   bash scripts/install-skills.sh ~/.dsh/skills               # 用户级，所有项目可用
#   bash scripts/install-skills.sh .dsh/skills                 # 项目级，随项目走
#
# 目标目录由调用者决定；重复执行即升级（覆盖），不会产生重复目录，也不会带缓存。
set -euo pipefail

TARGET="${1:-}"
shift || true

if [ -z "$TARGET" ]; then
  echo "用法：bash scripts/install-skills.sh <目标技能目录> [技能名...]" >&2
  echo "例：  bash scripts/install-skills.sh ~/.dsh/skills" >&2
  echo "      bash scripts/install-skills.sh .dsh/skills tf-dev-plan tf-dev-check" >&2
  echo >&2
  echo "可用技能：" >&2
  for name in $(ls "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/skills"); do
    echo "  - $name" >&2
  done
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_DIR="$ROOT/skills"
ALL=(tf-dev-plan tf-dev-implement tf-dev-check tf-test-plan tf-test-implement tf-test-check tf-register tf-release tf-lifecycle tf-init tf-work tf-create-case tf-bug-link-case tf-two-agent-lead tf-rule-consistency)
# v1.17.0 起 tf-release-status 收口为 tf-release；安装时清掉旧目录，避免并存两套入口。
RETIRED=(tf-release-status)

if [ "$#" -gt 0 ]; then
  SELECTED=("$@")
else
  SELECTED=("${ALL[@]}")
fi

for name in "${SELECTED[@]}"; do
  if [ ! -f "$SKILLS_DIR/$name/SKILL.md" ]; then
    echo "缺少技能：$name（$SKILLS_DIR/$name/SKILL.md 不存在）" >&2
    exit 1
  fi
done

mkdir -p "$TARGET"

for name in "${RETIRED[@]}"; do
  if [ -e "$TARGET/$name" ]; then
    rm -rf "$TARGET/$name"
    echo "清理已退役技能：$TARGET/$name"
  fi
done

for name in "${SELECTED[@]}"; do
  src="$SKILLS_DIR/$name"
  dst="$TARGET/$name"
  if [ -e "$dst" ] && ! cmp -s "$src/SKILL.md" "$dst/SKILL.md"; then
    echo "覆盖已存在的技能：$dst"
  fi
  rm -rf "$dst"
  cp -R "$src" "$dst"
  find "$dst" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
  find "$dst" -type f -name "*.pyc" -delete 2>/dev/null || true
done

# 071 / DEP-13：安装脚本摘要清单（按相对路径列出已安装技能文件的 SHA-256）。
MANIFEST="$TARGET/MANIFEST.sha256"
: > "$MANIFEST"
for name in "${SELECTED[@]}"; do
  while IFS= read -r -d '' file; do
    rel="${file#"$TARGET"/}"
    (cd "$TARGET" && sha256sum "$rel") >> "$MANIFEST"
  done < <(find "$TARGET/$name" -type f -print0 | LC_ALL=C sort -z)
done

echo "已安装 ${#SELECTED[@]} 个技能到：$TARGET"
for name in "${SELECTED[@]}"; do
  echo "  - $name"
done
echo "脚本摘要清单：$MANIFEST"
