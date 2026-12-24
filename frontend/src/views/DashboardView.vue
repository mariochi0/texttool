<script setup lang="ts">
import { onMounted, ref } from "vue";

import http from "@/api/http";

interface PageData<T> {
  items: T[];
  total: number;
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

const projectCount = ref("0");

onMounted(async () => {
  try {
    const response = await http.get<ApiResponse<PageData<unknown>>>("/projects", {
      params: { page: 1, page_size: 1 },
    });
    projectCount.value = String(response.data.data.total);
  } catch {
    projectCount.value = "0";
  }
});
</script>

<template>
  <div class="dashboard">
    <el-alert
      title="首期基础能力已就绪：登录、项目、成员、环境与变量"
      type="info"
      :closable="false"
      show-icon
    />

    <el-row :gutter="16" class="stat-row">
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ projectCount }}</div>
          <div class="stat-label">项目数</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">0</div>
          <div class="stat-label">用例总数</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">0</div>
          <div class="stat-label">本月执行次数</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">--</div>
          <div class="stat-label">AI 草稿采纳率</div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.dashboard {
  display: grid;
  gap: 16px;
}

.stat-row {
  margin-top: 0;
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
</style>
