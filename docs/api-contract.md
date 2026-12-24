# 一体化测试平台 API 接口约定（首期 v1）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v0.1（评审稿） |
| 日期 | 2026-12-24 |
| Base URL | `/api/v1` |
| 对应文档 | [phase1-prd.md](./phase1-prd.md)、[data-model.md](./data-model.md) |
| 协议 | HTTPS（内网可 HTTP），JSON UTF-8 |

---

## 1. 通用约定

### 1.1 请求

- 认证方式：`Authorization: Bearer <access_token>`；CI 使用 API Token（`tt_` 前缀）。
- 请求体默认 `Content-Type: application/json`；OpenAPI 导入接口使用 `multipart/form-data`。
- 时间均为 ISO 8601 UTC，例如 `2026-12-24T08:00:00Z`。
- ID 均为 UUID 字符串。
- 可选请求头：
  - `X-Request-Id`：调用方链路 ID，响应原样返回。
  - `Idempotency-Key`：用于执行触发与 Webhook，24 小时内相同 Key 返回同一资源。

### 1.2 响应包络

成功：

```json
{
  "code": "OK",
  "message": "success",
  "data": {},
  "request_id": "req_01h..."
}
```

失败：

```json
{
  "code": "DSL_INVALID",
  "message": "用例 DSL 校验失败",
  "details": {
    "errors": [{ "path": "steps[1].url", "message": "不能为空" }]
  },
  "request_id": "req_01h..."
}
```

### 1.3 分页

查询参数：`page`（默认 1）、`page_size`（默认 20，最大 100）。

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "items": [],
    "page": 1,
    "page_size": 20,
    "total": 0
  },
  "request_id": "req_01h..."
}
```

### 1.4 错误码

| HTTP | code | 说明 |
| --- | --- | --- |
| 400 | BAD_REQUEST | 请求格式错误 |
| 401 | UNAUTHENTICATED | 未登录或 Token 无效 |
| 401 | TOKEN_EXPIRED | Token 过期 |
| 403 | FORBIDDEN | 无权限 |
| 403 | TOKEN_SCOPE_DENIED | Token 缺少所需 scope |
| 404 | NOT_FOUND | 资源不存在或不可见 |
| 409 | CONFLICT | 唯一约束冲突 |
| 409 | CASE_VERSION_CONFLICT | 用例 base_version 过期 |
| 409 | EXECUTION_TERMINATED | 执行已进入终态，无法取消 |
| 422 | VALIDATION_ERROR | 参数校验失败 |
| 422 | DSL_INVALID | 用例 DSL 校验失败 |
| 422 | OPENAPI_PARSE_FAILED | OpenAPI 文档解析失败 |
| 422 | CASE_NOT_PUBLISHED | 用例未发布，不能加入计划 |
| 429 | RATE_LIMITED | 请求过于频繁 |
| 503 | AI_DISABLED | 项目未开启 AI |
| 503 | AI_MODEL_ERROR | 模型调用失败或超时 |
| 500 | INTERNAL_ERROR | 服务内部错误 |

---

## 2. 认证与当前用户

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| POST | `/auth/login` | 本地账号登录，返回 JWT | 公开 |
| POST | `/auth/logout` | 退出登录（服务端吊销会话，可选） | 已登录 |
| GET | `/auth/me` | 当前用户与项目角色 | 已登录 |
| POST | `/auth/change-password` | 修改本地密码（P1） | 已登录 |

**登录示例**

```json
POST /api/v1/auth/login
{
  "username": "tester",
  "password": "******"
}
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "access_token": "eyJ...",
    "token_type": "bearer",
    "expires_in": 28800,
    "user": {
      "id": "7c1e...",
      "username": "tester",
      "display_name": "测试同学",
      "is_admin": false
    }
  },
  "request_id": "req_01h..."
}
```

> SSO（OIDC/LDAP）接入作为后续增强，接口层预留 `/auth/sso/authorize` 与回调地址。

---

## 3. 项目、成员与模块

### 3.1 项目

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects` | 项目列表，支持 `status`、`keyword` | 已登录（仅返回有权限项目） |
| POST | `/projects` | 创建项目 | 管理员 |
| GET | `/projects/{project_id}` | 项目详情 | viewer+ |
| PATCH | `/projects/{project_id}` | 修改名称、描述 | owner+ |
| POST | `/projects/{project_id}/archive` | 归档项目 | owner+ |

