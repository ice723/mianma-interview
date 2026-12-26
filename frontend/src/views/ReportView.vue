<template>
  <div class="page" v-if="view">
    <div class="card score-card">
      <p class="page-kicker">本场结果</p>
      <h2>复盘报告</h2>
      <div class="meta-row">
        <span class="chip">{{ typeLabel(view.session.interviewType) }}</span>
        <span class="chip">{{ difficultyLabel(view.session.difficulty) }}</span>
        <el-button size="small" @click="download">导出 Markdown</el-button>
        <router-link :to="'/interviews/' + view.session.id + '/replay'">逐题回放</router-link>
      </div>
      <div class="score-hero">
        <div>
          <div class="muted">总分</div>
          <strong>{{ view.session.totalScore ?? "无法评分" }}</strong>
        </div>
        <div>
          <div class="muted">等级</div>
          <strong>{{ view.session.grade }}</strong>
        </div>
      </div>
      <p class="muted">{{ totalRule }}</p>
      <p v-if="view.report?.haltReason" class="muted">结束原因：{{ view.report.haltReason }}</p>
    </div>
    <div class="card radar-card" v-if="dimensions">
      <h3>分维度评分</h3>
      <p v-if="dimensions.method === 'rubric-v2'" class="muted">表达结构由模型按切题、层次和细节单独评估。岗位匹配取技术与项目题均分。未考查的维度显示暂无。</p>
      <p v-else class="muted">历史报告沿用当时的估算规则，分项结果仅供参考。</p>
      <div class="radar-wrap" :class="{ partial: !completeRadar }">
        <svg v-if="completeRadar" viewBox="0 0 240 240" class="radar">
          <polygon :points="grid(10)" class="grid" />
          <polygon :points="grid(6)" class="grid" />
          <polygon :points="grid(3)" class="grid" />
          <polygon :points="radarPoints" class="area" />
          <text v-for="item in radarLabels" :key="item.label" :x="item.x" :y="item.y" text-anchor="middle">{{ item.label }} {{ item.value ?? "-" }}</text>
        </svg>
        <ul>
          <li>技术正确性：{{ dimensions.technical ?? "暂无" }}</li>
          <li>表达结构：{{ dimensions.expression ?? "暂无" }}</li>
          <li>项目理解：{{ dimensions.project ?? "暂无" }}</li>
          <li>岗位匹配：{{ dimensions.jobMatch ?? "暂无" }}</li>
        </ul>
      </div>
    </div>
    <div class="card" v-if="historyItems.length">
      <h3>与历史成绩对比</h3>
      <p v-if="view.historyCompare?.delta != null">相对上一场：{{ view.historyCompare.delta }}</p>
      <div v-for="item in historyItems" :key="item.id" class="muted">第 {{ item.id }} 场 · {{ item.totalScore ?? "无法评分" }} · {{ item.grade }}</div>
    </div>
    <div class="card" v-if="weakPoints.length">
      <h3>本场没讲到的内容</h3>
      <ul class="weak-list">
        <li v-for="(w, idx) in weakPoints" :key="'w' + idx">
          {{ w.topic }}：{{ w.point_text }}<span v-if="w.code_ref?.file" class="muted">（{{ w.code_ref.file }} 第 {{ w.code_ref.start }}-{{ w.code_ref.end }} 行）</span>
        </li>
      </ul>
    </div>
    <details class="card topic-card" v-for="group in groups" :key="group.topic" open>
      <summary>
        <strong>{{ group.topic }}</strong>
        <span class="muted"> · {{ group.turns.length }} 轮 · 主题得分 {{ group.score }}</span>
      </summary>
      <div v-for="turn in group.turns" :key="turn.turnNo" class="turn">
        <p>
          <span class="tag" v-if="turn.isFollowup">追问</span>
          第 {{ turn.turnNo }} 轮：{{ turn.question }}
          <strong> · {{ turn.score }} · {{ turn.grade }}</strong>
        </p>
        <p class="muted answer">回答：{{ turn.answer }}</p>
        <div v-if="turn.missed.length">没讲到：{{ turn.missed.join("；") }}</div>
        <div v-else class="muted">没讲到：无</div>
        <p v-if="turn.reference">参考答案：{{ turn.reference }}</p>
        <p v-if="turn.improvement">改进建议：{{ turn.improvement }}</p>
        <div v-if="turn.problems.length" class="err">{{ turn.problems.join("；") }}</div>
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from "element-plus";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { asList, difficultyLabel, typeLabel } from "../labels";

const route = useRoute();
const auth = useAuthStore();
const view = ref<any>(null);
const fallbackRule = "总分是各轮得分的加权平均：普通题权重 1，追问权重 0.5。某一轮无法评分时，该轮不计入；如果没有任何可计分的轮次，总分显示为无法评分。";
const totalRule = computed(() => view.value?.report?.totalRule || fallbackRule);
const weakPoints = computed(() => (view.value?.report?.weakPoints || []) as any[]);
const dimensions = computed(() => view.value?.report?.dimensions || null);
const completeRadar = computed(() => {
  const d = dimensions.value;
  return d && [d.technical, d.expression, d.project, d.jobMatch].every(Number.isFinite);
});
const historyItems = computed(() => view.value?.historyCompare?.previous || []);

