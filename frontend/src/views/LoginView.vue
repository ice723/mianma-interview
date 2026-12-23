<template>
  <div class="login-wrap">
    <div class="card login-card">
      <h1>登录面码</h1>
      <p class="muted">对照岗位要求、简历和自己的项目代码，再做模拟面试。没有配置模型 Key 时会进入 mock 模式。</p>
      <el-form @submit.prevent="onSubmit">
        <el-form-item label="用户名">
          <el-input v-model="username" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="password" type="password" show-password />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" style="width:100%">登录</el-button>
      </el-form>
      <p v-if="error" class="err">{{ error }}</p>
      <div class="muted accounts">
        演示账号：student / Student@123<br />
        隔离测试账号：peer / Peer@123
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();

const username = ref("student");
const password = ref("Student@123");
const loading = ref(false);
const error = ref("");
const router = useRouter();

async function onSubmit() {
  loading.value = true;
  error.value = "";
  try {
    await auth.login(username.value, password.value);
    await auth.refreshMeta();
    router.push("/");
  } catch (e: any) {
    error.value = e.message || "登录失败";
  } finally {
    loading.value = false;
  }
}
auth.pageMode = "";
</script>

<style scoped>
.login-wrap { min-height: 100vh; display: grid; place-items: center; }
.login-card { width: 420px; }
.err { color: #a33; }
.accounts { margin-top: 16px; line-height: 1.7; }
</style>