创建项目请求：

```json
POST /api/v1/projects
{
  "key": "PAY",
  "name": "支付中台",
  "description": "支付核心接口回归"
}
```

### 3.2 成员

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/members` | 成员列表 | viewer+ |
| POST | `/projects/{project_id}/members` | 添加成员 `{user_id, role}` | owner+ |
| PATCH | `/projects/{project_id}/members/{user_id}` | 修改角色 `{role}` | owner+ |
| DELETE | `/projects/{project_id}/members/{user_id}` | 移除成员 | owner+ |

### 3.3 模块

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/modules` | 模块树（嵌套 children） | viewer+ |
| POST | `/projects/{project_id}/modules` | 创建模块 `{name, parent_id?, sort_order?}` | member+ |
| PATCH | `/modules/{module_id}` | 修改模块 | member+ |
| DELETE | `/modules/{module_id}` | 删除空模块；有子节点或用例时返回 409 | member+ |

---

## 4. 环境与变量

### 4.1 环境

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/environments` | 环境列表 | viewer+ |
| POST | `/projects/{project_id}/environments` | 创建环境 | owner+ |
| PATCH | `/environments/{environment_id}` | 修改环境 | owner+ |
| DELETE | `/environments/{environment_id}` | 删除环境；被计划引用时禁止删除 | owner+ |
| POST | `/environments/{environment_id}/duplicate` | 复制环境（P1） | owner+ |

创建环境：

```json
POST /api/v1/projects/{project_id}/environments
{
  "name": "test",
  "base_url": "https://test-api.example.com",
  "headers_json": {
    "X-Tenant": "{{tenant_id}}"
  },
  "is_default": true
}
```

### 4.2 变量

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/variables` | 变量列表，支持 `scope_type`、`scope_id` | viewer+（密钥值仅返回掩码） |
| POST | `/projects/{project_id}/variables` | 创建变量 | member+ |
| PATCH | `/variables/{variable_id}` | 修改变量；`value` 省略表示不修改 | member+ |
| DELETE | `/variables/{variable_id}` | 删除变量 | member+ |

请求字段：`scope_type`（global/project/env/case）、`scope_id`、`key`、`value`、`is_secret`、`remark`。

响应中 `is_secret=true` 时：

```json
{
  "id": "v_...",
  "scope_type": "env",
  "scope_id": "env_...",
  "key": "password",
  "value": "******",
  "is_secret": true
}
```

> 变量优先级：case > env > project > global；执行时解析顺序由 Runner 统一处理。

---

## 5. 接口定义与 OpenAPI 导入

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/api-definitions` | 列表，支持 `module_id`、`method`、`keyword`、分页 | viewer+ |
| POST | `/projects/{project_id}/api-definitions` | 手工创建接口定义 | member+ |
| GET | `/api-definitions/{api_definition_id}` | 详情 | viewer+ |
| PATCH | `/api-definitions/{api_definition_id}` | 修改 | member+ |
| DELETE | `/api-definitions/{api_definition_id}` | 删除；被用例引用时返回 409 | member+ |
| POST | `/projects/{project_id}/openapi/import` | 导入 OpenAPI/Swagger | member+ |
| POST | `/projects/{project_id}/openapi/preview` | 导入差异预览（P1） | member+ |

**OpenAPI 导入**

```http
POST /api/v1/projects/{project_id}/openapi/import
Content-Type: multipart/form-data

file=<openapi.json|yaml>
module_id=<可选，统一挂载模块>
strategy=skip|overwrite
```

响应（部分成功也返回 200）：

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "summary": { "created": 12, "updated": 3, "skipped": 5, "failed": 1 },
    "errors": [
      { "method": "POST", "path": "/pay/refund", "message": "缺少 response schema" }
    ]
  },
  "request_id": "req_01h..."
}
```

约束：文件大小上限 5MB；支持 OpenAPI 3.0/3.1 与 Swagger 2.0 常见字段；解析失败整体返回 422。

---

