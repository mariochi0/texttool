<script setup lang="ts">
import PagePlaceholder from "@/components/PagePlaceholder.vue";
</script>

<template>
  <PagePlaceholder
    title="测试计划"
    description="按环境与用例集合组织回归计划，支持手动触发与定时执行。"
    :features="[
      '计划创建、环境选择与用例编排',
      'cron 定时与手动 / API 触发',
      '执行策略：并发、重试、超时',
      '与 CI 质量门禁联动',
    ]"
  />
</template>
