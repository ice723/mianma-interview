<template>
  <div class="page">
    <div class="page-head">
      <div>
        <p class="page-kicker">针对缺口再练一次</p>
        <h2>薄弱点</h2>
        <p class="muted">漏掉的得分点会记在这里。可以单独重答，系统会记录掌握情况。</p>
      </div>
    </div>
    <div class="card">
      <div v-if="!list.length" class="empty">还没有薄弱点。完成一场面试后，没讲到的内容会记在这里。</div>
      <article v-for="item in list" :key="item.id" class="weak-row">
        <div class="weak-main">
          <strong>{{ item.pointText }}</strong>
          <div class="muted">{{ item.topic }} · 漏了 {{ item.missCount }} 次<span v-if="item.practiceCount"> · 已练 {{ item.practiceCount }} 次</span><span v-if="item.lastPracticeScore != null"> · 最近练习 {{ item.lastPracticeScore }}</span></div>
          <div v-if="activeId === item.id" class="practice">
            <el-input v-model="answer" type="textarea" :rows="4" placeholder="针对这条薄弱点重新作答" />
            <el-button type="primary" :loading="saving" @click="practice(item.id)">提交练习</el-button>
            <p v-if="result" class="muted">本次得分 {{ result.score ?? "无法评分" }} · {{ result.grade || "" }} · {{ result.mastered ? "已掌握" : "仍待复习" }}</p>
            <p v-if="error" class="err">{{ error }}</p>
          </div>
        </div>
        <div class="weak-side">
          <span class="tag" :class="item.status === '已掌握' ? 'tag-ok' : 'tag-warn'">{{ item.status }}</span>
          <el-button size="small" @click="open(item.id)">再练一次</el-button>
        </div>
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
const activeId = ref<number | null>(null);
const answer = ref("");
const saving = ref(false);
const error = ref("");
const result = ref<any>(null);

async function load() {
  const { data } = await http.get("/weak-points");
  list.value = data.data || [];
}

function open(id: number) {
  activeId.value = id;
  answer.value = "";
  result.value = null;
  error.value = "";
}

async function practice(id: number) {
  saving.value = true;
  error.value = "";
  try {
    const { data } = await http.post("/weak-points/" + id + "/practice", { answerText: answer.value });
    result.value = {
      ...(data.data.evaluation || {}),
      mastered: data.data.practice?.mastered === 1,
      score: data.data.practice?.score,
      grade: data.data.practice?.grade,
    };
    await load();
  } catch (e: any) {
    error.value = e.message;
  } finally {
    saving.value = false;
  }
}

auth.pageMode = "";
onMounted(load);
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
.weak-main { flex: 1; }
.weak-side { display: flex; flex-direction: column; gap: 8px; align-items: flex-end; }
.practice { margin-top: 10px; display: grid; gap: 8px; }
</style>