## 6. UI 元素库

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/ui-elements` | 元素列表，支持 `module_id`、`keyword`、`status` | viewer+ |
| POST | `/projects/{project_id}/ui-elements` | 创建元素与版本 1 | member+ |
| GET | `/ui-elements/{element_id}` | 元素详情（含当前定位器） | viewer+ |
| PATCH | `/ui-elements/{element_id}` | 修改名称/页面/定位器；定位器变化生成新版本 | member+ |
| DELETE | `/ui-elements/{element_id}` | 停用元素（status=deprecated） | member+ |
| GET | `/ui-elements/{element_id}/versions` | 版本列表 | viewer+ |

创建元素：

```json
POST /api/v1/projects/{project_id}/ui-elements
{
  "name": "login_submit",
  "page": "登录页",
  "module_id": null,
  "locators": [
    { "type": "testid", "value": "login-submit" },
    { "type": "css", "value": "button[type=submit]" }
  ]
}
```

---

## 7. 测试用例与版本

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/cases` | 列表，支持 `type`、`status`、`module_id`、`keyword`、`tag`、分页 | viewer+ |
| POST | `/projects/{project_id}/cases` | 创建草稿用例与版本 1 | member+ |
| GET | `/cases/{case_id}` | 详情；`include_content=true` 返回当前版本 DSL | viewer+ |
| PATCH | `/cases/{case_id}` | 修改元数据（名称、模块、优先级、标签、描述） | member+ |
| DELETE | `/cases/{case_id}` | 仅草稿可删除；其他返回 409 | member+ |
| GET | `/cases/{case_id}/versions` | 版本列表 | viewer+ |
| POST | `/cases/{case_id}/versions` | 保存新版本（内容变更） | member+ |
| POST | `/cases/{case_id}/submit-review` | 草稿提交评审 | member+ |
| POST | `/cases/{case_id}/approve` | 评审通过并发布 | owner+ |
| POST | `/cases/{case_id}/reject` | 评审驳回 `{comment}` | owner+ |
| POST | `/cases/{case_id}/deprecate` | 废弃用例 | owner+ |
| POST | `/cases/{case_id}/debug` | 调试执行（trigger=debug） | member+ |
| POST | `/cases/{case_id}/runs` | 正式单用例执行 | member+ |
| GET | `/projects/{project_id}/cases/export` | 导出 JSON（P1） | viewer+ |
| POST | `/projects/{project_id}/cases/import` | 导入 JSON（P1） | member+ |

**创建用例**

```json
POST /api/v1/projects/{project_id}/cases
{
  "module_id": "9d2b...",
  "type": "api",
  "name": "登录成功返回 token",
  "description": "覆盖正常登录流程",
  "priority": "P0",
  "tags": ["smoke", "login"],
  "content": {
    "version": 1,
    "steps": [
      {
        "type": "http",
        "name": "登录",
        "method": "POST",
        "url": "{{base_url}}/login",
        "json": { "username": "{{username}}", "password": "{{password}}" },
        "extract": { "token": "$.data.token" }
      },
      {
        "type": "http",
        "name": "获取个人信息",
        "method": "GET",
        "url": "{{base_url}}/profile",
        "headers": { "Authorization": "Bearer {{token}}" },
        "assertions": [
          { "source": "status", "op": "eq", "value": 200 },
          { "source": "json", "path": "$.data.id", "op": "not_empty" }
        ]
      }
    ]
  }
}
```

**保存新版本**

```json
POST /api/v1/cases/{case_id}/versions
{
  "base_version": 1,
  "change_note": "补充断言",
  "content": { "version": 1, "steps": [] }
}
```

- 成功返回 `201` 与新版本；`base_version` 与服务端当前版本不一致返回 `409 CASE_VERSION_CONFLICT`。
- 保存内容后 `test_cases.current_version_id` 指向新版本；已发布用例保存新版本后状态保持已发布（或按项目策略回到待评审，首期默认保持已发布）。

**调试 / 执行**

```json
POST /api/v1/cases/{case_id}/debug
{ "env_id": "env_...", "step_index": null }
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "run_id": "run_...",
    "execution_id": "exec_..."
  }
}
```

返回 `202`，客户端轮询 `GET /executions/{execution_id}` 获取步骤结果。

---

## 8. 测试计划与执行

