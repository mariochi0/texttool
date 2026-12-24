<script setup lang="ts">
import PagePlaceholder from "@/components/PagePlaceholder.vue";
</script>

<template>
  <PagePlaceholder
    title="用例管理"
    description="统一管理层接口与 UI 用例，包含版本快照、状态流转与编排调试。"
    :features="[
      '接口 / UI 用例列表与筛选',
      '用例版本快照与状态流转',
      '场景编排器与调试执行',
      'OpenAPI 导入与接口定义管理',
    ]"
  />
</template>
