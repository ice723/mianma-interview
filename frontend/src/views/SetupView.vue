<template>
  <div class="page" v-if="detail">
    <div class="page-head">
      <div>
        <p class="page-kicker">开始前确认</p>
        <h2>面试设置</h2>
        <p class="muted">{{ detail.target.title }} · 选好类型、难度和题量后再开始。仓库可选。</p>
      </div>
    </div>
    <div class="card setup-card">
      <el-form label-position="top">
        <el-form-item label="面试类型">
          <el-radio-group v-model="form.interviewType">
            <el-radio-button label="COMPREHENSIVE">综合</el-radio-button>
            <el-radio-button label="TECH">技术</el-radio-button>
            <el-radio-button label="PROJECT">项目深挖</el-radio-button>
            <el-radio-button label="HR">HR</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="难度">
          <el-radio-group v-model="form.difficulty">
            <el-radio-button label="INTERN">实习</el-radio-button>
            <el-radio-button label="CAMPUS">校招</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="'轮数上限（含追问） · ' + form.maxTurns + ' 轮'">
          <el-slider v-model="form.maxTurns" :min="4" :max="12" :step="1" show-stops />
        </el-form-item>
        <el-form-item label="是否关联代码仓库">
          <el-switch :model-value="form.interviewType !== 'HR' && form.useRepo" @update:model-value="form.useRepo = Boolean($event)" :disabled="!hasRepo || form.interviewType === 'HR'" />
          <p class="muted">{{ form.interviewType === "HR" ? "HR 面试不出代码题。" : hasRepo ? "打开后，只在项目深挖环节插入少量对照代码的题。" : "这个目标没有关联仓库，将按 JD 和简历走常规面试。" }}</p>
        </el-form-item>
        <el-button type="primary" :loading="starting" @click="start">开始面试</el-button>
      </el-form>
      <p v-if="error" class="err">{{ error }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const detail = ref<any>(null);
const starting = ref(false);
const error = ref("");
const form = reactive({
  interviewType: "COMPREHENSIVE",
  difficulty: "INTERN",
  maxTurns: 6,
  useRepo: false,
});
const hasRepo = computed(() => Boolean(detail.value?.repo?.localRoot || detail.value?.repo?.status === "READY"));

onMounted(async () => {
  const { data } = await http.get("/targets/" + route.params.id);
  detail.value = data.data;
  form.useRepo = hasRepo.value;
  auth.pageMode = detail.value?.target?.modelMode || "";
});

async function start() {
  starting.value = true;
  error.value = "";
  try {
    const { data } = await http.post("/targets/" + route.params.id + "/interviews", {
      interviewType: form.interviewType,
      difficulty: form.difficulty,
      maxTurns: form.maxTurns,
      maxTopics: form.maxTurns,
      useRepo: form.interviewType !== "HR" && form.useRepo,
    });
    router.push("/interviews/" + data.data.id);
  } catch (e: any) {
    error.value = e.message;
  } finally {
    starting.value = false;
  }
}
</script>
