#!/usr/bin/env bash
# 一条命令拉起本地开发环境：装依赖 → 建库灌示例 → 起后端与前端。
#
# 用法：
#   bash scripts/dev.sh              # 首次会自动装依赖并写入示例项目
#   bash scripts/dev.sh --no-seed    # 空库启动，不写示例数据
#   bash scripts/dev.sh --fresh      # 重建本地库（旧库先备份到 data/backups/）
#
# 端口固定：后端8000（frontend/vite.config.ts 的代理指向它）、前端5173。
# 端口被占用时直接报错，避免起了却打不开正确地址。
# Ctrl-C 同时停掉两个进程。

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
DB="$ROOT/data/tableflow.db"
LOG_DIR="$ROOT/.dev-logs"

SEED=1
FRESH=0
for arg in "$@"; do
  case "$arg" in
    --no-seed) SEED=0 ;;
    --fresh) FRESH=1 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "未知参数：$arg（可用：--no-seed、--fresh）" >&2; exit 2 ;;
  esac
done

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "缺少 $1，请先安装：$2" >&2; exit 1; }
}
need_cmd uv "https://docs.astral.sh/uv/"
need_cmd node "https://nodejs.org/"
need_cmd npm "随 Node 一起安装"
need_cmd curl "系统自带"

port_busy() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}
for p in 8000 5173; do
  if port_busy "$p"; then
    echo "端口$p已被占用，先停掉占用的进程（或换机器上的另一个终端会话）" >&2
    exit 1
  fi
done

if [ ! -x "$BACKEND/.venv/bin/python" ]; then
  echo "[1/4] 安装后端依赖（uv sync）…"
  (cd "$BACKEND" && uv sync)
else
  echo "[1/4] 后端依赖已就绪"
fi

if [ ! -d "$FRONTEND/node_modules" ]; then
  echo "[2/4] 安装前端依赖（npm ci）…"
  (cd "$FRONTEND" && npm ci)
else
  echo "[2/4] 前端依赖已就绪"
fi

if [ "$FRESH" = 1 ] && [ -f "$DB" ]; then
  mkdir -p "$ROOT/data/backups"
  bak="$ROOT/data/backups/tableflow-$(date +%Y%m%d-%H%M%S).db"
  cp "$DB" "$bak"
  rm -f "$DB" "$DB-wal" "$DB-shm"
  echo "旧库已备份到 ${bak#"$ROOT/"}"
fi
FIRST_RUN=0
[ -f "$DB" ] || FIRST_RUN=1

mkdir -p "$LOG_DIR"
PIDS=()
cleanup() {
  trap - INT TERM EXIT
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
  echo
  echo "已停止。日志在 ${LOG_DIR#"$ROOT/"}/"
}
trap cleanup INT TERM EXIT

echo "[3/4] 准备本地库并启动后端 http://127.0.0.1:8000 …"
# 先建库：读接口在库不存在时返回503，先建库才能用 health 判断就绪。
(
  cd "$BACKEND"
  TABLEFLOW_DB="$DB" .venv/bin/python - <<'PY'
from tableflow.config import db_path
from tableflow.db import connect_write, init_schema

conn = connect_write(db_path())
init_schema(conn)
conn.close()
PY
)

(
  cd "$BACKEND"
  TABLEFLOW_DB="$DB" TABLEFLOW_AUTH_MODE="${TABLEFLOW_AUTH_MODE:-legacy}" \
    exec "$BACKEND/.venv/bin/python" -m uvicorn tableflow.app:app --reload --port 8000
) >"$LOG_DIR/backend.log" 2>&1 &
PIDS+=("$!")

backend_ready=0
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    backend_ready=1
    break
  fi
  if ! kill -0 "${PIDS[0]}" 2>/dev/null; then
    echo "后端启动失败，最后20行日志：" >&2
    tail -20 "$LOG_DIR/backend.log" >&2
    exit 1
  fi
  sleep 1
done
if [ "$backend_ready" != 1 ]; then
  echo "后端60秒内未就绪，health 返回：" >&2
  curl -sS http://127.0.0.1:8000/api/health >&2 || true
  echo >&2
  echo "日志：${LOG_DIR#"$ROOT/"}/backend.log" >&2
  exit 1
fi

if [ "$SEED" = 1 ] && [ "$FIRST_RUN" = 1 ]; then
  echo "    首次运行，写入示例项目…"
  if ! (cd "$ROOT" && "$BACKEND/.venv/bin/python" data/load_demo_project.py); then
    echo "    示例数据写入失败，看板仍可打开但为空" >&2
  fi
fi

echo "[4/4] 启动前端 http://127.0.0.1:5173 …"
(cd "$FRONTEND" && exec npm run dev) >"$LOG_DIR/frontend.log" 2>&1 &
PIDS+=("$!")

for _ in $(seq 1 60); do
  curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1 && break
  sleep 1
done

echo
echo "  看板     http://127.0.0.1:5173"
echo "  接口文档 http://127.0.0.1:8000/docs"
echo "  健康检查 http://127.0.0.1:8000/api/health"
echo "  日志     ${LOG_DIR#"$ROOT/"}/"
echo
echo "Ctrl-C 停止。"

wait
