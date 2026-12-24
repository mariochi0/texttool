<script setup lang="ts">
import {
  DataAnalysis,
  Folder,
  List,
  MagicStick,
  Odometer,
  Setting,
  Timer,
} from "@element-plus/icons-vue";
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

const projectId = computed(() =>
  typeof route.params.projectId === "string" ? route.params.projectId : "",
);
const activePath = computed(() => route.path);

function handleLogout() {
  auth.logout();
  router.push({ name: "login" });
}
</script>

<template>
  <el-container class="app-shell">
    <el-aside width="220px" class="app-aside">
      <div class="brand">Test Platform</div>
      <el-menu :default-active="activePath" router class="app-menu">
        <el-menu-item index="/">
          <el-icon><DataAnalysis /></el-icon>
          <span>工作台</span>
        </el-menu-item>
        <el-menu-item index="/projects">
          <el-icon><Folder /></el-icon>
          <span>项目</span>
        </el-menu-item>
        <template v-if="projectId">
          <el-menu-item :index="`/projects/${projectId}/cases`">
            <el-icon><List /></el-icon>
            <span>用例管理</span>
          </el-menu-item>
          <el-menu-item :index="`/projects/${projectId}/plans`">
            <el-icon><Odometer /></el-icon>
            <span>测试计划</span>
          </el-menu-item>
          <el-menu-item :index="`/projects/${projectId}/runs`">
            <el-icon><Timer /></el-icon>
            <span>执行与报告</span>
          </el-menu-item>
          <el-menu-item :index="`/projects/${projectId}/ai`">
            <el-icon><MagicStick /></el-icon>
            <span>AI 助手</span>
          </el-menu-item>
          <el-menu-item :index="`/projects/${projectId}/settings`">
            <el-icon><Setting /></el-icon>
            <span>项目设置</span>
          </el-menu-item>
        </template>
      </el-menu>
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
