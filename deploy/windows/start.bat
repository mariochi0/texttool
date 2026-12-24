@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

echo ==========================================
echo   一体化测试平台 - 本地一键部署 (Docker)
echo ==========================================

where docker >nul 2>&1
if errorlevel 1 (
  echo.
  echo [错误] 未找到 Docker，请先安装并启动 Docker Desktop:
  echo        https://www.docker.com/products/docker-desktop/
  echo.
  pause
  exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo [错误] Docker Desktop 未启动，请先打开 Docker Desktop，等待其显示 Running 后再试。
  echo.
  pause
  exit /b 1
)

echo.
echo [1/3] 构建并启动平台（首次构建会下载依赖与 Chromium，可能需要几分钟，请耐心等待）...
docker compose -f docker-compose.local.yml up --build -d
if errorlevel 1 (
  echo.
  echo [错误] 启动失败，请查看上方日志，或执行以下命令排查:
  echo        docker compose -f docker-compose.local.yml logs
  echo.
  pause
  exit /b 1
)

echo.
echo [2/3] 等待服务就绪...
powershell -NoProfile -Command "for ($i=0; $i -lt 45; $i++) { try { Invoke-WebRequest -UseBasicParsing http://localhost:8080/health -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Seconds 2 } }; exit 1"
if errorlevel 1 (
  echo [警告] 服务启动较慢，尚未通过健康检查，请稍后手动访问 http://localhost:8080
) else (
  echo [3/3] 启动成功，正在打开浏览器...
  start "" http://localhost:8080
)

echo.
echo 访问地址: http://localhost:8080
echo 默认账号: admin / Admin12345
echo 数据文件: %~dp0..\data\preview.db
echo.
echo 停止服务请双击 deploy\windows\stop.bat
echo.
pause
