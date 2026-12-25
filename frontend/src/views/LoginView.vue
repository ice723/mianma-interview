<template>
  <div class="login-wrap">
    <section class="login-hero">
      <div class="hero-mark">码</div>
      <p class="page-kicker">MIANMA INTERVIEW</p>
      <h1>把简历、岗位和项目讲清楚</h1>
      <p class="hero-copy">先整理简历和岗位匹配，再按类型和难度做模拟面试。关联公开仓库时，只在项目深挖里对照真实代码。</p>
      <ul class="hero-points">
        <li>简历可保存复用，并给出画像、匹配和优化建议</li>
        <li>自我介绍、技术、项目和 HR 题都可以练，支持追问</li>
        <li>报告有分维度评分，薄弱点可以单独再练</li>
      </ul>
    </section>
    <div class="card login-card">
      <h2>登录面码</h2>
      <p class="muted">使用用户名、密码和验证码进入练习。</p>
      <el-form label-position="top" @submit.prevent="onSubmit">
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
.login-wrap {
  min-height: 100vh;
  display: grid;
  grid-template-columns: minmax(280px, 1.05fr) minmax(320px, 440px);
  gap: 48px;
  align-items: center;
  max-width: 1080px;
  margin: 0 auto;
  padding: 40px 28px;
}
.login-hero { padding: 12px 8px; }
.hero-mark {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  display: grid;
  place-items: center;
  background: var(--header);
  color: #f4fffe;
  font-weight: 700;
  margin-bottom: 18px;
}
.hero-copy {
  max-width: 460px;
  color: var(--muted);
  font-size: 15px;
}
.hero-points {
  margin: 22px 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 10px;
}
.hero-points li {
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
}
.login-card { width: 100%; margin: 0; padding: 28px; }
.login-card h2 { margin-bottom: 6px; }
.login-card .muted { margin: 0 0 18px; }
.captcha-row { display: flex; gap: 8px; width: 100%; align-items: center; }
.captcha-btn {
  flex: 0 0 132px;
  height: 44px;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #f7fbfb;
  cursor: pointer;
  overflow: hidden;
}
.captcha-btn img { display: block; width: 132px; height: 44px; }
@media (max-width: 860px) {
  .login-wrap {
    grid-template-columns: 1fr;
    gap: 20px;
    padding: 24px 16px 40px;
  }
}
</style>
