<template>
  <div class="shell">
    <div v-if="bannerMode === 'mock'" class="mock-banner">{{ pageScoped ? "本页是模拟规则模式" : "当前是模拟规则模式" }}：对照、题目和评分由规则生成，不是真实模型结果。</div>
    <header v-if="auth.token" class="top">
      <router-link to="/" class="brand">
        <span class="brand-mark">码</span>
        <span>
          <strong>面码</strong>
          <small>对照代码的模拟面试</small>
        </span>
      </router-link>
      <nav>
        <router-link to="/">目标岗位</router-link>
        <router-link to="/weak">薄弱点</router-link>
      </nav>
      <div class="who">
        <span class="who-name">{{ auth.user?.displayName }}</span>
        <el-button size="small" @click="logout">退出</el-button>
      </div>
    </header>
    <router-view />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "./stores/auth";

const auth = useAuthStore();
const router = useRouter();
const pageScoped = computed(() => Boolean(auth.pageMode));
const bannerMode = computed(() => auth.pageMode || auth.modelMode);
function logout() {
  auth.logout();
  router.push("/login");
}
onMounted(() => {
  if (auth.token) auth.refreshMeta();
});
</script>

<style scoped>
.shell { min-height: 100vh; }
.top {
  display: flex;
  align-items: center;
  gap: 28px;
  padding: 12px 28px;
  background: rgba(255, 255, 255, 0.88);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(12px);
  position: sticky;
  top: 0;
  z-index: 20;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.brand-mark {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: var(--header);
  color: #f4fffe;
  font-weight: 700;
}
.brand strong {
  display: block;
  font-size: 15px;
  line-height: 1.1;
}
.brand small {
  display: block;
  color: var(--muted);
  font-size: 12px;
}
nav { display: flex; gap: 8px; flex: 1; }
nav a {
  padding: 7px 12px;
  border-radius: 999px;
  color: #3b4d57;
  font-weight: 600;
  font-size: 14px;
}
nav a.router-link-exact-active {
  background: var(--accent-soft);
  color: var(--accent-hover);
}
.who { display: flex; gap: 12px; align-items: center; }
.who-name {
  padding: 6px 10px;
  border-radius: 999px;
  background: #f4f7f8;
  border: 1px solid var(--line);
  font-size: 13px;
}
</style>
