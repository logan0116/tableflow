#!/usr/bin/env bash
# 把 tableflow 部署到远端主机（docker compose，单端口，前后端同容器）。
#
# 用法：
#   bash deploy/deploy.sh --env dev                  # 部署到开发环境（117 本机）
#   bash deploy/deploy.sh --env test                 # 部署到测试环境（155）
#   bash deploy/deploy.sh --env test --seed          # 同时重建数据（seed.sh 会先备份旧库）
#   bash deploy/deploy.sh --env dev --allow-dirty     # 跳过工作树干净检查（仅本地调试）
#
# 环境到主机的映射写在 deploy/.env（不入库，已 gitignore）：DEV_HOST / TEST_HOST。
# 未指定 --env 且没有显式 HOST 时直接报错，避免把构建推到错误的机器。
# 默认不 seed：线上可能有通过 Agent 写入的项目，重建会把它们清掉。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/.env" ]; then
  # shellcheck disable=SC1091
  . "$SCRIPT_DIR/.env"
fi

DEST="${DEST:-/srv/tableflow}"
PORT="${PORT:-8090}"
SSH_OPTS=(-F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=accept-new)

# 051：环境到主机的映射。地址只从显式配置来，脚本不猜默认值。
SEED=0
ALLOW_DIRTY=0
ENV_NAME=""
while [ $# -gt 0 ]; do
  case "$1" in
    --env) ENV_NAME="${2:-}"; shift 2 ;;
    --env=*) ENV_NAME="${1#*=}"; shift ;;
    --seed) SEED=1; shift ;;
    --allow-dirty) ALLOW_DIRTY=1; shift ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "未知参数：$1（可用：--env dev|test、--seed）" >&2; exit 2 ;;
  esac
done

case "$ENV_NAME" in
  dev)
    HOST="${DEV_HOST:?开发环境地址未配置：请在 deploy/.env 设 DEV_HOST（如 root@host）}"
    ;;
  test)
    HOST="${TEST_HOST:?测试环境地址未配置：请在 deploy/.env 设 TEST_HOST（如 root@host）}"
    ;;
  "")
    if [ -n "${HOST:-}" ]; then
      echo "警告：未指定 --env，按显式 HOST=$HOST 部署（兼容旧用法）" >&2
      ENV_NAME="unspecified"
    else
      echo "必须指定目标环境：bash deploy/deploy.sh --env dev|test" >&2
      exit 2
    fi
    ;;
  *) echo "--env 只能是 dev 或 test，当前：$ENV_NAME" >&2; exit 2 ;;
esac

if [ -n "${DEV_HOST:-}" ] && [ "${DEV_HOST}" = "${TEST_HOST:-}" ]; then
  echo "警告：开发环境与测试环境指向同一主机（$DEV_HOST），硬件隔离未生效" >&2
fi

echo "== 目标环境：$ENV_NAME（$HOST）"

# 远端命令里拼接的路径/端口先转义，避免 .env 里的值被当成 shell 语法执行。
QDEST=$(printf %q "$DEST")
QPORT=$(printf %q "$PORT")
# 镜像 tag 由 git tag 驱动（单一真源）；无 tag 时回退当前版本号。
VERSION="${TABLEFLOW_VERSION:-$(git describe --tags --abbrev=0 2>/dev/null || echo v1.0.2)}"
VERSION="${VERSION#v}"
QVERSION=$(printf %q "$VERSION")

# 061：部署必须能对上一个提交。工作树有未提交改动时拒绝，避免线上产物无法复现。
GIT_SHA=$(git rev-parse HEAD 2>/dev/null || true)
if [ -z "$GIT_SHA" ]; then
  echo "无法读取 git 提交号：请在 git 仓库内执行部署" >&2
  exit 2
fi
if [ "$ALLOW_DIRTY" != "1" ]; then
  DIRTY=$(git status --porcelain --untracked-files=no || true)
  if [ -n "$DIRTY" ]; then
    echo "工作树有未提交改动，拒绝部署（确认后用 --allow-dirty 跳过）：" >&2
    echo "$DIRTY" >&2
    exit 2
  fi
fi
QGIT_SHA=$(printf %q "$GIT_SHA")

health() {
  ssh "${SSH_OPTS[@]}" "$HOST" \
    "curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:${QPORT}/api/health" 2>/dev/null || echo "000"
}

echo "== 1/4 rsync → $HOST:$DEST"
rsync -az --delete \
  --exclude '.git' --exclude '.agent-teams' \
  --exclude 'backend/.venv' --exclude 'backend/**/__pycache__' --exclude 'backend/.pytest_cache' \
  --exclude 'frontend/node_modules' --exclude 'data/*.db*' --exclude 'data/backups' --exclude 'deploy/data' --exclude '/dist' --exclude 'frontend/dist' \
  --exclude '.tmp-*' --exclude 'deploy/.env' --exclude 'deploy/pilot.env' --exclude 'release' --exclude '.dsh' \
  -e "ssh -F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=accept-new" \
  ./ "$HOST:$DEST/"

echo "== 2/4 构建并启动"
ssh "${SSH_OPTS[@]}" "$HOST" "cd ${QDEST} && TABLEFLOW_VERSION=${QVERSION} GIT_SHA=${QGIT_SHA} docker compose -f deploy/docker-compose.yml up -d --build"

echo "== 2.5/4 等待服务就绪"
code="000"
for _ in $(seq 1 30); do
  code=$(health)
  [ "$code" = "200" ] && break
  sleep 1
done
if [ "$code" = "200" ]; then
  echo "ready=200"
elif [ "$SEED" = "1" ]; then
  echo "ready=$code（enforced 下尚未签发 key；seed 后复验）"
else
  echo "健康检查失败（$code）：enforced 模式下需先对库签发 API key（backend/scripts/tf_keys.py issue）" >&2
  exit 1
fi

if [ "$SEED" = "1" ]; then
  echo "== 3/4 重建数据（--seed，seed.sh 内部会先备份旧库）"
  ssh "${SSH_OPTS[@]}" "$HOST" "docker exec tableflow sh /app/seed.sh"
  echo 'seed key 位于容器 /data/seed-key.txt；技能侧：export TF_API_KEY=$(docker exec tableflow cat /data/seed-key.txt)'
  code=$(health)
  if [ "$code" != "200" ]; then
    echo "seed 后健康检查仍失败（$code）" >&2
    exit 1
  fi
  echo "ready=200（seed 后复验）"
else
  echo "== 3/4 跳过数据初始化（默认不动数据；需要重建请加 --seed）"
fi

echo "== 4/4 验证"
ssh "${SSH_OPTS[@]}" "$HOST" "curl -sS -o /dev/null -w 'api=%{http_code}\n' http://127.0.0.1:${QPORT}/api/projects; curl -sS -o /dev/null -w 'ui=%{http_code}\n' http://127.0.0.1:${QPORT}/; curl -sS http://127.0.0.1:${QPORT}/api/projects"
echo
echo "部署完成：环境=$ENV_NAME 主机=$HOST http://${HOST#*@}:$PORT/"
