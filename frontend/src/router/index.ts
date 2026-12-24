import { createRouter, createWebHistory } from "vue-router";

import AppLayout from "@/layouts/AppLayout.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("@/views/LoginView.vue"),
      meta: { title: "登录" },
    },
    {
      path: "/",
      component: AppLayout,
      children: [
        {
          path: "",
          name: "dashboard",
          component: () => import("@/views/DashboardView.vue"),
          meta: { title: "工作台" },
        },
        {
          path: "projects",
          name: "projects",
          component: () => import("@/views/ProjectsView.vue"),
          meta: { title: "项目" },
        },
        {
          path: "projects/:projectId/apis",
          name: "project-apis",
          component: () => import("@/views/ProjectApisView.vue"),
          meta: { title: "接口管理" },
        },
        {
          path: "projects/:projectId/ui-elements",
          name: "project-ui-elements",
          component: () => import("@/views/ProjectUiElementsView.vue"),
          meta: { title: "UI 元素库" },
        },
        {
          path: "projects/:projectId/cases",
          name: "project-cases",
          component: () => import("@/views/ProjectCasesView.vue"),
          meta: { title: "用例管理" },
        },
        {
          path: "projects/:projectId/plans",
          name: "project-plans",
          component: () => import("@/views/ProjectPlansView.vue"),
          meta: { title: "测试计划" },
        },
        {
          path: "projects/:projectId/runs",
          name: "project-runs",
          component: () => import("@/views/ProjectRunsView.vue"),
          meta: { title: "执行与报告" },
        },
        {
          path: "projects/:projectId/ai",
          name: "project-ai",
          component: () => import("@/views/ProjectAiView.vue"),
          meta: { title: "AI 助手" },
        },
        {
          path: "projects/:projectId/settings",
          name: "project-settings",
          component: () => import("@/views/ProjectSettingsView.vue"),
          meta: { title: "项目设置" },
        },
      ],
    },
  ],
});

router.beforeEach((to) => {
  const token = localStorage.getItem("access_token");
  if (to.name !== "login" && !token) {
    return { name: "login" };
  }
  if (to.name === "login" && token) {
    return { name: "dashboard" };
  }
  return true;
});

router.afterEach((to) => {
  const title = typeof to.meta.title === "string" ? to.meta.title : "一体化测试平台";
  document.title = `${title} - Test Platform`;
});

export default router;