### 8.1 计划

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/plans` | 列表，支持 `status`、`keyword` | viewer+ |
| POST | `/projects/{project_id}/plans` | 创建计划 | member+ |
| GET | `/plans/{plan_id}` | 详情（含用例列表） | viewer+ |
| PATCH | `/plans/{plan_id}` | 修改名称、环境、cron、策略 | member+ |
| DELETE | `/plans/{plan_id}` | 仅 draft/archived 可删除 | owner+ |
| PUT | `/plans/{plan_id}/cases` | 全量设置用例 `{case_ids:[...]}` | member+ |
| POST | `/plans/{plan_id}/activate` | 启用计划 | owner+ |
| POST | `/plans/{plan_id}/archive` | 归档计划 | owner+ |
| POST | `/plans/{plan_id}/runs` | 触发计划执行 | member+ |

触发计划：

```json
POST /api/v1/plans/{plan_id}/runs
{
  "env_id": "env_...",
  "case_ids": null,
  "callback_url": "https://ci.example.com/hooks/test-done"
}
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "run_id": "run_...",
    "status": "pending"
  },
  "request_id": "req_01h..."
}
```

返回 `202`。支持 `Idempotency-Key`；`case_ids` 为空时使用计划全部用例；仅已发布用例可执行。

### 8.2 执行与报告

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/runs` | 批次列表，支持 `plan_id`、`status`、`from`、`to` | viewer+ |
| GET | `/runs/{run_id}` | 批次详情与统计 | viewer+ |
| GET | `/runs/{run_id}/executions` | 批次内用例执行列表 | viewer+ |
| GET | `/runs/{run_id}/report` | 聚合报告 | viewer+ |
| POST | `/runs/{run_id}/gate/evaluate` | 按阈值计算质量门禁 | viewer+ |
| POST | `/runs/{run_id}/cancel` | 取消未完成批次 | member+ |
| GET | `/executions/{execution_id}` | 用例执行详情（可选 `include=steps`） | viewer+ |
| GET | `/executions/{execution_id}/steps` | 步骤结果列表 | viewer+ |
| GET | `/executions/{execution_id}/artifacts` | 附件列表 | viewer+ |
| POST | `/executions/{execution_id}/cancel` | 取消运行中的执行 | member+ |
| POST | `/executions/{execution_id}/retry` | 重试执行（生成新 attempt） | member+ |
| GET | `/artifacts/{artifact_id}/url` | 获取签名访问 URL | viewer+ |

**聚合报告示例**

```json
GET /api/v1/runs/{run_id}/report
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "run_id": "run_...",
    "plan_id": "plan_...",
    "env_id": "env_...",
    "status": "failed",
    "stats": {
      "total": 10,
      "passed": 8,
      "failed": 1,
      "error": 1,
      "skipped": 0,
      "pass_rate": 0.8,
      "duration_ms": 48210
    },
    "cases": [
      {
        "execution_id": "exec_...",
        "case_id": "case_...",
        "name": "登录成功返回 token",
        "status": "failed",
        "duration_ms": 1350,
        "failed_step_index": 1,
        "failed_step_name": "获取个人信息"
      }
    ],
    "created_at": "2026-12-24T08:00:00Z",
    "finished_at": "2026-12-24T08:00:48Z"
  },
  "request_id": "req_01h..."
}
```

**质量门禁**

```json
POST /api/v1/runs/{run_id}/gate/evaluate
{
  "min_pass_rate": 0.95,
  "max_failed": 0,
  "max_error": 0
}
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "passed": false,
    "reasons": ["通过率 0.80 低于阈值 0.95", "失败用例数 1 超过阈值 0"],
    "stats": { "pass_rate": 0.8, "failed": 1, "error": 1 }
  },
  "request_id": "req_01h..."
}
```

**步骤结果字段**

```json
{
  "id": "step_...",
  "step_index": 1,
  "step_type": "http",
  "name": "获取个人信息",
  "status": "failed",
  "duration_ms": 320,
  "request_json": { "method": "GET", "url": "https://test-api.../profile" },
  "response_json": { "status": 401, "body": { "message": "unauthorized" } },
  "assertions_json": [
    { "source": "status", "op": "eq", "expected": 200, "actual": 401, "passed": false }
  ],
  "extracted_json": {},
  "error_type": "assertion_failed",
  "error_message": "status expected 200 but got 401",
  "artifact_ids": []
}
```

