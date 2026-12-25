import { createRouter, createWebHistory } from "vue-router";
import LoginView from "../views/LoginView.vue";
import HomeView from "../views/HomeView.vue";
import TargetView from "../views/TargetView.vue";
import InterviewView from "../views/InterviewView.vue";
import ReportView from "../views/ReportView.vue";
import WeakView from "../views/WeakView.vue";
import ResumeView from "../views/ResumeView.vue";
import ResumeDetailView from "../views/ResumeDetailView.vue";
import SetupView from "../views/SetupView.vue";
import HistoryView from "../views/HistoryView.vue";
import ReplayView from "../views/ReplayView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: LoginView },
    { path: "/", component: HomeView },
    { path: "/resumes", component: ResumeView },
    { path: "/resumes/:id", component: ResumeDetailView },
    { path: "/targets/:id", component: TargetView },
    { path: "/targets/:id/setup", component: SetupView },
    { path: "/interviews/:id", component: InterviewView },
    { path: "/interviews/:id/report", component: ReportView },
    { path: "/interviews/:id/replay", component: ReplayView },
    { path: "/history", component: HistoryView },
    { path: "/weak", component: WeakView },
  ],
});

router.beforeEach((to) => {
  const token = localStorage.getItem("mianma_token");
  if (to.path !== "/login" && !token) {
    return "/login";
  }
  return true;
});

export default router;
