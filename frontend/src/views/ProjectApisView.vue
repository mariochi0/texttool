<script setup lang="ts">
import { Connection, Plus, Upload } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import http from "@/api/http";

interface ModuleNode {
  id: string;
  project_id: string;
  parent_id: string | null;
  name: string;
  sort_order: number;
  children: ModuleNode[];
}

interface ApiDefinition {
  id: string;
  project_id: string;
  module_id: string | null;
  name: string;
  method: string;
  path: string;
  description: string | null;
  source: string;
}

interface PageData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

interface FlatModule {
  id: string;
  name: string;
  depth: number;
  parent_id: string | null;
}

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));

const modules = ref<ModuleNode[]>([]);
const apis = ref<ApiDefinition[]>([]);
const total = ref(0);
const loading = ref(false);

const filters = reactive({
  moduleId: "",
  method: "",
  keyword: "",
});

const moduleDialogVisible = ref(false);
const moduleSubmitting = ref(false);
const moduleForm = reactive({
  name: "",
  parent_id: "",
});

const apiDialogVisible = ref(false);
const apiSubmitting = ref(false);
const apiForm = reactive({
  name: "",
  method: "GET",
  path: "",
  module_id: "",
  description: "",
});

const importDialogVisible = ref(false);
const importing = ref(false);
const importFile = ref<File | null>(null);
const importForm = reactive({
  module_id: "",
  strategy: "skip",
});
const importErrors = ref<Array<{ method: string; path: string; message: string }>>([]);

const methodOptions = ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"];

const flatModules = computed<FlatModule[]>(() => {
  const result: FlatModule[] = [];
  const walk = (nodes: ModuleNode[], depth: number) => {
    for (const node of nodes) {
      result.push({ id: node.id, name: node.name, depth, parent_id: node.parent_id });
      if (node.children?.length) {
        walk(node.children, depth + 1);
      }
    }
  };
  walk(modules.value, 0);
  return result;
});

const moduleNameMap = computed(() => {
  const map = new Map<string, string>();
  for (const item of flatModules.value) {
    map.set(item.id, item.name);
  }
  return map;
});

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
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

async function fetchApis() {
  loading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<ApiDefinition>>>(
      `/projects/${projectId.value}/api-definitions`,
      {
        params: {
          module_id: filters.moduleId || undefined,
          method: filters.method || undefined,
          keyword: filters.keyword || undefined,
          page: 1,
          page_size: 100,
        },
      },
    );
    apis.value = response.data.data.items;
    total.value = response.data.data.total;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    loading.value = false;
  }
}

function openModuleDialog() {
  moduleForm.name = "";
  moduleForm.parent_id = "";
  moduleDialogVisible.value = true;
}

async function submitModule() {
  if (!moduleForm.name.trim()) {
    ElMessage.warning("请输入模块名称");
    return;
  }
  moduleSubmitting.value = true;
  try {
    await http.post(`/projects/${projectId.value}/modules`, {
      name: moduleForm.name.trim(),
      parent_id: moduleForm.parent_id || null,
      sort_order: 0,
    });
    ElMessage.success("模块创建成功");
    moduleDialogVisible.value = false;
    await fetchModules();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    moduleSubmitting.value = false;
  }
}

