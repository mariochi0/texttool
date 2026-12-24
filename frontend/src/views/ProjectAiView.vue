<script setup lang="ts">
import { MagicStick, Setting } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import http from "@/api/http";

interface AiConfig {
  provider: string;
  base_url: string;
  model: string;
  api_key_set: boolean;
  api_key_masked: string | null;
  enabled: boolean;
  params_json: Record<string, unknown>;
  updated_at: string | null;
}

interface ApiDefinition {
  id: string;
  name: string;
  method: string;
  path: string;
}

interface Suggestion {
  id: string;
  project_id: string;
  case_id: string | null;
  type: string;
  status: string;
  input_ref: Record<string, unknown>;
  output_json: Record<string, unknown>;
  rationale: string | null;
  confidence: number | null;
  model: string;
  prompt_version: string;
  created_at: string;
  updated_at: string;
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
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));

const activeTab = ref("drafts");
const config = ref<AiConfig | null>(null);
const configDialogVisible = ref(false);
const configSaving = ref(false);
const configForm = reactive({
  provider: "internal",
  base_url: "",
  model: "internal-rule-v1",
  api_key: "",
  enabled: false,
  paramsText: '{"temperature": 0.2, "max_tokens": 2000}',
});

const apis = ref<ApiDefinition[]>([]);
const draftForm = reactive({
  apiIds: [] as string[],
  countPerApi: 2,
  instructions: "",
});
const generatingDrafts = ref(false);

const stepForm = reactive({
  description: "",
  apiIds: [] as string[],
});
const generatingStep = ref(false);

const suggestions = ref<Suggestion[]>([]);
const suggestionLoading = ref(false);
const filters = reactive({ type: "", status: "" });

const detailVisible = ref(false);
const selectedSuggestion = ref<Suggestion | null>(null);
const editOutputText = ref("");
const savingEdit = ref(false);

const acceptDialogVisible = ref(false);
const accepting = ref(false);
const acceptForm = reactive({
  name: "",
  priority: "P2",
  tags: "ai",
});

const typeLabels: Record<string, string> = {
  case_draft: "用例草稿",
  step_draft: "步骤草稿",
  triage: "失败归因",
  test_points: "测试点",
};

const statusLabels: Record<string, string> = {
  generated: "待确认",
  edited: "已编辑",
  accepted: "已采纳",
  rejected: "已拒绝",
};

const statusTypes: Record<string, "info" | "success" | "warning" | "danger"> = {
  generated: "warning",
  edited: "info",
  accepted: "success",
  rejected: "danger",
};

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

