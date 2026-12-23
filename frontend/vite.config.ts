import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 8090,
    proxy: {
      "/api": "http://127.0.0.1:8081",
    },
  },
  preview: {
    port: 8090,
    proxy: {
      "/api": "http://127.0.0.1:8081",
    },
  },
});
