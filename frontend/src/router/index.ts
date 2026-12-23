import { createRouter, createWebHistory } from "vue-router";
import LoginView from "../views/LoginView.vue";
import HomeView from "../views/HomeView.vue";
import TargetView from "../views/TargetView.vue";
import InterviewView from "../views/InterviewView.vue";
import ReportView from "../views/ReportView.vue";
import WeakView from "../views/WeakView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: LoginView },
    { path: "/", component: HomeView },
    { path: "/targets/:id", component: TargetView },
    { path: "/interviews/:id", component: InterviewView },
    { path: "/interviews/:id/report", component: ReportView },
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
