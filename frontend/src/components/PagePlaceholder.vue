<script setup lang="ts">
defineProps<{
  title: string;
  description: string;
  features?: string[];
}>();
</script>

<template>
  <el-card shadow="never" class="placeholder-card">
    <template #header>
      <span class="placeholder-title">{{ title }}</span>
    </template>
    <p class="placeholder-desc">{{ description }}</p>
    <el-alert
      title="该模块当前为骨架占位，后续按 API 契约逐步实现"
      type="info"
      :closable="false"
      show-icon
    />
    <ul v-if="features?.length" class="placeholder-list">
      <li v-for="item in features" :key="item">{{ item }}</li>
    </ul>
  </el-card>
</template>

<style scoped>
.placeholder-card {
  max-width: 900px;
}

.placeholder-title {
  font-size: 16px;
  font-weight: 500;
}

.placeholder-desc {
  margin: 0 0 16px;
  color: #52525b;
  font-size: 14px;
  line-height: 1.6;
}

.placeholder-list {
  margin: 16px 0 0;
  padding-left: 20px;
  color: #374151;
  font-size: 14px;
  line-height: 1.9;
}
</style>
