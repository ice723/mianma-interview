<template>
  <div class="page" v-if="view">
    <div class="page-head">
      <div>
        <p class="page-kicker">逐题回放</p>
        <h2>第 {{ view.session.id }} 场</h2>
        <p class="muted">{{ statusLabel(view.session.status) }} · {{ view.session.grade || "" }} {{ view.session.totalScore ?? "" }}</p>
      </div>
    </div>
    <article v-for="turn in view.turns" :key="turn.turnNo" class="card">
      <div class="meta-row">
        <span class="chip">第 {{ turn.turnNo }} 轮</span>
        <span class="chip">{{ turn.topic }}</span>
        <span v-if="turn.isFollowup" class="tag tag-warn">追问</span>
      </div>
      <h3>{{ turn.questionText }}</h3>
      <p class="answer">回答：{{ turn.answerText || "尚未作答" }}</p>
      <p>得分：{{ turn.score ?? "尚未评分" }} · {{ turn.grade || "" }}</p>
      <p v-if="turn.comment" class="muted">点评：{{ turn.comment }}</p>
      <p v-if="turn.referenceAnswer">参考答案：{{ turn.referenceAnswer }}</p>
      <p v-if="turn.improvement">改进建议：{{ turn.improvement }}</p>
      <div v-if="turn.questionKind === 'code' && (turn.codeRefs || []).length">
        <div class="muted">代码位置：</div>
        <ul><li v-for="(item, idx) in turn.codeRefs" :key="idx">{{ evidenceLine(item) }}</li></ul>
      </div>
    </article>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { evidenceLine, statusLabel } from "../labels";

const route = useRoute();
const auth = useAuthStore();
const view = ref<any>(null);
auth.pageMode = "";
onMounted(async () => {
  const { data } = await http.get("/interviews/" + route.params.id + "/replay");
  view.value = data.data;
});
</script>

<style scoped>
.answer { white-space: pre-wrap; }
</style>
