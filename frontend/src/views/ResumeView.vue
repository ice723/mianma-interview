<template>
  <div class="page">
    <div class="page-head">
      <div>
        <p class="page-kicker">保存后可反复使用</p>
        <h2>简历管理与分析</h2>
        <p class="muted">粘贴文本，或上传 PDF / DOCX。分析会给出技能、项目、经历画像，以及和 JD 的匹配建议。</p>
      </div>
    </div>
    <div class="home-grid">
      <div class="card">
        <el-form label-position="top">
          <el-form-item label="简历名称"><el-input v-model="form.title" /></el-form-item>
          <el-form-item label="对照用的岗位要求（可选）"><el-input v-model="form.jdText" type="textarea" :rows="4" /></el-form-item>
          <el-form-item label="简历文本"><el-input v-model="form.resumeText" type="textarea" :rows="8" /></el-form-item>
          <el-form-item label="或上传文件">
            <label class="file-pick">
              <input type="file" accept=".pdf,.docx" @change="onFile" />
              <span class="file-btn">选择 PDF / DOCX</span>
              <span class="file-name">{{ file?.name || "未选择文件" }}</span>
            </label>
          </el-form-item>
          <el-button type="primary" :loading="saving" @click="save">保存并分析</el-button>
        </el-form>
        <p v-if="error" class="err">{{ error }}</p>
      </div>
      <div class="card">
        <h3>已保存的简历</h3>
        <div v-if="!list.length" class="empty">还没有保存的简历。</div>
        <router-link v-for="item in list" :key="item.id" :to="'/resumes/' + item.id" class="target-row">
          <div>
            <strong>{{ item.title }}</strong>
            <div class="muted">{{ item.fileName || "文本简历" }}</div>
          </div>
          <span class="tag">查看分析</span>
        </router-link>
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
const router = useRouter();
const list = ref<any[]>([]);
const saving = ref(false);
const error = ref("");
const file = ref<File | null>(null);
const form = reactive({
  title: "实习简历",
  jdText: "熟悉 Java 和 Spring Boot。了解权限设计和接口调用。有 Python 服务协作经验更好。",
  resumeText: "做过智企知识库项目，使用 Spring Boot、JWT 登录、权限隔离，并用 Python 做检索服务。",
});

function onFile(e: Event) {
  file.value = (e.target as HTMLInputElement).files?.[0] || null;
}

async function load() {
  const { data } = await http.get("/resumes");
  list.value = data.data || [];
}

async function save() {
  saving.value = true;
  error.value = "";
  try {
    const body = new FormData();
    body.append("title", form.title);
    body.append("resumeText", form.resumeText);
    body.append("jdText", form.jdText);
    if (file.value) body.append("resumeFile", file.value);
    const { data } = await http.post("/resumes", body);
    router.push("/resumes/" + data.data.id);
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
.home-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(280px, 0.8fr);
  gap: 16px;
}
.target-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  padding: 12px 0;
  border-top: 1px solid var(--line);
}
@media (max-width: 900px) {
  .home-grid { grid-template-columns: 1fr; }
}
</style>
