<script setup lang="ts">
import PagePlaceholder from "@/components/PagePlaceholder.vue";
</script>

<template>
  <PagePlaceholder
    title="执行与报告"
    description="展示执行批次、用例结果、步骤明细与聚合报告，支持失败归因与缺陷关联。"
    :features="[
      '批次列表与通过率统计',
      '用例与步骤级结果下钻',
      '截图、trace 等运行产物查看',
      'AI 失败归因与外部缺陷关联',
    ]"
  />
</template>
