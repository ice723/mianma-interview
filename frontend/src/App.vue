<template>
  <div>
    <div v-if="bannerMode === 'mock'" class="mock-banner">{{ pageScoped ? "本页是模拟规则模式" : "当前是模拟规则模式" }}：对照、题目和评分由规则生成，不是真实模型结果。</div>
    <header v-if="auth.token" class="top">
      <div class="brand">面码 · 对照代码的模拟面试</div>
      <nav>
        <router-link to="/">目标岗位</router-link>
        <router-link to="/weak">薄弱点</router-link>
      </nav>
      <div class="who">
        <span>{{ auth.user?.displayName }}</span>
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
.top {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 14px 24px;
  background: #1f2a24;
  color: #f4f1ea;
}
.brand { font-weight: 700; }
nav { display: flex; gap: 16px; flex: 1; }
.who { display: flex; gap: 12px; align-items: center; }
</style>
