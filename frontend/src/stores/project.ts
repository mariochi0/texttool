import { defineStore } from "pinia";
import { ref } from "vue";

const PROJECT_KEY = "last_project_id";

export const useProjectStore = defineStore("project", () => {
  const currentProjectId = ref(localStorage.getItem(PROJECT_KEY) ?? "");

  function setCurrentProject(projectId: string) {
    currentProjectId.value = projectId;
    localStorage.setItem(PROJECT_KEY, projectId);
  }

  function clearCurrentProject() {
    currentProjectId.value = "";
    localStorage.removeItem(PROJECT_KEY);
  }

  return { currentProjectId, setCurrentProject, clearCurrentProject };
});
