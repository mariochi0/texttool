# 一体化测试平台 数据模型设计（首期 v1）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v0.1（评审稿） |
| 日期 | 2026-12-24 |
| 对应 PRD | [phase1-prd.md](./phase1-prd.md) |
| 数据库 | PostgreSQL 16（单人早期可用 SQLite 兼容） |
| ORM / 迁移 | SQLAlchemy 2.0 + Alembic |

---

## 1. 设计原则

- 主键统一使用 UUID；时间统一使用 `timestamptz`，按 UTC 存储。
- 命名统一 `snake_case`；枚举值使用小写下划线字符串。
- 用例执行必须绑定 `case_version` 快照，保证历史结果可复现。
- 所有测试类型（接口 / UI）共用 `executions` 与 `step_results`，通过 `step_type` 区分。
- 变量解析优先级：用例 > 环境 > 项目 > 全局；密钥变量加密存储、日志脱敏。
- 在执行记录之上增加 `test_runs` 作为批次聚合，用于承载测试计划、报告与质量门禁。
- 资产类数据优先使用状态归档（`archived` / `deprecated`），避免误删导致历史报告失效。
- 所有 AI 输出先进入 `ai_suggestions`，人工确认后才生成正式用例版本。

---

## 2. 关系概览

```text
users ─┬─< project_members >─ projects
       ├─< api_tokens
       └─< audit_logs

projects ─┬─< modules
          ├─< environments ──< variables(env)
          ├─< variables(project)
          ├─< api_definitions
          ├─< ui_elements ──< ui_element_versions
          ├─< test_cases ──< case_versions
          ├─< test_plans ──< plan_cases >── test_cases
          ├─< test_runs ──< executions ──< step_results ──< artifacts
          │                        └──< defect_links
          └─< ai_suggestions
```

说明：

- `test_runs`：一次执行批次（计划执行或单用例执行）。
- `executions`：批次内单个用例的一次执行。
- `step_results`：某个用例执行内每个步骤的结果。
- `artifacts`：截图、视频、trace、日志等运行产物。
- `variables` 通过 `scope_type + scope_id` 支持四级作用域；`scope_id` 为 `NULL` 时表示全局。

---

## 3. 表定义

### 3.1 基础与权限

#### users

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 用户 ID |
| username | varchar(64) | UNIQUE NOT NULL | 登录名 |
| display_name | varchar(128) | NOT NULL | 显示名 |
| email | varchar(255) | UNIQUE | 邮箱 |
| password_hash | varchar(255) | NULL | 本地登录密码哈希；SSO 用户可为空 |
| is_admin | boolean | NOT NULL DEFAULT false | 系统管理员标识 |
| status | varchar(16) | NOT NULL DEFAULT 'active' | active / disabled |
| last_login_at | timestamptz | NULL | 最近登录时间 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

> 角色模型：系统管理员用 `is_admin`；项目内角色在 `project_members.role` 中定义（owner / member / viewer）。

#### project_members

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| project_id | uuid | PK, FK projects.id | 项目 |
| user_id | uuid | PK, FK users.id | 用户 |
| role | varchar(16) | NOT NULL | owner / member / viewer |
| created_at | timestamptz | NOT NULL DEFAULT now() | 加入时间 |

索引：`idx_project_members_user(user_id)`。

#### api_tokens

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | Token ID |
| project_id | uuid | FK projects.id, NOT NULL | 所属项目 |
| name | varchar(128) | NOT NULL | 用途说明，如 GitLab CI |
| token_hash | varchar(255) | UNIQUE NOT NULL | Token 哈希，不存明文 |
| signing_secret_encrypted | text | NULL | Webhook 签名密钥，加密存储；创建时明文仅返回一次 |
| scopes | jsonb | NOT NULL DEFAULT '[]' | 权限范围，如 execute:write、report:read |
| created_by | uuid | FK users.id | 创建人 |
| expires_at | timestamptz | NULL | 过期时间 |
| last_used_at | timestamptz | NULL | 最近使用时间 |
| revoked_at | timestamptz | NULL | 吊销时间 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

> Webhook 防重放 Nonce 使用 Redis 存储 5 分钟，不落库。

