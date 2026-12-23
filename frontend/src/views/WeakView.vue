<template>
  <div class="page">
    <div class="card">
      <h2>薄弱点</h2>
      <p class="muted">漏掉的得分点会记在这里。下一场面试会优先考还没掌握的条目。</p>
      <div v-for="item in list" :key="item.id" class="row">
        <strong>{{ item.pointText }}</strong>
        <span class="tag">{{ item.status }}</span>
        <span class="muted">{{ item.topic }} · 漏了 {{ item.missCount }} 次</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();
const list = ref<any[]>([]);
auth.pageMode = "";
onMounted(async () => {
  const { data } = await http.get("/weak-points");
  list.value = data.data || [];
});
</script>

<style scoped>
.row { display: flex; gap: 12px; padding: 8px 0; border-top: 1px solid var(--line); }
</style>
