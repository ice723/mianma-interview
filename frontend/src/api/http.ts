import axios from "axios";

const http = axios.create({ baseURL: "/api", timeout: 120000 });

http.interceptors.request.use((config) => {
  const token = localStorage.getItem("mianma_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use((resp) => {
  const body = resp.data;
  if (body && typeof body.code === "number" && body.code !== 0) {
    return Promise.reject(new Error(body.message || "请求失败"));
  }
  return resp;
});

export default http;