const triageOutput = computed(() => {
  const output = selectedSuggestion.value?.output_json;
  if (!output || selectedSuggestion.value?.type !== "triage") return null;
  return output as {
    category?: string;
    summary?: string;
    evidence?: Array<{ type?: string; ref?: string; detail?: string }>;
    suggestions?: string[];
  };
});

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function pretty(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function suggestionTitle(suggestion: Suggestion): string {
  if (suggestion.type === "triage") {
    const output = suggestion.output_json as { summary?: string; category?: string };
    return output.summary ?? categoryLabels[output.category ?? ""] ?? "失败归因";
  }
  return String(suggestion.output_json?.name ?? "AI 建议");
}

async function fetchConfig() {
  try {
    const response = await http.get<ApiResponse<AiConfig>>(
      `/projects/${projectId.value}/ai/config`,
    );
    config.value = response.data.data;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function openConfigDialog() {
  const current = config.value;
  configForm.provider = current?.provider ?? "internal";
  configForm.base_url = current?.base_url ?? "";
  configForm.model = current?.model ?? "internal-rule-v1";
  configForm.api_key = "";
  configForm.enabled = current?.enabled ?? false;
  configForm.paramsText = JSON.stringify(current?.params_json ?? { temperature: 0.2, max_tokens: 2000 }, null, 2);
  configDialogVisible.value = true;
}

async function saveConfig() {
  if (!configForm.model.trim()) {
    ElMessage.warning("请填写模型名称");
    return;
  }
  if (configForm.provider === "openai_compatible" && !configForm.base_url.trim()) {
    ElMessage.warning("请填写模型 Base URL");
    return;
  }
  let params: Record<string, unknown>;
  try {
    const parsed = JSON.parse(configForm.paramsText || "{}");
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("模型参数必须是 JSON 对象");
    }
    params = parsed as Record<string, unknown>;
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "模型参数格式错误");
    return;
  }
  configSaving.value = true;
  try {
    await http.put(`/projects/${projectId.value}/ai/config`, {
      provider: configForm.provider,
      base_url: configForm.base_url.trim(),
      model: configForm.model.trim(),
      api_key: configForm.api_key.trim() || undefined,
      enabled: configForm.enabled,
      params_json: params,
    });
    ElMessage.success("AI 配置已保存");
    configDialogVisible.value = false;
    await fetchConfig();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    configSaving.value = false;
  }
}

async function fetchApis() {
  try {
    const response = await http.get<ApiResponse<PageData<ApiDefinition>>>(
      `/projects/${projectId.value}/api-definitions`,
      { params: { page: 1, page_size: 100 } },
    );
    apis.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function fetchSuggestions() {
  suggestionLoading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<Suggestion>>>(
      `/projects/${projectId.value}/ai/suggestions`,
      {
        params: {
          type: filters.type || undefined,
          status: filters.status || undefined,
          page: 1,
          page_size: 100,
        },
      },
    );
    suggestions.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    suggestionLoading.value = false;
  }
}

async function generateCaseDrafts() {
  if (!draftForm.apiIds.length) {
    ElMessage.warning("请选择至少一个接口");
    return;
  }
  generatingDrafts.value = true;
  try {
    const response = await http.post<ApiResponse<{ suggestions: Suggestion[] }>>(
      `/projects/${projectId.value}/ai/case-drafts`,
      {
        api_definition_ids: draftForm.apiIds,
        count_per_api: draftForm.countPerApi,
        instructions: draftForm.instructions.trim() || null,
      },
    );
    ElMessage.success(`已生成 ${response.data.data.suggestions.length} 条用例草稿`);
    activeTab.value = "box";
    await fetchSuggestions();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    generatingDrafts.value = false;
  }
}

async function generateStepDraft() {
  if (!stepForm.description.trim()) {
    ElMessage.warning("请填写步骤描述");
    return;
  }
  generatingStep.value = true;
  try {
    await http.post<ApiResponse<{ suggestion: Suggestion }>>(
      `/projects/${projectId.value}/ai/step-drafts`,
      {
        description: stepForm.description.trim(),
        api_definition_ids: stepForm.apiIds,
      },
    );
    ElMessage.success("步骤草稿已生成");
    activeTab.value = "box";
    await fetchSuggestions();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    generatingStep.value = false;
  }
}

function openDetail(suggestion: Suggestion) {
  selectedSuggestion.value = suggestion;
  editOutputText.value = pretty(suggestion.output_json);
  detailVisible.value = true;
}

function refreshSelected() {
  if (!selectedSuggestion.value) return;
  const latest = suggestions.value.find((item) => item.id === selectedSuggestion.value?.id);
  if (latest) {
    selectedSuggestion.value = latest;
    editOutputText.value = pretty(latest.output_json);
  }
}

async function saveEditedOutput() {
  if (!selectedSuggestion.value) return;
  let parsed: Record<string, unknown>;
  try {
    const value = JSON.parse(editOutputText.value);
    if (!value || typeof value !== "object" || Array.isArray(value)) {
      throw new Error("输出必须是 JSON 对象");
    }
    parsed = value as Record<string, unknown>;
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "输出 JSON 格式错误");
    return;
  }
  savingEdit.value = true;
  try {
    const response = await http.patch<ApiResponse<Suggestion>>(
      `/ai/suggestions/${selectedSuggestion.value.id}`,
      { output_json: parsed },
    );
    ElMessage.success("草稿已保存");
    selectedSuggestion.value = response.data.data;
    editOutputText.value = pretty(response.data.data.output_json);
    await fetchSuggestions();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    savingEdit.value = false;
  }
}

function openAcceptDialog(suggestion?: Suggestion) {
  const target = suggestion ?? selectedSuggestion.value;
  if (!target) return;
  if (suggestion) {
    selectedSuggestion.value = suggestion;
  }
  const output = target.output_json;
  acceptForm.name = String(output.name ?? "AI 用例草稿");
  const priority = String(output.priority ?? "P2");
  acceptForm.priority = ["P0", "P1", "P2", "P3"].includes(priority) ? priority : "P2";
  const tags = Array.isArray(output.tags) ? output.tags.join(",") : "ai";
  acceptForm.tags = tags;
  acceptDialogVisible.value = true;
}

async function confirmAccept() {
  if (!selectedSuggestion.value) return;
  if (!acceptForm.name.trim()) {
    ElMessage.warning("请填写用例名称");
    return;
  }
  accepting.value = true;
  try {
    const tags = acceptForm.tags
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    await http.post(`/ai/suggestions/${selectedSuggestion.value.id}/accept`, {
      case_id: null,
      case_meta: {
        name: acceptForm.name.trim(),
        priority: acceptForm.priority,
        tags,
      },
    });
    ElMessage.success("已采纳并生成用例草稿");
    acceptDialogVisible.value = false;
    detailVisible.value = false;
    await fetchSuggestions();
    const accepted = suggestions.value.find((item) => item.id === selectedSuggestion.value?.id);
    if (accepted) {
      selectedSuggestion.value = accepted;
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    accepting.value = false;
  }
}

async function rejectSuggestion(suggestion: Suggestion) {
  let reason = "";
  try {
    const result = await ElMessageBox.prompt("拒绝原因（可选）", "拒绝建议", {
      confirmButtonText: "拒绝",
      cancelButtonText: "取消",
      inputPlaceholder: "例如：与现有用例重复",
    });
    reason = result.value ?? "";
  } catch {
    return;
  }
  try {
    await http.post(`/ai/suggestions/${suggestion.id}/reject`, { reason: reason || null });
    ElMessage.success("已拒绝该建议");
    detailVisible.value = false;
    await fetchSuggestions();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function canAccept(suggestion: Suggestion): boolean {
  if (!["generated", "edited"].includes(suggestion.status)) return false;
  return Boolean(suggestion.output_json?.content);
}

function canReview(suggestion: Suggestion): boolean {
  return ["generated", "edited"].includes(suggestion.status);
}

function handleTabChange() {
  if (activeTab.value === "box") {
    fetchSuggestions();
  }
}

onMounted(async () => {
  await Promise.all([fetchConfig(), fetchApis(), fetchSuggestions()]);
});
</script>

<template>
  <div class="ai-page">
    <div class="panel ai-header">
      <div>
        <h3>AI 助手</h3>
        <p class="subtitle">所有 AI 输出先进入草稿箱，人工确认后才生成正式用例</p>
      </div>
      <div class="header-actions">
        <el-tag v-if="config?.enabled" type="success">AI 已启用</el-tag>
        <el-tag v-else type="info">AI 未启用</el-tag>
        <el-button :icon="Setting" @click="openConfigDialog">AI 配置</el-button>
      </div>
    </div>

    <el-alert
      v-if="config && !config.enabled"
      title="AI 当前未启用，请先点击右上角“AI 配置”启用（单人环境可使用内置规则，也可以配置 OpenAI 兼容模型）"
      type="warning"
      :closable="false"
      show-icon
    />

    <div class="panel">
      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <el-tab-pane label="用例草稿生成" name="drafts">
          <el-form label-width="110px" class="generator-form">
            <el-form-item label="选择接口" required>
              <el-select
                v-model="draftForm.apiIds"
                multiple
                filterable
                placeholder="选择一个或多个接口定义"
                style="width: 100%"
              >
                <el-option
                  v-for="api in apis"
                  :key="api.id"
                  :label="`${api.method} ${api.path} — ${api.name}`"
                  :value="api.id"
                />
              </el-select>
              <div v-if="!apis.length" class="form-tip">还没有接口定义，请先到接口管理导入 OpenAPI 或新建接口</div>
            </el-form-item>
            <el-form-item label="每个接口生成">
              <el-input-number v-model="draftForm.countPerApi" :min="1" :max="5" />
              <span class="form-tip inline-tip">条草稿（正常调用 / 鉴权失败 / 参数异常）</span>
            </el-form-item>
            <el-form-item label="额外要求">
              <el-input
                v-model="draftForm.instructions"
                type="textarea"
                :rows="3"
                placeholder="可选，例如：重点覆盖登录失败、token 过期与参数缺失"
                maxlength="2000"
              />
            </el-form-item>
            <el-form-item>
              <el-button
                type="primary"
                :icon="MagicStick"
                :loading="generatingDrafts"
                :disabled="!config?.enabled"
                @click="generateCaseDrafts"
              >
                生成用例草稿
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="自然语言转步骤" name="steps">
          <el-form label-width="110px" class="generator-form">
            <el-form-item label="步骤描述" required>
              <el-input
                v-model="stepForm.description"
                type="textarea"
                :rows="4"
                placeholder="例如：先登录获取 token，再查询订单列表，校验返回条数大于 0"
                maxlength="4000"
              />
            </el-form-item>
            <el-form-item label="参考接口">
              <el-select
                v-model="stepForm.apiIds"
                multiple
                filterable
                placeholder="可选，选择要串联的接口定义"
                style="width: 100%"
              >
                <el-option
                  v-for="api in apis"
                  :key="api.id"
                  :label="`${api.method} ${api.path} — ${api.name}`"
                  :value="api.id"
                />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button
                type="primary"
                :icon="MagicStick"
                :loading="generatingStep"
                :disabled="!config?.enabled"
                @click="generateStepDraft"
              >
                生成步骤草稿
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="草稿箱" name="box">
          <div class="filters">
            <el-select v-model="filters.type" placeholder="全部类型" clearable style="width: 150px" @change="fetchSuggestions">
              <el-option label="用例草稿" value="case_draft" />
              <el-option label="步骤草稿" value="step_draft" />
              <el-option label="失败归因" value="triage" />
            </el-select>
            <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 140px" @change="fetchSuggestions">
              <el-option label="待确认" value="generated" />
              <el-option label="已编辑" value="edited" />
              <el-option label="已采纳" value="accepted" />
              <el-option label="已拒绝" value="rejected" />
            </el-select>
            <el-button @click="fetchSuggestions">刷新</el-button>
          </div>
          <el-table v-loading="suggestionLoading" :data="suggestions" empty-text="草稿箱为空，先生成一些 AI 建议吧">
            <el-table-column label="类型" width="100">
              <template #default="{ row }">
                <el-tag size="small" type="info" effect="plain">
                  {{ typeLabels[row.type] ?? row.type }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="内容" min-width="260">
              <template #default="{ row }">
                <el-link type="primary" :underline="false" @click="openDetail(row)">
                  {{ suggestionTitle(row) }}
                </el-link>
                <div v-if="row.type === 'triage' && row.output_json?.category" class="row-sub">
                  <el-tag
                    size="small"
                    :type="categoryTypes[String(row.output_json.category)] ?? 'info'"
                  >
                    {{ categoryLabels[String(row.output_json.category)] ?? row.output_json.category }}
                  </el-tag>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTypes[row.status] ?? 'info'">
                  {{ statusLabels[row.status] ?? row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="置信度" width="90">
              <template #default="{ row }">
                {{ row.confidence != null ? `${Math.round(row.confidence * 100)}%` : "-" }}
              </template>
            </el-table-column>
            <el-table-column prop="model" label="模型" min-width="140" />
            <el-table-column label="创建时间" width="180">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openDetail(row)">查看</el-button>
                <el-button
                  v-if="canAccept(row)"
                  link
                  type="success"
                  @click="openAcceptDialog(row)"
                >
                  采纳
                </el-button>
                <el-button
                  v-if="canReview(row)"
                  link
                  type="danger"
                  @click="rejectSuggestion(row)"
                >
                  拒绝
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="configDialogVisible" title="AI 配置" width="600px">
      <el-form label-width="110px">
        <el-form-item label="启用 AI">
          <el-switch v-model="configForm.enabled" />
        </el-form-item>
        <el-form-item label="模型提供方">
          <el-radio-group v-model="configForm.provider">
            <el-radio value="internal">内置规则（无需外部 Key）</el-radio>
            <el-radio value="openai_compatible">OpenAI 兼容接口</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="configForm.provider === 'openai_compatible'" label="Base URL" required>
          <el-input v-model="configForm.base_url" placeholder="例如 https://api.openai.com/v1" />
        </el-form-item>
        <el-form-item label="模型名称" required>
          <el-input
            v-model="configForm.model"
            :placeholder="configForm.provider === 'internal' ? 'internal-rule-v1' : 'gpt-4o-mini'"
          />
        </el-form-item>
        <el-form-item v-if="configForm.provider === 'openai_compatible'" label="API Key">
          <el-input
            v-model="configForm.api_key"
            type="password"
            show-password
            :placeholder="config?.api_key_set ? '已配置，留空保持不变' : '输入 API Key'"
          />
        </el-form-item>
        <el-form-item label="默认参数">
          <el-input
            v-model="configForm.paramsText"
            type="textarea"
            :rows="4"
            placeholder='{"temperature": 0.2, "max_tokens": 2000}'
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="configDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="configSaving" @click="saveConfig">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="AI 建议详情" size="70%">
      <template v-if="selectedSuggestion">
        <div class="detail-meta">
          <el-tag :type="statusTypes[selectedSuggestion.status] ?? 'info'">
            {{ statusLabels[selectedSuggestion.status] ?? selectedSuggestion.status }}
          </el-tag>
          <span>{{ typeLabels[selectedSuggestion.type] ?? selectedSuggestion.type }}</span>
          <span>模型：{{ selectedSuggestion.model }}</span>
          <span>
            置信度：
            {{
              selectedSuggestion.confidence != null
                ? `${Math.round(selectedSuggestion.confidence * 100)}%`
                : "-"
            }}
          </span>
        </div>

        <div v-if="triageOutput" class="triage-card">
          <div class="triage-head">
            <el-tag :type="categoryTypes[triageOutput.category ?? ''] ?? 'info'">
              {{ categoryLabels[triageOutput.category ?? ""] ?? triageOutput.category }}
            </el-tag>
            <strong>{{ triageOutput.summary }}</strong>
          </div>
          <div v-if="triageOutput.evidence?.length" class="triage-block">
            <div class="block-title">证据</div>
            <ul class="evidence-list">
              <li v-for="(item, index) in triageOutput.evidence" :key="index">
                <el-tag size="small" type="info" effect="plain">{{ item.type }}</el-tag>
                <span>{{ item.detail }}</span>
              </li>
            </ul>
          </div>
          <div v-if="triageOutput.suggestions?.length" class="triage-block">
            <div class="block-title">建议动作</div>
            <ul class="evidence-list">
              <li v-for="(item, index) in triageOutput.suggestions" :key="index">{{ item }}</li>
            </ul>
          </div>
        </div>

        <div v-if="selectedSuggestion.rationale" class="rationale">
          生成理由：{{ selectedSuggestion.rationale }}
        </div>

        <div class="editor-header">
          <span class="block-title">输出 JSON</span>
          <div class="detail-actions">
            <el-button
              size="small"
              :loading="savingEdit"
              :disabled="!canReview(selectedSuggestion)"
              @click="saveEditedOutput"
            >
              保存修改
            </el-button>
            <el-button
              v-if="canAccept(selectedSuggestion)"
              size="small"
              type="success"
              @click="openAcceptDialog()"
            >
              采纳并生成用例
            </el-button>
            <el-button
              v-if="canReview(selectedSuggestion)"
              size="small"
              type="danger"
              plain
              @click="rejectSuggestion(selectedSuggestion)"
            >
              拒绝
            </el-button>
          </div>
        </div>
        <el-input
          v-model="editOutputText"
          type="textarea"
          :rows="18"
          class="json-editor"
          :disabled="!canReview(selectedSuggestion)"
        />
        <div v-if="selectedSuggestion.case_id" class="accepted-tip">
          已生成用例草稿：
          <el-link
            type="primary"
            :underline="false"
            @click="router.push({ name: 'project-cases', params: { projectId } })"
          >
            去用例管理查看
          </el-link>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="acceptDialogVisible" title="采纳为用例草稿" width="480px">
      <el-form label-width="90px">
        <el-form-item label="用例名称" required>
          <el-input v-model="acceptForm.name" maxlength="255" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="acceptForm.priority" style="width: 100%">
            <el-option label="P0" value="P0" />
            <el-option label="P1" value="P1" />
            <el-option label="P2" value="P2" />
            <el-option label="P3" value="P3" />
          </el-select>
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="acceptForm.tags" placeholder="多个标签用逗号分隔" />
        </el-form-item>
      </el-form>
      <div class="form-tip">采纳后会创建一条“草稿”状态的正式用例，可在用例管理中继续编辑和提交评审。</div>
      <template #footer>
        <el-button @click="acceptDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="accepting" @click="confirmAccept">确认采纳</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.ai-page {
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

.ai-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.ai-header h3 {
  margin: 0 0 4px;
  font-size: 18px;
}

.subtitle {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.generator-form {
  max-width: 820px;
}

.form-tip {
  color: #94a3b8;
  font-size: 12px;
  margin-top: 4px;
}

.inline-tip {
  margin-left: 10px;
  margin-top: 0;
}

.filters {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.row-sub {
  margin-top: 4px;
}

.detail-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
  color: #64748b;
  font-size: 13px;
}

.triage-card {
  background: #f8fafc;
  border-radius: 8px;
  padding: 14px 16px;
  margin-bottom: 12px;
}

.triage-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.triage-block {
  margin-top: 10px;
}

.block-title {
  font-size: 13px;
  font-weight: 500;
  color: #475569;
  margin-bottom: 6px;
}

.evidence-list {
  margin: 0;
  padding-left: 18px;
  color: #475569;
  font-size: 13px;
  line-height: 1.8;
}

.evidence-list li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.rationale {
  color: #64748b;
  font-size: 13px;
  margin-bottom: 10px;
  white-space: pre-wrap;
}

.editor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}

.detail-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.json-editor :deep(textarea) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
}

.accepted-tip {
  margin-top: 12px;
  color: #16a34a;
  font-size: 13px;
}
</style>
