# Unified Test Platform

内部自用的一体化测试平台，首期覆盖测试管理、接口自动化、UI 自动化与 AI 用例 / 失败归因。

## 文档

- [首期 PRD 与功能清单](docs/phase1-prd.md)
- [数据模型设计](docs/data-model.md)
- [API 接口约定](docs/api-contract.md)

## 目录结构

```text
.
├── backend/               # FastAPI + SQLAlchemy + Alembic + Celery
│   ├── app/
│   │   ├── api/v1/        # 按领域拆分的路由（当前为占位实现）
│   │   ├── core/          # 配置
│   │   ├── db/            # 连接、Base、Mixin
│   │   ├── models/        # SQLAlchemy 模型（待按数据模型填充）
│   │   ├── schemas/       # Pydantic 公共响应模型
│   │   ├── services/      # 领域服务
│   │   ├── runner/        # 执行器协议与结果结构
│   │   ├── worker/        # Celery 应用
│   │   └── main.py
│   ├── alembic/           # 数据库迁移
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/              # Vue 3 + TypeScript + Element Plus + Vite
│   ├── src/
│   │   ├── api/           # Axios 实例
│   │   ├── components/    # 公共组件
│   │   ├── layouts/       # 应用布局
│   │   ├── router/        # 路由
│   │   ├── styles/        # 全局样式
│   │   └── views/         # 页面骨架
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── runner/                # Playwright Runner 镜像骨架
├── deploy/                # Docker Compose 与本地环境变量
└── docs/                  # PRD、数据模型、API 契约
```

## Trae 单端口预览（无 Docker）

如果 Trae 运行/预览只能暴露一个固定端口（出现 `dynamic target port not allowed` 等报错），可以使用单端口预览脚本：前端构建后由 FastAPI 同端口托管，数据库使用 SQLite，不需要 PostgreSQL/Redis/MinIO。

首次准备依赖：

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cd ../frontend && npm install
```

启动：

```bash
cd ..
bash scripts/preview.sh
```

默认监听 `8080`（与 Trae 预览的默认目标端口一致），默认账号：`admin / Admin12345`。

首次执行 UI 用例前需准备 Playwright 浏览器：

```bash
cd backend
.venv/bin/python -m playwright install chromium
```

如果环境中已有 Chrome / Chromium，也可以直接指定可执行文件路径，跳过下载：

```bash
BROWSER_EXECUTABLE_PATH=/path/to/chrome bash scripts/preview.sh
```

启动后请在 Trae 的预览面板中打开，不要手动把公开链接里的端口改成 `16000`；`16000` 是预览代理自身，会报 `dynamic target port not allowed`。

如果 8080 被占用，可以换一个固定端口：

```bash
PORT=8081 bash scripts/preview.sh
```

## 部署到自己的电脑（Windows + Docker Desktop，一键部署）

适合单人在 Windows 10/11 自己电脑上长期使用：单容器内置后端、前端、SQLite 与 Playwright Chromium，不需要额外安装 PostgreSQL / Redis / MinIO。

### 方式 A：全自动安装（一条命令，推荐）

在 Windows 上打开 PowerShell，复制粘贴下面这一整行命令并回车（会弹出 UAC 管理员确认，点“是”）：

```powershell
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $f="$env:TEMP\install-test-platform.ps1"; if(Test-Path $f){Remove-Item $f -Force}; (New-Object Net.WebClient).DownloadFile('https://raw.githubusercontent.com/mariochi0/texttool/trae/agent-ZsVLeW/deploy/windows/install-all.ps1',$f); Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$f`""
```

脚本会自动完成：
- 检查并通过 winget 安装 Git、Docker Desktop（如缺失）
- 启动 Docker Desktop 并等待引擎就绪
- 把代码下载到 `%USERPROFILE%\texttool`
- 构建镜像并启动平台（自动迁移内置数据）
- 等待健康检查通过后打开 http://localhost:8080

> 如果 Docker Desktop 是刚安装的，脚本提示引擎未就绪，请先重启电脑，再重新执行一次上面的命令即可。

### 方式 B：手动安装（已安装 Docker Desktop）

双击 `deploy\windows\start.bat`，或在 PowerShell 中运行：

```powershell
cd $env:USERPROFILE
git clone -b trae/agent-ZsVLeW https://github.com/mariochi0/texttool.git
cd texttool
.\deploy\windows\start.bat
```

首次启动会构建镜像并下载 Playwright Chromium，需要几分钟；启动完成后自动打开：

- 访问地址：http://localhost:8080
- 默认账号：`admin / Admin12345`
- API 文档：http://localhost:8080/docs

> 首次启动会自动把仓库内置的会话数据（`deploy/seed/preview.db`，包含当前的项目、用例、UI 元素库、执行记录）复制到 `deploy/data/preview.db`，无需手动初始化。

### 停止 / 重启 / 升级

- 停止服务：双击 `deploy\windows\stop.bat`，或 `docker compose -f docker-compose.local.yml down`
- 再次启动：`docker compose -f docker-compose.local.yml up -d`（不需要重新 build）
- 升级代码：`git pull` 后重新执行 `start.bat`，数据保存在 `deploy\data`，不会丢失

