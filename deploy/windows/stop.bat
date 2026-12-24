@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

echo 正在停止一体化测试平台...
docker compose -f docker-compose.local.yml down
echo 已停止。数据仍保存在 deploy\data\preview.db，不会丢失。
pause