function questionOf(turnNo: number) {
  return (view.value.questions || []).find((q: any) => q.turnNo === turnNo) || {};
}
function evalOf(turnNo: number) {
  return (view.value.evaluations || []).find((e: any) => e.turnNo === turnNo)?.evaluation || {};
}
function claimText(claim: any) {
  if (typeof claim === "string") return claim;
  return `${claim.claim || "与代码不符的说法"}${claim.reason ? "：" + claim.reason : ""}`;
}

const groups = computed(() => {
  const out: any[] = [];
  const byTopic = new Map<string, any>();
  for (const item of view.value?.evaluations || []) {
    const q = questionOf(item.turnNo);
    const topic = String(q.topic || "未标注主题");
    if (!byTopic.has(topic)) {
      const g = { topic, turns: [] as any[], score: "" };
      byTopic.set(topic, g);
      out.push(g);
    }
    const ev = item.evaluation || {};
    const missed = asList(ev.missedPoints).map(String);
    const codeQuestion = q.questionKind === "code";
    const problems = codeQuestion ? [
      ...asList(ev.incorrectClaims).map((c: any) => "与代码矛盾：" + claimText(c)),
      ...asList(ev.unknownIdentifiers).map((n: any) => "仓库里查不到：" + n),
    ] : [];
    byTopic.get(topic).turns.push({
      turnNo: item.turnNo,
      isFollowup: !!q.isFollowup,
      question: q.questionText || "",
      answer: item.answerText,
      score: ev.score ?? "无法评分",
      grade: ev.grade || "",
      missed,
      problems,
      raw: ev.score,
      reference: ev.referenceAnswer || q.referenceAnswer || "",
      improvement: ev.improvement || "",
    });
  }
  for (const g of out) {
    let sum = 0, weight = 0;
    for (const t of g.turns) {
      if (typeof t.raw !== "number") continue;
      const w = t.isFollowup ? 0.5 : 1;
      sum += t.raw * w;
      weight += w;
    }
    g.score = weight ? (Math.round((sum / weight) * 10) / 10).toString() : "无法评分";
  }
  return out;
});

function polar(score: number, index: number) {
  const angle = (-Math.PI / 2) + index * (Math.PI / 2);
  const r = Math.max(0, Math.min(11.2, score || 0)) * 7.8;
  return [120 + r * Math.cos(angle), 120 + r * Math.sin(angle)];
}
function grid(score: number) {
  return [0, 1, 2, 3].map((i) => polar(score, i).join(",")).join(" ");
}
const radarPoints = computed(() => {
  const d = dimensions.value || {};
  return [d.technical, d.expression, d.project, d.jobMatch].map((v, i) => polar(Number(v || 0), i).join(",")).join(" ");
});
const radarLabels = computed(() => {
  const d = dimensions.value || {};
  const labels = [
    ["技术", d.technical],
    ["表达", d.expression],
    ["项目", d.project],
    ["匹配", d.jobMatch],
  ];
  return labels.map((item, i) => {
    const [x, y] = polar(11.2, i);
    return { label: item[0], value: item[1], x, y };
  });
});

async function download() {
  try {
    await exportReport();
  } catch {
    ElMessage.error("报告导出失败，请检查登录状态和网络后重试");
  }
}

async function exportReport() {
  const token = localStorage.getItem("mianma_token");
  const resp = await fetch(`/api/interviews/${route.params.id}/export`, {
    headers: token ? { Authorization: "Bearer " + token } : {},
  });
  if (!resp.ok || resp.headers.get("content-type")?.includes("application/json")) {
    throw new Error("报告导出失败");
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `interview-${route.params.id}.md`;
  a.click();
  URL.revokeObjectURL(url);
}

onMounted(async () => {
  const { data } = await http.get(`/interviews/${route.params.id}`);
  view.value = data.data;
  auth.pageMode = "";
});
onUnmounted(() => {
  auth.pageMode = "";
});
</script>

<style scoped>
.score-hero {
  display: grid;
  grid-template-columns: repeat(2, minmax(120px, 180px));
  gap: 12px;
  margin: 8px 0 14px;
}
.score-hero > div {
  padding: 14px 16px;
  border-radius: 14px;
  background: #f4f8f8;
  border: 1px solid var(--line);
}
.score-hero strong { display: block; margin-top: 4px; font-size: 28px; }
.radar-wrap { display: grid; grid-template-columns: 240px 1fr; gap: 16px; align-items: center; }
.radar-wrap.partial { grid-template-columns: 1fr; }
.radar { width: 240px; height: 240px; }
.radar .grid { fill: none; stroke: #d5e0e4; }
.radar .area { fill: rgba(15, 110, 106, 0.25); stroke: #0f6e6a; }
.radar text { font-size: 11px; fill: #31444e; }
.weak-list { margin: 8px 0 0 18px; padding: 0; }
.topic-card summary { cursor: pointer; }
.turn { border-top: 1px solid var(--line); padding: 12px 0 4px; }
.turn p { margin: 4px 0; }
.answer { white-space: pre-wrap; }
@media (max-width: 720px) { .radar-wrap { grid-template-columns: 1fr; } }
</style>