### 数据与备份

- 所有运行时数据（项目、用例、元素库、执行记录）都在 `deploy\data\preview.db` 一个文件里。
- 备份：直接复制 `deploy\data\preview.db` 到别处即可。
- 恢复：停止服务后，把备份文件覆盖回 `deploy\data\preview.db`，再启动。
- 重置为内置初始数据：停止服务后删除 `deploy\data\preview.db`，再次启动会自动重新从 `deploy/seed/preview.db` 初始化。
- 如果想让本地从空数据库开始：把 `deploy/docker-compose.local.yml` 里的 `SEED_PREVIEW_DATA` 改为 `"false"`，删除 `deploy\data\preview.db` 后重启（会用 `ADMIN_USERNAME / ADMIN_PASSWORD` 自动创建管理员）。
- 在容器中测试你电脑上的其他本地服务时，请使用 `http://host.docker.internal:<端口>` 而不是 `127.0.0.1`；测试平台自身仍使用环境里配置的 `http://127.0.0.1:8080`。

## 快速启动（Docker Compose 开发环境）

```bash
cp deploy/.env.example deploy/.env
cd deploy
docker compose up --build -d
```

启动后：

- 前端：http://localhost:8080
- 后端健康检查：http://localhost:8000/api/v1/health
- API 文档：http://localhost:8000/docs
- MinIO 控制台：http://localhost:9001

初始化数据库与管理员：

```bash
cd deploy
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.cli create-admin \
  --username admin --password 'Admin12345' --email admin@example.com
```

## 本地开发

### 后端

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../deploy/.env.example .env    # 按需修改连接地址
uvicorn app.main:app --reload
```

先用 Compose 启动依赖：`cd deploy && docker compose up -d postgres redis minio minio-init`。

### 前端

```bash
cd frontend
npm install
npm run dev
```

Vite 已将 `/api` 代理到 `http://localhost:8000`。

## 账号

首次使用需要通过 CLI 创建管理员账号（见上方“初始化数据库与管理员”）。创建后可在 `/login` 登录。

## 当前状态

- 数据库：24 张业务表已落成 SQLAlchemy 模型，初始 Alembic 迁移可执行。
- 后端：已实现本地账号登录 / 当前用户 / 修改密码，项目、成员、模块、环境、变量、接口定义 CRUD，OpenAPI / Swagger 导入（JSON / YAML），UI 元素库（多定位器、版本快照、启停用），录制会话 API（远程操作页面、自动抓取元素、生成用例草稿），用例 CRUD、版本快照、评审状态流转与调试执行，测试计划 CRUD、用例编排、激活/归档、批量执行与执行批次/结果查询，以及 AI 项目配置、AI 用例草稿、自然语言转步骤、失败归因与草稿箱（编辑/采纳/拒绝/反馈）。
- 前端：已完成登录页、路由鉴权、左侧功能导航、工作台（项目与执行统计、最近执行）、项目管理、接口管理、UI 元素库（列表筛选、定位器编排、版本与状态、录制脚本入口）、用例管理（列表、录制脚本弹窗、步骤编排器、变量提取、断言、UI 步骤、调试结果与截图）、项目设置（环境/变量管理）、测试计划（计划编辑、选用例、启用/归档、立即执行与结果弹窗）、执行与报告（批次列表、报告抽屉、步骤明细、断言/请求响应下钻与截图）以及 AI 助手（模型配置、草稿生成、草稿箱、详情编辑/采纳/拒绝、执行失败一键归因弹窗）。
- 调试执行器：支持 HTTP / wait / UI 步骤、`{{变量}}` 替换、JSON 路径提取、状态码 / 响应头 / JSON / 文本 / 变量断言，单步调试与失败后跳过。
- Playwright Runner：使用 Playwright headless Chromium 执行 `ui.goto / ui.fill / ui.click / ui.press / ui.wait / ui.assert_visible / ui.assert_text / ui.assert_url / ui.screenshot` 等步骤；元素按 UI 元素库定位器列表顺序回退，支持 CSS 选择器直接定位；失败自动补截图；步骤截图以 base64 随响应返回，敏感变量脱敏。
- 脚本录制器：在页面弹窗中打开目标页面画面，直接点击/输入即可按操作顺序生成 UI 步骤；点击控件时自动抓取定位器并写入 UI 元素库，优先级为 `data-testid > id > name > placeholder > label > aria-label > text > CSS 路径`，自动跳过 `el-id-xxx` 等框架生成的随机 id，并复用已存在的同名/同定位器元素；支持跳转、刷新、撤销上一步，停止后可一键生成 UI 用例草稿。
- AI：支持 `internal` 内置规则（离线可用）与 `openai_compatible` 兼容接口，API Key 加密存储；所有输出先进入草稿箱，人工确认后才生成正式用例；失败归因支持 product_defect / script_issue / env_issue / data_issue / unknown。
- 仍未实现：测试点生成、AI 质量反馈落库、Token、通知、审计查询、质量门禁与缺陷关联等（返回 501）。
- Runner / Worker：Celery 应用与 Playwright 镜像骨架已配置；本地预览使用内嵌 asyncio Playwright Runner（需安装 Chromium）。
