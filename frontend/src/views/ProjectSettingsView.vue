<script setup lang="ts">
import { Plus } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import http from "@/api/http";

interface Environment {
  id: string;
  project_id: string;
  name: string;
  base_url: string;
  headers_json: Record<string, unknown>;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

interface Variable {
  id: string;
  scope_type: string;
  scope_id: string | null;
  key: string;
  value: string;
  is_secret: boolean;
  remark: string | null;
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
}

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));

const activeTab = ref<"env" | "var">("env");
const environments = ref<Environment[]>([]);
const envLoading = ref(false);

const envDialogVisible = ref(false);
const envSubmitting = ref(false);
const envEditingId = ref<string | null>(null);
const envForm = reactive({
  name: "",
  base_url: "",
  headersText: "",
  is_default: false,
});

const variables = ref<Variable[]>([]);
const varLoading = ref(false);
const varScope = ref<"project" | "env" | "global">("project");
const varEnvId = ref("");
const varDialogVisible = ref(false);
const varSubmitting = ref(false);
const varEditing = ref<Variable | null>(null);
const varForm = reactive({
  scope_type: "project" as "project" | "env" | "global",
  env_id: "",
  key: "",
  value: "",
  is_secret: false,
  remark: "",
});

const scopeLabels: Record<string, string> = {
  global: "全局",
  project: "项目",
  env: "环境",
  case: "用例",
};

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function headersSummary(headers: Record<string, unknown>): string {
  const keys = Object.keys(headers ?? {});
  return keys.length ? keys.join(", ") : "-";
}

async function fetchEnvironments() {
  envLoading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<Environment>>>(
      `/projects/${projectId.value}/environments`,
    );
    environments.value = response.data.data.items;
    if (!varEnvId.value && environments.value.length) {
      const preferred = environments.value.find((item) => item.is_default) ?? environments.value[0];
      varEnvId.value = preferred.id;
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    envLoading.value = false;
  }
}

async function fetchVariables() {
  if (varScope.value === "env" && !varEnvId.value) {
    variables.value = [];
    return;
  }
  varLoading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<Variable>>>(
      `/projects/${projectId.value}/variables`,
      {
        params: {
          scope_type: varScope.value,
          scope_id: varScope.value === "env" ? varEnvId.value : undefined,
        },
      },
    );
    variables.value = response.data.data.items;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    varLoading.value = false;
  }
}

function openCreateEnv() {
  envEditingId.value = null;
  envForm.name = "";
  envForm.base_url = "";
  envForm.headersText = "";
  envForm.is_default = environments.value.length === 0;
  envDialogVisible.value = true;
}

function openEditEnv(env: Environment) {
  envEditingId.value = env.id;
  envForm.name = env.name;
  envForm.base_url = env.base_url;
  envForm.headersText =
    env.headers_json && Object.keys(env.headers_json).length
      ? JSON.stringify(env.headers_json, null, 2)
      : "";
  envForm.is_default = env.is_default;
  envDialogVisible.value = true;
}

function parseHeaders(): Record<string, unknown> {
  const text = envForm.headersText.trim();
  if (!text) return {};
  try {
    const parsed = JSON.parse(text);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("headers 必须是 JSON 对象");
    }
    return parsed as Record<string, unknown>;
  } catch (error) {
    throw new Error(error instanceof Error ? error.message : "headers 不是合法的 JSON 对象");
  }
}

async function submitEnvironment() {
  if (!envForm.name.trim() || !envForm.base_url.trim()) {
    ElMessage.warning("请填写环境名称和 Base URL");
    return;
  }
  if (!/^https?:\/\//.test(envForm.base_url.trim())) {
    ElMessage.warning("Base URL 需以 http:// 或 https:// 开头");
    return;
  }
  let headers: Record<string, unknown>;
  try {
    headers = parseHeaders();
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "headers 格式错误");
    return;
  }
  envSubmitting.value = true;
  try {
    const payload = {
      name: envForm.name.trim(),
      base_url: envForm.base_url.trim().replace(/\/+$/, ""),
      headers_json: headers,
      is_default: envForm.is_default,
    };
    if (envEditingId.value) {
      await http.patch(`/environments/${envEditingId.value}`, payload);
      ElMessage.success("环境已更新");
    } else {
      await http.post(`/projects/${projectId.value}/environments`, payload);
      ElMessage.success("环境已创建");
    }
    envDialogVisible.value = false;
    await fetchEnvironments();
    if (activeTab.value === "var" && varScope.value === "env") {
      await fetchVariables();
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    envSubmitting.value = false;
  }
}

