<script setup lang="ts">
import { MagicStick, Refresh } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import http from "@/api/http";

interface Environment {
  id: string;
  name: string;
  base_url: string;
  is_default: boolean;
}

interface Plan {
  id: string;
  name: string;
}

interface RunItem {
  id: string;
  project_id: string;
  plan_id: string | null;
  trigger: string;
  env_id: string;
  status: string;
  stats_json: {
    total?: number;
    passed?: number;
    failed?: number;
    error?: number;
    skipped?: number;
    pass_rate?: number;
    duration_ms?: number;
  };
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

interface RunCaseResult {
  execution_id: string;
  case_id: string;
  case_name: string | null;
  case_version: number | null;
  status: string;
  duration_ms: number | null;
  stats_json: Record<string, number>;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
}

interface RunReport {
  run_id: string;
  plan_id: string | null;
  env_id: string;
  status: string;
  stats: RunItem["stats_json"];
  cases: RunCaseResult[];
}

interface ExecutionDetail {
  id: string;
  status: string;
  attempt: number;
  duration_ms: number | null;
  stats_json: Record<string, number>;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
}

interface StepItem {
  id: string;
  step_index: number;
  step_type: string;
  name: string | null;
  status: string;
  duration_ms: number | null;
  request_json: unknown;
  response_json: unknown;
  assertions_json: unknown;
  extracted_json: unknown;
  error_type: string | null;
  error_message: string | null;
  log_text: string | null;
}

interface AssertionRow {
  source?: string;
  path?: string;
  op?: string;
  expected?: unknown;
  actual?: unknown;
  passed?: boolean;
  message?: string;
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

interface PageData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));

const loading = ref(false);
const runs = ref<RunItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const environments = ref<Environment[]>([]);
const plans = ref<Plan[]>([]);
const filters = reactive({ planId: "", status: "" });

const reportVisible = ref(false);
const reportLoading = ref(false);
const report = ref<RunReport | null>(null);
const currentRun = ref<RunItem | null>(null);

const stepDialogVisible = ref(false);
const stepLoading = ref(false);
const currentCase = ref<RunCaseResult | null>(null);
const execution = ref<ExecutionDetail | null>(null);
const steps = ref<StepItem[]>([]);

const triageLoading = ref(false);
const triageDialogVisible = ref(false);
const triageSuggestion = ref<{
  id: string;
  confidence: number | null;
  output_json: {
    category?: string;
    summary?: string;
    evidence?: Array<{ type?: string; ref?: string; detail?: string }>;
    suggestions?: string[];
  };
} | null>(null);

const categoryLabels: Record<string, string> = {
  product_defect: "产品缺陷",
  script_issue: "脚本问题",
  env_issue: "环境问题",
  data_issue: "数据问题",
  unknown: "未知原因",
};

const categoryTypes: Record<string, "danger" | "warning" | "info" | "success"> = {
  product_defect: "danger",
  script_issue: "warning",
  env_issue: "info",
  data_issue: "info",
  unknown: "info",
};

const statusLabels: Record<string, string> = {
  success: "成功",
  failed: "失败",
  error: "异常",
  timeout: "超时",
  running: "运行中",
  cancelled: "已取消",
};

const statusTypes: Record<string, "success" | "danger" | "warning" | "info"> = {
  success: "success",
  failed: "danger",
  error: "warning",
  timeout: "warning",
  running: "info",
  cancelled: "info",
};

const triggerLabels: Record<string, string> = {
  manual: "手动",
  ci: "CI",
  webhook: "Webhook",
  schedule: "定时",
};

const planNameMap = computed(() => new Map(plans.value.map((plan) => [plan.id, plan.name])));
const envNameMap = computed(
  () => new Map(environments.value.map((env) => [env.id, env.name])),
);

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function shortId(value: string): string {
  return value.slice(0, 8);
}

function runDuration(run: RunItem): number {
  if (typeof run.stats_json?.duration_ms === "number") {
    return run.stats_json.duration_ms;
  }
  if (run.started_at && run.finished_at) {
    const diff = new Date(run.finished_at).getTime() - new Date(run.started_at).getTime();
    return Number.isFinite(diff) ? Math.max(diff, 0) : 0;
  }
  return 0;
}

function passRate(run: RunItem): string {
  const rate = run.stats_json?.pass_rate;
  if (typeof rate === "number") {
    return `${Math.round(rate * 100)}%`;
  }
  const totalCount = run.stats_json?.total ?? 0;
  const passed = run.stats_json?.passed ?? 0;
  return totalCount ? `${Math.round((passed / totalCount) * 100)}%` : "-";
}

