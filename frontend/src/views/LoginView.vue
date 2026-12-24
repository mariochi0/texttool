<script setup lang="ts">
import { Lock, User } from "@element-plus/icons-vue";
import { reactive } from "vue";

const form = reactive({
  username: "",
  password: "",
});
</script>

<template>
  <div class="login-page">
    <el-card shadow="never" class="login-card">
      <div class="login-brand">Test Platform</div>
      <p class="login-subtitle">一体化测试平台</p>
      <el-form :model="form" label-position="top">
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
        <el-button type="primary" class="login-button" disabled>登录（接口待实现）</el-button>
      </el-form>
      <div class="login-tip">
        <router-link to="/">暂不登录，查看骨架页面</router-link>
      </div>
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

.login-button {
  width: 100%;
  margin-top: 8px;
}

.login-tip {
  margin-top: 16px;
  font-size: 13px;
  text-align: center;
}

.login-tip a {
  color: #4b3fe3;
}
</style>