#### audit_logs

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 日志 ID |
| project_id | uuid | FK projects.id, NULL | 项目；全局操作为空 |
| actor_id | uuid | NULL | 操作用户或 Token 关联用户 |
| actor_type | varchar(16) | NOT NULL | user / token / system |
| action | varchar(64) | NOT NULL | 如 case.create、execution.trigger |
| object_type | varchar(64) | NOT NULL | 对象类型 |
| object_id | uuid | NULL | 对象 ID |
| detail_json | jsonb | NOT NULL DEFAULT '{}' | 变更摘要，敏感字段脱敏 |
| ip | varchar(64) | NULL | 来源 IP |
| request_id | varchar(64) | NULL | 请求链路 ID |
| created_at | timestamptz | NOT NULL DEFAULT now() | 时间 |

索引：`idx_audit_project_time(project_id, created_at desc)`、`idx_audit_actor(actor_id, created_at desc)`。

### 3.2 项目与测试资产

#### projects

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 项目 ID |
| key | varchar(32) | UNIQUE NOT NULL | 项目短标识，如 PAY |
| name | varchar(128) | NOT NULL | 项目名称 |
| description | text | NULL | 描述 |
| owner_id | uuid | FK users.id, NOT NULL | 负责人 |
| status | varchar(16) | NOT NULL DEFAULT 'active' | active / archived |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

#### modules

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 模块 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| parent_id | uuid | FK modules.id, NULL | 父模块 |
| name | varchar(128) | NOT NULL | 模块名 |
| sort_order | int | NOT NULL DEFAULT 0 | 排序 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

约束：`UNIQUE(project_id, parent_id, name)`；索引 `idx_modules_project(project_id, parent_id)`。

#### environments

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 环境 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| name | varchar(64) | NOT NULL | 如 dev / test / staging |
| base_url | varchar(512) | NOT NULL | 基础地址 |
| headers_json | jsonb | NOT NULL DEFAULT '{}' | 公共请求头，密钥值使用变量引用 |
| is_default | boolean | NOT NULL DEFAULT false | 默认环境 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

约束：`UNIQUE(project_id, name)`。

#### variables

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 变量 ID |
| scope_type | varchar(16) | NOT NULL | global / project / env / case |
| scope_id | uuid | NULL | project_id / env_id / case_id；global 为空 |
| key | varchar(128) | NOT NULL | 变量名，匹配 `[A-Za-z_][A-Za-z0-9_]*` |
| value | text | NOT NULL | 值；密钥变量在应用层加密存储 |
| is_secret | boolean | NOT NULL DEFAULT false | 是否密钥 |
| remark | varchar(255) | NULL | 备注 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

约束：`UNIQUE(scope_type, scope_id, key)`；索引 `idx_variables_scope(scope_type, scope_id)`。

#### api_definitions

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 接口 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| module_id | uuid | FK modules.id, NULL | 所属模块 |
| name | varchar(255) | NOT NULL | 接口名称 |
| method | varchar(16) | NOT NULL | GET / POST / PUT / DELETE / PATCH |
| path | varchar(512) | NOT NULL | 接口路径 |
| description | text | NULL | 描述 |
| schema_json | jsonb | NOT NULL DEFAULT '{}' | 请求参数、请求体、响应结构、示例 |
| source | varchar(16) | NOT NULL DEFAULT 'manual' | manual / openapi |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

约束：`UNIQUE(project_id, method, path)`；索引 `idx_api_def_project_module(project_id, module_id)`。

#### ui_elements

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 元素 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| module_id | uuid | FK modules.id, NULL | 所属模块 |
| name | varchar(128) | NOT NULL | 元素名称，用例通过 id 引用 |
| page | varchar(128) | NULL | 所属页面或业务域 |
| current_version_id | uuid | NULL | 当前生效版本 |
| status | varchar(16) | NOT NULL DEFAULT 'active' | active / deprecated |
| created_by | uuid | FK users.id | 创建人 |
| updated_by | uuid | FK users.id | 最近修改人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

约束：`UNIQUE(project_id, name)`；索引 `idx_ui_elements_project(project_id, module_id)`。

#### ui_element_versions

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 版本 ID |
| element_id | uuid | FK ui_elements.id, NOT NULL | 元素 |
| version | int | NOT NULL | 递增版本号 |
| locators | jsonb | NOT NULL | 定位器数组，按优先级排序，如 `[{"type":"testid","value":"login-btn"}]` |
| created_by | uuid | FK users.id | 创建人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

约束：`UNIQUE(element_id, version)`；版本记录不可修改。

