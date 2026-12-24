<script setup lang="ts">
import { Lock, User } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const auth = useAuthStore();

const form = reactive({
  username: "",
  password: "",
});
const loading = ref(false);
const errorMessage = ref("");

async function handleLogin() {
  if (!form.username || !form.password) {
    errorMessage.value = "请输入用户名和密码";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    await auth.login(form.username, form.password);
    ElMessage.success("登录成功");
    await router.push({ name: "dashboard" });
  } catch (error: unknown) {
    const axiosError = error as { response?: { data?: { message?: string } } };
    errorMessage.value = axiosError.response?.data?.message ?? "登录失败，请稍后重试";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="login-page">
    <el-card shadow="never" class="login-card">
      <div class="login-brand">Test Platform</div>
      <p class="login-subtitle">一体化测试平台</p>
      <el-alert
        v-if="errorMessage"
        :title="errorMessage"
        type="error"
        :closable="false"
        show-icon
        class="login-alert"
      />
      <el-form :model="form" label-position="top" @submit.prevent="handleLogin">
        <el-form-item label="用户名">
          <el-input v-model="form.username" placeholder="请输入用户名" :prefix-icon="User" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            placeholder="请输入密码"
            :prefix-icon="Lock"
          />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" class="login-button">
          登录
        </el-button>
      </el-form>
      <div class="login-tip">初始账号可通过后端 CLI 创建</div>
    </el-card>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
}

.login-card {
  width: 380px;
}

.login-brand {
  color: #1a1759;
  font-size: 20px;
  font-weight: 600;
  text-align: center;
}

.login-subtitle {
  margin: 8px 0 24px;
  color: #6b7280;
  font-size: 13px;
  text-align: center;
}

.login-alert {
  margin-bottom: 16px;
}

.login-button {
  width: 100%;
  margin-top: 8px;
}

.login-tip {
  margin-top: 16px;
  color: #6b7280;
  font-size: 12px;
  text-align: center;
}
</style>
