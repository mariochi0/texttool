#!/bin/sh
set -e

mkdir -p /data

# 首次启动且没有数据库文件时，导入仓库内置的示例/迁移数据
if [ ! -f /data/preview.db ] && [ "${SEED_PREVIEW_DATA:-true}" = "true" ] && [ -f /app/seed/preview.db ]; then
  cp /app/seed/preview.db /data/preview.db
  echo "[init] 已从内置数据初始化数据库: /data/preview.db"
fi

python -m alembic upgrade head

python -m app.cli create-admin \
  --username "${ADMIN_USERNAME:-admin}" \
  --password "${ADMIN_PASSWORD:-Admin12345}" \
  --email "${ADMIN_EMAIL:-admin@example.com}" || true

exec "$@"
