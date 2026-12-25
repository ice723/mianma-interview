<template>
  <div class="page" v-if="detail">
    <div class="page-head">
      <div>
        <p class="page-kicker">结构化画像</p>
        <h2>{{ detail.resume.title }}</h2>
        <p class="muted">{{ analysis?.match?.summary || "已保存，可继续对照岗位要求。" }}</p>
      </div>
      <el-button @click="reanalyze" :loading="loading">按当前 JD 重新分析</el-button>
    </div>
    <div class="card">
      <el-input v-model="jdText" type="textarea" :rows="3" placeholder="可选：贴一段 JD，查看匹配和优化建议" />
    </div>
    <div class="grid">
      <div class="card">
        <h3>技能</h3>
        <div class="meta-row">
          <span v-for="item in profile.skills || []" :key="item" class="chip">{{ item }}</span>
          <span v-if="!(profile.skills || []).length" class="muted">暂未识别到技能</span>
        </div>
        <h3>项目</h3>
        <ul v-if="(profile.projects || []).length"><li v-for="item in profile.projects" :key="item">{{ item }}</li></ul>
        <p v-else class="muted">简历里还没有单独的项目段落。</p>
        <h3>经历</h3>
        <ul v-if="(profile.experiences || []).length"><li v-for="item in profile.experiences" :key="item">{{ item }}</li></ul>
        <p v-else class="muted">简历里还没有单独的实习或工作经历。</p>
        <h3>教育</h3>
        <ul v-if="(profile.education || []).length"><li v-for="item in profile.education" :key="item">{{ item }}</li></ul>
        <p v-else class="muted">简历里还没有单独的教育背景。</p>
      </div>
      <div class="card">
        <h3>与 JD 的匹配</h3>
        <p v-if="analysis?.match?.score != null">匹配分：{{ analysis.match.score }} / 10</p>
        <p class="muted">{{ analysis?.match?.summary }}</p>
        <div v-for="item in analysis?.match?.matched || []" :key="'m' + item.requirement" class="hit">对上：{{ item.requirement }}</div>
        <div v-for="item in analysis?.match?.missing || []" :key="'x' + item.requirement" class="miss">未体现：{{ item.requirement }}</div>
        <h3>优化建议</h3>
        <ul><li v-for="item in analysis?.suggestions || []" :key="item">{{ item }}</li></ul>
      </div>
    </div>
    <div class="card">
      <h3>简历原文</h3>
      <pre class="plain">{{ detail.resume.contentText }}</pre>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";

const route = useRoute();
const auth = useAuthStore();
const detail = ref<any>(null);
const jdText = ref("熟悉 Java 和 Spring Boot。了解权限设计和接口调用。");
const loading = ref(false);
const analysis = computed(() => detail.value?.analysis || {});
const profile = computed(() => analysis.value?.profile || {});

async function load() {
  const { data } = await http.get("/resumes/" + route.params.id);
  detail.value = data.data;
}

async function reanalyze() {
  loading.value = true;
  try {
    const body = new URLSearchParams();
    body.append("jdText", jdText.value);
    const { data } = await http.post("/resumes/" + route.params.id + "/analyze", body);
    detail.value = data.data;
  } finally {
    loading.value = false;
  }
}

auth.pageMode = "";
onMounted(load);
</script>

<style scoped>
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.hit, .miss { padding: 8px 0; border-top: 1px solid var(--line); }
.miss { color: var(--danger); }
.plain { white-space: pre-wrap; background: #f6f8f8; color: inherit; }
@media (max-width: 900px) { .grid { grid-template-columns: 1fr; } }
</style>
