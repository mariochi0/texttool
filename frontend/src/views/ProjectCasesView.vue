<script setup lang="ts">
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Delete,
  Plus,
  VideoCamera,
  VideoPlay,
} from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import http from "@/api/http";
import ScriptRecorderDialog from "@/components/ScriptRecorderDialog.vue";

interface ModuleNode {
  id: string;
  name: string;
  children?: ModuleNode[];
}

interface Environment {
  id: string;
  name: string;
  base_url: string;
  is_default: boolean;
}

interface CaseItem {
  id: string;
  project_id: string;
  module_id: string | null;
  type: string;
  name: string;
  description: string | null;
  priority: string;
  tags: string[];
  status: string;
  source: string;
  current_version_id: string | null;
  current_version: number | null;
  version_count: number;
  created_at: string;
  updated_at: string;
  published_at: string | null;
}

interface Assertion {
  source: string;
  path?: string;
  op: string;
  value?: unknown;
}

interface Step {
  type: string;
  name?: string;
  method?: string;
  url?: string;
  headers?: Record<string, unknown>;
  params?: Record<string, unknown>;
  json?: unknown;
  data?: unknown;
  timeout_ms?: number;
  duration_ms?: number;
  extract?: Record<string, string>;
  assertions?: Assertion[];
  element?: string;
  selector?: string;
  value?: unknown;
  op?: string;
  key?: string;
}

interface CaseContent {
  version: number;
  steps: Step[];
  variables?: Record<string, unknown>;
}

interface CaseDetail extends CaseItem {
  content: CaseContent | null;
}

interface AssertionDraft {
  source: string;
  path: string;
  op: string;
  valueText: string;
}

interface StepDraft {
  type: string;
  name: string;
  method: string;
  url: string;
  timeout_ms: number;
  duration_ms: number;
  headersText: string;
  paramsText: string;
  jsonText: string;
  extractText: string;
  assertions: AssertionDraft[];
  element: string;
  selector: string;
  value: string;
  op: string;
  key: string;
}

interface UiElementOption {
  id: string;
  name: string;
  page: string | null;
  status: string;
  locators: Array<{ type: string; value: string }>;
}

interface StepResult {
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

interface ExecutionDetail {
  id: string;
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
  page: number;
  page_size: number;
}

interface CaseForm {
  name: string;
  description: string;
  module_id: string;
  type: "api" | "ui";
  priority: string;
  tags: string[];
}

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));

const mode = ref<"list" | "editor">("list");
const loading = ref(false);
const cases = ref<CaseItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const modules = ref<ModuleNode[]>([]);
const environments = ref<Environment[]>([]);
const uiElements = ref<UiElementOption[]>([]);

const filters = reactive({
  keyword: "",
  type: "",
  status: "",
});

const editingId = ref<string | null>(null);
const saving = ref(false);
const debugging = ref(false);
const currentStatus = ref("draft");
const currentVersion = ref(0);
const originalContentJson = ref("");

const form = reactive<CaseForm>({
  name: "",
  description: "",
  module_id: "",
  type: "api",
  priority: "P2",
  tags: [],
});

const steps = ref<StepDraft[]>([]);
const debugEnvId = ref("");
const debugBaseUrl = ref("");
const debugDialogVisible = ref(false);
const debugExecution = ref<ExecutionDetail | null>(null);
const debugSteps = ref<StepResult[]>([]);
const recorderVisible = ref(false);

const statusLabels: Record<string, string> = {
  draft: "草稿",
  in_review: "待评审",
  published: "已发布",
  deprecated: "已废弃",
};

const statusTagTypes: Record<string, "info" | "warning" | "success" | "danger"> = {
  draft: "info",
  in_review: "warning",
  published: "success",
  deprecated: "danger",
};

const stepStatusLabels: Record<string, string> = {
  success: "成功",
  failed: "断言失败",
  error: "执行异常",
  timeout: "超时",
  skipped: "已跳过",
};

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

const flatModules = computed(() => {
  const result: Array<{ id: string; label: string }> = [];
  const walk = (nodes: ModuleNode[], depth: number) => {
    for (const node of nodes) {
      result.push({ id: node.id, label: `${"　".repeat(depth)}${node.name}` });
      if (node.children?.length) walk(node.children, depth + 1);
    }
  };
  walk(modules.value, 0);
  return result;
});

const moduleNameMap = computed(() => {
  const map = new Map<string, string>();
  const walk = (nodes: ModuleNode[]) => {
    for (const node of nodes) {
      map.set(node.id, node.name);
      if (node.children?.length) walk(node.children);
    }
  };
  walk(modules.value);
  return map;
});

function defaultHttpStep(): StepDraft {
  return {
    type: "http",
    name: "请求",
    method: "GET",
    url: "{{base_url}}/",
    timeout_ms: 10000,
    duration_ms: 500,
    headersText: "",
    paramsText: "",
    jsonText: "",
    extractText: "",
    assertions: [],
    element: "",
    selector: "",
    value: "",
    op: "contains",
    key: "Enter",
  };
}

