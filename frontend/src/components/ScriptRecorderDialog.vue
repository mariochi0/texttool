<script setup lang="ts">
import { Refresh, RefreshLeft, VideoCamera } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue";

import http from "@/api/http";

interface Locator {
  type: string;
  value: string;
}

interface RecordedStep {
  type: string;
  name?: string;
  element?: string;
  value?: string;
  key?: string;
  url?: string;
  timeout_ms?: number;
}

interface RecordedElement {
  id?: string;
  name: string;
  page?: string | null;
  locators: Locator[];
  created?: boolean;
}

interface RecordingTarget {
  name: string;
  label: string;
  locators: Locator[];
}

interface RecordingState {
  session_id: string;
  project_id: string;
  url: string;
  title: string;
  viewport: { width: number; height: number };
  screenshot: string;
  steps: RecordedStep[];
  elements: RecordedElement[];
  action?: string;
  target?: RecordingTarget;
  message?: string;
}

interface Environment {
  id: string;
  name: string;
  base_url: string;
  is_default: boolean;
}

interface ModuleNode {
  id: string;
  name: string;
  parent_id?: string | null;
  children?: ModuleNode[];
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

interface PageData<T> {
  items: T[];
  total: number;
}

interface PendingFill {
  x: number;
  y: number;
  target: RecordingTarget;
  value: string;
}

const props = defineProps<{
  modelValue: boolean;
  projectId: string;
}>();

const emit = defineEmits<{
  (e: "update:modelValue", value: boolean): void;
  (e: "created", payload: { caseId: string; name: string }): void;
}>();

const environments = ref<Environment[]>([]);
const modules = ref<ModuleNode[]>([]);
const envId = ref("");
const moduleId = ref("");
const startUrl = ref("");
const starting = ref(false);
const busy = ref(false);
const stopping = ref(false);
const sessionId = ref("");
const caseName = ref("");
const gotoUrl = ref("");
const statusHint = ref("");
const pendingFill = ref<PendingFill | null>(null);
const fillInputRef = ref<{ focus: () => void } | null>(null);
const imageRef = ref<HTMLImageElement | null>(null);

const recording = reactive<RecordingState>({
  session_id: "",
  project_id: "",
  url: "",
  title: "",
  viewport: { width: 1280, height: 800 },
  screenshot: "",
  steps: [],
  elements: [],
});

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit("update:modelValue", value),
});

const isRecording = computed(() => Boolean(sessionId.value));
const baseUrlToken = "{{base_url}}";
const variableToken = "{{变量}}";

const stepTypeLabels: Record<string, string> = {
  "ui.goto": "打开页面",
  "ui.click": "点击",
  "ui.fill": "输入",
  "ui.press": "按键",
  "ui.wait": "等待",
};

const locatorTypeLabels: Record<string, string> = {
  testid: "data-testid",
  id: "id",
  css: "CSS",
  text: "text",
  xpath: "XPath",
  placeholder: "placeholder",
  label: "label",
};

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: { message?: string } } })?.response?.data;
  return data?.message ?? "操作失败，请稍后重试";
}

function flattenModules(items: ModuleNode[], depth = 0): Array<{ id: string; label: string }> {
  const result: Array<{ id: string; label: string }> = [];
  for (const item of items) {
    result.push({ id: item.id, label: `${"　".repeat(depth)}${item.name}` });
    if (item.children?.length) result.push(...flattenModules(item.children, depth + 1));
  }
  return result;
}

const moduleOptions = computed(() => flattenModules(modules.value));

function applyState(data: RecordingState) {
  sessionId.value = data.session_id;
  recording.session_id = data.session_id;
  recording.project_id = data.project_id;
  recording.url = data.url;
  recording.title = data.title ?? "";
  recording.viewport = data.viewport ?? { width: 1280, height: 800 };
  recording.screenshot = data.screenshot;
  recording.steps = data.steps ?? [];
  recording.elements = data.elements ?? [];
  recording.action = data.action;
  recording.target = data.target;
  recording.message = data.message;
}