### 8.3 缺陷关联

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/executions/{execution_id}/defects` | 查看关联缺陷 | viewer+ |
| POST | `/executions/{execution_id}/defects` | 新增外链 `{step_result_id?, external_key, external_url, title?, note?}` | member+ |
| DELETE | `/defect-links/{defect_link_id}` | 删除关联 | member+ |

---

## 9. AI 接口

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/ai/config` | 查看 AI 配置（Key 脱敏） | owner+ |
| PUT | `/projects/{project_id}/ai/config` | 更新 AI 配置 | 管理员 |
| POST | `/projects/{project_id}/ai/case-drafts` | OpenAPI 生成用例草稿 | member+ |
| POST | `/projects/{project_id}/ai/step-drafts` | 自然语言转步骤 | member+ |
| POST | `/projects/{project_id}/ai/test-points` | 需求文档生成测试点（P1） | member+ |
| POST | `/executions/{execution_id}/ai/triage` | 失败归因 | member+ |
| GET | `/projects/{project_id}/ai/suggestions` | 草稿箱列表，支持 `type`、`status`、`case_id` | viewer+ |
| GET | `/ai/suggestions/{suggestion_id}` | 建议详情 | viewer+ |
| PATCH | `/ai/suggestions/{suggestion_id}` | 编辑草稿输出 | member+ |
| POST | `/ai/suggestions/{suggestion_id}/accept` | 采纳并生成正式用例 | member+ |
| POST | `/ai/suggestions/{suggestion_id}/reject` | 拒绝草稿 `{reason?}` | member+ |
| POST | `/ai/suggestions/{suggestion_id}/feedback` | 反馈质量（P1） | member+ |

**生成用例草稿**

```json
POST /api/v1/projects/{project_id}/ai/case-drafts
{
  "api_definition_ids": ["api_..."],
  "count_per_api": 3,
  "instructions": "重点覆盖登录失败、token 过期与参数缺失"
}
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "suggestions": [
      {
        "id": "sug_...",
        "type": "case_draft",
        "status": "generated",
        "output_json": {
          "name": "登录密码错误返回 401",
          "priority": "P1",
          "content": { "version": 1, "steps": [] }
        },
        "rationale": "覆盖异常分支，验证错误提示与状态码",
        "model": "internal-llm-v1",
        "prompt_version": "case_draft_v1"
      }
    ]
  },
  "request_id": "req_01h..."
}
```

> 首期为同步调用（超时 60 秒）；AI 不可用返回 `503 AI_MODEL_ERROR`，不阻塞手动用例流程。

**自然语言转步骤**

```json
POST /api/v1/projects/{project_id}/ai/step-drafts
{
  "description": "先登录获取 token，再查询订单列表，校验返回条数大于 0",
  "api_definition_ids": ["api_login", "api_orders"]
}
```

返回单个 `step_draft` 建议，`output_json.content` 为 DSL，客户端可直接打开编排器编辑。

**失败归因**

```json
POST /api/v1/executions/{execution_id}/ai/triage
{
  "step_result_id": "step_..."
}
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "suggestion": {
      "id": "sug_...",
      "type": "triage",
      "status": "generated",
      "confidence": 0.83,
      "output_json": {
        "category": "product_defect",
        "summary": "接口返回 401，但请求头已携带 token",
        "evidence": [
          { "type": "response", "ref": "step_result", "detail": "status=401" },
          { "type": "log", "ref": "artifact", "detail": "token 提取成功但前缀缺少 Bearer" }
        ],
        "suggestions": ["确认 Authorization 头格式", "关联后端缺陷"]
      }
    }
  },
  "request_id": "req_01h..."
}
```

**采纳草稿**

```json
POST /api/v1/ai/suggestions/{suggestion_id}/accept
{
  "case_id": null,
  "case_meta": {
    "name": "登录密码错误返回 401",
    "module_id": "mod_...",
    "priority": "P1",
    "tags": ["ai"]
  }
}
```

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "suggestion_id": "sug_...",
    "status": "accepted",
    "case_id": "case_...",
    "version_id": "ver_..."
  },
  "request_id": "req_01h..."
}
```

> 归因建议类别限定：`product_defect`、`script_issue`、`env_issue`、`data_issue`、`unknown`；采纳不自动关闭外部缺陷。

---

## 10. Token、通知与审计

### 10.1 API Token

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/tokens` | Token 列表（不返回明文） | owner+ |
| POST | `/projects/{project_id}/tokens` | 创建 Token，明文仅返回一次 | owner+ |
| DELETE | `/tokens/{token_id}` | 吊销 Token | owner+ |