#### test_cases

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 用例 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| module_id | uuid | FK modules.id, NULL | 模块 |
| type | varchar(16) | NOT NULL | api / ui |
| name | varchar(255) | NOT NULL | 用例名称 |
| description | text | NULL | 描述 |
| priority | varchar(8) | NOT NULL DEFAULT 'P2' | P0 / P1 / P2 / P3 |
| tags | jsonb | NOT NULL DEFAULT '[]' | 标签数组 |
| status | varchar(16) | NOT NULL DEFAULT 'draft' | draft / in_review / published / deprecated |
| source | varchar(16) | NOT NULL DEFAULT 'manual' | manual / ai / import |
| current_version_id | uuid | NULL | 当前生效版本 |
| created_by | uuid | FK users.id | 创建人 |
| updated_by | uuid | FK users.id | 最近修改人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |
| published_at | timestamptz | NULL | 发布时间 |

索引：`idx_case_project_status(project_id, status)`、`idx_case_project_module(project_id, module_id)`、`idx_case_type(project_id, type)`。

#### case_versions

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 版本 ID |
| case_id | uuid | FK test_cases.id, NOT NULL | 用例 |
| version | int | NOT NULL | 递增版本号，从 1 开始 |
| content_json | jsonb | NOT NULL | DSL 快照，见 API 契约与 PRD 第 8 章 |
| change_note | varchar(255) | NULL | 变更说明 |
| created_by | uuid | FK users.id | 创建人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

约束：`UNIQUE(case_id, version)`；版本记录不可修改、不可删除。

### 3.3 测试计划与执行

#### test_plans

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 计划 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| name | varchar(128) | NOT NULL | 计划名称 |
| description | text | NULL | 描述 |
| env_id | uuid | FK environments.id, NOT NULL | 默认执行环境 |
| cron | varchar(64) | NULL | 定时表达式；为空表示仅手动/API 触发 |
| strategy_json | jsonb | NOT NULL DEFAULT '{}' | 并发度、重试次数、超时、遇错是否继续 |
| status | varchar(16) | NOT NULL DEFAULT 'draft' | draft / active / archived |
| created_by | uuid | FK users.id | 创建人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

索引：`idx_plan_project(project_id, status)`。

#### plan_cases

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| plan_id | uuid | PK, FK test_plans.id | 计划 |
| case_id | uuid | PK, FK test_cases.id | 用例 |
| sort_order | int | NOT NULL DEFAULT 0 | 排序 |

> 执行时按用例当前已发布版本生成快照；计划不保存用例内容。

#### test_runs

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 批次 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| plan_id | uuid | FK test_plans.id, NULL | 计划；单用例执行为空 |
| trigger | varchar(16) | NOT NULL | manual / schedule / api / webhook / cli / debug |
| env_id | uuid | FK environments.id, NOT NULL | 环境 |
| status | varchar(16) | NOT NULL DEFAULT 'pending' | pending / running / success / failed / error / timeout / canceled |
| stats_json | jsonb | NOT NULL DEFAULT '{}' | total / passed / failed / error / skipped / duration_ms |
| triggered_by | uuid | FK users.id, NULL | 触发人；Token 触发可为空 |
| callback_url | varchar(512) | NULL | 执行结束回调地址；为空不回调 |
| started_at | timestamptz | NULL | 开始时间 |
| finished_at | timestamptz | NULL | 结束时间 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

索引：`idx_run_project_time(project_id, created_at desc)`、`idx_run_plan(plan_id, created_at desc)`。

#### executions

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 用例执行 ID |
| run_id | uuid | FK test_runs.id, NOT NULL | 所属批次 |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| case_id | uuid | FK test_cases.id, NOT NULL | 用例 |
| case_version_id | uuid | FK case_versions.id, NOT NULL | 执行绑定的版本快照 |
| env_id | uuid | FK environments.id, NOT NULL | 环境 |
| status | varchar(16) | NOT NULL DEFAULT 'pending' | pending / running / success / failed / error / timeout / canceled |
| attempt | int | NOT NULL DEFAULT 1 | 重试次数 |
| duration_ms | int | NULL | 总耗时 |
| snapshot_json | jsonb | NOT NULL | 执行快照：DSL、环境基础信息、变量键（值脱敏） |
| stats_json | jsonb | NOT NULL DEFAULT '{}' | 步骤统计 |
| error_message | text | NULL | 顶层错误信息 |
| started_at | timestamptz | NULL | 开始时间 |
| finished_at | timestamptz | NULL | 结束时间 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

索引：`idx_exec_run(run_id)`、`idx_exec_case(case_id, created_at desc)`、`idx_exec_status(status)`。

> `failed` 表示断言失败；`error` 表示 Runner 或环境异常；`timeout` 表示超时；`canceled` 表示用户取消。终态不可回退。

