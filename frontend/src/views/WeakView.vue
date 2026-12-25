<template>
  <div class="page">
    <div class="page-head">
      <div>
        <p class="page-kicker">下一场优先练</p>
        <h2>薄弱点</h2>
        <p class="muted">漏掉的得分点会记在这里。下一场面试会优先考还没掌握的条目。</p>
      </div>
    </div>
    <div class="card">
      <div v-if="!list.length" class="empty">还没有薄弱点。完成一场面试后，没讲到的内容会记在这里。</div>
      <article v-for="item in list" :key="item.id" class="weak-row">
        <div>
          <strong>{{ item.pointText }}</strong>
          <div class="muted">{{ item.topic }} · 漏了 {{ item.missCount }} 次</div>
        </div>
        <span class="tag tag-warn">{{ item.status }}</span>
      </article>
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
.weak-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  padding: 14px 0;
  border-top: 1px solid var(--line);
}
.weak-row:first-of-type { border-top: 0; padding-top: 4px; }
</style>