function defaultUiStep(): StepDraft {
  return {
    ...defaultHttpStep(),
    type: "ui.goto",
    name: "打开页面",
    url: "{{base_url}}/",
    timeout_ms: 10000,
  };
}

function stepToDraft(step: Step): StepDraft {
  const headers =
    step.headers && Object.keys(step.headers).length ? JSON.stringify(step.headers, null, 2) : "";
  const params =
    step.params && Object.keys(step.params).length ? JSON.stringify(step.params, null, 2) : "";
  const jsonBody = step.json !== undefined ? JSON.stringify(step.json, null, 2) : "";
  const extract =
    step.extract && Object.keys(step.extract).length ? JSON.stringify(step.extract, null, 2) : "";
  let draftType = "http";
  if (step.type === "wait") draftType = "wait";
  else if (String(step.type).startsWith("ui.")) draftType = step.type;
  return {
    type: draftType,
    name: step.name ?? "",
    method: step.method ?? "GET",
    url: step.url ?? "",
    timeout_ms: step.timeout_ms ?? 10000,
    duration_ms: step.duration_ms ?? 500,
    headersText: headers,
    paramsText: params,
    jsonText: jsonBody,
    extractText: extract,
    assertions: (step.assertions ?? []).map((item) => ({
      source: item.source,
      path: item.path ?? "",
      op: item.op,
      valueText:
        item.value === undefined || item.value === null
          ? ""
          : typeof item.value === "string"
            ? item.value
            : JSON.stringify(item.value),
    })),
    element: step.element ?? "",
    selector: step.selector ?? "",
    value:
      step.value === undefined || step.value === null
        ? ""
        : typeof step.value === "string"
          ? step.value
          : JSON.stringify(step.value),
    op: step.op ?? "contains",
    key: step.key ?? "Enter",
  };
}

function parseJsonText(text: string, label: string): unknown {
  const trimmed = text.trim();
  if (!trimmed) return undefined;
  try {
    return JSON.parse(trimmed);
  } catch {
    throw new Error(`${label} 不是合法的 JSON`);
  }
}

function parseAssertionValue(text: string): unknown {
  const trimmed = text.trim();
  if (!trimmed) return "";
  if (trimmed.startsWith("{{") && trimmed.endsWith("}}")) return trimmed;
  if (trimmed === "true" || trimmed === "false" || trimmed === "null") {
    return JSON.parse(trimmed);
  }
  if (trimmed.startsWith("[") || trimmed.startsWith("{")) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return trimmed;
    }
  }
  return trimmed;
}

function buildContent(): CaseContent {
  const outSteps: Step[] = steps.value.map((step, index) => {
    const label = `第 ${index + 1} 步`;
    if (step.type === "wait") {
      return {
        type: "wait",
        name: step.name.trim() || undefined,
        duration_ms: Number(step.duration_ms) || 0,
      };
    }
    if (step.type.startsWith("ui.")) {
      const result: Step = {
        type: step.type,
        name: step.name.trim() || undefined,
        timeout_ms: Number(step.timeout_ms) || 10000,
      };
      const element = step.element.trim();
      const selector = step.selector.trim();
      const needsTarget = ["ui.click", "ui.fill", "ui.assert_visible", "ui.assert_text"];
      if (needsTarget.includes(step.type) && !element && !selector) {
        throw new Error(`${label} 需要选择元素或填写 CSS 选择器`);
      }
      if (element) result.element = element;
      if (selector) result.selector = selector;
      if (step.type === "ui.goto") {
        if (!step.url.trim()) throw new Error(`${label} 缺少页面 URL`);
        result.url = step.url.trim();
      } else if (step.type === "ui.fill") {
        result.value = step.value;
      } else if (step.type === "ui.press") {
        if (!step.key.trim()) throw new Error(`${label} 缺少按键`);
        result.key = step.key.trim();
      } else if (step.type === "ui.assert_text") {
        if (!step.value.trim()) throw new Error(`${label} 缺少断言期望值`);
        result.op = step.op || "contains";
        result.value = step.value;
      } else if (step.type === "ui.assert_url") {
        if (!step.value.trim()) throw new Error(`${label} 缺少 URL 断言期望值`);
        result.op = step.op || "contains";
        result.value = step.value;
      }
      return result;
    }
    if (!step.url.trim()) {
      throw new Error(`${label} 缺少请求 URL`);
    }
    const result: Step = {
      type: "http",
      name: step.name.trim() || undefined,
      method: step.method,
      url: step.url.trim(),
      timeout_ms: Number(step.timeout_ms) || 10000,
    };
    const headers = parseJsonText(step.headersText, `${label} headers`);
    if (headers !== undefined) result.headers = headers as Record<string, unknown>;
    const params = parseJsonText(step.paramsText, `${label} params`);
    if (params !== undefined) result.params = params as Record<string, unknown>;
    const jsonBody = parseJsonText(step.jsonText, `${label} 请求体`);
    if (jsonBody !== undefined) result.json = jsonBody;
    const extract = parseJsonText(step.extractText, `${label} 提取规则`);
    if (extract !== undefined) result.extract = extract as Record<string, string>;
    const assertions: Assertion[] = step.assertions.map((item) => ({
      source: item.source,
      path: item.path.trim() || undefined,
      op: item.op,
      value: parseAssertionValue(item.valueText),
    }));
    if (assertions.length) result.assertions = assertions;
    return result;
  });
  return { version: 1, steps: outSteps };
}

