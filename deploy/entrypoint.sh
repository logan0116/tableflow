#!/bin/sh
# 容器以 root 启动，修正数据卷属主后降权运行（090-25：非 root 运行）。
# Render 这类没有持久磁盘的环境：首次启动时从镜像内的种子库复制一份 demo 数据，
# 之后的重启沿用同一份文件；生产部署（/data 已有库）不会触发复制。
set -eu
mkdir -p /data
chown -R tableflow:tableflow /data
if [ ! -f /data/tableflow.db ] && [ -f /app/data/demo-seed.db ]; then
  cp /app/data/demo-seed.db /data/tableflow.db
  chown tableflow:tableflow /data/tableflow.db
  echo "[entrypoint] demo seed copied to /data/tableflow.db"
fi
exec gosu tableflow "$@"
