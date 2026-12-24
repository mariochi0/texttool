<script setup lang="ts">
import { ArrowRight } from "@element-plus/icons-vue";
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import http from "@/api/http";
import { useProjectStore } from "@/stores/project";

interface Project {
  id: string;
  key: string;
  name: string;
  description: string | null;
  status: string;
}

interface RunItem {
  id: string;
  plan_id: string | null;
  trigger: string;
  status: string;
  stats_json: {
    total?: number;
    passed?: number;
    pass_rate?: number;
    duration_ms?: number;
  };
  created_at: string;
  started_at: string | null;
}

interface PageData<T> {
  items: T[];
  total: number;
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

const router = useRouter();
const projectStore = useProjectStore();

const loading = ref(false);
const projectCount = ref(0);
const currentProject = ref<Project | null>(null);
const caseCount = ref(0);
const runCount = ref(0);
const recentRuns = ref<RunItem[]>([]);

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

const latestPassRate = computed(() => {
  const latest = recentRuns.value[0];
  if (!latest) return "--";
  const rate = latest.stats_json?.pass_rate;
  if (typeof rate === "number") return `${Math.round(rate * 100)}%`;
  const total = latest.stats_json?.total ?? 0;
  return total ? `${Math.round(((latest.stats_json?.passed ?? 0) / total) * 100)}%` : "-";
});

function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function shortId(value: string): string {
  return value.slice(0, 8);
}

async function fetchStats() {
  loading.value = true;
  try {
    const projectsResponse = await http.get<ApiResponse<PageData<Project>>>("/projects", {
      params: { page: 1, page_size: 100 },
    });
    projectCount.value = projectsResponse.data.data.total;
    const projects = projectsResponse.data.data.items;
    const remembered = projects.find((item) => item.id === projectStore.currentProjectId);
    const selected = remembered ?? projects.find((item) => item.status === "active") ?? projects[0];
    currentProject.value = selected ?? null;
    if (selected) {
      projectStore.setCurrentProject(selected.id);
      const [casesResponse, runsResponse] = await Promise.all([
        http.get<ApiResponse<PageData<unknown>>>(`/projects/${selected.id}/cases`, {
          params: { page: 1, page_size: 1 },
        }),
        http.get<ApiResponse<PageData<RunItem>>>(`/projects/${selected.id}/runs`, {
          params: { page: 1, page_size: 5 },
        }),
      ]);
      caseCount.value = casesResponse.data.data.total;
      runCount.value = runsResponse.data.data.total;
      recentRuns.value = runsResponse.data.data.items;
    }
  } catch {
    // 工作台统计失败不阻塞页面
  } finally {
    loading.value = false;
  }
}

function go(path: string) {
  if (!currentProject.value) return;
  router.push(`/projects/${currentProject.value.id}/${path}`);
}

onMounted(fetchStats);
</script>

<template>
  <div v-loading="loading" class="dashboard">
    <el-alert
      v-if="!currentProject"
      title="还没有项目，先去创建一个项目，再配置环境和接口"
      type="info"
      :closable="false"
      show-icon
    >
      <template #default>
        <el-button link type="primary" @click="router.push({ name: 'projects' })">前往项目列表</el-button>
      </template>
    </el-alert>

    <div v-else class="current-project panel">
      <div>
        <div class="project-label">当前项目</div>
        <div class="project-name">
          {{ currentProject.name }}
          <el-tag size="small" type="info" effect="plain">{{ currentProject.key }}</el-tag>
        </div>
        <div v-if="currentProject.description" class="project-desc">{{ currentProject.description }}</div>
      </div>
      <div class="project-actions">
        <el-button @click="go('apis')">接口管理</el-button>
        <el-button @click="go('cases')">用例管理</el-button>
        <el-button @click="go('plans')">测试计划</el-button>
        <el-button type="primary" @click="go('runs')">执行与报告</el-button>
      </div>
    </div>

    <el-row :gutter="16" class="stat-row">
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ projectCount }}</div>
          <div class="stat-label">项目数</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ caseCount }}</div>
          <div class="stat-label">当前项目用例数</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ runCount }}</div>
          <div class="stat-label">当前项目执行次数</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ latestPassRate }}</div>
          <div class="stat-label">最近批次通过率</div>
        </el-card>
      </el-col>
    </el-row>

    <div v-if="currentProject" class="panel">
      <div class="panel-header">
        <div>
          <h3>最近执行</h3>
          <p class="subtitle">当前项目最新 5 次批量执行</p>
        </div>
        <el-button link type="primary" @click="go('runs')">
          全部记录
          <el-icon class="el-icon--right"><ArrowRight /></el-icon>
        </el-button>
      </div>
      <el-table :data="recentRuns" empty-text="还没有执行记录，去测试计划里执行一次吧">
        <el-table-column label="批次" width="110">
          <template #default="{ row }">{{ shortId(row.id) }}</template>
        </el-table-column>
        <el-table-column label="触发" width="90">
          <template #default="{ row }">{{ triggerLabels[row.trigger] ?? row.trigger }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTypes[row.status] ?? 'info'">
              {{ statusLabels[row.status] ?? row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="用例数" width="80">
          <template #default="{ row }">{{ row.stats_json?.total ?? 0 }}</template>
        </el-table-column>
        <el-table-column label="通过率" width="90">
          <template #default="{ row }">
            {{
              typeof row.stats_json?.pass_rate === "number"
                ? `${Math.round(row.stats_json.pass_rate * 100)}%`
                : "-"
            }}
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">{{ row.stats_json?.duration_ms ?? 0 }} ms</template>
        </el-table-column>
        <el-table-column label="开始时间" min-width="180">
          <template #default="{ row }">{{ formatTime(row.started_at ?? row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.dashboard {
  display: grid;
  gap: 16px;
}

.panel {
  background: #fff;
  border-radius: 10px;
  padding: 20px;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
}

.current-project {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.project-label {
  color: #94a3b8;
  font-size: 12px;
}

.project-name {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
  font-size: 18px;
  font-weight: 600;
  color: #1e293b;
}

.project-desc {
  margin-top: 4px;
  color: #64748b;
  font-size: 13px;
}

.project-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.stat-card {
  text-align: center;
}

.stat-value {
  color: #171717;
  font-size: 28px;
  font-weight: 600;
  line-height: 1.2;
}

.stat-label {
  margin-top: 8px;
  color: #6b7280;
  font-size: 13px;
}

.panel-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 14px;
}

.panel-header h3 {
  margin: 0 0 4px;
  font-size: 16px;
}

.subtitle {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}
</style>
