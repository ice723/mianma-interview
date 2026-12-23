<template>
  <div class="page" v-if="view">
    <div class="card">
      <h2>模拟面试</h2>
      <p class="muted">状态：{{ statusLabel(view.session.status) }} · 第 {{ view.session.currentTurn }} 轮 · 模式：{{ modeLabel(view.session.modelMode) }}</p>
      <p v-if="view.session.modelMode === 'mock'" class="mock-inline">本场是模拟规则结果，题目和追问由规则生成。</p>
      <p v-if="view.session.status === 'FAILED'" class="err">{{ view.session.errorMessage || "本场面试已中断" }}</p>
    </div>
    <div class="card" v-if="view.question">
      <div class="muted">{{ view.question.topic }} <span v-if="view.question.isFollowup" class="tag">追问</span></div>
      <ul v-if="contextLines.length" class="context">
        <li v-for="(line, idx) in contextLines" :key="'ctx' + idx">{{ line }}</li>
      </ul>
      <h3>{{ view.question.questionText }}</h3>
      <div v-if="refs.length">
        <div>对照位置：</div>
        <ul>
          <li v-for="(item, idx) in refs" :key="idx">{{ evidenceLine(item) }}</li>
        </ul>
      </div>
      <pre v-if="view.question.snippet">{{ view.question.snippet }}</pre>
      <el-input v-model="answer" type="textarea" :rows="6" placeholder="结合题目回答。刷新页面后可以继续。" />
      <div style="margin-top:12px">
        <el-button type="primary" :loading="sending" :disabled="view.session.status !== 'WAITING_ANSWER'" @click="submit">提交回答</el-button>
      </div>
      <p v-if="error" class="err">{{ error }}</p>
    </div>
    <div class="card" v-else-if="view.session.status !== 'FAILED'">
      <p>正在出题或评分，请稍候。中途退出后回到本页即可继续。</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { evidenceLine, modeLabel, statusLabel } from "../labels";

const route = useRoute();
const auth = useAuthStore();
const router = useRouter();
const view = ref<any>(null);
const answer = ref("");
const sending = ref(false);
const error = ref("");
let timer: number | undefined;
const refs = computed(() => {
  const raw = view.value?.question?.codeRefs;
  if (Array.isArray(raw)) return raw;
  if (typeof raw === "string") {
    try { return JSON.parse(raw) || []; } catch { return []; }
  }
  return [];
});

const CONTEXT_LABELS: Record<string, string> = {
  requirement: "JD 要求",
  resume: "简历",
  compare: "对照结论",
  review: "上一场没讲清",
  code: "代码位置",
};
const contextLines = computed(() => {
  const ctx = view.value?.question?.context || {};
  return Object.keys(CONTEXT_LABELS).filter((k) => ctx[k]).map((k) => `${CONTEXT_LABELS[k]}：${ctx[k]}`);
});

async function load() {
  const { data } = await http.get(`/interviews/${route.params.id}`);
  view.value = data.data;
  auth.pageMode = view.value?.session?.modelMode || "";
  if (view.value.session.status === "FINISHED") {
    router.replace("/interviews/" + route.params.id + "/report");
  }
}

async function submit() {
  sending.value = true;
  error.value = "";
  try {
    await http.post(`/interviews/${route.params.id}/answers`, {
      turnNo: view.value.session.currentTurn,
      answerText: answer.value,
    });
    answer.value = "";
    await load();
  } catch (e: any) {
    error.value = e.message;
  } finally {
    sending.value = false;
  }
}

onMounted(async () => {
  await load();
  timer = window.setInterval(load, 1500);
});
onUnmounted(() => { if (timer) window.clearInterval(timer); });
onUnmounted(() => {
  auth.pageMode = "";
});
</script>

<style scoped>
.err { color: #a33; }
.mock-inline { color: #8a4b12; font-weight: 700; }
.context { margin: 6px 0; padding: 6px 10px; list-style: none; background: #f6f7f9; border-radius: 6px; font-size: 13px; color: #555; }
ul { margin: 6px 0 10px 18px; padding: 0; }
</style>
