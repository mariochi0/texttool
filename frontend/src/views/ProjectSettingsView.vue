<script setup lang="ts">
import PagePlaceholder from "@/components/PagePlaceholder.vue";
</script>

<template>
  <PagePlaceholder
    title="项目设置"
    description="维护环境、变量、元素库、AI 配置、Token 与通知通道。"
    :features="[
      '环境与四级变量管理',
      'UI 元素库与定位器版本',
      'AI 模型配置与开关',
      'API Token 与通知通道',
    ]"
  />
</template>
