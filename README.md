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

启动后请在 Trae 的预览面板中打开，不要手动把公开链接里的端口改成 `16000`；`16000` 是预览代理自身，会报 `dynamic target port not allowed`。

如果 8080 被占用，可以换一个固定端口：

```bash
PORT=8081 bash scripts/preview.sh
```

## 快速启动（Docker Compose）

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
- 后端：已实现本地账号登录 / 当前用户 / 修改密码，项目、成员、模块、环境、变量、接口定义 CRUD，OpenAPI / Swagger 导入（JSON / YAML），用例 CRUD、版本快照、评审状态流转与 HTTP 场景调试执行，测试计划 CRUD、用例编排、激活/归档、批量执行与执行批次/结果查询，以及 AI 项目配置、AI 用例草稿、自然语言转步骤、失败归因与草稿箱（编辑/采纳/拒绝/反馈）。
- 前端：已完成登录页、路由鉴权、左侧功能导航、工作台（项目与执行统计、最近执行）、项目管理、接口管理、用例管理（列表、步骤编排器、变量提取、断言、调试结果）、项目设置（环境/变量管理）、测试计划（计划编辑、选用例、启用/归档、立即执行与结果弹窗）、执行与报告（批次列表、报告抽屉、步骤明细与断言/请求响应下钻）以及 AI 助手（模型配置、草稿生成、草稿箱、详情编辑/采纳/拒绝、执行失败一键归因弹窗）。
- 调试执行器：支持 HTTP / wait 步骤、`{{变量}}` 替换、JSON 路径提取、状态码 / 响应头 / JSON / 文本 / 变量断言，单步调试与失败后跳过。
- AI：支持 `internal` 内置规则（离线可用）与 `openai_compatible` 兼容接口，API Key 加密存储；所有输出先进入草稿箱，人工确认后才生成正式用例；失败归因支持 product_defect / script_issue / env_issue / data_issue / unknown。
- 仍未实现：测试点生成、AI 质量反馈落库、UI 元素库、Token、通知、审计查询、质量门禁与缺陷关联等（返回 501）。
- Runner / Worker：Celery 应用与 Playwright 镜像骨架已配置。
