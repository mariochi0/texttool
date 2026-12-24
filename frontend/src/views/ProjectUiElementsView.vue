<script setup lang="ts">
import { Delete, Plus, VideoCamera } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import http from "@/api/http";
import ScriptRecorderDialog from "@/components/ScriptRecorderDialog.vue";

interface Locator {
  type: string;
  value: string;
}

interface UiElement {
  id: string;
  project_id: string;
  module_id: string | null;
  name: string;
  page: string | null;
  status: string;
  current_version: number | null;
  locators: Locator[];
  created_at: string;
  updated_at: string;
}

interface ModuleItem {
  id: string;
  name: string;
  parent_id: string | null;
  children?: ModuleItem[];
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

const loading = ref(false);
const elements = ref<UiElement[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const filters = reactive({ keyword: "", status: "active", moduleId: "" });
const modules = ref<ModuleItem[]>([]);

const dialogVisible = ref(false);
const recorderVisible = ref(false);
const submitting = ref(false);
const editingId = ref<string | null>(null);
const form = reactive({
  name: "",
  page: "",
  module_id: "",
  locators: [{ type: "testid", value: "" }] as Locator[],
});

const locatorTypes = [
  { label: "data-testid", value: "testid" },
  { label: "id", value: "id" },
  { label: "CSS 选择器", value: "css" },
  { label: "文本 text", value: "text" },
  { label: "XPath", value: "xpath" },
  { label: "占位符 placeholder", value: "placeholder" },
  { label: "标签 label", value: "label" },
];

const locatorTypeLabels: Record<string, string> = Object.fromEntries(
  locatorTypes.map((item) => [item.value, item.label]),
);

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function locatorSummary(locators: Locator[]): string {
  if (!locators?.length) return "-";
  const first = locators[0];
  return `${locatorTypeLabels[first.type] ?? first.type}: ${first.value}`;
}

async function fetchModules() {
  try {
    const response = await http.get<ApiResponse<ModuleItem[]>>(
      `/projects/${projectId.value}/modules`,
    );
    modules.value = response.data.data;
  } catch {
    modules.value = [];
  }
}

async function fetchElements() {
  loading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<UiElement>>>(
      `/projects/${projectId.value}/ui-elements`,
      {
        params: {
          keyword: filters.keyword || undefined,
          status: filters.status || undefined,
          module_id: filters.moduleId || undefined,
          page: page.value,
          page_size: pageSize,
        },
      },
    );
    elements.value = response.data.data.items;
    total.value = response.data.data.total;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    loading.value = false;
  }
}

function search() {
  page.value = 1;
  fetchElements();
}

function handlePageChange(next: number) {
  page.value = next;
  fetchElements();
}

function openCreate() {
  editingId.value = null;
  form.name = "";
  form.page = "";
  form.module_id = "";
  form.locators = [{ type: "testid", value: "" }];
  dialogVisible.value = true;
}

function openEdit(item: UiElement) {
  editingId.value = item.id;
  form.name = item.name;
  form.page = item.page ?? "";
  form.module_id = item.module_id ?? "";
  form.locators = item.locators?.length
    ? item.locators.map((locator) => ({ ...locator }))
    : [{ type: "testid", value: "" }];
  dialogVisible.value = true;
}

function addLocator() {
  if (form.locators.length >= 10) {
    ElMessage.warning("最多添加 10 个定位器");
    return;
  }
  form.locators.push({ type: "css", value: "" });
}

function removeLocator(index: number) {
  if (form.locators.length <= 1) return;
  form.locators.splice(index, 1);
}

function moveLocator(index: number, offset: number) {
  const target = index + offset;
  if (target < 0 || target >= form.locators.length) return;
  const current = form.locators[index];
  form.locators[index] = form.locators[target];
  form.locators[target] = current;
}

async function submitElement() {
  if (!form.name.trim()) {
    ElMessage.warning("请填写元素名称");
    return;
  }
  const locators = form.locators
    .map((item) => ({ type: item.type, value: item.value.trim() }))
    .filter((item) => item.value);
  if (!locators.length) {
    ElMessage.warning("至少填写一个定位器");
    return;
  }
  submitting.value = true;
  try {
    const payload = {
      name: form.name.trim(),
      page: form.page.trim() || null,
      module_id: form.module_id || null,
      locators,
    };
    if (editingId.value) {
      await http.patch(`/ui-elements/${editingId.value}`, payload);
      ElMessage.success("元素已更新");
    } else {
      await http.post(`/projects/${projectId.value}/ui-elements`, payload);
      ElMessage.success("元素已创建");
    }
    dialogVisible.value = false;
    await fetchElements();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    submitting.value = false;
  }
}

async function deprecateElement(item: UiElement) {
  try {
    await ElMessageBox.confirm(`确认停用元素「${item.name}」吗？停用后不建议在新用例中使用。`, "停用元素", {
      type: "warning",
    });
  } catch {
    return;
  }
  try {
    await http.delete(`/ui-elements/${item.id}`);
    ElMessage.success("元素已停用");
    await fetchElements();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function flattenModules(items: ModuleItem[], depth = 0): Array<{ id: string; label: string }> {
  const result: Array<{ id: string; label: string }> = [];
  for (const item of items) {
    result.push({ id: item.id, label: `${"　".repeat(depth)}${item.name}` });
    if (item.children?.length) {
      result.push(...flattenModules(item.children, depth + 1));
    }
  }
  return result;
}

const moduleOptions = computed(() => flattenModules(modules.value));

watch(recorderVisible, (value) => {
  if (!value) {
    void fetchElements();
  }
});

onMounted(async () => {
  await Promise.all([fetchModules(), fetchElements()]);
});
</script>

<template>
  <div class="ui-elements-page">
    <div class="panel">
      <div class="panel-header">
        <div>
          <h3>UI 元素库</h3>
          <p class="subtitle">维护页面元素定位器，按优先级排序；Playwright 执行时依次尝试每个定位器</p>
        </div>
        <div class="header-actions">
          <el-button :icon="VideoCamera" @click="recorderVisible = true">录制脚本</el-button>
          <el-button type="primary" :icon="Plus" @click="openCreate">新建元素</el-button>
        </div>
      </div>

      <div class="filters">
        <el-input
          v-model="filters.keyword"
          placeholder="搜索元素名称或页面"
          clearable
          style="width: 220px"
          @keyup.enter="search"
          @clear="search"
        />
        <el-select v-model="filters.moduleId" placeholder="全部模块" clearable style="width: 180px" @change="search">
          <el-option v-for="item in moduleOptions" :key="item.id" :label="item.label" :value="item.id" />
        </el-select>
        <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 130px" @change="search">
          <el-option label="启用" value="active" />
          <el-option label="已停用" value="deprecated" />
        </el-select>
        <el-button type="primary" @click="search">查询</el-button>
      </div>

      <el-table v-loading="loading" :data="elements" empty-text="还没有 UI 元素，新建一个开始搭建 UI 自动化">
        <el-table-column prop="name" label="元素名称" min-width="160" />
        <el-table-column prop="page" label="所属页面" min-width="150">
          <template #default="{ row }">{{ row.page || "-" }}</template>
        </el-table-column>
        <el-table-column label="首选定位器" min-width="220">
          <template #default="{ row }">
            <span class="locator-text">{{ locatorSummary(row.locators) }}</span>
            <el-tag v-if="row.locators?.length > 1" size="small" type="info" class="extra-tag">
              +{{ row.locators.length - 1 }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="版本" width="80">
          <template #default="{ row }">v{{ row.current_version ?? "-" }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">
              {{ row.status === "active" ? "启用" : "已停用" }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="180">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button v-if="row.status === 'active'" link type="danger" @click="deprecateElement(row)">
              停用
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination">
        <span class="subtitle">共 {{ total }} 个元素</span>
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next"
          @current-change="handlePageChange"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑 UI 元素' : '新建 UI 元素'" width="640px">
      <el-form label-width="100px">
        <el-form-item label="元素名称" required>
          <el-input v-model="form.name" placeholder="例如 login_username / submit_button" maxlength="128" />
        </el-form-item>
        <el-form-item label="所属页面">
          <el-input v-model="form.page" placeholder="例如 /login 或 登录页" maxlength="128" />
        </el-form-item>
        <el-form-item label="所属模块">
          <el-select v-model="form.module_id" placeholder="可选" clearable style="width: 100%">
            <el-option v-for="item in moduleOptions" :key="item.id" :label="item.label" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="定位器" required>
          <div class="locator-editor">
            <div v-for="(locator, index) in form.locators" :key="index" class="locator-row">
              <span class="locator-index">{{ index + 1 }}</span>
              <el-select v-model="locator.type" style="width: 150px">
                <el-option v-for="item in locatorTypes" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-input
                v-model="locator.value"
                placeholder="定位器值，例如 login-submit"
                style="flex: 1"
              />
              <el-button :icon="Plus" size="small" @click="addLocator" />
              <el-button size="small" :disabled="index === 0" @click="moveLocator(index, -1)">↑</el-button>
              <el-button size="small" :disabled="index === form.locators.length - 1" @click="moveLocator(index, 1)">↓</el-button>
              <el-button :icon="Delete" size="small" type="danger" :disabled="form.locators.length <= 1" @click="removeLocator(index)" />
            </div>
            <div class="subtitle" style="margin-top: 6px">
              执行时按从上到下顺序尝试，修改定位器会生成新版本
            </div>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitElement">保存</el-button>
      </template>
    </el-dialog>

    <ScriptRecorderDialog v-model="recorderVisible" :project-id="projectId" />
  </div>
</template>

<style scoped>
.ui-elements-page {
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

.locator-text {
  color: #334155;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
}

.extra-tag {
  margin-left: 6px;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 14px;
}

.locator-editor {
  width: 100%;
}

.locator-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}

.locator-index {
  width: 18px;
  color: #94a3b8;
  font-size: 12px;
  text-align: center;
}

@media (max-width: 960px) {
  .panel-header {
    flex-direction: column;
  }
}
</style>
