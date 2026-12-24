<script setup lang="ts">
import { Plus, Refresh, Search } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";

import http from "@/api/http";
import { useAuthStore } from "@/stores/auth";
import { useProjectStore } from "@/stores/project";

interface Project {
  id: string;
  key: string;
  name: string;
  description: string | null;
  owner_id: string;
  status: string;
  created_at: string;
  updated_at: string;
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

const router = useRouter();
const auth = useAuthStore();
const projectStore = useProjectStore();

const loading = ref(false);
const projects = ref<Project[]>([]);
const total = ref(0);
const keyword = ref("");
const statusFilter = ref("active");

const dialogVisible = ref(false);
const submitting = ref(false);
const form = reactive({
  key: "",
  name: "",
  description: "",
});

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response
    ?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

async function fetchProjects() {
  loading.value = true;
  try {
    const response = await http.get<ApiResponse<PageData<Project>>>("/projects", {
      params: {
        keyword: keyword.value || undefined,
        status: statusFilter.value || undefined,
        page: 1,
        page_size: 100,
      },
    });
    projects.value = response.data.data.items;
    total.value = response.data.data.total;
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    loading.value = false;
  }
}

function resetForm() {
  form.key = "";
  form.name = "";
  form.description = "";
}

function openCreateDialog() {
  resetForm();
  dialogVisible.value = true;
}

async function submitCreate() {
  if (!form.key.trim() || !form.name.trim()) {
    ElMessage.warning("请填写项目标识和项目名称");
    return;
  }
  if (!/^[A-Za-z][A-Za-z0-9_-]*$/.test(form.key.trim())) {
    ElMessage.warning("项目标识需以字母开头，只能包含字母、数字、下划线和短横线");
    return;
  }
  submitting.value = true;
  try {
    await http.post<ApiResponse<Project>>("/projects", {
      key: form.key.trim(),
      name: form.name.trim(),
      description: form.description.trim() || null,
    });
    ElMessage.success("项目创建成功");
    dialogVisible.value = false;
    await fetchProjects();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    submitting.value = false;
  }
}

function enterProject(project: Project) {
  projectStore.setCurrentProject(project.id);
  router.push({ name: "project-apis", params: { projectId: project.id } });
}

async function archiveProject(project: Project) {
  try {
    await ElMessageBox.confirm(
      `确认归档项目「${project.name}」吗？归档后仍可查看历史记录。`,
      "归档项目",
      { type: "warning", confirmButtonText: "归档", cancelButtonText: "取消" },
    );
  } catch {
    return;
  }
  try {
    await http.post(`/projects/${project.id}/archive`);
    ElMessage.success("项目已归档");
    await fetchProjects();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

onMounted(fetchProjects);
</script>

<template>
  <div class="projects-page">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <div>
            <div class="card-title">项目列表</div>
            <div class="card-subtitle">共 {{ total }} 个项目</div>
          </div>
          <div class="toolbar">
            <el-input
              v-model="keyword"
              placeholder="搜索项目名称或标识"
              clearable
              class="search-input"
              @keyup.enter="fetchProjects"
              @clear="fetchProjects"
            >
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
            <el-select v-model="statusFilter" class="status-select" @change="fetchProjects">
              <el-option label="进行中" value="active" />
              <el-option label="已归档" value="archived" />
              <el-option label="全部" value="" />
            </el-select>
            <el-button :icon="Refresh" @click="fetchProjects">刷新</el-button>
            <el-button
              v-if="auth.user?.is_admin"
              type="primary"
              :icon="Plus"
              @click="openCreateDialog"
            >
              新建项目
            </el-button>
          </div>
        </div>
      </template>

      <el-table v-loading="loading" :data="projects" empty-text="暂无项目">
        <el-table-column prop="name" label="项目名称" min-width="160">
          <template #default="{ row }">
            <span class="project-name" @click="enterProject(row)">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="key" label="标识" width="140" />
        <el-table-column prop="description" label="描述" min-width="200">
          <template #default="{ row }">{{ row.description || "-" }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'" effect="plain">
              {{ row.status === "active" ? "进行中" : "已归档" }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="enterProject(row)">进入项目</el-button>
            <el-button
              v-if="row.status === 'active'"
              link
              type="warning"
              @click="archiveProject(row)"
            >
              归档
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="新建项目" width="520px">
      <el-form label-width="88px">
        <el-form-item label="项目标识" required>
          <el-input
            v-model="form.key"
            placeholder="例如 shop-api，以字母开头"
            maxlength="32"
          />
        </el-form-item>
        <el-form-item label="项目名称" required>
          <el-input v-model="form.name" placeholder="例如 商城接口测试" maxlength="128" />
        </el-form-item>
        <el-form-item label="项目描述">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            placeholder="可选，说明项目用途"
            maxlength="500"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.projects-page {
  display: grid;
  gap: 16px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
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
  width: 220px;
}

.status-select {
  width: 110px;
}

.project-name {
  color: #4b3fe3;
  cursor: pointer;
}

.project-name:hover {
  text-decoration: underline;
}
</style>
