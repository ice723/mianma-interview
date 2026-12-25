<template>
  <div class="page" v-if="detail">
    <div class="card hero-card">
      <p class="page-kicker">目标岗位</p>
      <div class="hero-top">
        <div>
          <h2>{{ detail.target.title }}</h2>
          <div class="meta-row">
            <span class="chip">状态：{{ statusLabel(detail.target.status) }}</span>
            <span class="chip">模式：{{ modeLabel(detail.target.modelMode) }}</span>
          </div>
        </div>
        <el-button v-if="detail.target.status === 'READY'" type="primary" @click="start">开始模拟面试</el-button>
      </div>
      <p v-if="detail.target.errorMessage" class="err">{{ detail.target.errorMessage }}</p>
      <p v-if="detail.repo" class="repo-line">仓库：{{ detail.repo.repoUrl || "上传的 zip" }} · commit {{ detail.repo.commitSha || "未记录" }} · 文件 {{ detail.repo.fileCount }}</p>
    </div>
    <div class="card">
      <h3>三方对照</h3>
      <p class="muted">每条 JD 要求都会看简历有没有写、代码里有没有实现。简历写了但代码找不到，会单独标出来。</p>
      <div v-if="!detail.gaps?.length" class="empty">对照结果还在生成，完成后会列在这里。</div>
      <article v-for="gap in detail.gaps" :key="gap.id" class="gap">
        <div class="gap-head">
          <strong>{{ gap.requirementText }}</strong>
          <span class="tag" :class="gapClass(gap.status)">{{ gapLabel(gap.status) }}</span>
        </div>
        <div class="muted">{{ gap.note }}</div>
        <div class="evidence">
          <div><span class="muted">简历：</span>{{ gap.resumeEvidence }}</div>
          <div class="muted">对照证据：</div>
          <ul v-if="parseEvidence(gap.codeEvidence).items.length">
            <li v-for="(item, idx) in parseEvidence(gap.codeEvidence).items" :key="idx">{{ evidenceLine(item) }}</li>
          </ul>
          <div v-else>无</div>
          <div v-if="parseEvidence(gap.codeEvidence).compare.length" class="muted">可对比的相近实现：</div>
          <ul v-if="parseEvidence(gap.codeEvidence).compare.length">
            <li v-for="(item, idx) in parseEvidence(gap.codeEvidence).compare" :key="'c' + idx">{{ evidenceLine(item) }}</li>
          </ul>
        </div>
      </article>
    </div>
    <div class="card">
      <h3>历史场次</h3>
      <div v-if="!sessions.length" class="empty">无</div>
      <router-link
        v-for="item in sessions"
        :key="item.id"
        class="session-row"
        :to="item.status === 'FINISHED' ? '/interviews/' + item.id + '/report' : '/interviews/' + item.id"
      >
        <span>第 {{ item.seq }} 场 · {{ statusLabel(item.status) }}</span>
        <span class="muted">{{ item.grade || "" }}</span>
      </router-link>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { evidenceLine, modeLabel, parseEvidence, statusLabel } from "../labels";

const route = useRoute();
const auth = useAuthStore();
const router = useRouter();
const detail = ref<any>(null);
const sessions = ref<any[]>([]);
let timer: number | undefined;

async function load() {
  const { data } = await http.get(`/targets/${route.params.id}`);
  detail.value = data.data;
  auth.pageMode = detail.value?.target?.modelMode || "";
  const s = await http.get(`/targets/${route.params.id}/sessions`);
  sessions.value = s.data.data || [];
}

async function start() {
  const { data } = await http.post(`/targets/${route.params.id}/interviews`);
  router.push("/interviews/" + data.data.id);
}

function gapLabel(status: string) {
  return ({
    COVERED: "简历和代码都有",
    CODE_ONLY: "简历没写但代码有",
    RESUME_ONLY: "简历写了但代码找不到",
    MISSING: "简历和代码都没有",
  } as any)[status] || status;
}

function gapClass(status: string) {
  return ({
    COVERED: "tag-ok",
    CODE_ONLY: "tag-neutral",
    RESUME_ONLY: "tag-warn",
    MISSING: "tag-miss",
  } as any)[status] || "";
}

onMounted(async () => {
  await load();
  timer = window.setInterval(load, 2000);
});
onUnmounted(() => { if (timer) window.clearInterval(timer); });
onUnmounted(() => {
  auth.pageMode = "";
});
</script>

<style scoped>
.hero-top {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
}
.repo-line {
  margin: 0;
  color: #31444e;
  word-break: break-all;
}
.gap {
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 14px 16px;
  margin-top: 12px;
  background: #fbfcfc;
}
.gap-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 6px;
}
.evidence { margin-top: 8px; }
.session-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 0;
  border-top: 1px solid var(--line);
}
.session-row:hover { color: var(--accent); }
ul { margin: 6px 0 0 18px; padding: 0; }
li { margin: 3px 0; word-break: break-all; }
</style>