async function fetchSetupData() {
  try {
    const [envResponse, moduleResponse] = await Promise.all([
      http.get<ApiResponse<PageData<Environment>>>(`/projects/${props.projectId}/environments`),
      http.get<ApiResponse<PageData<ModuleNode>>>(`/projects/${props.projectId}/modules`),
    ]);
    environments.value = envResponse.data.data.items;
    modules.value = moduleResponse.data.data.items;
    if (!envId.value && environments.value.length) {
      const preferred =
        environments.value.find((item) => item.is_default) ?? environments.value[0];
      envId.value = preferred.id;
      startUrl.value = `${preferred.base_url.replace(/\/+$/, "")}/`;
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  }
}

function handleEnvChange() {
  const env = environments.value.find((item) => item.id === envId.value);
  if (env) {
    startUrl.value = `${env.base_url.replace(/\/+$/, "")}/`;
  }
}

async function startRecording() {
  if (!startUrl.value.trim()) {
    ElMessage.warning("请输入要打开的起始 URL");
    return;
  }
  starting.value = true;
  statusHint.value = "";
  try {
    const payload: Record<string, unknown> = {
      url: startUrl.value.trim(),
      module_id: moduleId.value || null,
    };
    if (envId.value) {
      payload.env_id = envId.value;
    } else {
      try {
        payload.base_url = new URL(startUrl.value.trim()).origin;
      } catch {
        ElMessage.warning("起始 URL 必须是完整地址，例如 http://127.0.0.1:8080/login");
        return;
      }
    }
    const response = await http.post<ApiResponse<RecordingState>>(
      `/projects/${props.projectId}/recordings`,
      payload,
    );
    applyState(response.data.data);
    caseName.value = "";
    gotoUrl.value = response.data.data.url;
    pendingFill.value = null;
    statusHint.value = "录制中：在左侧页面画面里点击控件，点击输入框后填写要输入的值";
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    starting.value = false;
  }
}

function handleImageClick(event: MouseEvent) {
  if (busy.value || pendingFill.value) return;
  const image = imageRef.value;
  if (!image) return;
  const rect = image.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const rawX = ((event.clientX - rect.left) / rect.width) * recording.viewport.width;
  const rawY = ((event.clientY - rect.top) / rect.height) * recording.viewport.height;
  const x = Math.min(Math.max(Math.round(rawX), 0), recording.viewport.width - 1);
  const y = Math.min(Math.max(Math.round(rawY), 0), recording.viewport.height - 1);
  void handleCanvasClick(x, y);
}

async function handleCanvasClick(x: number, y: number) {
  busy.value = true;
  statusHint.value = "";
  try {
    const response = await http.post<ApiResponse<RecordingState>>(
      `/recordings/${sessionId.value}/click`,
      { x, y },
    );
    applyState(response.data.data);
    if (response.data.data.action === "need_value" && response.data.data.target) {
      pendingFill.value = {
        x,
        y,
        target: response.data.data.target,
        value: "",
      };
      statusHint.value = `请填写「${response.data.data.target.label}」要输入的内容`;
      await nextTick();
      fillInputRef.value?.focus();
    } else if (response.data.data.action === "noop") {
      ElMessage.info(response.data.data.message ?? "未找到可操作元素");
    }
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    busy.value = false;
  }
}

function cancelFill() {
  pendingFill.value = null;
  statusHint.value = "录制中：在左侧页面画面里点击控件，点击输入框后填写要输入的值";
}

async function confirmFill() {
  const pending = pendingFill.value;
  if (!pending) return;
  busy.value = true;
  try {
    const response = await http.post<ApiResponse<RecordingState>>(
      `/recordings/${sessionId.value}/fill`,
      { x: pending.x, y: pending.y, value: pending.value },
    );
    applyState(response.data.data);
    pendingFill.value = null;
    statusHint.value = "录制中：在左侧页面画面里点击控件，点击输入框后填写要输入的值";
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    busy.value = false;
  }
}

async function refreshView() {
  if (!sessionId.value || busy.value) return;
  busy.value = true;
  try {
    const response = await http.get<ApiResponse<RecordingState>>(
      `/recordings/${sessionId.value}`,
    );
    applyState(response.data.data);
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    busy.value = false;
  }
}

async function undoStep() {
  if (!sessionId.value || busy.value) return;
  busy.value = true;
  try {
    const response = await http.post<ApiResponse<RecordingState>>(
      `/recordings/${sessionId.value}/undo`,
    );
    applyState(response.data.data);
    pendingFill.value = null;
    if (response.data.data.message) ElMessage.info(response.data.data.message);
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    busy.value = false;
  }
}

async function submitGoto() {
  if (!sessionId.value || busy.value) return;
  const url = gotoUrl.value.trim();
  if (!url) {
    ElMessage.warning("请输入要跳转的地址");
    return;
  }
  busy.value = true;
  try {
    const response = await http.post<ApiResponse<RecordingState>>(
      `/recordings/${sessionId.value}/goto`,
      { url },
    );
    applyState(response.data.data);
    pendingFill.value = null;
    statusHint.value = "已记录页面跳转步骤";
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    busy.value = false;
  }
}

function resetState() {
  sessionId.value = "";
  recording.session_id = "";
  recording.screenshot = "";
  recording.url = "";
  recording.title = "";
  recording.steps = [];
  recording.elements = [];
  recording.target = undefined;
  caseName.value = "";
  gotoUrl.value = "";
  pendingFill.value = null;
  statusHint.value = "";
}

async function stopSession(createCase: boolean) {
  if (!sessionId.value) return;
  const response = await http.post<ApiResponse<{ case: { id: string; name: string; step_count: number } | null }>>(
    `/recordings/${sessionId.value}/stop`,
    {
      create_case: createCase,
      case_name: createCase ? caseName.value.trim() || undefined : undefined,
      module_id: moduleId.value || null,
    },
  );
  const result = response.data.data;
  resetState();
  if (createCase && result.case) {
    ElMessage.success(`已生成用例草稿「${result.case.name}」，共 ${result.case.step_count} 步`);
    emit("created", { caseId: result.case.id, name: result.case.name });
  }
  visible.value = false;
}

async function generateCase() {
  if (!sessionId.value || stopping.value) return;
  if (recording.steps.length <= 1) {
    ElMessage.warning("还没有录制到点击或输入步骤");
    return;
  }
  stopping.value = true;
  try {
    await stopSession(true);
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    stopping.value = false;
  }
}

async function handleBeforeClose(done: () => void) {
  if (!sessionId.value) {
    done();
    return;
  }
  try {
    await ElMessageBox.confirm(
      "结束录制并关闭窗口吗？未生成用例的操作步骤不会保存，已抓取的元素会保留在元素库。",
      "结束录制",
      { type: "warning", confirmButtonText: "结束录制", cancelButtonText: "继续录制" },
    );
  } catch {
    return;
  }
  stopping.value = true;
  try {
    await stopSession(false);
    done();
  } catch (error) {
    ElMessage.error(errorMessage(error));
  } finally {
    stopping.value = false;
  }
}

function firstLocatorSummary(locators: Locator[]): string {
  if (!locators?.length) return "-";
  const first = locators[0];
  return `${locatorTypeLabels[first.type] ?? first.type}: ${first.value}`;
}

watch(
  () => props.modelValue,
  (value) => {
    if (value) {
      envId.value = "";
      moduleId.value = "";
      resetState();
      void fetchSetupData();
    }
  },
);

onBeforeUnmount(() => {
  if (!sessionId.value) return;
  const id = sessionId.value;
  sessionId.value = "";
  void http
    .post(`/recordings/${id}/stop`, { create_case: false })
    .catch(() => undefined);
});
</script>

<template>
  <el-dialog
    v-model="visible"
    title="录制脚本"
    width="86%"
    top="4vh"
    class="recorder-dialog"
    :close-on-click-modal="false"
    :before-close="handleBeforeClose"
    destroy-on-close
  >
    <template v-if="!isRecording">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="录制会自动打开目标页面：在页面画面中点击/输入完成操作，系统按操作顺序生成 UI 用例步骤，并把抓取到的元素加入 UI 元素库。"
        description="元素定位器按稳定性优先级抓取：data-testid > id > name > placeholder > label > aria-label > text > CSS 路径，自动跳过 el-id-xxx 这类框架生成的随机 id。"
        class="setup-alert"
      />
      <el-form label-width="96px" class="setup-form">
        <el-form-item label="目标环境">
          <el-select
            v-model="envId"
            placeholder="选择项目环境"
            clearable
            style="width: 100%"
            @change="handleEnvChange"
          >
            <el-option
              v-for="env in environments"
              :key="env.id"
              :label="`${env.name} · ${env.base_url}`"
              :value="env.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="起始 URL" required>
          <el-input
            v-model="startUrl"
            placeholder="例如 http://127.0.0.1:8080/login"
            @keyup.enter="startRecording"
          />
          <div class="setup-hint">
            选择环境后可填写相对路径，如 {{ baseUrlToken }}/login；也可以直接填写完整 URL
          </div>
        </el-form-item>
        <el-form-item label="归属模块">
          <el-select v-model="moduleId" placeholder="未分类" clearable style="width: 100%">
            <el-option
              v-for="item in moduleOptions"
              :key="item.id"
              :label="item.label"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="setup-actions">
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :icon="VideoCamera" :loading="starting" @click="startRecording">
          开始录制
        </el-button>
      </div>
    </template>

    <template v-else>
      <div class="recorder-toolbar">
        <div class="url-info">
          <el-tag size="small" effect="plain">当前页面</el-tag>
          <span class="url-text" :title="recording.url">{{ recording.title || "未命名页面" }}</span>
          <span class="url-sub" :title="recording.url">{{ recording.url }}</span>
        </div>
        <div class="toolbar-actions">
          <el-input
            v-model="gotoUrl"
            size="small"
            placeholder="跳转地址，如 /login 或完整 URL"
            style="width: 260px"
            @keyup.enter="submitGoto"
          />
          <el-button size="small" :loading="busy" @click="submitGoto">跳转</el-button>
          <el-button size="small" :icon="Refresh" :loading="busy" @click="refreshView">刷新画面</el-button>
          <el-button size="small" :icon="RefreshLeft" :disabled="busy" @click="undoStep">
            撤销上一步
          </el-button>
        </div>
      </div>

      <div v-if="pendingFill" class="fill-prompt">
        <span class="fill-label">输入「{{ pendingFill.target.label }}」的值</span>
        <span class="fill-locator" :title="firstLocatorSummary(pendingFill.target.locators)">
          {{ firstLocatorSummary(pendingFill.target.locators) }}
        </span>
        <el-input
          ref="fillInputRef"
          v-model="pendingFill.value"
          size="small"
          placeholder="支持 {{变量}}，例如 {{username}}"
          style="width: 260px"
          @keyup.enter="confirmFill"
        />
        <el-button size="small" type="primary" :loading="busy" @click="confirmFill">确认输入</el-button>
        <el-button size="small" :disabled="busy" @click="cancelFill">取消</el-button>
      </div>

      <div v-if="statusHint" class="status-hint">{{ statusHint }}</div>

      <div class="recorder-body">
        <div class="canvas-wrap" v-loading="busy" element-loading-text="执行操作中...">
          <img
            ref="imageRef"
            :src="recording.screenshot"
            alt="录制页面画面"
            draggable="false"
            class="recorder-canvas-image"
            @click="handleImageClick"
            @dragstart.prevent
          />
        </div>

        <div class="side-panel">
          <div class="side-section">
            <div class="side-title">
              已录制步骤
              <span class="side-count">{{ recording.steps.length }}</span>
            </div>
            <div class="steps-list">
              <div v-for="(step, index) in recording.steps" :key="index" class="recorded-step">
                <span class="step-index">{{ index + 1 }}</span>
                <div class="step-body">
                  <div class="step-line">
                    <el-tag size="small" effect="plain">
                      {{ stepTypeLabels[step.type] ?? step.type }}
                    </el-tag>
                    <span class="step-name">{{ step.name || step.type }}</span>
                  </div>
                  <div v-if="step.element" class="step-meta">元素：{{ step.element }}</div>
                  <div v-if="step.type === 'ui.fill'" class="step-meta">输入值：{{ step.value }}</div>
                  <div v-if="step.type === 'ui.goto'" class="step-meta">地址：{{ step.url }}</div>
                  <div v-if="step.type === 'ui.press'" class="step-meta">按键：{{ step.key }}</div>
                </div>
              </div>
            </div>
          </div>
          <div class="side-section">
            <div class="side-title">
              自动抓取的元素
              <span class="side-count">{{ recording.elements.length }}</span>
            </div>
            <div v-if="!recording.elements.length" class="side-empty">
              点击页面控件后，会自动按优先级抓取定位器并入库
            </div>
            <div v-for="element in recording.elements" :key="element.name" class="recorded-element">
              <div class="element-line">
                <span class="element-name">{{ element.name }}</span>
                <el-tag size="small" :type="element.created ? 'success' : 'info'" effect="plain">
                  {{ element.created ? "新建" : "复用" }}
                </el-tag>
              </div>
              <div class="element-meta">{{ element.page || "-" }} · {{ firstLocatorSummary(element.locators) }}</div>
            </div>
          </div>
        </div>
      </div>

      <div class="recorder-footer">
        <span class="footer-tip">
          点击画面中的控件即可录制；点击输入框后填写要输入的值。密码等敏感值可在生成后改为 {{ variableToken }}
        </span>
        <div class="footer-actions">
          <el-input
            v-model="caseName"
            size="small"
            placeholder="用例名称（可选，默认自动生成）"
            style="width: 230px"
          />
          <el-button type="primary" :loading="stopping" @click="generateCase">
            停止并生成用例
          </el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.setup-alert {
  margin-bottom: 16px;
}

.setup-form {
  max-width: 720px;
}

.setup-hint {
  margin-top: 6px;
  color: #94a3b8;
  font-size: 12px;
}

.setup-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 8px;
}

