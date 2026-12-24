<script setup lang="ts">
import {
  Aim,
  Connection,
  DataAnalysis,
  Document,
  Folder,
  List,
  MagicStick,
  Odometer,
  Setting,
  Timer,
} from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import { computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";
import { useProjectStore } from "@/stores/project";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const projectStore = useProjectStore();

const projectId = computed(() =>
  typeof route.params.projectId === "string" ? route.params.projectId : "",
);
const effectiveProjectId = computed(
  () => projectId.value || projectStore.currentProjectId,
);
const activePath = computed(() => route.path);

watch(
  projectId,
  (value) => {
    if (value) {
      projectStore.setCurrentProject(value);
    }
  },
  { immediate: true },
);

const projectModules = [
  { key: "apis", label: "接口管理", icon: Connection },
  { key: "ui-elements", label: "UI 元素库", icon: Aim },
  { key: "cases", label: "用例管理", icon: List },
  { key: "plans", label: "测试计划", icon: Odometer },
  { key: "runs", label: "执行与报告", icon: Timer },
  { key: "ai", label: "AI 助手", icon: MagicStick },
  { key: "settings", label: "项目设置", icon: Setting },
];

function moduleIndex(key: string) {
  return effectiveProjectId.value
    ? `/projects/${effectiveProjectId.value}/${key}`
    : `module-${key}`;
}

function openProjectModule(key: string) {
  if (!effectiveProjectId.value) {
    ElMessage.info("请先在「项目」中进入一个项目");
    router.push({ name: "projects" });
    return;
  }
  router.push(`/projects/${effectiveProjectId.value}/${key}`);
}

function handleLogout() {
  auth.logout();
  router.push({ name: "login" });
}
</script>

<template>
  <el-container class="app-shell">
    <el-aside width="220px" class="app-aside">
      <div class="brand">Test Platform</div>
      <el-menu :default-active="activePath" class="app-menu">
        <el-menu-item index="/" @click="router.push({ name: 'dashboard' })">
          <el-icon><DataAnalysis /></el-icon>
          <span>工作台</span>
        </el-menu-item>
        <el-menu-item index="/projects" @click="router.push({ name: 'projects' })">
          <el-icon><Folder /></el-icon>
          <span>项目</span>
        </el-menu-item>

        <div class="menu-section">项目功能</div>
        <el-menu-item
          v-for="item in projectModules"
          :key="item.key"
          :index="moduleIndex(item.key)"
          @click="openProjectModule(item.key)"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>

      <div class="aside-footer">
        <a href="/docs" target="_blank" rel="noreferrer">
          <el-icon><Document /></el-icon>
          <span>后端 API 文档</span>
        </a>
      </div>
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <span class="page-title">{{ route.meta.title ?? "一体化测试平台" }}</span>
        <div class="header-right">
          <el-tag type="info" effect="plain">首期骨架</el-tag>
          <span class="user-name">{{ auth.user?.display_name ?? "未登录" }}</span>
          <el-button link type="primary" @click="handleLogout">退出登录</el-button>
        </div>
      </el-header>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.app-shell {
  height: 100%;
}

.app-aside {
  display: flex;
  flex-direction: column;
  background: #ffffff;
  border-right: 1px solid #e5e7eb;
}

.brand {
  height: 56px;
  display: flex;
  align-items: center;
  padding: 0 20px;
  color: #1a1759;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.2px;
}

.app-menu {
  border-right: none;
  flex: 1;
}

.menu-section {
  padding: 16px 20px 6px;
  color: #9ca3af;
  font-size: 12px;
  letter-spacing: 0.4px;
}

.aside-footer {
  border-top: 1px solid #e5e7eb;
  padding: 12px 20px;
}

.aside-footer a {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #6b7280;
  font-size: 13px;
}

.aside-footer a:hover {
  color: #4b3fe3;
}

.app-header {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #ffffff;
  border-bottom: 1px solid #e5e7eb;
}

.page-title {
  font-size: 16px;
  font-weight: 500;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.user-name {
  color: #374151;
  font-size: 13px;
}

.app-main {
  background: #f5f7fa;
}
</style>
