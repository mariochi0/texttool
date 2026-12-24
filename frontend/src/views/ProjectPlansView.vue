<script setup lang="ts">
import { ArrowLeft, Plus, VideoPlay } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import http from "@/api/http";

interface Environment {
  id: string;
  name: string;
  base_url: string;
  is_default: boolean;
}

interface CaseItem {
  id: string;
  name: string;
  type: string;
  priority: string;
  status: string;
  current_version: number | null;
}

interface Plan {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  env_id: string;
  env_name: string | null;
  cron: string | null;
  strategy_json: Record<string, unknown>;
  status: string;
  case_count: number;
  created_at: string;
  updated_at: string;
}

interface PlanCaseItem {
  case_id: string;
  name: string;
  type: string;
  priority: string;
  status: string;
  current_version: number | null;
  sort_order: number;
}

interface PlanDetail extends Plan {
  cases: PlanCaseItem[];
}

interface RunDetail {
  id: string;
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
  duration_ms?: number;
  started_at: string | null;
  finished_at: string | null;
}

interface RunExecution {
  execution_id: string;
  case_id: string;
  case_name: string | null;
  case_version: number | null;
  status: string;
  duration_ms: number | null;
  stats_json: Record<string, number>;
  error_message: string | null;
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

interface PageData<T> {
  items: T[];
  total: number;
}

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));