#### step_results

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 步骤结果 ID |
| execution_id | uuid | FK executions.id, NOT NULL | 用例执行 |
| step_index | int | NOT NULL | 步骤序号，从 0 开始 |
| step_type | varchar(32) | NOT NULL | http / assert / ui.goto / ui.click / ui.fill 等 |
| name | varchar(255) | NULL | 步骤名称 |
| status | varchar(16) | NOT NULL | success / failed / error / skipped / timeout |
| duration_ms | int | NULL | 耗时 |
| request_json | jsonb | NULL | 实际请求或 UI 动作参数，脱敏后存储 |
| response_json | jsonb | NULL | 响应摘要或 UI 结果，超限截断并附 artifact |
| assertions_json | jsonb | NULL | 断言明细 |
| extracted_json | jsonb | NULL | 提取变量，密钥值脱敏 |
| error_type | varchar(32) | NULL | assertion_failed / runner_error / timeout / element_not_found 等 |
| error_message | text | NULL | 错误信息 |
| log_text | text | NULL | 步骤日志，超限转 artifact |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

索引：`idx_step_exec(execution_id, step_index)`。

#### artifacts

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 附件 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| execution_id | uuid | FK executions.id, NOT NULL | 用例执行 |
| step_result_id | uuid | FK step_results.id, NULL | 关联步骤 |
| kind | varchar(16) | NOT NULL | screenshot / video / trace / log / response |
| filename | varchar(255) | NOT NULL | 文件名 |
| object_key | varchar(512) | NOT NULL | MinIO/S3 对象键 |
| content_type | varchar(128) | NULL | MIME 类型 |
| size_bytes | bigint | NULL | 文件大小 |
| expires_at | timestamptz | NULL | 过期清理时间 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

索引：`idx_artifact_exec(execution_id)`、`idx_artifact_expire(expires_at)`。

#### defect_links

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 关联 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| execution_id | uuid | FK executions.id, NOT NULL | 用例执行 |
| step_result_id | uuid | FK step_results.id, NULL | 失败步骤 |
| external_key | varchar(64) | NOT NULL | 外部缺陷编号，如 BUG-123 |
| external_url | varchar(512) | NOT NULL | 外部缺陷链接 |
| title | varchar(255) | NULL | 缺陷标题快照 |
| note | text | NULL | 备注 |
| created_by | uuid | FK users.id | 创建人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

索引：`idx_defect_exec(execution_id)`、`idx_defect_external(project_id, external_key)`。

### 3.4 AI 与辅助能力

#### ai_suggestions

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 建议 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| case_id | uuid | FK test_cases.id, NULL | 关联用例；草稿阶段可为空 |
| type | varchar(24) | NOT NULL | case_draft / step_draft / triage / test_points |
| status | varchar(16) | NOT NULL DEFAULT 'generated' | generated / accepted / edited / rejected |
| input_ref | jsonb | NOT NULL DEFAULT '{}' | 输入引用：api_definition_id、execution_id、doc 引用等 |
| output_json | jsonb | NOT NULL | 结构化输出 |
| rationale | text | NULL | 生成理由或归因证据 |
| confidence | numeric(4,3) | NULL | 归因置信度 0-1 |
| model | varchar(128) | NOT NULL | 模型名 |
| model_params | jsonb | NOT NULL DEFAULT '{}' | 温度、最大 token 等 |
| prompt_version | varchar(32) | NOT NULL | 提示词版本 |
| reviewer_id | uuid | FK users.id, NULL | 确认人 |
| reviewed_at | timestamptz | NULL | 确认时间 |
| created_by | uuid | FK users.id | 发起人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

索引：`idx_ai_project_status(project_id, status)`、`idx_ai_type(project_id, type, created_at desc)`。

#### ai_configs

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 配置 ID |
| project_id | uuid | FK projects.id, NULL | 为空表示全局配置 |
| provider | varchar(32) | NOT NULL | openai_compatible / internal |
| base_url | varchar(512) | NOT NULL | 模型端点 |
| model | varchar(128) | NOT NULL | 默认模型 |
| api_key_encrypted | text | NULL | 加密后的 Key；优先使用环境变量/密钥管理 |
| enabled | boolean | NOT NULL DEFAULT false | 是否启用 |
| params_json | jsonb | NOT NULL DEFAULT '{}' | 默认参数与配额 |
| updated_by | uuid | FK users.id | 修改人 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

> 单项目仅允许一条配置；`enabled=false` 时前端隐藏 AI 入口。

