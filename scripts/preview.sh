#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
PYTHON_BIN="${PYTHON_BIN:-$BACKEND_DIR/.venv/bin/python}"
PORT="${PORT:-8080}"

if [ ! -x "$PYTHON_BIN" ]; then
  echo "未找到后端虚拟环境: $PYTHON_BIN"
  echo "请先执行: cd backend && python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'"
  exit 1
fi

echo "[1/4] 构建前端..."
cd "$FRONTEND_DIR"
npm run build

echo "[2/4] 迁移 SQLite 预览库..."
cd "$BACKEND_DIR"
export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///./preview.db}"
export SECRET_KEY="${SECRET_KEY:-preview-secret-key-change-me-32-bytes-min}"
"$PYTHON_BIN" -m alembic upgrade head

echo "[3/4] 创建预览管理员..."
"$PYTHON_BIN" -m app.cli create-admin \
  --username "${ADMIN_USERNAME:-admin}" \
  --password "${ADMIN_PASSWORD:-Admin12345}" \
  --email "${ADMIN_EMAIL:-admin@example.com}"

echo "[4/4] 启动单端口服务: http://localhost:${PORT}"
echo "预览账号: ${ADMIN_USERNAME:-admin} / ${ADMIN_PASSWORD:-Admin12345}"
exec "$PYTHON_BIN" -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