async function setDefaultEnvironment(env: Environment) {
  try {
    await http.patch(`/environments/${env.id}`, { is_default: true });
    ElMessage.success("已设为默认环境");
    await fetchEnvironments();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

async function deleteEnvironment(env: Environment) {
  try {
    await ElMessageBox.confirm(`确认删除环境「${env.name}」吗？`, "删除环境", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/environments/${env.id}`);
    ElMessage.success("环境已删除");
    await fetchEnvironments();
    if (varScope.value === "env" && varEnvId.value === env.id) {
      varEnvId.value = environments.value[0]?.id ?? "";
      await fetchVariables();
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function openCreateVariable() {
  varEditing.value = null;
  varForm.scope_type = varScope.value;
  if (varForm.scope_type === "env" && !varEnvId.value) {
    varForm.scope_type = "project";
  }
  varForm.env_id = varEnvId.value;
  varForm.key = "";
  varForm.value = "";
  varForm.is_secret = false;
  varForm.remark = "";
  varDialogVisible.value = true;
}

function openEditVariable(variable: Variable) {
  varEditing.value = variable;
  varForm.scope_type = variable.scope_type === "env" ? "env" : variable.scope_type === "global" ? "global" : "project";
  varForm.env_id = variable.scope_id ?? "";
  varForm.key = variable.key;
  varForm.value = variable.is_secret ? "" : variable.value;
  varForm.is_secret = variable.is_secret;
  varForm.remark = variable.remark ?? "";
  varDialogVisible.value = true;
}

async function submitVariable() {
  if (!varEditing.value && !varForm.key.trim()) {
    ElMessage.warning("请填写变量名");
    return;
  }
  if (!varEditing.value && !/^[A-Za-z_][A-Za-z0-9_]*$/.test(varForm.key.trim())) {
    ElMessage.warning("变量名需以字母或下划线开头，只能包含字母、数字和下划线");
    return;
  }
  if (!varEditing.value && varForm.scope_type === "env" && !varForm.env_id) {
    ElMessage.warning("请选择所属环境");
    return;
  }
  varSubmitting.value = true;
  try {
    if (varEditing.value) {
      const payload: Record<string, unknown> = {
        is_secret: varForm.is_secret,
        remark: varForm.remark.trim() || null,
      };
      if (varForm.value !== "") {
        payload.value = varForm.value;
      }
      await http.patch(`/variables/${varEditing.value.id}`, payload);
      ElMessage.success("变量已更新");
    } else {
      await http.post(`/projects/${projectId.value}/variables`, {
        scope_type: varForm.scope_type,
        scope_id: varForm.scope_type === "env" ? varForm.env_id : undefined,
        key: varForm.key.trim(),
        value: varForm.value,
        is_secret: varForm.is_secret,
        remark: varForm.remark.trim() || null,
      });
      ElMessage.success("变量已创建");
    }
    varDialogVisible.value = false;
    await fetchVariables();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    varSubmitting.value = false;
  }
}

async function deleteVariable(variable: Variable) {
  try {
    await ElMessageBox.confirm(`确认删除变量「${variable.key}」吗？`, "删除变量", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/variables/${variable.id}`);
    ElMessage.success("变量已删除");
    await fetchVariables();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function handleScopeChange() {
  fetchVariables();
}

function handleEnvFilterChange() {
  fetchVariables();
}

function handleTabChange() {
  if (activeTab.value === "var") {
    fetchVariables();
  } else {
    fetchEnvironments();
  }
}

onMounted(async () => {
  await fetchEnvironments();
  await fetchVariables();
});
</script>

<template>
  <div class="settings-page">
    <div class="panel">
      <div class="panel-header">
        <div>
          <h3>项目设置</h3>
          <p class="subtitle">管理测试环境与项目变量，环境用于调试与计划执行</p>
        </div>
      </div>

      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <el-tab-pane label="环境管理" name="env">
          <div class="section-header">
            <span class="subtitle">共 {{ environments.length }} 个环境</span>
            <el-button type="primary" :icon="Plus" @click="openCreateEnv">新建环境</el-button>
          </div>
          <el-table v-loading="envLoading" :data="environments" empty-text="还没有环境">
            <el-table-column label="名称" min-width="160">
              <template #default="{ row }">
                <span>{{ row.name }}</span>
                <el-tag v-if="row.is_default" size="small" type="success" class="default-tag">默认</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="base_url" label="Base URL" min-width="220" />
            <el-table-column label="公共 Headers" min-width="140">
              <template #default="{ row }">{{ headersSummary(row.headers_json) }}</template>
            </el-table-column>
            <el-table-column label="创建时间" width="180">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="210" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openEditEnv(row)">编辑</el-button>
                <el-button v-if="!row.is_default" link type="primary" @click="setDefaultEnvironment(row)">
                  设为默认
                </el-button>
                <el-button link type="danger" @click="deleteEnvironment(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="变量管理" name="var">
          <div class="filter-bar">
            <el-select v-model="varScope" style="width: 140px" @change="handleScopeChange">
              <el-option label="项目变量" value="project" />
              <el-option label="环境变量" value="env" />
              <el-option label="全局变量" value="global" />
            </el-select>
            <el-select
              v-if="varScope === 'env'"
              v-model="varEnvId"
              placeholder="选择环境"
              style="width: 240px"
              @change="handleEnvFilterChange"
            >
              <el-option
                v-for="env in environments"
                :key="env.id"
                :label="`${env.name}（${env.base_url}）`"
                :value="env.id"
              />
            </el-select>
            <el-button type="primary" :icon="Plus" @click="openCreateVariable">新建变量</el-button>
            <span class="subtitle">密钥类变量返回时自动脱敏</span>
          </div>
          <el-table v-loading="varLoading" :data="variables" empty-text="暂无变量">
            <el-table-column prop="key" label="变量名" min-width="160" />
            <el-table-column label="值" min-width="180">
              <template #default="{ row }">
                <span :class="{ secret: row.is_secret }">{{ row.value }}</span>
              </template>
            </el-table-column>
            <el-table-column label="作用域" width="90">
              <template #default="{ row }">{{ scopeLabels[row.scope_type] ?? row.scope_type }}</template>
            </el-table-column>
            <el-table-column prop="remark" label="备注" min-width="160">
              <template #default="{ row }">{{ row.remark || "-" }}</template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openEditVariable(row)">编辑</el-button>
                <el-button link type="danger" @click="deleteVariable(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="envDialogVisible" :title="envEditingId ? '编辑环境' : '新建环境'" width="560px">
      <el-form label-width="110px">
        <el-form-item label="环境名称" required>
          <el-input v-model="envForm.name" placeholder="例如 测试环境 / 预发环境" maxlength="64" />
        </el-form-item>
        <el-form-item label="Base URL" required>
          <el-input v-model="envForm.base_url" placeholder="https://api.example.com" />
        </el-form-item>
        <el-form-item label="公共 Headers">
          <el-input
            v-model="envForm.headersText"
            type="textarea"
            :rows="4"
            placeholder='{"X-Env": "test"}（JSON 对象，可选）'
          />
        </el-form-item>
        <el-form-item label="设为默认">
          <el-switch v-model="envForm.is_default" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="envDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="envSubmitting" @click="submitEnvironment">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="varDialogVisible" :title="varEditing ? '编辑变量' : '新建变量'" width="540px">
      <el-form label-width="96px">
        <template v-if="!varEditing">
          <el-form-item label="作用域">
            <el-select v-model="varForm.scope_type" style="width: 100%">
              <el-option label="项目变量" value="project" />
              <el-option label="环境变量" value="env" />
              <el-option label="全局变量（管理员）" value="global" />
            </el-select>
          </el-form-item>
          <el-form-item v-if="varForm.scope_type === 'env'" label="所属环境" required>
            <el-select v-model="varForm.env_id" placeholder="选择环境" style="width: 100%">
              <el-option
                v-for="env in environments"
                :key="env.id"
                :label="env.name"
                :value="env.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="变量名" required>
            <el-input v-model="varForm.key" placeholder="例如 username" maxlength="128" />
          </el-form-item>
        </template>
        <el-form-item :label="varEditing ? '新值' : '变量值'" :required="!varEditing">
          <el-input
            v-model="varForm.value"
            :placeholder="varEditing ? '留空则保持原值' : '变量值'"
            type="textarea"
            :rows="2"
          />
        </el-form-item>
        <el-form-item label="密钥变量">
          <el-switch v-model="varForm.is_secret" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="varForm.remark" placeholder="可选" maxlength="255" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="varDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="varSubmitting" @click="submitVariable">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.settings-page {
  display: grid;
  gap: 16px;
}

.panel {
  background: #fff;
  border-radius: 10px;
  padding: 20px;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
}

.panel-header {
  margin-bottom: 8px;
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

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.filter-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.default-tag {
  margin-left: 8px;
}

.secret {
  color: #94a3b8;
  letter-spacing: 1px;
}
</style>