创建请求：`{name, scopes, expires_at?}`。

可用 scope：`project:read`、`case:read`、`case:write`、`execute:write`、`report:read`、`ai:write`。

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "id": "tok_...",
    "name": "GitLab CI",
    "token": "tt_live_xxxxxxxx",
    "signing_secret": "whsec_xxxxxxxx",
    "scopes": ["execute:write", "report:read"],
    "expires_at": "2027-06-30T00:00:00Z"
  },
  "request_id": "req_01h..."
}
```

### 10.2 通知通道（P1）

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/notification-channels` | 列表 | owner+ |
| POST | `/projects/{project_id}/notification-channels` | 新建 | owner+ |
| PATCH | `/notification-channels/{channel_id}` | 修改 | owner+ |
| DELETE | `/notification-channels/{channel_id}` | 删除 | owner+ |

### 10.3 审计日志

| 方法 | 路径 | 说明 | 权限 |
| --- | --- | --- | --- |
| GET | `/projects/{project_id}/audit-logs` | 项目审计，支持 `actor_id`、`action`、`from`、`to` | owner+ |
| GET | `/audit-logs` | 全局审计 | 管理员 |
| GET | `/health` | 健康检查 | 公开 |

---

## 11. Webhook 与回调

### 11.1 入站 Webhook：触发计划

```http
POST /api/v1/webhooks/plans/{plan_id}/run
X-Token-Id: tok_...
X-Timestamp: 1766563200
X-Nonce: 8f3a...
X-Signature: <hex(HMAC-SHA256(timestamp + "." + raw_body, signing_secret))>
Content-Type: application/json

{ "env_id": "env_...", "callback_url": "https://ci.example.com/hooks/test-done" }
```

规则：

- 使用 Token 对应的 `signing_secret` 校验签名；时间戳偏差超过 5 分钟拒绝；`X-Nonce` 在 5 分钟内不可重复。
- 成功返回 `202 {run_id}`；重放或 Nonce 重复返回 `409`。

### 11.2 出站回调

执行批次结束后，如配置 `callback_url`，平台发送：

```http
POST <callback_url>
X-Event: run.finished
X-Timestamp: 1766563248
X-Signature: <hex(HMAC-SHA256(timestamp + "." + raw_body, signing_secret))>
Content-Type: application/json

{
  "event": "run.finished",
  "run_id": "run_...",
  "project_id": "proj_...",
  "plan_id": "plan_...",
  "status": "failed",
  "stats": { "total": 10, "passed": 8, "failed": 1, "error": 1, "skipped": 0, "pass_rate": 0.8 },
  "finished_at": "2026-12-24T08:00:48Z"
}
```

- 回调超时为 5 秒；失败按 1 分钟、5 分钟、15 分钟重试 3 次。
- 回调结果记录在运行日志中，不阻塞执行终态。

---

## 12. 权限与兼容性

### 12.1 角色权限简表

| 能力 | viewer | member | owner | 管理员 |
| --- | --- | --- | --- | --- |
| 查看资产与报告 | 是 | 是 | 是 | 是 |
| 编辑用例/接口/环境/变量/元素 | 否 | 是（变量与环境为 owner+） | 是 | 是 |
| 触发执行与调试 | 否 | 是 | 是 | 是 |
| 创建/修改计划 | 否 | 是 | 是 | 是 |
| 启用/归档计划、发布用例 | 否 | 否 | 是 | 是 |
| 成员管理、Token 管理 | 否 | 否 | 是 | 是 |
| AI 配置 | 否 | 否 | 可查看 | 可修改 |

### 12.2 版本与兼容

- 路径版本：`/api/v1`；破坏性变更升级为 `/api/v2`。
- 响应新增字段视为兼容；客户端应忽略未知字段。
- 枚举值新增视为兼容；客户端对未知枚举展示为原始值。
- DSL 版本独立于 API 版本，由 `content.version` 控制。

### 12.3 与数据模型的对应

- 接口字段命名与 [data-model.md](./data-model.md) 保持一致；响应默认使用 snake_case。
- 列表接口默认不返回大字段（`snapshot_json`、`content_json`、`log_text`）；详情接口按参数返回。
- 所有写操作生成审计日志；AI 调用记录模型与提示词版本。
