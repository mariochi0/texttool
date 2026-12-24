<script setup lang="ts">
import PagePlaceholder from "@/components/PagePlaceholder.vue";
</script>

<template>
  <PagePlaceholder
    title="项目管理"
    description="管理测试项目、成员角色与模块树，后续接入项目 CRUD 与成员管理接口。"
    :features="[
      '项目列表、创建、归档',
      '项目成员与角色：owner / member / viewer',
      '模块树维护与用例归类',
      '进入项目后的用例、计划、执行、AI 与设置页面',
    ]"
  />
</template>
