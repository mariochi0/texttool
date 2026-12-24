<script setup lang="ts">
const stats = [
  { label: "项目数", value: "0" },
  { label: "用例总数", value: "0" },
  { label: "本月执行次数", value: "0" },
  { label: "AI 草稿采纳率", value: "--" },
];
</script>

<template>
  <div class="dashboard">
    <el-alert
      title="首期骨架已就绪，请从「项目」进入后续功能模块"
      type="info"
      :closable="false"
      show-icon
    />

    <el-row :gutter="16" class="stat-row">
      <el-col v-for="item in stats" :key="item.label" :span="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ item.value }}</div>
          <div class="stat-label">{{ item.label }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="quick-card">
      <template #header>快速入口</template>
      <div class="quick-links">
        <router-link to="/projects">项目管理</router-link>
        <router-link to="/projects/demo/cases">用例管理</router-link>
        <router-link to="/projects/demo/runs">执行与报告</router-link>
        <router-link to="/projects/demo/ai">AI 助手</router-link>
        <a href="/docs" target="_blank" rel="noreferrer">后端 API 文档</a>
      </div>
    </el-card>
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

.quick-links {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  font-size: 14px;
}

.quick-links a {
  color: #4b3fe3;
}
</style>