.recorder-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid #e5e7eb;
  flex-wrap: wrap;
}

.url-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.url-text {
  font-weight: 500;
  color: #1f2937;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 240px;
}

.url-sub {
  color: #94a3b8;
  font-size: 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 320px;
}

.toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.fill-prompt {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  padding: 10px 12px;
  background: #eef2ff;
  border: 1px solid #c7d2fe;
  border-radius: 8px;
  flex-wrap: wrap;
}

.fill-label {
  color: #3730a3;
  font-weight: 500;
  font-size: 13px;
}

.fill-locator {
  color: #6366f1;
  font-size: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  max-width: 260px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.status-hint {
  margin-top: 8px;
  color: #64748b;
  font-size: 12px;
}

.recorder-body {
  display: flex;
  gap: 14px;
  margin-top: 12px;
  align-items: flex-start;
}

.canvas-wrap {
  flex: 1;
  min-width: 0;
  max-height: 64vh;
  overflow: auto;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 8px;
}

.recorder-canvas-image {
  display: block;
  width: 100%;
  height: auto;
  cursor: crosshair;
  user-select: none;
  border-radius: 4px;
  box-shadow: 0 1px 6px rgba(15, 23, 42, 0.08);
}

.side-panel {
  width: 320px;
  flex-shrink: 0;
  max-height: 64vh;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.side-section {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 10px;
  background: #fff;
}

.side-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 500;
  color: #1f2937;
  margin-bottom: 8px;
}

.side-count {
  color: #6366f1;
  font-size: 12px;
}

.steps-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.recorded-step {
  display: flex;
  gap: 8px;
  padding: 8px;
  background: #f8fafc;
  border-radius: 6px;
}

.step-index {
  color: #94a3b8;
  font-size: 12px;
  line-height: 20px;
  width: 16px;
  text-align: right;
}

.step-body {
  min-width: 0;
  flex: 1;
}

.step-line {
  display: flex;
  align-items: center;
  gap: 6px;
}

.step-name {
  color: #1f2937;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.step-meta,
.element-meta {
  color: #64748b;
  font-size: 12px;
  margin-top: 3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.side-empty {
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.6;
}

.recorded-element {
  padding: 8px;
  background: #f8fafc;
  border-radius: 6px;
  margin-bottom: 8px;
}

.recorded-element:last-child {
  margin-bottom: 0;
}

.element-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.element-name {
  color: #1f2937;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recorder-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #e5e7eb;
  flex-wrap: wrap;
}

.footer-tip {
  color: #94a3b8;
  font-size: 12px;
}

.footer-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

@media (max-width: 1100px) {
  .recorder-body {
    flex-direction: column;
  }

  .side-panel {
    width: 100%;
    max-height: 240px;
  }
}
</style>
