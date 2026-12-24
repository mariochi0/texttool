<script setup lang="ts">
import PagePlaceholder from "@/components/PagePlaceholder.vue";
</script>

<template>
  <PagePlaceholder
    title="AI 助手"
    description="AI 用例草稿、自然语言转步骤、失败归因都在草稿箱中人工确认后生效。"
    :features="[
      'OpenAPI 生成用例草稿',
      '自然语言转 DSL 步骤',
      '失败自动归因与证据展示',
      '草稿箱：编辑、采纳、拒绝与反馈',
    ]"
  />
</template>
