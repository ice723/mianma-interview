<template>
  <div class="page" v-if="view">
    <div class="card">
      <h2>复盘报告</h2>
      <p class="muted">模式：{{ modeLabel(view.session.modelMode) }}</p>
      <p v-if="view.session.modelMode === 'mock'" class="mock-inline">本报告是模拟规则结果，不能当成真实模型评分。</p>
      <p>总分：{{ view.session.totalScore ?? "无法评分" }} · 等级：{{ view.session.grade }}</p>
      <p class="muted">{{ totalRule }}</p>
    </div>
    <div class="card" v-for="item in view.evaluations" :key="item.turnNo">
      <h3>第 {{ item.turnNo }} 轮</h3>
      <p>{{ questionText(item.turnNo) }}</p>
      <p class="muted">回答：{{ item.answerText }}</p>
      <p>得分：{{ item.evaluation?.score ?? "无法评分" }} · {{ item.evaluation?.grade }}</p>
      <div>覆盖：</div>
      <ul v-if="asList(item.evaluation?.coveredPoints).length">
        <li v-for="(point, idx) in asList(item.evaluation?.coveredPoints)" :key="'c' + idx">{{ point }}</li>
      </ul>
      <div v-else>无</div>
      <div>遗漏：</div>
      <ul v-if="asList(item.evaluation?.missedPoints).length">
        <li v-for="(point, idx) in asList(item.evaluation?.missedPoints)" :key="'m' + idx">{{ point }}</li>
      </ul>
      <div v-else>无</div>
      <div>与代码矛盾：</div>
      <ul v-if="asList(item.evaluation?.incorrectClaims).length">
        <li v-for="(claim, idx) in asList(item.evaluation?.incorrectClaims)" :key="'x' + idx">{{ claimText(claim) }}</li>
      </ul>
      <div v-else>无</div>
      <div>查不到的标识符：</div>
      <ul v-if="asList(item.evaluation?.unknownIdentifiers).length">
        <li v-for="(name, idx) in asList(item.evaluation?.unknownIdentifiers)" :key="'u' + idx">{{ name }}</li>
      </ul>
      <div v-else>无</div>
      <div>必须提到的得分点：</div>
      <ul v-if="rubricOf(item.turnNo).must.length">
        <li v-for="(point, idx) in rubricOf(item.turnNo).must" :key="'must' + idx">{{ point }}</li>
      </ul>
      <div v-else>无</div>
      <div>加分点：</div>
      <ul v-if="rubricOf(item.turnNo).good.length">
        <li v-for="(point, idx) in rubricOf(item.turnNo).good" :key="'good' + idx">{{ point }}</li>
      </ul>
      <div v-else>无</div>
    </div>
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

function questionText(turnNo: number) {
  return (view.value.questions || []).find((q: any) => q.turnNo === turnNo)?.questionText || "";
}
function rubricOf(turnNo: number) {
  const q = (view.value.questions || []).find((item: any) => item.turnNo === turnNo);
  let rubric = q?.rubricJson ?? q?.rubric ?? {};
  if (typeof rubric === "string") {
    try { rubric = JSON.parse(rubric); } catch { rubric = {}; }
  }
  return {
    must: asList(rubric.must_points || rubric.mustPoints),
    good: asList(rubric.good_points || rubric.goodPoints),
  };
}
function claimText(claim: any) {
  if (typeof claim === "string") return claim;
  const file = claim.file || "";
  const start = claim.start ?? "";
  const end = claim.end ?? start;
  const where = file ? `（${file}，第 ${start} 行到第 ${end} 行）` : "";
  return `${claim.claim || "与代码不符的说法"}${where}${claim.reason ? "：" + claim.reason : ""}`;
}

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
ul { margin: 6px 0 10px 18px; padding: 0; }
</style>
