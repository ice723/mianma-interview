<template>
  <div class="page">
    <div class="page-head">
      <div>
        <p class="page-kicker">跨目标回看</p>
        <h2>面试记录</h2>
        <p class="muted">可以按状态和类型筛选，并打开逐题回放。</p>
      </div>
    </div>
    <div class="card filters">
      <el-select v-model="status" clearable placeholder="状态" style="width:160px" @change="load">
        <el-option label="已完成" value="FINISHED" />
        <el-option label="等待回答" value="WAITING_ANSWER" />
        <el-option label="已暂停" value="PAUSED" />
        <el-option label="失败" value="FAILED" />
      </el-select>
      <el-select v-model="interviewType" clearable placeholder="类型" style="width:160px" @change="load">
        <el-option label="综合" value="COMPREHENSIVE" />
        <el-option label="技术" value="TECH" />
        <el-option label="项目深挖" value="PROJECT" />
        <el-option label="HR" value="HR" />
      </el-select>
    </div>
    <div class="card">
      <div v-if="!list.length" class="empty">还没有面试记录。</div>
      <article v-for="item in list" :key="item.id" class="row">
        <div>
          <strong>{{ item.targetTitle || "未命名岗位" }}</strong>
          <div class="muted">{{ typeLabel(item.interviewType) }} · {{ difficultyLabel(item.difficulty) }} · {{ statusLabel(item.status) }}</div>
        </div>
        <div class="actions">
          <span class="tag">{{ item.grade || "未出分" }} {{ item.totalScore ?? "" }}</span>
          <router-link :to="item.status === 'FINISHED' ? '/interviews/' + item.id + '/report' : '/interviews/' + item.id">进入</router-link>
          <router-link :to="'/interviews/' + item.id + '/replay'">回放</router-link>
        </div>
      </article>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
import { difficultyLabel, statusLabel, typeLabel } from "../labels";

const auth = useAuthStore();
const list = ref<any[]>([]);
const status = ref("");
const interviewType = ref("");

async function load() {
  const { data } = await http.get("/interviews", { params: { status: status.value, interviewType: interviewType.value } });
  list.value = data.data || [];
}

auth.pageMode = "";
onMounted(load);
</script>

<style scoped>
.filters { display: flex; gap: 12px; }
.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 0;
  border-top: 1px solid var(--line);
}
.actions { display: flex; gap: 12px; align-items: center; }
.actions a { color: var(--accent); font-weight: 600; }
</style>