#### ai_eval_samples（P1）

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 样本 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| suggestion_type | varchar(24) | NOT NULL | 对应 ai_suggestions.type |
| input_json | jsonb | NOT NULL | 输入样本 |
| expected_json | jsonb | NOT NULL | 标注结果 |
| label | varchar(64) | NULL | 分类标签 |
| created_by | uuid | FK users.id | 创建人 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |

#### notification_channels（P1）

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| id | uuid | PK | 通道 ID |
| project_id | uuid | FK projects.id, NOT NULL | 项目 |
| type | varchar(16) | NOT NULL | feishu / dingtalk / email / webhook |
| target | varchar(512) | NOT NULL | Webhook 地址或收件人；地址可加密存储 |
| events | jsonb | NOT NULL DEFAULT '[]' | 订阅事件，如 run.finished、run.failed |
| enabled | boolean | NOT NULL DEFAULT true | 是否启用 |
| created_at | timestamptz | NOT NULL DEFAULT now() | 创建时间 |
| updated_at | timestamptz | NOT NULL DEFAULT now() | 更新时间 |

---

## 4. 枚举与状态

| 枚举 | 取值 |
| --- | --- |
| 项目状态 | active / archived |
| 项目角色 | owner / member / viewer |
| 用例类型 | api / ui |
| 用例状态 | draft / in_review / published / deprecated |
| 用例来源 | manual / ai / import |
| 用例优先级 | P0 / P1 / P2 / P3 |
| 变量作用域 | global / project / env / case |
| 计划状态 | draft / active / archived |
| 执行状态 | pending / running / success / failed / error / timeout / canceled |
| 执行触发方式 | manual / schedule / api / webhook / cli / debug |
| 步骤状态 | success / failed / error / skipped / timeout |
| 附件类型 | screenshot / video / trace / log / response |
| AI 建议类型 | case_draft / step_draft / triage / test_points |
| AI 建议状态 | generated / accepted / edited / rejected |
| 审计主体类型 | user / token / system |

**状态流转约束：**

- 用例：`draft → in_review → published → deprecated`；驳回时 `in_review → draft`。
- 执行：`pending → running → success / failed / error / timeout / canceled`；终态不可修改。
- AI 建议：`generated → accepted / edited / rejected`；`accepted` 后可生成正式用例版本。

---

## 5. 关键数据规则

### 5.1 用例快照

- 执行创建时，将用例当前已发布版本的 `content_json` 复制到 `executions.snapshot_json`；UI 用例同时固化引用元素的当前版本与定位器。
- 执行关联 `case_version_id`；历史报告只读取执行时的快照，不读取用例当前内容。
- 用例版本不可修改、不可删除；编辑用例始终生成新版本。

### 5.2 变量解析与脱敏

- 解析顺序：用例级 > 环境级 > 项目级 > 全局；同名变量按优先级覆盖。
- `is_secret=true` 的变量在存储时加密，接口响应仅返回掩码（如 `******`）。
- 写入 `step_results.request_json`、`response_json`、`log_text` 前执行敏感字段清洗。
- 执行快照中的变量值需脱敏，仅保留变量键与掩码。

### 5.3 报告聚合

- 报告不单独建表，由 `test_runs`、`executions`、`step_results`、`artifacts` 聚合生成。
- `test_runs.stats_json` 在批次状态变化时更新，作为列表页快速读取的汇总数据。
- 对外报告接口返回聚合结果 + 下钻明细接口，避免一次返回大 JSON。

### 5.4 删除与归档

- 已发布用例、用例版本、执行记录、步骤结果不允许物理删除。
- 用例停用使用 `status=deprecated`；项目停用使用 `status=archived`。
- 草稿用例可物理删除；删除操作必须写入审计日志。
- 附件超过保留期由清理任务删除对象与记录。

### 5.5 索引与性能

- 列表查询高频条件：`project_id + status`、`project_id + created_at desc`、`run_id`、`execution_id`。
- 大字段（`snapshot_json`、`log_text`、`response_json`）避免放在列表查询的默认返回中；需要时在详情接口按需加载。
- 单人早期使用 SQLite 时，上述结构兼容；迁移到 PostgreSQL 后启用 `jsonb` 与上述索引。

---

## 6. 迁移与初始化

- 使用 Alembic 管理迁移，提交 `versions/` 下的迁移脚本；禁止手改线上表结构。
- 初始数据：创建管理员账号（由环境变量初始化）、示例项目与默认环境可选。
- 时区统一 UTC，前端按浏览器时区展示。
- 表结构变更需同步更新本文档与 API 契约文档。
