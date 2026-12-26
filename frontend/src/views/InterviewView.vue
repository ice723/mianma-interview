<template>
  <div class="page interview-page" v-if="view">
    <div class="card">
      <p class="page-kicker">进行中的练习</p>
      <h2>模拟面试</h2>
      <div class="meta-row">
        <span class="chip">状态：{{ statusLabel(view.session.status) }}</span>
        <span class="chip">第 {{ view.session.currentTurn }} 轮</span>
        <span class="chip">{{ typeLabel(view.session.interviewType) }}</span>
        <span class="chip">{{ difficultyLabel(view.session.difficulty) }}</span>
      </div>
      <p v-if="view.session.status === 'FAILED'" class="err">{{ view.session.errorMessage || "本场面试已中断" }}</p>
      <div class="ctrl-row" v-if="!sending && (view.session.status === 'WAITING_ANSWER' || view.session.status === 'PAUSED')">
        <el-button v-if="view.session.status === 'WAITING_ANSWER'" @click="pause">暂停</el-button>
        <el-button v-if="view.session.status === 'PAUSED'" type="primary" @click="resume">继续面试</el-button>
        <el-button v-if="view.session.status === 'WAITING_ANSWER'" @click="skip">跳过本题</el-button>
        <el-button v-if="view.session.status === 'WAITING_ANSWER'" type="danger" plain @click="finishEarly">提前结束并生成报告</el-button>
      </div>
    </div>
    <div class="card" v-if="view.session.status === 'PAUSED'">
      <p>面试已暂停。当前题目会保留，点“继续面试”后可以接着作答。</p>
    </div>
    <div class="interview-grid" v-if="view.question && view.session.status !== 'PAUSED'">
      <div class="card question-card">
        <div class="topic-row">
          <span class="muted">{{ view.question.topic }}</span>
          <span v-if="view.question.isFollowup" class="tag tag-warn">追问</span>
        </div>
        <ul v-if="contextLines.length" class="context">
          <li v-for="(line, idx) in contextLines" :key="'ctx' + idx">{{ line }}</li>
        </ul>
        <h3>{{ view.question.questionText }}</h3>
        <div v-if="refs.length">
          <div class="muted">对照位置：</div>
          <ul>
            <li v-for="(item, idx) in refs" :key="idx">{{ evidenceLine(item) }}</li>
          </ul>
        </div>
        <pre v-if="view.question.snippet" class="code-block snippet">{{ view.question.snippet }}</pre>
      </div>
      <div class="card answer-card">
        <h3>你的回答</h3>
        <el-input v-model="answer" type="textarea" :rows="10" placeholder="结合题目回答。刷新页面后可以继续。" />
        <div class="answer-actions">
          <el-button type="primary" :loading="sending" :disabled="view.session.status !== 'WAITING_ANSWER'" @click="submit()">提交回答</el-button>
        </div>
        <p v-if="error" class="err">{{ error }}</p>
      </div>
    </div>
    <div class="card" v-if="view.session.status === 'FAILED' && answered.length">
      <h3>已回答的内容</h3>
      <div v-for="item in answered" :key="item.turnNo" class="answered">
        <div class="muted">第 {{ item.turnNo }} 轮<span v-if="item.topic"> · {{ item.topic }}</span><span v-if="item.score !== undefined && item.score !== null"> · 得分 {{ item.score }}<span v-if="item.grade">（{{ item.grade }}）</span></span><span v-else> · 尚未评分</span></div>
        <div v-if="item.questionText">题目：{{ item.questionText }}</div>
        <div>回答：{{ item.answerText }}</div>
      </div>
    </div>
    <div class="card waiting" v-else-if="!view.question && view.session.status !== 'FAILED' && view.session.status !== 'PAUSED'">
      <p>正在出题或评分，请稍候。中途退出后回到本页即可继续。</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { difficultyLabel, evidenceLine, statusLabel, typeLabel } from "../labels";

const route = useRoute();
const auth = useAuthStore();
const router = useRouter();
const view = ref<any>(null);
const answer = ref("");
const sending = ref(false);
const error = ref("");
const answered = computed(() => (Array.isArray(view.value?.answered) ? view.value.answered : []));
let timer: number | undefined;
let loadVersion = 0;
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
  stage: "阶段",
};
const contextLines = computed(() => {
  const ctx = view.value?.question?.context || {};
  return Object.keys(CONTEXT_LABELS).filter((k) => ctx[k]).map((k) => `${CONTEXT_LABELS[k]}：${ctx[k]}`);
});

async function load() {
  const version = ++loadVersion;
  const { data } = await http.get(`/interviews/${route.params.id}`);
  if (version !== loadVersion) return;
  if (error.value === "网络异常，正在重试") error.value = "";
  view.value = data.data;
  auth.pageMode = "";
  if (view.value.session.status === "FINISHED") {
    router.replace("/interviews/" + route.params.id + "/report");
  }
}

async function submit(action = "") {
  if (sending.value || view.value?.session.status !== "WAITING_ANSWER") return;
  if (!action && !answer.value.trim()) {
    error.value = "请填写回答，或选择跳过本题";
    return;
  }
  sending.value = true;
  error.value = "";
  try {
    await http.post(`/interviews/${route.params.id}/answers`, {
      turnNo: view.value.session.currentTurn,
      answerText: answer.value,
      action,
    });
    answer.value = "";
    await load();
  } catch (e: any) {
    error.value = e.message;
  } finally {
    sending.value = false;
  }
}

async function skip() { await submit("skip"); }
async function finishEarly() { await submit("finish"); }
async function pause() {
  await http.post(`/interviews/${route.params.id}/pause`);
  await load();
}
async function resume() {
  await http.post(`/interviews/${route.params.id}/continue`);
  await load();
}

onMounted(async () => {
  await load();
  timer = window.setInterval(() => {
    if (!sending.value && !["FAILED", "FINISHED"].includes(view.value?.session.status)) {
      load().catch(() => { error.value = "网络异常，正在重试"; });
    }
  }, 1500);
});
onUnmounted(() => { if (timer) window.clearInterval(timer); });
onUnmounted(() => {
  auth.pageMode = "";
});
</script>

<style scoped>
.topic-row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; }
.ctrl-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.answered {
  margin: 8px 0;
  padding: 12px 14px;
  background: #f6f8f8;
  border: 1px solid var(--line);
  border-radius: 12px;
  white-space: pre-wrap;
}
.context {
  margin: 0 0 12px;
  padding: 12px 14px;
  list-style: none;
  background: #f4f8f8;
  border: 1px solid var(--line);
  border-radius: 12px;
  font-size: 13px;
  color: #41525c;
}
.interview-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(280px, 0.75fr);
  gap: 16px;
  align-items: start;
}
.answer-card { position: sticky; top: 84px; }
.snippet { max-height: 420px; margin: 0; }
.answer-actions { margin-top: 12px; }
@media (max-width: 960px) {
  .interview-grid { grid-template-columns: 1fr; }
  .answer-card { position: static; }
}
.waiting p { margin: 0; }
ul { margin: 6px 0 10px 18px; padding: 0; }
li { word-break: break-all; }
</style>
