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
    <div class="card" v-if="view.session.status === 'FAILED' && answered.length">
      <h3>已回答的内容</h3>
      <div v-for="item in answered" :key="item.turnNo" class="answered">
        <div class="muted">第 {{ item.turnNo }} 轮<span v-if="item.topic"> · {{ item.topic }}</span><span v-if="item.score !== undefined && item.score !== null"> · 得分 {{ item.score }}<span v-if="item.grade">（{{ item.grade }}）</span></span><span v-else> · 尚未评分</span></div>
        <div v-if="item.questionText">题目：{{ item.questionText }}</div>
        <div>回答：{{ item.answerText }}</div>
      </div>
    </div>
    <div class="card" v-else-if="!view.question && view.session.status !== 'FAILED'">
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
const answered = computed(() => (Array.isArray(view.value?.answered) ? view.value.answered : []));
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
  note: "对照说明",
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
.answered { margin: 8px 0; padding: 6px 10px; background: #f6f7f9; border-radius: 6px; white-space: pre-wrap; }
.context { margin: 6px 0; padding: 6px 10px; list-style: none; background: #f6f7f9; border-radius: 6px; font-size: 13px; color: #555; }
ul { margin: 6px 0 10px 18px; padding: 0; }
</style>
