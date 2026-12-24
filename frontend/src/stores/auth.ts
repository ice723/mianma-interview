import { defineStore } from "pinia";
import http from "../api/http";

export interface UserInfo {
  id: number;
  username: string;
  displayName: string;
  role: string;
}

export const useAuthStore = defineStore("auth", {
  state: () => ({
    token: localStorage.getItem("mianma_token") || "",
    user: JSON.parse(localStorage.getItem("mianma_user") || "null") as UserInfo | null,
    modelMode: localStorage.getItem("mianma_mode") || "",
    // 当前页面展示的对象（某一场面试或某个目标岗位）自己的模式；为空时顶部显示服务器当前模式
    pageMode: "",
  }),
  actions: {
    async fetchCaptcha() {
      const { data } = await http.get("/auth/captcha");
      return data.data as { captchaId: string; image: string };
    },
    async login(username: string, password: string, captchaId: string, captchaCode: string) {
      const { data } = await http.post("/auth/login", { username, password, captchaId, captchaCode });
      this.token = data.data.token;
      this.user = data.data.user;
      localStorage.setItem("mianma_token", this.token);
      localStorage.setItem("mianma_user", JSON.stringify(this.user));
    },
    async refreshMeta() {
      try {
        const { data } = await http.get("/meta");
        this.modelMode = data.data.modelMode || "";
        localStorage.setItem("mianma_mode", this.modelMode);
      } catch {
        /* 登录前也可以失败 */
      }
    },
    logout() {
      this.token = "";
      this.user = null;
      localStorage.removeItem("mianma_token");
      localStorage.removeItem("mianma_user");
    },
  },
});