async function deleteModule(module: FlatModule) {
  try {
    await ElMessageBox.confirm(`确认删除模块「${module.name}」吗？`, "删除模块", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/modules/${module.id}`);
    ElMessage.success("模块已删除");
    await fetchModules();
    if (filters.moduleId === module.id) {
      filters.moduleId = "";
      await fetchApis();
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function openApiDialog() {
  apiForm.name = "";
  apiForm.method = "GET";
  apiForm.path = "";
  apiForm.module_id = filters.moduleId;
  apiForm.description = "";
  apiDialogVisible.value = true;
}

async function submitApi() {
  if (!apiForm.name.trim() || !apiForm.path.trim()) {
    ElMessage.warning("请填写接口名称和路径");
    return;
  }
  if (!apiForm.path.trim().startsWith("/")) {
    ElMessage.warning("接口路径必须以 / 开头");
    return;
  }
  apiSubmitting.value = true;
  try {
    await http.post(`/projects/${projectId.value}/api-definitions`, {
      name: apiForm.name.trim(),
      method: apiForm.method,
      path: apiForm.path.trim(),
      module_id: apiForm.module_id || null,
      description: apiForm.description.trim() || null,
      schema_json: {},
    });
    ElMessage.success("接口创建成功");
    apiDialogVisible.value = false;
    await fetchApis();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    apiSubmitting.value = false;
  }
}

async function deleteApi(api: ApiDefinition) {
  try {
    await ElMessageBox.confirm(`确认删除接口「${api.method} ${api.path}」吗？`, "删除接口", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/api-definitions/${api.id}`);
    ElMessage.success("接口已删除");
    await fetchApis();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function openImportDialog() {
  importFile.value = null;
  importForm.module_id = filters.moduleId;
  importForm.strategy = "skip";
  importErrors.value = [];
  importDialogVisible.value = true;
}

function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  importFile.value = input.files?.[0] ?? null;
}

async function submitImport() {
  if (!importFile.value) {
    ElMessage.warning("请选择 OpenAPI JSON / YAML 文件");
    return;
  }
  importing.value = true;
  importErrors.value = [];
  try {
    const formData = new FormData();
    formData.append("file", importFile.value);
    formData.append("strategy", importForm.strategy);
    if (importForm.module_id) {
      formData.append("module_id", importForm.module_id);
    }
    const response = await http.post<
      ApiResponse<{
        summary: { created: number; updated: number; skipped: number; failed: number };
        errors: Array<{ method: string; path: string; message: string }>;
      }>
    >(`/projects/${projectId.value}/openapi/import`, formData);
    const { summary, errors } = response.data.data;
    importErrors.value = errors;
    ElMessage.success(
      `导入完成：新增 ${summary.created}，更新 ${summary.updated}，跳过 ${summary.skipped}，失败 ${summary.failed}`,
    );
    if (errors.length === 0) {
      importDialogVisible.value = false;
    }
    await fetchApis();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    importing.value = false;
  }
}

function methodTagType(method: string): "success" | "warning" | "danger" | "info" | "primary" {
  const map: Record<string, "success" | "warning" | "danger" | "info" | "primary"> = {
    GET: "success",
    POST: "primary",
    PUT: "warning",
    PATCH: "warning",
    DELETE: "danger",
  };
  return map[method] ?? "info";
}

onMounted(async () => {
  await Promise.all([fetchModules(), fetchApis()]);
});
</script>

<template>
  <div class="apis-page">
    <el-card shadow="never" class="module-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">模块</span>
          <el-button size="small" :icon="Plus" @click="openModuleDialog">新建</el-button>
        </div>
      </template>
      <div class="module-list">
        <div
          class="module-item"
          :class="{ active: filters.moduleId === '' }"
          @click="((filters.moduleId = ''), fetchApis())"
        >
          全部接口
        </div>
        <div
          v-for="item in flatModules"
          :key="item.id"
          class="module-item"
          :class="{ active: filters.moduleId === item.id }"
          :style="{ paddingLeft: `${12 + item.depth * 14}px` }"
          @click="((filters.moduleId = item.id), fetchApis())"
        >
          <span class="module-name">{{ item.name }}</span>
          <el-button
            link
            type="danger"
            size="small"
            @click.stop="deleteModule(item)"
          >
            删除
          </el-button>
        </div>
        <div v-if="flatModules.length === 0" class="empty-tip">暂无模块</div>
      </div>
    </el-card>

    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <div>
            <div class="card-title">接口定义</div>
            <div class="card-subtitle">共 {{ total }} 个接口</div>
          </div>
          <div class="toolbar">
            <el-input
              v-model="filters.keyword"
              placeholder="搜索名称或路径"
              clearable
              class="search-input"
              @keyup.enter="fetchApis"
              @clear="fetchApis"
            />
            <el-select
              v-model="filters.method"
              placeholder="方法"
              clearable
              class="method-select"
              @change="fetchApis"
            >
              <el-option v-for="item in methodOptions" :key="item" :label="item" :value="item" />
            </el-select>
            <el-button :icon="Upload" @click="openImportDialog">导入 OpenAPI</el-button>
            <el-button type="primary" :icon="Plus" @click="openApiDialog">新建接口</el-button>
          </div>
        </div>
      </template>

      <el-table v-loading="loading" :data="apis" empty-text="暂无接口定义">
        <el-table-column label="方法" width="90">
          <template #default="{ row }">
            <el-tag :type="methodTagType(row.method)" effect="plain">{{ row.method }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="path" label="路径" min-width="220" />
        <el-table-column prop="name" label="名称" min-width="160" />
        <el-table-column label="模块" width="130">
          <template #default="{ row }">
            {{ row.module_id ? moduleNameMap.get(row.module_id) ?? "-" : "未分类" }}
          </template>
        </el-table-column>
        <el-table-column label="来源" width="100">
          <template #default="{ row }">
            <el-tag type="info" effect="plain">
              {{ row.source === "openapi" ? "OpenAPI" : "手工" }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" @click="deleteApi(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="moduleDialogVisible" title="新建模块" width="460px">
      <el-form label-width="84px">
        <el-form-item label="模块名称" required>
          <el-input v-model="moduleForm.name" placeholder="例如 用户中心" maxlength="128" />
        </el-form-item>
        <el-form-item label="父模块">
          <el-select v-model="moduleForm.parent_id" clearable placeholder="不选则为顶级模块">
            <el-option
              v-for="item in flatModules"
              :key="item.id"
              :label="`${'　'.repeat(item.depth)}${item.name}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="moduleDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="moduleSubmitting" @click="submitModule">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="apiDialogVisible" title="新建接口" width="520px">
      <el-form label-width="84px">
        <el-form-item label="名称" required>
          <el-input v-model="apiForm.name" placeholder="例如 用户登录" maxlength="255" />
        </el-form-item>
        <el-form-item label="方法" required>
          <el-select v-model="apiForm.method">
            <el-option v-for="item in methodOptions" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="路径" required>
          <el-input v-model="apiForm.path" placeholder="例如 /api/v1/login" maxlength="512" />
        </el-form-item>
        <el-form-item label="所属模块">
          <el-select v-model="apiForm.module_id" clearable placeholder="未分类">
            <el-option
              v-for="item in flatModules"
              :key="item.id"
              :label="`${'　'.repeat(item.depth)}${item.name}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="apiForm.description"
            type="textarea"
            :rows="2"
            placeholder="可选"
            maxlength="500"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="apiDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="apiSubmitting" @click="submitApi">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importDialogVisible" title="导入 OpenAPI" width="560px">
      <el-form label-width="84px">
        <el-form-item label="文件" required>
          <input
            type="file"
            accept=".json,.yaml,.yml"
            class="file-input"
            @change="handleFileChange"
          />
          <div class="form-tip">支持 OpenAPI 3.x / Swagger 2.0，JSON 或 YAML，最大 5MB</div>
        </el-form-item>
        <el-form-item label="挂载模块">
          <el-select v-model="importForm.module_id" clearable placeholder="不选则为未分类">
            <el-option
              v-for="item in flatModules"
              :key="item.id"
              :label="`${'　'.repeat(item.depth)}${item.name}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="冲突策略">
          <el-radio-group v-model="importForm.strategy">
            <el-radio value="skip">已存在则跳过</el-radio>
            <el-radio value="overwrite">已存在则覆盖</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="importErrors.length"
        type="warning"
        :closable="false"
        show-icon
        title="部分接口导入失败"
      >
        <ul class="import-errors">
          <li v-for="item in importErrors" :key="`${item.method}-${item.path}`">
            {{ item.method }} {{ item.path }}：{{ item.message }}
          </li>
        </ul>
      </el-alert>
      <template #footer>
        <el-button @click="importDialogVisible = false">关闭</el-button>
        <el-button type="primary" :loading="importing" :icon="Connection" @click="submitImport">
          开始导入
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.apis-page {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

@media (max-width: 900px) {
  .apis-page {
    grid-template-columns: 1fr;
  }
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.card-title {
  font-size: 16px;
  font-weight: 500;
}

.card-subtitle {
  margin-top: 4px;
  color: #6b7280;
  font-size: 12px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.search-input {
  width: 200px;
}

.method-select {
  width: 110px;
}

.module-list {
  display: grid;
  gap: 4px;
}

.module-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  border-radius: 6px;
  color: #374151;
  font-size: 13px;
  cursor: pointer;
}

.module-item:hover {
  background: #f5f7fa;
}

.module-item.active {
  background: #eef2ff;
  color: #4b3fe3;
  font-weight: 500;
}

.module-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-tip {
  padding: 12px;
  color: #9ca3af;
  font-size: 12px;
}

.file-input {
  width: 100%;
}

.form-tip {
  margin-top: 6px;
  color: #9ca3af;
  font-size: 12px;
}

.import-errors {
  margin: 6px 0 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.7;
}
</style>
