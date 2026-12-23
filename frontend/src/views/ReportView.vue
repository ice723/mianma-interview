<template>
  <div class="page" v-if="view">
    <div class="card">
      <h2>复盘报告</h2>
      <p class="muted">模式：{{ modeLabel(view.session.modelMode) }}</p>
      <p v-if="view.session.modelMode === 'mock'" class="mock-inline">本报告是模拟规则结果，不能当成真实模型评分。</p>
      <p>总分：{{ view.session.totalScore ?? "无法评分" }} · 等级：{{ view.session.grade }}</p>
      <p class="muted">{{ totalRule }}</p>
      <p v-if="view.report?.haltReason" class="muted">结束原因：{{ view.report.haltReason }}</p>
    </div>
    <div class="card" v-if="weakPoints.length">
      <h3>本场没讲到的内容</h3>
      <ul>
        <li v-for="(w, idx) in weakPoints" :key="'w' + idx">
          {{ w.topic }}：{{ w.point_text }}<span v-if="w.code_ref?.file" class="muted">（{{ w.code_ref.file }} 第 {{ w.code_ref.start }}-{{ w.code_ref.end }} 行）</span>
        </li>
      </ul>
    </div>
    <details class="card" v-for="group in groups" :key="group.topic" open>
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
        <div v-if="turn.problems.length" class="err">{{ turn.problems.join("；") }}</div>
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
import { modeLabel } from "../labels";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { asList } from "../labels";

const route = useRoute();
const auth = useAuthStore();
const view = ref<any>(null);
const fallbackRule = "总分是各轮得分的加权平均：普通题权重 1，追问权重 0.5。某一轮无法评分时，该轮不计入；如果没有任何可计分的轮次，总分显示为无法评分。";
const totalRule = computed(() => view.value?.report?.totalRule || fallbackRule);
const weakPoints = computed(() => (view.value?.report?.weakPoints || []) as any[]);

function questionOf(turnNo: number) {
  return (view.value.questions || []).find((q: any) => q.turnNo === turnNo) || {};
}
function claimText(claim: any) {
  if (typeof claim === "string") return claim;
  return `${claim.claim || "与代码不符的说法"}${claim.reason ? "：" + claim.reason : ""}`;
}

// 按主题分组，每个主题可以折叠；每轮只列关键遗漏、矛盾说法和查不到的类名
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
    const problems = [
      ...asList(ev.incorrectClaims).map((c: any) => "与代码矛盾：" + claimText(c)),
      ...asList(ev.unknownIdentifiers).map((n: any) => "仓库里查不到：" + n),
    ];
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

onMounted(async () => {
  const { data } = await http.get(`/interviews/${route.params.id}`);
  view.value = data.data;
  auth.pageMode = view.value?.session?.modelMode || "";
});
onUnmounted(() => {
  auth.pageMode = "";
});
</script>

<style scoped>
.mock-inline { color: #8a4b12; font-weight: 700; }
.err { color: #a33; }
ul { margin: 6px 0 10px 18px; padding: 0; }
summary { cursor: pointer; }
.turn { border-top: 1px solid var(--line); padding: 6px 0; }
.turn p { margin: 4px 0; }
.answer { white-space: pre-wrap; }
.tag { background: #eef; padding: 0 6px; border-radius: 4px; margin-right: 4px; }
</style>