function pretty(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function assertionRows(step: StepItem): AssertionRow[] {
  if (Array.isArray(step.assertions_json)) {
    return step.assertions_json as AssertionRow[];
  }
  return [];
}

function responsePreview(step: StepItem): unknown {
  if (!step.response_json || typeof step.response_json !== "object") return step.response_json;
  const clone: Record<string, unknown> = { ...(step.response_json as Record<string, unknown>) };
  delete clone.screenshot;
  delete clone.failure_screenshot;
  return clone;
}

function screenshotOf(step: StepItem): string | null {
  if (!step.response_json || typeof step.response_json !== "object") return null;
  const data = step.response_json as Record<string, unknown>;
  const value = data.failure_screenshot ?? data.screenshot;
  return typeof value === "string" ? value : null;
}

function hasContent(value: unknown): boolean {
  if (value === null || value === undefined) return false;
  if (typeof value === "string") return value.length > 0;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === "object") return Object.keys(value as object).length > 0;
  return true;
}

async function fetchEnvironments() {
  try {
    const response = await http.get<ApiResponse<PageData<Environment>>>(
      `/projects/${projectId.value}/environments`,
    );
    environments.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function fetchPlans() {
  try {
    const response = await http.get<ApiResponse<PageData<Plan>>>(
      `/projects/${projectId.value}/plans`,
      { params: { page: 1, page_size: 100 } },
    );
    plans.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function fetchRuns() {
  loading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<RunItem>>>(
      `/projects/${projectId.value}/runs`,
      {
        params: {
          plan_id: filters.planId || undefined,
          status: filters.status || undefined,
          page: page.value,
          page_size: pageSize,
        },
      },
    );
    runs.value = response.data.data.items;
    total.value = response.data.data.total;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    loading.value = false;
  }
}

function search() {
  page.value = 1;
  fetchRuns();
}

function handlePageChange(next: number) {
  page.value = next;
  fetchRuns();
}

async function openReport(run: RunItem) {
  currentRun.value = run;
  reportVisible.value = true;
  reportLoading.value = true;
  report.value = null;
  try {
    const response = await http.get<ApiResponse<RunReport>>(`/runs/${run.id}/report`);
    report.value = response.data.data;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    reportLoading.value = false;
  }
}

async function openSteps(row: RunCaseResult) {
  currentCase.value = row;
  stepDialogVisible.value = true;
  stepLoading.value = true;
  execution.value = null;
  steps.value = [];
  try {
    const [execResponse, stepsResponse] = await Promise.all([
      http.get<ApiResponse<ExecutionDetail>>(`/executions/${row.execution_id}`),
      http.get<ApiResponse<PageData<StepItem>>>(`/executions/${row.execution_id}/steps`),
    ]);
    execution.value = execResponse.data.data;
    steps.value = stepsResponse.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    stepLoading.value = false;
  }
}

async function runTriage() {
  if (!currentCase.value) return;
  triageLoading.value = true;
  try {
    const response = await http.post<ApiResponse<{ suggestion: typeof triageSuggestion.value }>>(
      `/executions/${currentCase.value.execution_id}/ai/triage`,
      {},
    );
    triageSuggestion.value = response.data.data.suggestion;
    triageDialogVisible.value = true;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    triageLoading.value = false;
  }
}

onMounted(async () => {
  await Promise.all([fetchEnvironments(), fetchPlans()]);
  await fetchRuns();
});
</script>

<template>
  <div class="runs-page">
    <div class="panel">
      <div class="panel-header">
        <div>
          <h3>执行与报告</h3>
          <p class="subtitle">查看计划批次、通过率与用例步骤明细</p>
        </div>
        <el-button :icon="Refresh" @click="fetchRuns">刷新</el-button>
      </div>

      <div class="filters">
        <el-select v-model="filters.planId" placeholder="全部计划" clearable style="width: 200px" @change="search">
          <el-option v-for="plan in plans" :key="plan.id" :label="plan.name" :value="plan.id" />
        </el-select>
        <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 140px" @change="search">
          <el-option label="成功" value="success" />
          <el-option label="失败" value="failed" />
          <el-option label="异常" value="error" />
          <el-option label="超时" value="timeout" />
        </el-select>
        <el-button type="primary" @click="search">查询</el-button>
      </div>

      <el-table v-loading="loading" :data="runs" empty-text="暂无执行记录，去测试计划里执行一次吧">
        <el-table-column label="批次" width="110">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openReport(row)">
              {{ shortId(row.id) }}
            </el-link>
          </template>
        </el-table-column>
        <el-table-column label="计划" min-width="160">
          <template #default="{ row }">
            {{ row.plan_id ? planNameMap.get(row.plan_id) ?? shortId(row.plan_id) : "未关联计划" }}
          </template>
        </el-table-column>
        <el-table-column label="触发" width="90">
          <template #default="{ row }">{{ triggerLabels[row.trigger] ?? row.trigger }}</template>
        </el-table-column>
        <el-table-column label="环境" min-width="120">
          <template #default="{ row }">{{ envNameMap.get(row.env_id) ?? "-" }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTypes[row.status] ?? 'info'">
              {{ statusLabels[row.status] ?? row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="用例" width="70">
          <template #default="{ row }">{{ row.stats_json?.total ?? 0 }}</template>
        </el-table-column>
        <el-table-column label="通过率" width="90">
          <template #default="{ row }">{{ passRate(row) }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">{{ runDuration(row) }} ms</template>
        </el-table-column>
        <el-table-column label="开始时间" width="180">
          <template #default="{ row }">{{ formatTime(row.started_at ?? row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openReport(row)">查看报告</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination">
        <span class="subtitle">共 {{ total }} 次执行</span>
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next"
          @current-change="handlePageChange"
        />
      </div>
    </div>

    <el-drawer v-model="reportVisible" title="执行报告" size="86%">
      <div v-loading="reportLoading" class="report-body">
        <template v-if="report">
          <div class="report-summary">
            <div class="summary-item">
              <span class="summary-label">批次状态</span>
              <el-tag :type="statusTypes[report.status] ?? 'info'">
                {{ statusLabels[report.status] ?? report.status }}
              </el-tag>
            </div>
            <div class="summary-item">
              <span class="summary-label">执行用例</span>
              <strong>{{ report.stats?.total ?? report.cases.length }}</strong>
            </div>
            <div class="summary-item">
              <span class="summary-label">通过 / 失败 / 异常</span>
              <strong class="passed">{{ report.stats?.passed ?? 0 }}</strong>
              <span>/</span>
              <strong class="failed">{{ report.stats?.failed ?? 0 }}</strong>
              <span>/</span>
              <strong class="error">{{ report.stats?.error ?? 0 }}</strong>
            </div>
            <div class="summary-item">
              <span class="summary-label">通过率</span>
              <strong>
                {{
                  report.stats?.total
                    ? `${Math.round(((report.stats?.passed ?? 0) / report.stats.total) * 100)}%`
                    : "-"
                }}
              </strong>
            </div>
            <div class="summary-item">
              <span class="summary-label">耗时</span>
              <strong>{{ report.stats?.duration_ms ?? currentRun?.stats_json?.duration_ms ?? 0 }} ms</strong>
            </div>
          </div>

          <div v-if="currentRun" class="report-meta">
            <span>批次：{{ currentRun.id }}</span>
            <span>
              计划：{{ currentRun.plan_id ? planNameMap.get(currentRun.plan_id) ?? shortId(currentRun.plan_id) : "未关联计划" }}
            </span>
            <span>环境：{{ envNameMap.get(currentRun.env_id) ?? "-" }}</span>
            <span>开始：{{ formatTime(currentRun.started_at ?? currentRun.created_at) }}</span>
          </div>

          <el-table :data="report.cases" empty-text="没有用例结果">
            <el-table-column label="用例" min-width="220">
              <template #default="{ row }">
                <span>{{ row.case_name ?? row.case_id }}</span>
                <span class="version-tag">v{{ row.case_version ?? "-" }}</span>
              </template>
            </el-table-column>
            <el-table-column label="结果" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTypes[row.status] ?? 'info'">
                  {{ statusLabels[row.status] ?? row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="步骤统计" width="180">
              <template #default="{ row }">
                <span class="step-stat passed">通过 {{ row.stats_json?.passed ?? 0 }}</span>
                <span class="step-stat failed">失败 {{ row.stats_json?.failed ?? 0 }}</span>
                <span class="step-stat error">异常 {{ row.stats_json?.error ?? 0 }}</span>
              </template>
            </el-table-column>
            <el-table-column label="耗时" width="100">
              <template #default="{ row }">{{ row.duration_ms ?? 0 }} ms</template>
            </el-table-column>
            <el-table-column label="错误信息" min-width="180">
              <template #default="{ row }">{{ row.error_message || "-" }}</template>
            </el-table-column>
            <el-table-column label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openSteps(row)">步骤明细</el-button>
              </template>
            </el-table-column>
          </el-table>
        </template>
        <el-empty v-else-if="!reportLoading" description="暂无报告数据" />
      </div>
    </el-drawer>

    <el-dialog v-model="stepDialogVisible" title="步骤明细" width="78%" top="6vh">
      <div v-loading="stepLoading" class="steps-body">
        <template v-if="currentCase">
          <div class="step-execution-summary">
            <span class="case-name">{{ currentCase.case_name ?? currentCase.case_id }}</span>
            <span class="version-tag">v{{ currentCase.case_version ?? "-" }}</span>
            <el-tag size="small" :type="statusTypes[currentCase.status] ?? 'info'">
              {{ statusLabels[currentCase.status] ?? currentCase.status }}
            </el-tag>
            <span class="subtitle">
              时长 {{ execution?.duration_ms ?? currentCase.duration_ms ?? 0 }} ms · 尝试次数
              {{ execution?.attempt ?? 1 }}
            </span>
            <el-button
              v-if="currentCase.status !== 'success'"
              type="primary"
              plain
              size="small"
              :icon="MagicStick"
              :loading="triageLoading"
              @click="runTriage"
            >
              AI 失败归因
            </el-button>
          </div>
          <el-alert
            v-if="execution?.error_message || currentCase.error_message"
            type="error"
            :closable="false"
            show-icon
            :title="execution?.error_message || currentCase.error_message"
            class="step-error"
          />
        </template>

        <el-empty v-if="!stepLoading && steps.length === 0" description="暂无步骤明细" />
        <div v-for="step in steps" :key="step.id" class="step-card">
          <div class="step-header">
            <div class="step-title">
              <span class="step-index">#{{ step.step_index + 1 }}</span>
              <span class="step-name">{{ step.name || step.step_type }}</span>
              <el-tag size="small" type="info" effect="plain">{{ step.step_type }}</el-tag>
              <el-tag size="small" :type="statusTypes[step.status] ?? 'info'">
                {{ statusLabels[step.status] ?? step.status }}
              </el-tag>
              <span class="step-duration">{{ step.duration_ms ?? 0 }} ms</span>
            </div>
          </div>

          <el-alert
            v-if="step.error_message"
            type="error"
            :closable="false"
            show-icon
            :title="`${step.error_type ? `[${step.error_type}] ` : ''}${step.error_message}`"
            class="step-error"
          />

          <template v-if="assertionRows(step).length">
            <div class="block-title">断言</div>
            <el-table :data="assertionRows(step)" size="small" border>
              <el-table-column label="断言项" min-width="180">
                <template #default="{ row }">
                  {{ row.source || "-" }}<span v-if="row.path"> · {{ row.path }}</span>
                  <span v-if="row.op"> {{ row.op }}</span>
                </template>
              </el-table-column>
              <el-table-column label="期望" min-width="120">
                <template #default="{ row }">{{ pretty(row.expected) || "-" }}</template>
              </el-table-column>
              <el-table-column label="实际" min-width="120">
                <template #default="{ row }">{{ pretty(row.actual) || "-" }}</template>
              </el-table-column>
              <el-table-column label="结果" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.passed ? 'success' : 'danger'">
                    {{ row.passed ? "通过" : "失败" }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
          </template>

          <template v-if="hasContent(step.extracted_json)">
            <div class="block-title">提取变量</div>
            <div class="extracted-list">
              <el-tag
                v-for="(value, key) in (step.extracted_json as Record<string, unknown>)"
                :key="key"
                type="success"
                effect="plain"
              >
                {{ key }} = {{ pretty(value) }}
              </el-tag>
            </div>
          </template>

          <template v-if="screenshotOf(step)">
            <div class="block-title">截图</div>
            <el-image
              :src="screenshotOf(step)!"
              :preview-src-list="[screenshotOf(step)!]"
              fit="contain"
              class="step-screenshot"
            />
          </template>

          <el-collapse v-if="step.step_type === 'http' || step.step_type.startsWith('ui.') || step.step_type === 'wait'" class="step-collapse">
            <el-collapse-item title="请求 / 动作" name="request">
              <pre class="json-block">{{ pretty(step.request_json) || "无" }}</pre>
            </el-collapse-item>
            <el-collapse-item title="响应" name="response">
              <pre class="json-block">{{ pretty(responsePreview(step)) || "无" }}</pre>
            </el-collapse-item>
          </el-collapse>
          <pre v-if="step.log_text" class="json-block log-block">{{ step.log_text }}</pre>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="triageDialogVisible" title="AI 失败归因" width="620px">
      <template v-if="triageSuggestion">
        <div class="triage-head">
          <el-tag :type="categoryTypes[triageSuggestion.output_json.category ?? ''] ?? 'info'">
            {{ categoryLabels[triageSuggestion.output_json.category ?? ""] ?? triageSuggestion.output_json.category }}
          </el-tag>
          <strong>{{ triageSuggestion.output_json.summary }}</strong>
          <span class="subtitle">
            置信度
            {{
              triageSuggestion.confidence != null
                ? `${Math.round(triageSuggestion.confidence * 100)}%`
                : "-"
            }}
          </span>
        </div>
        <div v-if="triageSuggestion.output_json.evidence?.length" class="triage-block">
          <div class="triage-block-title">证据</div>
          <ul class="triage-list">
            <li v-for="(item, index) in triageSuggestion.output_json.evidence" :key="index">
              <el-tag size="small" type="info" effect="plain">{{ item.type }}</el-tag>
              <span>{{ item.detail }}</span>
            </li>
          </ul>
        </div>
        <div v-if="triageSuggestion.output_json.suggestions?.length" class="triage-block">
          <div class="triage-block-title">建议动作</div>
          <ul class="triage-list">
            <li v-for="(item, index) in triageSuggestion.output_json.suggestions" :key="index">
              {{ item }}
            </li>
          </ul>
        </div>
        <div class="subtitle">该归因已写入 AI 草稿箱，可在 AI 助手中查看与拒绝。</div>
      </template>
      <template #footer>
        <el-button @click="triageDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.runs-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel {
  background: #fff;
  border-radius: 10px;
  padding: 20px;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
}

.panel-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.panel-header h3 {
  margin: 0 0 4px;
  font-size: 18px;
}

.subtitle {
  color: #64748b;
  font-size: 13px;
  margin: 0;
}

.filters {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 14px;
}

.report-body {
  min-height: 200px;
}

.report-summary {
  display: flex;
  align-items: center;
  gap: 28px;
  flex-wrap: wrap;
  padding: 14px 16px;
  background: #f8fafc;
  border-radius: 8px;
  margin-bottom: 12px;
}

.summary-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #475569;
}

.summary-label {
  color: #94a3b8;
}

.passed {
  color: #16a34a;
}

.failed {
  color: #dc2626;
}

.error {
  color: #d97706;
}

.report-meta {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
  margin-bottom: 14px;
  color: #64748b;
  font-size: 12px;
}

.version-tag {
  margin-left: 6px;
  color: #94a3b8;
  font-size: 12px;
}

.step-stat {
  margin-right: 10px;
  font-size: 12px;
}

.steps-body {
  max-height: 72vh;
  overflow-y: auto;
  padding-right: 4px;
}

.step-execution-summary {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.case-name {
  font-size: 16px;
  font-weight: 600;
}

.step-error {
  margin-bottom: 10px;
}

.step-card {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 12px 14px;
  margin-bottom: 12px;
  background: #fff;
}

.step-header {
  margin-bottom: 8px;
}

.step-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 13px;
}

.step-index {
  color: #4b3fe3;
  font-weight: 600;
}

.step-name {
  font-weight: 500;
  color: #1e293b;
}

.step-duration {
  color: #94a3b8;
  font-size: 12px;
}

.block-title {
  margin: 10px 0 6px;
  color: #475569;
  font-size: 13px;
  font-weight: 500;
}

.extracted-list {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.step-collapse {
  margin-top: 8px;
}

.json-block {
  margin: 0;
  padding: 10px 12px;
  background: #0f172a;
  color: #e2e8f0;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.6;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 320px;
  overflow-y: auto;
}

.log-block {
  margin-top: 8px;
}

.step-screenshot {
  max-width: 100%;
  max-height: 380px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}

.triage-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
  color: #1e293b;
}

.triage-block {
  margin-bottom: 12px;
}

.triage-block-title {
  margin-bottom: 6px;
  color: #475569;
  font-size: 13px;
  font-weight: 500;
}

.triage-list {
  margin: 0;
  padding-left: 18px;
  color: #475569;
  font-size: 13px;
  line-height: 1.8;
}

.triage-list li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

@media (max-width: 960px) {
  .panel-header {
    flex-direction: column;
  }
}
</style>
