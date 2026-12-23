<template>
  <div class="page">
    <div class="card">
      <h2>新建目标岗位</h2>
      <p class="muted">贴 JD、简历，再给公开仓库地址或 zip。系统只读解析代码，不会运行仓库里的程序。</p>
      <el-form label-width="110px">
        <el-form-item label="岗位名称"><el-input v-model="form.title" /></el-form-item>
        <el-form-item label="岗位要求"><el-input v-model="form.jdText" type="textarea" :rows="5" /></el-form-item>
        <el-form-item label="简历文本"><el-input v-model="form.resumeText" type="textarea" :rows="5" /></el-form-item>
        <el-form-item label="简历 PDF"><input type="file" accept=".pdf" @change="onResume" /></el-form-item>
        <el-form-item label="仓库地址"><el-input v-model="form.repoUrl" placeholder="https://github.com/owner/repo" /></el-form-item>
        <el-form-item label="或上传 zip"><input type="file" accept=".zip" @change="onZip" /></el-form-item>
        <el-button type="primary" :loading="saving" @click="create">保存并开始对照</el-button>
      </el-form>
      <p v-if="error" class="err">{{ error }}</p>
    </div>
    <div class="card">
      <h3>我的目标岗位</h3>
      <div v-for="item in list" :key="item.id" class="row">
        <router-link :to="'/targets/' + item.id">{{ item.title }}</router-link>
        <span class="tag">{{ statusLabel(item.status) }}</span>
        <span class="muted">{{ modeLabel(item.modelMode) }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();
import { modeLabel, statusLabel } from "../labels";

const router = useRouter();
const list = ref<any[]>([]);
const saving = ref(false);
const error = ref("");
const resumeFile = ref<File | null>(null);
const zipFile = ref<File | null>(null);
const form = reactive({
  title: "AI 应用开发实习",
  jdText: "熟悉 Java 和 Spring Boot。了解权限设计和接口调用。有 Python 服务协作经验更好。了解 SSE 或流式输出。",
  resumeText: "做过智企知识库项目，使用 Spring Boot、JWT 登录、权限隔离，并用 Python 做检索服务。",
  repoUrl: "https://github.com/ice723/zhiqi-kb-pro",
});

function onResume(e: Event) {
  resumeFile.value = (e.target as HTMLInputElement).files?.[0] || null;
}
function onZip(e: Event) {
  zipFile.value = (e.target as HTMLInputElement).files?.[0] || null;
}

async function load() {
  const { data } = await http.get("/targets");
  list.value = data.data || [];
}

async function create() {
  saving.value = true;
  error.value = "";
  try {
    const body = new FormData();
    body.append("title", form.title);
    body.append("jdText", form.jdText);
    body.append("resumeText", form.resumeText);
    if (form.repoUrl) body.append("repoUrl", form.repoUrl);
    if (resumeFile.value) body.append("resumeFile", resumeFile.value);
    if (zipFile.value) body.append("repoZip", zipFile.value);
    const { data } = await http.post("/targets", body);
    router.push("/targets/" + data.data.id);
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
.row { display: flex; gap: 12px; align-items: center; padding: 8px 0; border-top: 1px solid var(--line); }
.err { color: #a33; }
</style>