function pretty(value: unknown): string {
  if (value === null || value === undefined) return "-";
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function assertionsOf(item: StepResult): Array<Record<string, unknown>> {
  return Array.isArray(item.assertions_json)
    ? (item.assertions_json as Array<Record<string, unknown>>)
    : [];
}

function hasKeys(value: unknown): boolean {
  return !!value && typeof value === "object" && Object.keys(value as object).length > 0;
}

async function fetchModules() {
  try {
    const response = await http.get<ApiResponse<PageData<ModuleNode>>>(
      `/projects/${projectId.value}/modules`,
    );
    modules.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function fetchUiElements() {
  try {
    const response = await http.get<ApiResponse<PageData<UiElementOption>>>(
      `/projects/${projectId.value}/ui-elements`,
      { params: { page: 1, page_size: 100, status: "active" } },
    );
    uiElements.value = response.data.data.items;
  } catch {
    uiElements.value = [];
  }
}

async function fetchEnvironments() {
  try {
    const response = await http.get<ApiResponse<PageData<Environment>>>(
      `/projects/${projectId.value}/environments`,
    );
    environments.value = response.data.data.items;
    if (!debugEnvId.value && environments.value.length) {
      const preferred = environments.value.find((item) => item.is_default) ?? environments.value[0];
      debugEnvId.value = preferred.id;
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function fetchCases() {
  loading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<CaseItem>>>(
      `/projects/${projectId.value}/cases`,
      {
        params: {
          keyword: filters.keyword || undefined,
          type: filters.type || undefined,
          status: filters.status || undefined,
          page: page.value,
          page_size: pageSize,
        },
      },
    );
    cases.value = response.data.data.items;
    total.value = response.data.data.total;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    loading.value = false;
  }
}

function resetNewCase() {
  editingId.value = null;
  form.name = "";
  form.description = "";
  form.module_id = "";
  form.type = "api";
  form.priority = "P2";
  form.tags = [];
  currentStatus.value = "draft";
  currentVersion.value = 0;
  originalContentJson.value = "";
  steps.value = [defaultHttpStep()];
  debugExecution.value = null;
  debugSteps.value = [];
  mode.value = "editor";
}

function applyDetail(detail: CaseDetail) {
  editingId.value = detail.id;
  form.name = detail.name;
  form.description = detail.description ?? "";
  form.module_id = detail.module_id ?? "";
  form.type = detail.type === "ui" ? "ui" : "api";
  form.priority = detail.priority;
  form.tags = [...(detail.tags ?? [])];
  currentStatus.value = detail.status;
  currentVersion.value = detail.current_version ?? 0;
  const content: CaseContent = detail.content ?? { version: 1, steps: [] };
  originalContentJson.value = JSON.stringify(content);
  steps.value = (content.steps ?? []).map(stepToDraft);
  if (!steps.value.length) steps.value = [defaultHttpStep()];
  try {
    originalContentJson.value = JSON.stringify(buildContent());
  } catch {
    originalContentJson.value = JSON.stringify(content);
  }
}

async function openEdit(item: CaseItem) {
  try {
    const response = await http.get<ApiResponse<CaseDetail>>(`/cases/${item.id}`, {
      params: { include_content: true },
    });
    applyDetail(response.data.data);
    mode.value = "editor";
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function backToList() {
  mode.value = "list";
  fetchCases();
}

function addStep(type: "http" | "wait" | "ui") {
  if (type === "wait") {
    steps.value.push({
      ...defaultHttpStep(),
      type: "wait",
      name: "等待",
      url: "",
      duration_ms: 500,
    });
  } else if (type === "ui") {
    steps.value.push(defaultUiStep());
  } else {
    steps.value.push(defaultHttpStep());
  }
}

function responsePreview(item: StepResult): unknown {
  if (!item.response_json || typeof item.response_json !== "object") return item.response_json;
  const clone: Record<string, unknown> = { ...(item.response_json as Record<string, unknown>) };
  delete clone.screenshot;
  delete clone.failure_screenshot;
  return clone;
}

function screenshotOf(item: StepResult): string | null {
  if (!item.response_json || typeof item.response_json !== "object") return null;
  const data = item.response_json as Record<string, unknown>;
  const value = data.failure_screenshot ?? data.screenshot;
  return typeof value === "string" ? value : null;
}

function removeStep(index: number) {
  steps.value.splice(index, 1);
}

function moveStep(index: number, offset: number) {
  const target = index + offset;
  if (target < 0 || target >= steps.value.length) return;
  const current = steps.value[index];
  steps.value[index] = steps.value[target];
  steps.value[target] = current;
}

function addAssertion(step: StepDraft) {
  step.assertions.push({ source: "status", path: "", op: "eq", valueText: "200" });
}

function removeAssertion(step: StepDraft, index: number) {
  step.assertions.splice(index, 1);
}

async function saveCase(silent = false): Promise<string | null> {
  if (!form.name.trim()) {
    ElMessage.warning("请输入用例名称");
    return null;
  }
  let content: CaseContent;
  try {
    content = buildContent();
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "用例内容有误");
    return null;
  }
  saving.value = true;
  try {
    const metadata = {
      module_id: form.module_id || null,
      name: form.name.trim(),
      description: form.description.trim() || null,
      priority: form.priority,
      tags: form.tags,
      type: form.type,
    };
    if (!editingId.value) {
      const response = await http.post<ApiResponse<CaseDetail>>(
        `/projects/${projectId.value}/cases`,
        { ...metadata, content },
      );
      const detail = response.data.data;
      editingId.value = detail.id;
      currentStatus.value = detail.status;
      currentVersion.value = detail.current_version ?? 1;
      originalContentJson.value = JSON.stringify(content);
      if (!silent) ElMessage.success("用例草稿已创建");
      fetchCases();
      return detail.id;
    }
    const id = editingId.value;
    await http.patch(`/cases/${id}`, metadata);
    if (JSON.stringify(content) !== originalContentJson.value) {
      const response = await http.post<ApiResponse<{ version: number; content_json: CaseContent }>>(
        `/cases/${id}/versions`,
        {
          base_version: currentVersion.value,
          change_note: "编辑保存",
          content,
        },
      );
      currentVersion.value = response.data.data.version;
      originalContentJson.value = JSON.stringify(content);
    }
    if (!silent) ElMessage.success("保存成功");
    fetchCases();
    return id;
  } catch (error) {
    ElMessage.error(errorMessage(error));
    return null;
  } finally {
    saving.value = false;
  }
}

async function fetchDebugResult(executionId: string) {
  const [executionResponse, stepsResponse] = await Promise.all([
    http.get<ApiResponse<ExecutionDetail>>(`/executions/${executionId}`),
    http.get<ApiResponse<PageData<StepResult>>>(`/executions/${executionId}/steps`),
  ]);
  debugExecution.value = executionResponse.data.data;
  debugSteps.value = stepsResponse.data.data.items;
}

async function handleDebug() {
  const id = await saveCase(true);
  if (!id) return;
  const payload: { env_id?: string; base_url?: string } = {};
  if (environments.value.length) {
    payload.env_id = debugEnvId.value || undefined;
  } else {
    if (!debugBaseUrl.value.trim()) {
      ElMessage.warning("项目还没有环境，请填写调试目标地址，例如 http://127.0.0.1:8000");
      return;
    }
    payload.base_url = debugBaseUrl.value.trim();
  }
  debugging.value = true;
  try {
    const response = await http.post<ApiResponse<{ execution_id: string }>>(
      `/cases/${id}/debug`,
      payload,
    );
    await fetchDebugResult(response.data.data.execution_id);
    debugDialogVisible.value = true;
    if (!environments.value.length) {
      await fetchEnvironments();
      debugBaseUrl.value = "";
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    debugging.value = false;
  }
}

async function transition(action: "submit-review" | "approve" | "reject" | "deprecate") {
  if (!editingId.value) return;
  const id = editingId.value;
  try {
    if (action === "reject") {
      let comment = "";
      try {
        const result = await ElMessageBox.prompt("请输入驳回原因（可选）", "驳回用例", {
          confirmButtonText: "驳回",
          cancelButtonText: "取消",
          inputPlaceholder: "驳回原因",
        });
        comment = result.value ?? "";
      } catch {
        return;
      }
      await http.post(`/cases/${id}/reject`, { comment });
    } else if (action === "deprecate") {
      try {
        await ElMessageBox.confirm("废弃后该用例将不再用于执行，确认废弃吗？", "废弃用例", {
          type: "warning",
        });
      } catch {
        return;
      }
      await http.post(`/cases/${id}/deprecate`);
    } else {
      await http.post(`/cases/${id}/${action}`);
    }
    const detailResponse = await http.get<ApiResponse<CaseDetail>>(`/cases/${id}`, {
      params: { include_content: false },
    });
    currentStatus.value = detailResponse.data.data.status;
    ElMessage.success("状态已更新");
    fetchCases();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function removeCase(item: CaseItem) {
  try {
    await ElMessageBox.confirm(`确认删除草稿用例「${item.name}」吗？`, "删除用例", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/cases/${item.id}`);
    ElMessage.success("用例已删除");
    fetchCases();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function handlePageChange(next: number) {
  page.value = next;
  fetchCases();
}

async function handleRecordingCreated(payload: { caseId: string; name: string }) {
  await Promise.all([fetchUiElements(), fetchCases()]);
  if (!payload.caseId) return;
  try {
    const response = await http.get<ApiResponse<CaseDetail>>(`/cases/${payload.caseId}`, {
      params: { include_content: true },
    });
    applyDetail(response.data.data);
    mode.value = "editor";
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

watch(recorderVisible, (value) => {
  if (!value) {
    void Promise.all([fetchCases(), fetchUiElements()]);
  }
});

onMounted(async () => {
  await Promise.all([fetchModules(), fetchEnvironments(), fetchUiElements()]);
  await fetchCases();
});
</script>

<template>
  <div class="cases-page">
    <template v-if="mode === 'list'">
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3>用例管理</h3>
            <p class="subtitle">支持接口与 UI 用例、版本快照、评审流转与场景调试</p>
          </div>
          <div class="header-actions">
            <el-button :icon="VideoCamera" @click="recorderVisible = true">录制脚本</el-button>
            <el-button type="primary" :icon="Plus" @click="resetNewCase">新建用例</el-button>
          </div>
        </div>
        <div class="filters">
          <el-input
            v-model="filters.keyword"
            placeholder="搜索名称或描述"
            clearable
            style="width: 220px"
            @keyup.enter="fetchCases"
            @clear="fetchCases"
          />
          <el-select v-model="filters.type" placeholder="类型" clearable style="width: 130px" @change="fetchCases">
            <el-option label="接口用例" value="api" />
            <el-option label="UI 用例" value="ui" />
          </el-select>
          <el-select v-model="filters.status" placeholder="状态" clearable style="width: 140px" @change="fetchCases">
            <el-option label="草稿" value="draft" />
            <el-option label="待评审" value="in_review" />
            <el-option label="已发布" value="published" />
            <el-option label="已废弃" value="deprecated" />
          </el-select>
          <el-button @click="fetchCases">查询</el-button>
        </div>
        <el-table v-loading="loading" :data="cases" empty-text="还没有用例，点击右上角新建">
          <el-table-column label="名称" min-width="220">
            <template #default="{ row }">
              <el-link type="primary" :underline="false" @click="openEdit(row)">
                {{ row.name }}
              </el-link>
              <div v-if="row.description" class="row-desc">{{ row.description }}</div>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="100">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ row.type === "ui" ? "UI" : "接口" }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="priority" label="优先级" width="90" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTagTypes[row.status] ?? 'info'">
                {{ statusLabels[row.status] ?? row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="版本" width="110">
            <template #default="{ row }">
              v{{ row.current_version ?? "-" }} · 共 {{ row.version_count }} 版
            </template>
          </el-table-column>
          <el-table-column label="模块" width="140">
            <template #default="{ row }">
              {{ row.module_id ? moduleNameMap.get(row.module_id) ?? "-" : "未分类" }}
            </template>
          </el-table-column>
          <el-table-column label="标签" min-width="140">
            <template #default="{ row }">
              <el-tag v-for="tag in row.tags" :key="tag" size="small" class="tag-item">{{ tag }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
              <el-button v-if="row.status === 'draft'" link type="danger" @click="removeCase(row)">
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="pagination">
          <span class="subtitle">共 {{ total }} 个用例</span>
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
              <h3>{{ editingId ? "编辑用例" : "新建用例" }}</h3>
              <p class="subtitle">
                <el-tag size="small" :type="statusTagTypes[currentStatus] ?? 'info'">
                  {{ statusLabels[currentStatus] ?? currentStatus }}
                </el-tag>
                <span v-if="currentVersion">当前版本 v{{ currentVersion }}</span>
              </p>
            </div>
          </div>
          <div class="actions">
            <el-button v-if="currentStatus === 'draft'" :loading="saving" @click="saveCase()">
              保存草稿
            </el-button>
            <el-button v-else :loading="saving" @click="saveCase()">保存</el-button>
            <el-button type="primary" :icon="VideoPlay" :loading="debugging" @click="handleDebug">
              调试
            </el-button>
            <el-button v-if="currentStatus === 'draft'" @click="transition('submit-review')">
              提交评审
            </el-button>
            <template v-if="currentStatus === 'in_review'">
              <el-button type="success" @click="transition('approve')">通过</el-button>
              <el-button type="warning" @click="transition('reject')">驳回</el-button>
            </template>
            <el-button v-if="currentStatus !== 'deprecated'" type="danger" plain @click="transition('deprecate')">
              废弃
            </el-button>
          </div>
        </div>

        <el-form label-width="80px" class="meta-form">
          <el-row :gutter="16">
            <el-col :span="12">
              <el-form-item label="名称" required>
                <el-input v-model="form.name" placeholder="例如：登录成功返回 token" />
              </el-form-item>
            </el-col>
            <el-col :span="6">
              <el-form-item label="类型">
                <el-select v-model="form.type" style="width: 100%">
                  <el-option label="接口用例" value="api" />
                  <el-option label="UI 用例" value="ui" />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="6">
              <el-form-item label="优先级">
                <el-select v-model="form.priority" style="width: 100%">
                  <el-option label="P0" value="P0" />
                  <el-option label="P1" value="P1" />
                  <el-option label="P2" value="P2" />
                  <el-option label="P3" value="P3" />
                </el-select>
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="16">
            <el-col :span="8">
              <el-form-item label="模块">
                <el-select v-model="form.module_id" clearable placeholder="未分类" style="width: 100%">
                  <el-option
                    v-for="module in flatModules"
                    :key="module.id"
                    :label="module.label"
                    :value="module.id"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="标签">
                <el-select
                  v-model="form.tags"
                  multiple
                  filterable
                  allow-create
                  default-first-option
                  placeholder="输入后回车添加"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="描述">
                <el-input v-model="form.description" placeholder="用例说明（可选）" />
              </el-form-item>
            </el-col>
          </el-row>
        </el-form>

        <div class="debug-bar">
          <span class="debug-label">调试环境</span>
          <el-select
            v-if="environments.length"
            v-model="debugEnvId"
            placeholder="选择环境"
            style="width: 260px"
          >
            <el-option
              v-for="env in environments"
              :key="env.id"
              :label="`${env.name}（${env.base_url}）`"
              :value="env.id"
            />
          </el-select>
          <el-input
            v-else
            v-model="debugBaseUrl"
            placeholder="项目尚未配置环境，输入调试地址，如 http://127.0.0.1:8000"
            style="width: 420px"
          />
          <span class="subtitle">调试会在保存当前修改后执行</span>
        </div>

        <div class="steps-header">
          <h4>场景步骤</h4>
          <div>
            <el-button size="small" :icon="Plus" @click="addStep('http')">添加 HTTP 步骤</el-button>
            <el-button size="small" :icon="Plus" @click="addStep('ui')">添加 UI 步骤</el-button>
            <el-button size="small" :icon="Plus" @click="addStep('wait')">添加等待</el-button>
          </div>
        </div>

        <el-empty v-if="!steps.length" description="还没有步骤，添加一个 HTTP 或 UI 步骤开始编排" />

        <div v-for="(step, index) in steps" :key="index" class="step-card">
          <div class="step-header">
            <div class="step-title">
              <el-tag size="small" effect="dark">步骤 {{ index + 1 }}</el-tag>
              <el-select v-model="step.type" size="small" style="width: 140px">
                <el-option-group label="接口 / 通用">
                  <el-option label="HTTP 请求" value="http" />
                  <el-option label="等待" value="wait" />
                </el-option-group>
                <el-option-group label="浏览器 UI">
                  <el-option label="打开页面" value="ui.goto" />
                  <el-option label="点击元素" value="ui.click" />
                  <el-option label="输入文本" value="ui.fill" />
                  <el-option label="按键" value="ui.press" />
                  <el-option label="断言可见" value="ui.assert_visible" />
                  <el-option label="断言文本" value="ui.assert_text" />
                  <el-option label="断言 URL" value="ui.assert_url" />
                  <el-option label="页面截图" value="ui.screenshot" />
                </el-option-group>
              </el-select>
              <el-input v-model="step.name" size="small" placeholder="步骤名称" style="width: 220px" />
            </div>
            <div>
              <el-button size="small" :icon="ArrowUp" :disabled="index === 0" @click="moveStep(index, -1)" />
              <el-button
                size="small"
                :icon="ArrowDown"
                :disabled="index === steps.length - 1"
                @click="moveStep(index, 1)"
              />
              <el-button size="small" type="danger" :icon="Delete" @click="removeStep(index)" />
            </div>
          </div>

          <template v-if="step.type === 'http'">
            <div class="step-row">
              <el-select v-model="step.method" style="width: 110px">
                <el-option v-for="m in ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']" :key="m" :label="m" :value="m" />
              </el-select>
              <el-input v-model="step.url" placeholder="{{base_url}}/api/path" />
              <span class="subtitle">超时(ms)</span>
              <el-input-number v-model="step.timeout_ms" :min="100" :max="60000" :step="1000" controls-position="right" />
            </div>
            <el-row :gutter="12">
              <el-col :span="12">
                <div class="field-label">Headers（JSON）</div>
                <el-input v-model="step.headersText" type="textarea" :rows="2" placeholder='{"Authorization": "Bearer {{token}}"}' />
              </el-col>
              <el-col :span="12">
                <div class="field-label">Query Params（JSON）</div>
                <el-input v-model="step.paramsText" type="textarea" :rows="2" placeholder='{"page": 1}' />
              </el-col>
            </el-row>
            <div class="field-label">请求体 JSON</div>
            <el-input v-model="step.jsonText" type="textarea" :rows="2" placeholder='{"username": "{{username}}"}' />
            <div class="field-label">变量提取（JSON，key 为变量名，value 为路径）</div>
            <el-input v-model="step.extractText" type="textarea" :rows="2" placeholder='{"token": "$.data.token"}' />

            <div class="assertion-header">
              <span class="field-label">断言</span>
              <el-button size="small" link type="primary" @click="addAssertion(step)">+ 添加断言</el-button>
            </div>
            <div v-for="(assertion, aIndex) in step.assertions" :key="aIndex" class="assertion-row">
              <el-select v-model="assertion.source" style="width: 120px" size="small">
                <el-option label="状态码 status" value="status" />
                <el-option label="JSON 字段" value="json" />
                <el-option label="响应头 header" value="header" />
                <el-option label="响应文本 text" value="text" />
                <el-option label="变量 variable" value="variable" />
              </el-select>
              <el-input
                v-if="['json', 'header', 'variable'].includes(assertion.source)"
                v-model="assertion.path"
                size="small"
                placeholder="路径，如 $.data.id"
                style="width: 180px"
              />
              <el-select v-model="assertion.op" style="width: 130px" size="small">
                <el-option v-for="op in ['eq', 'ne', 'contains', 'not_contains', 'regex', 'in', 'not_in', 'not_empty', 'empty', 'gt', 'gte', 'lt', 'lte']" :key="op" :label="op" :value="op" />
              </el-select>
              <el-input
                v-model="assertion.valueText"
                size="small"
                placeholder="期望值"
                style="width: 180px"
                :disabled="['not_empty', 'empty'].includes(assertion.op)"
              />
              <el-button size="small" link type="danger" :icon="Delete" @click="removeAssertion(step, aIndex)" />
            </div>
          </template>

          <template v-else-if="step.type === 'wait'">
            <div class="step-row">
              <span class="subtitle">等待时长(ms)</span>
              <el-input-number v-model="step.duration_ms" :min="0" :max="60000" :step="500" controls-position="right" />
            </div>
          </template>

          <template v-else>
            <div v-if="step.type === 'ui.goto'" class="step-row">
              <el-input v-model="step.url" :placeholder="'{{base_url}}/login'" />
              <span class="subtitle">超时(ms)</span>
              <el-input-number v-model="step.timeout_ms" :min="1000" :max="60000" :step="1000" controls-position="right" />
            </div>
            <div v-else-if="step.type === 'ui.screenshot'" class="subtitle">
              执行时会截取当前页面全页截图，并保存到步骤结果中用于报告查看
            </div>
            <template v-else>
              <div class="step-row">
                <el-select
                  v-if="['ui.click', 'ui.fill', 'ui.press', 'ui.assert_visible', 'ui.assert_text'].includes(step.type)"
                  v-model="step.element"
                  filterable
                  clearable
                  placeholder="选择元素库元素"
                  style="width: 230px"
                >
                  <el-option
                    v-for="el in uiElements"
                    :key="el.id"
                    :label="`${el.name}${el.page ? ` · ${el.page}` : ''}`"
                    :value="el.name"
                  />
                </el-select>
                <el-input
                  v-if="['ui.click', 'ui.fill', 'ui.press', 'ui.assert_visible', 'ui.assert_text'].includes(step.type)"
                  v-model="step.selector"
                  placeholder="或填 CSS 选择器（可选）"
                  style="width: 220px"
                />
                <template v-if="step.type === 'ui.press'">
                  <span class="subtitle">按键</span>
                  <el-input v-model="step.key" placeholder="Enter / Tab / Control+A" style="width: 170px" />
                </template>
                <template v-if="step.type === 'ui.assert_url'">
                  <el-select v-model="step.op" style="width: 140px">
                    <el-option v-for="op in ['contains', 'eq', 'ne', 'not_contains', 'regex', 'not_empty', 'empty']" :key="op" :label="op" :value="op" />
                  </el-select>
                  <el-input v-model="step.value" :placeholder="'期望 URL，支持 {{变量}}'" />
                </template>
                <span class="subtitle">超时(ms)</span>
                <el-input-number v-model="step.timeout_ms" :min="1000" :max="60000" :step="1000" controls-position="right" />
              </div>
              <div v-if="step.type === 'ui.fill'" class="step-row">
                <span class="subtitle">输入值</span>
                <el-input v-model="step.value" :placeholder="'支持 {{变量}}，例如 {{username}}'" />
              </div>
              <div v-if="step.type === 'ui.assert_text'" class="step-row">
                <el-select v-model="step.op" style="width: 140px">
                  <el-option v-for="op in ['contains', 'eq', 'ne', 'not_contains', 'regex', 'not_empty', 'empty']" :key="op" :label="op" :value="op" />
                </el-select>
                <el-input v-model="step.value" :placeholder="'期望文本，支持 {{变量}}'" />
              </div>
              <div v-if="step.type === 'ui.assert_visible'" class="subtitle">
                等待元素可见，超时则步骤失败
              </div>
              <div v-if="['ui.click', 'ui.fill', 'ui.assert_visible', 'ui.assert_text'].includes(step.type) && !uiElements.length" class="subtitle">
                还没有 UI 元素，可直接填写 CSS 选择器，或先到「UI 元素库」创建元素
              </div>
            </template>
          </template>
        </div>
      </div>
    </template>

    <el-dialog v-model="debugDialogVisible" title="调试结果" width="70%" top="6vh">
      <template v-if="debugExecution">
        <div class="debug-summary">
          <el-tag :type="debugExecution.status === 'success' ? 'success' : debugExecution.status === 'failed' ? 'danger' : 'warning'">
            {{ debugExecution.status }}
          </el-tag>
          <span>耗时 {{ debugExecution.duration_ms ?? 0 }} ms</span>
          <span>
            通过 {{ debugExecution.stats_json?.passed ?? 0 }} /
            失败 {{ debugExecution.stats_json?.failed ?? 0 }} /
            异常 {{ debugExecution.stats_json?.error ?? 0 }}
          </span>
        </div>
        <el-alert
          v-if="debugExecution.error_message"
          :title="debugExecution.error_message"
          type="error"
          :closable="false"
          show-icon
          class="debug-error"
        />
        <el-collapse>
          <el-collapse-item
            v-for="item in debugSteps"
            :key="item.id"
            :name="String(item.step_index)"
          >
            <template #title>
              <div class="debug-step-title">
                <el-tag size="small" :type="item.status === 'success' ? 'success' : item.status === 'failed' ? 'danger' : item.status === 'skipped' ? 'info' : 'warning'">
                  {{ stepStatusLabels[item.status] ?? item.status }}
                </el-tag>
                <span>步骤 {{ item.step_index + 1 }}：{{ item.name || item.step_type }}</span>
                <span class="subtitle">{{ item.duration_ms ?? 0 }} ms</span>
              </div>
            </template>
            <div v-if="item.error_message" class="step-error">{{ item.error_message }}</div>
            <div v-if="assertionsOf(item).length" class="result-block">
              <div class="field-label">断言结果</div>
              <div
                v-for="(assertion, aIndex) in assertionsOf(item)"
                :key="aIndex"
                class="assertion-result"
              >
                <el-tag size="small" :type="assertion.passed ? 'success' : 'danger'">
                  {{ assertion.passed ? "通过" : "失败" }}
                </el-tag>
                <span>
                  {{ assertion.source }} {{ assertion.path ?? "" }} {{ assertion.op }}
                  期望 {{ pretty(assertion.expected) }}，实际 {{ pretty(assertion.actual) }}
                </span>
              </div>
            </div>
            <div v-if="hasKeys(item.extracted_json)" class="result-block">
              <div class="field-label">提取变量</div>
              <pre class="code-block">{{ pretty(item.extracted_json) }}</pre>
            </div>
            <div v-if="screenshotOf(item)" class="result-block">
              <div class="field-label">截图</div>
              <el-image
                :src="screenshotOf(item)!"
                :preview-src-list="[screenshotOf(item)!]"
                fit="contain"
                class="debug-screenshot"
              />
            </div>
            <div v-if="item.request_json" class="result-block">
              <div class="field-label">请求</div>
              <pre class="code-block">{{ pretty(item.request_json) }}</pre>
            </div>
            <div v-if="item.response_json" class="result-block">
              <div class="field-label">响应</div>
              <pre class="code-block">{{ pretty(responsePreview(item)) }}</pre>
            </div>
          </el-collapse-item>
        </el-collapse>
      </template>
      <el-empty v-else description="暂无调试结果" />
    </el-dialog>

    <ScriptRecorderDialog
      v-model="recorderVisible"
      :project-id="projectId"
      @created="handleRecordingCreated"
    />
  </div>
</template>

<style scoped>
.cases-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.debug-screenshot {
  max-width: 100%;
  max-height: 420px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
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

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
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

.tag-item {
  margin-right: 4px;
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

.debug-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.debug-label {
  font-size: 13px;
  color: #475569;
  font-weight: 600;
}

.steps-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.steps-header h4 {
  margin: 0;
  font-size: 15px;
}

.step-card {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 14px;
  margin-bottom: 12px;
  background: #fff;
}

.step-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  gap: 10px;
}

.step-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.step-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.step-row .el-input {
  flex: 1;
  min-width: 240px;
}

.field-label {
  font-size: 12px;
  color: #64748b;
  margin: 8px 0 4px;
}

.assertion-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
}

.assertion-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.debug-summary {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 12px;
  color: #475569;
  font-size: 13px;
}

.debug-error {
  margin-bottom: 12px;
}

.debug-step-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.step-error {
  color: #dc2626;
  background: #fef2f2;
  border-radius: 6px;
  padding: 8px 10px;
  margin-bottom: 10px;
  font-size: 13px;
}

.result-block {
  margin-bottom: 10px;
}

.assertion-result {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  margin-bottom: 4px;
  flex-wrap: wrap;
}

.code-block {
  background: #0f172a;
  color: #e2e8f0;
  border-radius: 6px;
  padding: 10px;
  font-size: 12px;
  max-height: 260px;
  overflow: auto;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
}

@media (max-width: 960px) {
  .panel-header {
    flex-direction: column;
  }

  .actions {
    justify-content: flex-start;
  }

  .meta-form :deep(.el-col-12),
  .meta-form :deep(.el-col-8),
  .meta-form :deep(.el-col-6) {
    max-width: 100%;
    flex: 0 0 100%;
  }

  .step-row .el-input {
    min-width: 150px;
  }

  .debug-bar .el-select,
  .debug-bar .el-input {
    width: 100% !important;
  }
}
</style>