const mode = ref<"list" | "editor">("list");
const loading = ref(false);
const plans = ref<Plan[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const filters = reactive({ keyword: "", status: "" });
const environments = ref<Environment[]>([]);
const cases = ref<CaseItem[]>([]);

const editingId = ref<string | null>(null);
const currentStatus = ref("draft");
const saving = ref(false);
const running = ref(false);
const form = reactive({
  name: "",
  description: "",
  env_id: "",
  cron: "",
});
const selectedCaseIds = ref<string[]>([]);

const runDialogVisible = ref(false);
const runDetail = ref<RunDetail | null>(null);
const runExecutions = ref<RunExecution[]>([]);

const planStatusLabels: Record<string, string> = {
  draft: "草稿",
  active: "已启用",
  archived: "已归档",
};

const planStatusTypes: Record<string, "info" | "success" | "warning"> = {
  draft: "info",
  active: "success",
  archived: "warning",
};

const caseStatusLabels: Record<string, string> = {
  draft: "草稿",
  in_review: "待评审",
  published: "已发布",
  deprecated: "已废弃",
};

const execStatusLabels: Record<string, string> = {
  success: "成功",
  failed: "失败",
  error: "异常",
  timeout: "超时",
  skipped: "跳过",
  running: "运行中",
};

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

const selectedPublishedCount = computed(
  () =>
    cases.value.filter((item) => selectedCaseIds.value.includes(item.id) && item.status === "published")
      .length,
);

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

async function fetchCases() {
  try {
    const response = await http.get<ApiResponse<PageData<CaseItem>>>(
      `/projects/${projectId.value}/cases`,
      { params: { page: 1, page_size: 100 } },
    );
    cases.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function fetchPlans() {
  loading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<Plan>>>(
      `/projects/${projectId.value}/plans`,
      {
        params: {
          keyword: filters.keyword || undefined,
          status: filters.status || undefined,
          page: page.value,
          page_size: pageSize,
        },
      },
    );
    plans.value = response.data.data.items;
    total.value = response.data.data.total;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    loading.value = false;
  }
}

function resetNewPlan() {
  editingId.value = null;
  currentStatus.value = "draft";
  form.name = "";
  form.description = "";
  const preferred = environments.value.find((env) => env.is_default) ?? environments.value[0];
  form.env_id = preferred?.id ?? "";
  form.cron = "";
  selectedCaseIds.value = [];
  mode.value = "editor";
}

function applyPlanDetail(detail: PlanDetail) {
  editingId.value = detail.id;
  currentStatus.value = detail.status;
  form.name = detail.name;
  form.description = detail.description ?? "";
  form.env_id = detail.env_id;
  form.cron = detail.cron ?? "";
  selectedCaseIds.value = detail.cases.map((item) => item.case_id);
}

async function openPlan(plan: Plan) {
  try {
    const response = await http.get<ApiResponse<PlanDetail>>(`/plans/${plan.id}`);
    applyPlanDetail(response.data.data);
    mode.value = "editor";
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function backToList() {
  mode.value = "list";
  fetchPlans();
}

function toggleCase(caseId: string) {
  if (selectedCaseIds.value.includes(caseId)) {
    selectedCaseIds.value = selectedCaseIds.value.filter((id) => id !== caseId);
  } else {
    selectedCaseIds.value = [...selectedCaseIds.value, caseId];
  }
}

function toggleAllCases() {
  const allIds = cases.value.map((item) => item.id);
  if (selectedCaseIds.value.length === allIds.length) {
    selectedCaseIds.value = [];
  } else {
    selectedCaseIds.value = allIds;
  }
}

async function savePlan(silent = false): Promise<string | null> {
  if (!form.name.trim()) {
    ElMessage.warning("请输入计划名称");
    return null;
  }
  saving.value = true;
  try {
    const metadata = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      env_id: form.env_id || null,
      cron: form.cron.trim() || null,
    };
    let planId = editingId.value;
    let detail: PlanDetail;
    if (!planId) {
      const response = await http.post<ApiResponse<PlanDetail>>(
        `/projects/${projectId.value}/plans`,
        metadata,
      );
      detail = response.data.data;
      planId = detail.id;
    } else {
      const response = await http.patch<ApiResponse<PlanDetail>>(`/plans/${planId}`, metadata);
      detail = response.data.data;
    }
    const casesResponse = await http.put<ApiResponse<PlanDetail>>(`/plans/${planId}/cases`, {
      case_ids: selectedCaseIds.value,
    });
    applyPlanDetail(casesResponse.data.data);
    if (!silent) ElMessage.success(editingId.value ? "计划已保存" : "计划已创建");
    fetchPlans();
    return planId;
  } catch (error) {
    ElMessage.error(errorMessage(error));
    return null;
  } finally {
    saving.value = false;
  }
}

async function changeStatus(action: "activate" | "archive") {
  if (!editingId.value) return;
  try {
    if (action === "archive") {
      await ElMessageBox.confirm("归档后计划不能执行，确认归档吗？", "归档计划", {
        type: "warning",
      });
    }
    const response = await http.post<ApiResponse<PlanDetail>>(
      `/plans/${editingId.value}/${action}`,
    );
    applyPlanDetail(response.data.data);
    ElMessage.success(action === "activate" ? "计划已启用" : "计划已归档");
    fetchPlans();
  } catch (error) {
    if (error !== "cancel") {
      ElMessage.error(errorMessage(error));
    }
  }
}

async function removePlan(plan: Plan) {
  try {
    await ElMessageBox.confirm(`确认删除计划「${plan.name}」吗？`, "删除计划", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/plans/${plan.id}`);
    ElMessage.success("计划已删除");
    if (editingId.value === plan.id) {
      backToList();
    } else {
      fetchPlans();
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function showRunResult(runId: string) {
  const [runResponse, execResponse] = await Promise.all([
    http.get<ApiResponse<RunDetail>>(`/runs/${runId}`),
    http.get<ApiResponse<PageData<RunExecution>>>(`/runs/${runId}/executions`),
  ]);
  runDetail.value = runResponse.data.data;
  runExecutions.value = execResponse.data.data.items;
  runDialogVisible.value = true;
}

async function executePlan(planId: string, envId?: string) {
  running.value = true;
  try {
    const response = await http.post<ApiResponse<{ run_id: string; status: string }>>(
      `/plans/${planId}/runs`,
      { env_id: envId || undefined },
    );
    await showRunResult(response.data.data.run_id);
    fetchPlans();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    running.value = false;
  }
}

async function handleRunFromEditor() {
  const planId = await savePlan(true);
  if (!planId) return;
  await executePlan(planId, form.env_id || undefined);
}

async function handleRunFromList(plan: Plan) {
  await executePlan(plan.id);
}

function handlePageChange(next: number) {
  page.value = next;
  fetchPlans();
}

function goSettings() {
  router.push({ name: "project-settings", params: { projectId: projectId.value } });
}

onMounted(async () => {
  await Promise.all([fetchEnvironments(), fetchCases()]);
  await fetchPlans();
});
</script>

<template>
  <div class="plans-page">
    <template v-if="mode === 'list'">
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3>测试计划</h3>
            <p class="subtitle">将已发布用例组织成计划，一键批量执行并查看结果</p>
          </div>
          <el-button type="primary" :icon="Plus" @click="resetNewPlan">新建计划</el-button>
        </div>
        <div class="filters">
          <el-input
            v-model="filters.keyword"
            placeholder="搜索计划名称或描述"
            clearable
            style="width: 220px"
            @keyup.enter="fetchPlans"
            @clear="fetchPlans"
          />
          <el-select v-model="filters.status" placeholder="状态" clearable style="width: 140px" @change="fetchPlans">
            <el-option label="草稿" value="draft" />
            <el-option label="已启用" value="active" />
            <el-option label="已归档" value="archived" />
          </el-select>
          <el-button @click="fetchPlans">查询</el-button>
        </div>
        <el-table v-loading="loading" :data="plans" empty-text="还没有测试计划">
          <el-table-column label="计划名称" min-width="200">
            <template #default="{ row }">
              <el-link type="primary" :underline="false" @click="openPlan(row)">{{ row.name }}</el-link>
              <div v-if="row.description" class="row-desc">{{ row.description }}</div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="planStatusTypes[row.status] ?? 'info'">
                {{ planStatusLabels[row.status] ?? row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="环境" min-width="150">
            <template #default="{ row }">{{ row.env_name ?? "-" }}</template>
          </el-table-column>
          <el-table-column label="用例数" width="90">
            <template #default="{ row }">{{ row.case_count }}</template>
          </el-table-column>
          <el-table-column label="定时" width="120">
            <template #default="{ row }">{{ row.cron || "-" }}</template>
          </el-table-column>
          <el-table-column label="更新时间" width="180">
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openPlan(row)">编辑</el-button>
              <el-button
                v-if="row.status !== 'archived'"
                link
                type="primary"
                :loading="running"
                @click="handleRunFromList(row)"
              >
                执行
              </el-button>
              <el-button
                v-if="row.status === 'draft' || row.status === 'archived'"
                link
                type="danger"
                @click="removePlan(row)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="pagination">
          <span class="subtitle">共 {{ total }} 个计划</span>
          <el-pagination
            :current-page="page"
            :page-size="pageSize"
            :total="total"
            layout="prev, pager, next"
            @current-change="handlePageChange"
          />
        </div>
      </div>
    </template>

    <template v-else>
      <div class="panel">
        <div class="panel-header">
          <div class="editor-title">
            <el-button :icon="ArrowLeft" circle @click="backToList" />
            <div>
              <h3>{{ editingId ? "编辑测试计划" : "新建测试计划" }}</h3>
              <p class="subtitle">
                <el-tag size="small" :type="planStatusTypes[currentStatus] ?? 'info'">
                  {{ planStatusLabels[currentStatus] ?? currentStatus }}
                </el-tag>
                <span>仅计划中的“已发布”用例会被执行（当前已选 {{ selectedPublishedCount }} 个）</span>
              </p>
            </div>
          </div>
          <div class="actions">
            <el-button :loading="saving" @click="savePlan()">保存</el-button>
            <el-button
              v-if="currentStatus !== 'active'"
              type="success"
              @click="changeStatus('activate')"
            >
              启用
            </el-button>
            <el-button
              v-if="currentStatus !== 'archived'"
              type="warning"
              plain
              @click="changeStatus('archive')"
            >
              归档
            </el-button>
            <el-button
              v-if="editingId && (currentStatus === 'draft' || currentStatus === 'archived')"
              type="danger"
              plain
              @click="removePlan({ id: editingId, name: form.name } as Plan)"
            >
              删除
            </el-button>
            <el-button
              type="primary"
              :icon="VideoPlay"
              :loading="running"
              :disabled="currentStatus === 'archived'"
              @click="handleRunFromEditor"
            >
              立即执行
            </el-button>
          </div>
        </div>

        <el-form label-width="86px" class="meta-form">
          <el-row :gutter="16">
            <el-col :span="12">
              <el-form-item label="计划名称" required>
                <el-input v-model="form.name" placeholder="例如：每日冒烟测试" maxlength="128" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="执行环境">
                <el-select v-model="form.env_id" placeholder="使用默认环境" style="width: 100%">
                  <el-option
                    v-for="env in environments"
                    :key="env.id"
                    :label="`${env.name}（${env.base_url}）${env.is_default ? ' · 默认' : ''}`"
                    :value="env.id"
                  />
                </el-select>
                <div v-if="!environments.length" class="empty-env-tip">
                  还没有环境，
                  <el-link type="primary" :underline="false" @click="goSettings">去项目设置创建</el-link>
                </div>
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="16">
            <el-col :span="12">
              <el-form-item label="Cron">
                <el-input v-model="form.cron" placeholder="可选，例如 0 2 * * *（本期仅保存）" maxlength="64" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="描述">
                <el-input v-model="form.description" placeholder="计划说明（可选）" />
              </el-form-item>
            </el-col>
          </el-row>
        </el-form>

        <div class="cases-header">
          <h4>选择用例</h4>
          <div class="cases-actions">
            <el-button size="small" @click="toggleAllCases">
              {{ selectedCaseIds.length === cases.length && cases.length ? "取消全选" : "全选" }}
            </el-button>
            <span class="subtitle">已选 {{ selectedCaseIds.length }} / {{ cases.length }}</span>
          </div>
        </div>
        <el-table :data="cases" empty-text="项目中还没有用例" max-height="420">
          <el-table-column width="60">
            <template #default="{ row }">
              <el-checkbox
                :model-value="selectedCaseIds.includes(row.id)"
                @change="toggleCase(row.id)"
              />
            </template>
          </el-table-column>
          <el-table-column prop="name" label="用例名称" min-width="220" />
          <el-table-column label="类型" width="90">
            <template #default="{ row }">{{ row.type === "ui" ? "UI" : "接口" }}</template>
          </el-table-column>
          <el-table-column prop="priority" label="优先级" width="90" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag
                size="small"
                :type="row.status === 'published' ? 'success' : row.status === 'deprecated' ? 'danger' : 'info'"
              >
                {{ caseStatusLabels[row.status] ?? row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="版本" width="90">
            <template #default="{ row }">v{{ row.current_version ?? "-" }}</template>
          </el-table-column>
        </el-table>
      </div>
    </template>

    <el-dialog v-model="runDialogVisible" title="计划执行结果" width="70%" top="8vh">
      <template v-if="runDetail">
        <div class="run-summary">
          <el-tag :type="runDetail.status === 'success' ? 'success' : runDetail.status === 'failed' ? 'danger' : 'warning'">
            {{ execStatusLabels[runDetail.status] ?? runDetail.status }}
          </el-tag>
          <span>共 {{ runDetail.stats_json.total ?? 0 }} 条</span>
          <span>通过 {{ runDetail.stats_json.passed ?? 0 }}</span>
          <span>失败 {{ runDetail.stats_json.failed ?? 0 }}</span>
          <span>异常 {{ runDetail.stats_json.error ?? 0 }}</span>
          <span>耗时 {{ runDetail.stats_json.duration_ms ?? runDetail.duration_ms ?? 0 }} ms</span>
        </div>
        <el-table :data="runExecutions" empty-text="没有执行记录">
          <el-table-column label="用例" min-width="220">
            <template #default="{ row }">
              {{ row.case_name ?? row.case_id }}
              <span class="subtitle">v{{ row.case_version ?? "-" }}</span>
            </template>
          </el-table-column>
          <el-table-column label="结果" width="100">
            <template #default="{ row }">
              <el-tag
                size="small"
                :type="row.status === 'success' ? 'success' : row.status === 'failed' ? 'danger' : 'warning'"
              >
                {{ execStatusLabels[row.status] ?? row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="步骤" width="130">
            <template #default="{ row }">
              通过 {{ row.stats_json?.passed ?? 0 }} / 失败 {{ row.stats_json?.failed ?? 0 }}
            </template>
          </el-table-column>
          <el-table-column label="耗时" width="100">
            <template #default="{ row }">{{ row.duration_ms ?? 0 }} ms</template>
          </el-table-column>
          <el-table-column label="错误信息" min-width="200">
            <template #default="{ row }">{{ row.error_message || "-" }}</template>
          </el-table-column>
        </el-table>
      </template>
      <el-empty v-else description="暂无执行结果" />
    </el-dialog>
  </div>
</template>

<style scoped>
.plans-page {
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

.row-desc {
  color: #94a3b8;
  font-size: 12px;
  margin-top: 2px;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 14px;
}

.editor-title {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.editor-title h3 {
  margin-bottom: 6px;
}

.editor-title .subtitle {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.meta-form {
  background: #f8fafc;
  border-radius: 8px;
  padding: 14px 14px 0;
  margin-bottom: 14px;
}

.empty-env-tip {
  color: #94a3b8;
  font-size: 12px;
  margin-top: 4px;
}

.cases-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.cases-header h4 {
  margin: 0;
  font-size: 15px;
}

.cases-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.run-summary {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 14px;
  color: #475569;
  font-size: 13px;
  flex-wrap: wrap;
}

@media (max-width: 960px) {
  .panel-header {
    flex-direction: column;
  }

  .actions {
    justify-content: flex-start;
  }

  .meta-form :deep(.el-col-12) {
    max-width: 100%;
    flex: 0 0 100%;
  }
}
</style>
