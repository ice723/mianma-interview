<template>
  <div class="login-wrap">
    <div class="card login-card">
      <h1>登录面码</h1>
      <p class="muted">对照岗位要求、简历和自己的项目代码，再做模拟面试。没有配置模型 Key 时会进入 mock 模式。</p>
      <el-form @submit.prevent="onSubmit">
        <el-form-item label="用户名">
          <el-input v-model="username" autocomplete="username" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="password" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="验证码">
          <div class="captcha-row">
            <el-input v-model="captchaCode" maxlength="8" autocomplete="off" />
            <button type="button" class="captcha-btn" title="点击刷新验证码" @click="loadCaptcha">
              <img v-if="captchaImage" :src="'data:image/png;base64,' + captchaImage" alt="验证码，点击刷新" />
              <span v-else>刷新验证码</span>
            </button>
          </div>
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" style="width:100%">登录</el-button>
      </el-form>
      <p v-if="error" class="err">{{ error }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();

const username = ref("");
const password = ref("");
const captchaId = ref("");
const captchaCode = ref("");
const captchaImage = ref("");
const loading = ref(false);
const error = ref("");
const router = useRouter();

async function loadCaptcha() {
  try {
    const next = await auth.fetchCaptcha();
    captchaId.value = next.captchaId;
    captchaImage.value = next.image;
    captchaCode.value = "";
  } catch (e: any) {
    captchaId.value = "";
    captchaImage.value = "";
    error.value = e.message || "验证码加载失败";
  }
}

async function onSubmit() {
  loading.value = true;
  error.value = "";
  try {
    await auth.login(username.value, password.value, captchaId.value, captchaCode.value);
    await auth.refreshMeta();
    router.push("/");
  } catch (e: any) {
    error.value = e.message || "登录失败";
    await loadCaptcha();
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  loadCaptcha();
});
auth.pageMode = "";
</script>

<style scoped>
.login-wrap { min-height: 100vh; display: grid; place-items: center; }
.login-card { width: 420px; }
.err { color: #a33; }
.captcha-row { display: flex; gap: 8px; width: 100%; align-items: center; }
.captcha-btn {
  flex: 0 0 132px;
  height: 44px;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: #f7f3ea;
  cursor: pointer;
  overflow: hidden;
}
.captcha-btn img { display: block; width: 132px; height: 44px; }
</style>
